import os, sys, json, time, logging, tempfile, traceback
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
root = Path(sys.argv[2]).resolve()
cases = sys.argv[3].split(",")
sys.path.insert(0, str(repo))
os.chdir(repo)
root.mkdir(parents=True, exist_ok=True)
tmp = root / "data"
tmp.mkdir(exist_ok=True)
os.environ.setdefault("SRIT_REQUIRE_CAPABLE_MODELS", "1")
os.environ.update(PORTAL_DATA_DIR=str(tmp), PORTAL_DB_PATH=str(tmp/"fixture.db"), ENABLE_STUDENT_TOOLS="true", PYTHONIOENCODING="utf-8")
# Keep signatures valid when separate verification processes resume saved checkpoints.
import secrets
_run_root = Path(os.environ.get("SRIT_RUN_ROOT") or (r"C:\tmp\srit-v15" if os.name == "nt" else "/tmp/srit-v15"))
_run_root.mkdir(parents=True, exist_ok=True)
_secret_file = Path(os.environ.get("SRIT_SECRET_FILE") or (r"C:\cursor\stores\self\srit-v15\verification-session-secret" if os.name == "nt" else str(_run_root / "verification-session-secret")))
if not os.environ.get("PORTAL_SESSION_SECRET") and not os.environ.get("ADMIN_SECRET"):
    if not _secret_file.exists():
        _secret_file.parent.mkdir(parents=True, exist_ok=True)
        _secret_file.write_text(secrets.token_hex(32), encoding="utf8")
        try:
            os.chmod(_secret_file, 0o600)
        except OSError:
            pass
    os.environ["PORTAL_SESSION_SECRET"] = _secret_file.read_text(encoding="utf8").strip()
key = os.environ.get("GEMINI_API_KEY", "")
from portal.ai_provider import provider_key_sources
KEY_LABELS = {value: label for label, value in provider_key_sources("gemini")}

def redact(text):
    for secret in KEY_LABELS:
        text = text.replace(secret, "[REDACTED]")
    return text

class Redact(logging.Filter):
    def filter(self, record):
        record.msg = redact(record.getMessage())
        record.args = ()
        return True

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                    handlers=[logging.StreamHandler(sys.stdout)])
for h in logging.getLogger().handlers:
    h.addFilter(Redact())
logging.getLogger("httpx").setLevel(logging.WARNING)

from scripts import verify_assignment_pdfs as v
from portal import ai_provider

# Remember daily-quota pauses (fingerprints only) so later runs do not probe exhausted keys again.
import re as _re
from portal import gemini_router as _gr
_pauses = _run_root / "daily-pauses.json"
def _load_pauses():
    try:
        return json.loads(_pauses.read_text())
    except (OSError, ValueError):
        return {}
def _apply_pauses():
    for k, until in _load_pauses().items():
        model, fp = k.split("|")
        left = until - time.time()
        if left > 0:
            ai_provider.router.key_cooldown[(model, fp)] = time.monotonic() + left
            ai_provider.router.key_reason[(model, fp)] = _gr.DAILY_QUOTA
_apply_pauses()
_orig_pause = ai_provider.router.pause_key
def _pause(model, key, response, single_gateway=True):
    wait = _orig_pause(model, key, response, single_gateway)
    if _gr.failure_kind(response) == _gr.DAILY_QUOTA:
        state = _load_pauses()
        state[f"{model}|{_gr.fingerprint(key)}"] = time.time() + wait
        _pauses.write_text(json.dumps(state))
    return wait
ai_provider.router.pause_key = _pause

original_post_gemini = ai_provider._post_gemini_generate
async def traced_gemini(client, base_url, model, api_key, body):
    started = time.time()
    kind = "search" if body.get("tools") else "text"
    try:
        r = await original_post_gemini(client, base_url, model, api_key, body)
        print(f"API {time.strftime('%H:%M:%S')} {model} {kind} {r.status_code} {time.time()-started:.1f}s {KEY_LABELS.get(api_key, 'unlabelled')}", flush=True)
        if r.status_code == 200 and kind == "text":
            try:
                system = body.get("systemInstruction") or body.get("system_instruction") or {}
                prompt = json.dumps(system, ensure_ascii=False)[:500]
                text = ai_provider._extract_gemini_text(r.json())
                from portal import model_tiers
                record = dict(stage=(model_tiers.current.get() or ("",))[0], time=time.strftime("%H:%M:%S"), model=model, seconds=round(time.time()-started,2), prompt=prompt, response=text)
                line=json.dumps(record,ensure_ascii=False)
                line=redact(line)
                with (root/"model-responses.jsonl").open("a",encoding="utf8") as f: f.write(line+"\n")
            except Exception as exc:
                print("trace error",type(exc).__name__,flush=True)
        if r.status_code == 200 and kind == "text":
            try:
                c = r.json().get("candidates", [{}])[0]
                if not ai_provider._valid_gemini_object(r):
                    text = ai_provider._extract_gemini_text(r.json())
                    with (root / "invalid-responses.txt").open("a", encoding="utf-8") as f:
                        f.write(f"\n=== {model} {c.get('finishReason')} ===\n" + redact(text) + "\n")
            except Exception:
                pass
        return r
    except BaseException as e:
        print(f"API {time.strftime('%H:%M:%S')} {model} {kind} {type(e).__name__} {time.time()-started:.1f}s {KEY_LABELS.get(api_key, 'unlabelled')}", flush=True)
        raise
ai_provider._post_gemini_generate = traced_gemini

import subprocess, hashlib, shutil
from portal.pdf_engine import checkpoints, provenance

# Diagnostics only: record which plan text carries each unsupported quantity.
original_uq_init = provenance.UnsupportedQuantity.__init__
def traced_uq_init(self, missing):
    original_uq_init(self, missing)
    try:
        import inspect as _inspect
        frame = _inspect.currentframe().f_back
        while frame and "plan" not in frame.f_locals:
            frame = frame.f_back
        plan = frame.f_locals["plan"] if frame else {}
        values = sorted(missing)
        lines = [f"MISSING {values}"]
        groups = [("abstract", plan.get("abstract", []))] + [(n, b) for n, _, b in plan.get("body", [])]
        for name, group in groups:
            for block in group:
                text = json.dumps(block, ensure_ascii=False, default=str)
                found = [pair for pair in values if pair in provenance.quantities(text.replace('", "', ' | '))]
                if found:
                    lines.append(f"[{name}] {found} :: {text[:3000]}")
        with (root / f"unsupported-{active_case[0]}.txt").open("a", encoding="utf8") as f:
            f.write("\n".join(lines) + "\n\n")
    except Exception as exc:
        print("unsupported trace error", type(exc).__name__, exc, flush=True)
provenance.UnsupportedQuantity.__init__ = traced_uq_init

# Diagnostics only: keep each synthetic render that fails the page-balance audit.
from portal import routes_assignments
original_audit = routes_assignments.audit_pdf_bytes
def traced_audit(pdf_bytes, *args, **kwargs):
    out = original_audit(pdf_bytes, *args, **kwargs)
    try:
        errors = [e for e in out.get("errors") or [] if "sparse" in e]
        if errors and active_case[0]:
            n = len(list(root.glob(f"sparse-{active_case[0]}-*.pdf"))) + 1
            stem = f"sparse-{active_case[0]}-{n}-{kwargs.get('style') or 'style'}"
            (root / f"{stem}.pdf").write_bytes(pdf_bytes)
            (root / f"{stem}.txt").write_text(redact("\n".join(errors)), encoding="utf8")
    except Exception as exc:
        print("audit trace error", type(exc).__name__, flush=True)
    return out
routes_assignments.audit_pdf_bytes = traced_audit

shared = _run_root / "checkpoints"
shared.mkdir(parents=True, exist_ok=True)
original_init = checkpoints.Job.__init__
original_save = checkpoints.Job.save
active_case = [None]

# A checkpoint saved under the harness's former default department may continue when every other
# input is identical. The saved work is still reviewed and rendered under the corrected department.
original_key = routes_assignments._checkpoint_key
former_keys = {}
def carry_key(existing, req):
    key = original_key(existing, req)
    draft = dict(existing["draft"])
    if draft.get("branchCode") != "CAD":
        draft.update(branchCode="CAD", customBranch="", customDepartment="")
        try:
            former_keys[key] = original_key(dict(existing, draft=draft), req)
        except ValueError:
            pass
    return key
routes_assignments._checkpoint_key = carry_key

def resume_init(self, job_id, inputs, force=False):
    original_init(self, job_id, inputs, force)
    case = active_case[0]
    if case and not self.data and not force:
        saved = shared / (case + ".json")
        if saved.exists():
            state = json.loads(saved.read_text())
            former = former_keys.get(inputs)
            if former and state.get("input") == checkpoints.digest(former):
                print("CARRIED OVER", case, "from the former default department", flush=True)
                state["input"] = self.key
            if state.get("input") == self.key:
                self.data = state["outputs"]
                print("RESUMED", case, len(self.data), "checkpoints", flush=True)

def resume_save(self):
    original_save(self)
    case = active_case[0]
    if case:
        shutil.copyfile(self.path, shared / (case + ".json"))

checkpoints.Job.__init__ = resume_init
checkpoints.Job.save = resume_save

commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
diff = subprocess.check_output(["git", "diff", "HEAD"], cwd=repo)
untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard"], cwd=repo, text=True).splitlines()
h = hashlib.sha256(diff)
for name in sorted(untracked):
    f = repo / name
    if f.is_file():
        h.update(name.encode())
        h.update(f.read_bytes())
(root / "revision.json").write_text(json.dumps({
    "commit": commit,
    "workingTreeDirty": bool(diff or untracked),
    "workingTreeChangesSha256": h.hexdigest() if diff or untracked else None,
    "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
}, indent=2), encoding="utf8")

from fastapi.testclient import TestClient

custom = root / "custom.json"
if custom.exists():
    from scripts import assignment_fixtures
    for name, c in json.loads(custom.read_text(encoding="utf-8")).items():
        v.EXTRA_CASES[name] = (c["kind"], name, c["pages"], c["course"], c.get("mode","title"), c.get("notes",""))
        assignment_fixtures.TOPICS[name] = {"topic": c["topic"]}

orig_post = TestClient.post
counter = [0]
def post(self, url, *args, **kwargs):
    started = time.time()
    r = orig_post(self, url, *args, **kwargs)
    if str(url).endswith("/render-pdf"):
        counter[0] += 1
        idx = counter[0] - 1
        name = cases[idx] if idx < len(cases) else str(idx)
        try:
            data = r.json()
        except Exception:
            data = {"text": r.text}
        text = json.dumps({"status": r.status_code, "seconds": round(time.time()-started,2), "response": data}, indent=2, ensure_ascii=False)
        text = redact(text)
        (root / f"{name}-response.json").write_text(text, encoding="utf-8")
        print("RENDER", name, r.status_code, round(time.time()-started,2), flush=True)
        from portal import model_tiers
        (root / f"{name}-usage.json").write_text(json.dumps(model_tiers.usage(), indent=1), encoding="utf-8")
        model_tiers.reset()
    return r
TestClient.post = post

# Continue other cases if one case raises an unexpected exception.
original_verify = v.verify
failed = []
for case in cases:
    active_case[0] = case
    print("START", case, time.strftime("%H:%M:%S"), flush=True)
    out = root / case
    out.mkdir(exist_ok=True)
    counter[0] = 0
    old_cases = cases
    cases = [case]
    try:
        original_verify(out, True, [case])
    except BaseException as e:
        failed.append(case)
        msg = traceback.format_exc()
        msg = redact(msg)
        print(msg, flush=True)
        (out/"error.txt").write_text(msg, encoding="utf-8")
    finally:
        cases = old_cases
    print("END", case, time.strftime("%H:%M:%S"), flush=True)
print("FAILED CASES:", failed, flush=True)
sys.exit(1 if failed else 0)
