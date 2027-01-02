# live9f runner review and proposed patch

**Status: proposed. The owner's runner is unpatched, so G13 cannot pass and live9f stays on HOLD.** G13 can be reconsidered after the owner applies this patch, confirms the resulting hash and records it in the acknowledgement and checkpoint.

The acknowledged runner `live3.py` calls `scripts/live_dispatch_guard.py claim` before generating and applies the granted environment before importing `portal`. The review found the defects below in the runner itself. The guard and the ledger are unchanged.

## Patch identity

| | sha256 |
|---|---|
| Base `live3.py` | `23c9909c00a69c147e0df331ddcb89c64cef6327d01f8d0e5fcf22396c6f435d` |
| Patched `live3.py` | `612574cea66162f00afbf948ce877dde6aa5b9589198616c921e4d7225c8497e` |

## What the patch changes

- **STORE.** The claim store has a fixed absolute path, and the runner refuses to start from any other folder.
- **STALE.** The runner fetches the branch again immediately before calling the guard.
- **CI.** It requires the `Regression checks` workflow and its three named jobs. Each job must have checked out the expected commit or a commit with the same tree. The newest run on the handoff head must pass the same checks.
- **POSTCLAIM.** An error after the claim exists prints `CLAIMED_NOT_SENT` and exits 3. Exit 2 means this invocation claimed nothing, which includes refusing an earlier claim.
- **OUTCOME.** Success requires a complete passed review and 9 pages. Failure exits 1. The outcome is saved before submission and at the end, in the run folder and in the store.
- **REDACT.** Every discovered key is redacted separately, including in tracebacks, console output and the verifier's JSON files.

## Before and after

Tested offline on `b2f4e61` in a separate clone, with a synthetic eligible pin, mocked `gh`, a virtual clock, a mocked HTTP transport and blocked network access. The harness redirected the fixed store path into its sandbox. Except in the full-flow run, generation was mocked.

| Defect | Test | Before (acknowledged runner) | After (patched copy) |
|---|---|---|---|
| STORE | Run a copy from another folder after a claim | Claimed again and submitted, exit 0 | HOLD, exit 2, no claim |
| STALE | HOLD pushed during the wait before 08:10 | Claimed and submitted, exit 0 | Refetched; HOLD, exit 2, no claim |
| CI | Three unrelated green jobs | Accepted, exit 0 | HOLD, exit 2 |
| CI | Job checked out a different tree | Accepted, exit 0 | HOLD, exit 2 |
| CI | No CI run on the handoff head | Accepted, exit 0 | HOLD, exit 2 |
| POSTCLAIM | Ledger creation fails after the claim | HOLD, exit 2 | CLAIMED_NOT_SENT, exit 3 |
| POSTCLAIM | Unreadable guard output after the claim | HOLD, exit 2 | CLAIMED_NOT_SENT, exit 3 |
| POSTCLAIM | Ledger already used | HOLD, exit 2 | CLAIMED_NOT_SENT, exit 3 |
| OUTCOME | Dropped connection, non-JSON body, second submission | Exit 0 | Exit 1 |
| OUTCOME | HTTP 200 with an unreviewed report (mocked) | `verified: true`, exit 0 | `verified: false`, exit 1 |
| OUTCOME | Ledger corrupted before reporting | Exit 1, no `outcome.json` | Exit 1, `outcome.json` records the ledger error |
| REDACT | One key of a comma-separated `GEMINI_API_KEYS` echoed | Key leaked; `keys` = 1 | No leak; `keys` = 2 |
| REDACT | Single key in stdout, a logged traceback and `failures.json` | Key leaked | No leak |

Controls behaved the same before and after: the real held pin exits 2, `check` exits 0 without claiming, a valid run and a start at 08:09:51 exit 0, a merge commit with the same tree is accepted, and a rerun exits 2.

## Full-flow run

**The runner's own request cannot be completed by strict replay.** No recorded capture or replay scenario covers "Database connection pool sizing for web applications". The only full-flow content in `scripts/replay_content.py` is the reconstructed circuit-breaker case study. Serving that cassette strictly for the runner's topic was refused at the first planning request (`stale`), and the run ended with HTTP 503 and no exports. The unfrozen scenario author does answer that request, but it returns the circuit-breaker report unchanged, so that run is not evidence.

**Fallback: reconstructed strict replay with a substituted topic.** The harness replaced only the topic with "Circuit breaker pattern for fault tolerance in microservices" and kept the runner's `topic` input mode, 9 pages and course. One authoring pass froze 19 responses into a cassette. That pass is not evidence. A fresh process then replayed the cassette through `StrictReplay`, with each answer returned inside a Gemini response by a mocked HTTP transport. The real provider adapter, router, runner tracing and attempt ledger stayed in the path. Research retrieval and grounded search were replaced by `Flow.isolated()`, as in the repository's own replays.

| Measure | Acknowledged runner | Patched copy |
|---|---|---|
| Strict replay | 19/19 calls, 0 violations, 0 unused | 19/19 calls, 0 violations, 0 unused |
| Ledger | 19 logical, 19 physical, 19 succeeded | 19 logical, 19 physical, 19 succeeded |
| Review | passed, 10/10 sections | passed, 10/10 sections |
| Exports | 3 PDFs of 9 pages and 3 DOCX | 3 PDFs of 9 pages and 3 DOCX |
| Independent checks | Expected values present, 0 audit findings | Expected values present, 0 audit findings |
| Runner output | `verified: true`, metrics, stage budget, 2 review captures, exit 0 | Same, plus a copy of the outcome in the store |

This shows that the runner carries one successful generation through to both exports. It says nothing about live model quality, live research retrieval or the scheduled topic.

## Applying the patch

1. Save the diff below as `live3.diff` with LF line endings. On Windows, avoid `>` redirection in PowerShell 5.1.
2. In the folder holding `live3.py`, confirm the base hash, then run `git -c core.autocrlf=false apply live3.diff`.
3. Confirm the patched hash and remove any other copy of the runner.
4. Before the timer fires, confirm that the CI job logs show the checked-out commit on the line after `git log -1 --format=%H`. `check` mode only reaches the guard inside the window. The CI check also accepted the real recorded run 53308280470 in a read-only trial. If it cannot find the checked-out commit, the runner holds.
5. Record the new hash and the new exit codes (1 and 3) in the acknowledgement and the checkpoint.

The release commit must have finished CI before the timer fires, because the patched runner checks the handoff head. The owner's earlier offline test for the runner calls `dispatch()` with a `ci` argument and will no longer run.

## Not covered by the patch

- Live scripts in the repository, such as `docs/live-verification-v15/runner/run.py` and `scripts/verify_assignment_pdfs.py --live`, still run without the guard.
- The existing timer prompt still names the superseded revision and defers to the owner's checkpoint.
- A commit pushed in the moment between the second fetch and the claim is still missed.
- `outcome.calls` still counts attempts the ledger refused. Use `ledger.physical`.

## Diff

```diff
--- a/live3.py
+++ b/live3.py
@@ -1,6 +1,7 @@
 """Guarded single live run. Usage:
 python live3.py check|run --source REPO --work DIR --head SHA --ci-sha SHA --pin-digest SHA256
-Exit 2 means HOLD and nothing was sent."""
+Exit 0: verified. Exit 1: the claimed run failed. Exit 2: HOLD, nothing claimed or sent.
+Exit 3: the run is claimed and nothing was sent by this invocation."""
 import os, sys, json, time, secrets, subprocess, logging, collections, argparse, re
 from datetime import datetime, timezone
 from pathlib import Path
@@ -8,13 +9,22 @@
 OWNER = "bc-aada8aed-76ca-4523-93e2-8f1bf70798a1"
 BRANCH = "cursor/srit-recovery-speed-universe-98a1"
 PIN = "docs/live-verification-v15/accelerated/scheduled-live-pin.json"
-STORE = Path(__file__).resolve().parent / "claims"
+HOME = Path(r"C:\cursor\stores\self\srit-live" if os.name == "nt" else "/cursor/stores/self/srit-live")
+STORE = HOME / "claims"
+SLUG = "The-NK/Srit-attendance-"
+CI_JOBS = {"tests (ubuntu-latest)", "tests (windows-latest)", "reports"}
 OPENS = datetime(2027, 1, 3, 8, 10, tzinfo=timezone.utc)
 name, kind, pages, course, topic = "live9f", "caseStudy", "9", "Computer Science", \
     "Database connection pool sizing for web applications"
 
 
+claiming = False
+
+
 def hold(reason):
+    if claiming and os.path.lexists(STORE / f"{name}.claim.json"):
+        print(json.dumps({"decision": "CLAIMED_NOT_SENT", "reason": reason}))
+        sys.exit(3)
     print(json.dumps({"decision": "HOLD", "reason": reason}))
     sys.exit(2)
 
@@ -26,13 +36,47 @@
     return done.stdout.decode("utf-8", "replace").strip()
 
 
-def dispatch(a, store=STORE, launch=subprocess.run, ci=None):
-    src, work = str(Path(a.source).resolve()), Path(a.work).resolve()
-    git = lambda *c: sh("git", "-C", src, *c)  # noqa: E731
+def gh_json(*cmd):
+    return json.loads(sh("gh", *cmd))
+
+
+def tree(sha):
+    return gh_json("api", f"repos/{SLUG}/git/commits/{sha}")["tree"]["sha"]
+
+
+def check_ci(run_id, sha):
+    info = gh_json("run", "view", str(run_id), "-R", SLUG, "--json", "headSha,conclusion,jobs,workflowName,event")
+    jobs = info.get("jobs") or []
+    if info.get("headSha") != sha or info.get("conclusion") != "success" \
+            or info.get("workflowName") != "Regression checks" \
+            or len(jobs) != len(CI_JOBS) or {j.get("name") for j in jobs} != CI_JOBS \
+            or any(j.get("conclusion") != "success" for j in jobs):
+        hold(f"CI has not passed on {sha[:12]}")
+    want = tree(sha)
+    for j in jobs:
+        log = sh("gh", "run", "view", str(run_id), "-R", SLUG, "--job", str(j["databaseId"]), "--log")
+        seen = set(re.findall(r"log -1 --format='?%H'?[^\n]*\n[^\n]*?\b([0-9a-f]{40})\b", log))
+        if len(seen) != 1 or any(s != sha and tree(s) != want for s in seen):
+            hold(f"CI job {j['name']} did not test the tree of {sha[:12]}")
+
+
+def fresh(git, a):
     git("fetch", "-q", "origin", BRANCH)
     head = git("rev-parse", "FETCH_HEAD")
     if head != a.head:
         hold("branch head differs from the confirmed head")
+    return head
+
+
+def dispatch(a, store=STORE, launch=subprocess.run):
+    global claiming
+    if Path(__file__).resolve().parent != HOME.resolve():
+        hold("run live3.py from its durable store")
+    if os.path.lexists(store / f"{name}.claim.json"):
+        hold("run was already claimed")
+    src, work = str(Path(a.source).resolve()), Path(a.work).resolve()
+    git = lambda *c: sh("git", "-C", src, *c)  # noqa: E731
+    head = fresh(git, a)
     pin = json.loads(git("show", f"{head}:{PIN}"))
     state = (pin.get("dispatch") or {}).get("state")
     if state != "ELIGIBLE":
@@ -40,11 +84,15 @@
     cand, run_id = pin.get("revision", ""), str(pin.get("ci", "")).rsplit("/", 1)[-1]
     if not re.fullmatch(r"[0-9a-f]{40}", cand) or not run_id.isdigit():
         hold("bad revision or CI link")
-    info = ci or json.loads(sh("gh", "run", "view", run_id, "-R", "The-NK/Srit-attendance-",
-                               "--json", "headSha,conclusion,jobs"))
-    if info.get("headSha") != cand or cand != a.ci_sha or info.get("conclusion") != "success" \
-            or len(info.get("jobs") or []) < 3 or any(j.get("conclusion") != "success" for j in info["jobs"]):
+    if cand != a.ci_sha:
         hold("CI has not passed on the candidate")
+    check_ci(run_id, cand)
+    if head != cand:
+        runs = gh_json("run", "list", "-R", SLUG, "--commit", head, "--workflow", "ci.yml",
+                       "--json", "databaseId,headSha,conclusion,status")
+        if not runs or any(r.get("status") != "completed" for r in runs):
+            hold("CI on the handoff head is missing or unfinished")
+        check_ci(runs[0]["databaseId"], head)
     env = {k: v for k, v in os.environ.items()
            if not (("API_KEY" in k.upper() and not k.upper().startswith("GEMINI_API_KEY"))
                    or k.upper() in ("AI_PROVIDER", "SRIT_ATTEMPT_LEDGER", "SRIT_MAX_PROVIDER_CALLS"))}
@@ -61,10 +109,13 @@
     wait = (OPENS - datetime.now(timezone.utc)).total_seconds()
     if a.mode == "run" and 0 < wait <= 600:
         time.sleep(wait + 2)
+    fresh(git, a)
     cmd = "claim" if a.mode == "run" else "check"
+    claiming = cmd == "claim"
     done = launch([sys.executable, str(repo / "scripts" / "live_dispatch_guard.py"), cmd, "--repo", str(repo),
                    "--head", head, "--owner", OWNER, "--run-id", name, "--store", str(store),
-                   "--ci-sha", a.ci_sha, "--pin-digest", a.pin_digest], env=env, capture_output=True, text=True)
+                   "--ci-sha", a.ci_sha, "--pin-digest", a.pin_digest], env=env, capture_output=True, text=True,
+                  timeout=600)
     result = json.loads(done.stdout)
     if done.returncode or result.get("decision") != ("CLAIMED" if cmd == "claim" else "ELIGIBLE"):
         hold(result.get("reason", "guard refused"))
@@ -86,6 +137,8 @@
         repo, root, env, grant = dispatch(args)
     except Exception as exc:
         hold(f"dispatch error: {type(exc).__name__}")
+    except KeyboardInterrupt:
+        hold("interrupted")
     print(json.dumps(grant))
     if args.mode == "check":
         sys.exit(0)
@@ -96,7 +149,27 @@
     raise ImportError("run directly")
 
 cap = int(os.environ["SRIT_MAX_PHYSICAL_ATTEMPTS"])
+out = dict(commit=grant["candidate"], name=name, kind=kind, pages=int(pages), topic=topic, cap=cap,
+           claim=grant["idempotencyKey"], submitted=False, verified=False)
+secrets_ = []
+def red(t):
+    for s in secrets_: t = t.replace(s, "[R]")
+    return t
+def save():
+    text = red(json.dumps(out, indent=1, default=str))
+    for f in (root/"outcome.json", STORE/f"{name}.outcome.json"):
+        try:
+            f.write_text(text, encoding="utf-8")
+        except OSError as e:
+            print(f"outcome not saved: {type(e).__name__}", file=sys.stderr)
+    return text
+def crashed(kind_, exc, tb):
+    out.update(verified=False, crash=red(repr(exc))[:800])
+    print(save()); sys.stderr.write(red("".join(traceback.format_exception(kind_, exc, tb))))
+import traceback
+sys.excepthook = crashed
 root.mkdir(parents=True, exist_ok=False)
+save()
 (root / "data").mkdir()
 os.environ.update(PORTAL_DATA_DIR=str(root/"data"), PORTAL_DB_PATH=str(root/"data"/"f.db"),
                   ENABLE_STUDENT_TOOLS="true", PORTAL_SESSION_SECRET=secrets.token_hex(32))
@@ -105,15 +178,23 @@
 if attempt_ledger.remaining() != cap:
     hold("attempt ledger is not fresh")
 attempt_ledger.install()
-secrets_ = [v for k, v in os.environ.items() if k.startswith("GEMINI_API_KEY") and v]
-def red(t):
-    for s in secrets_: t = t.replace(s, "[R]")
-    return t
+from portal import providers
+found = [k for _, k in providers.discover_keys("gemini")]
+raw_ = [v for k, v in os.environ.items() if k.upper().startswith("GEMINI_API_KEY") and v]
+parts_ = [p.strip().strip("'\"") for v in raw_ for p in re.split(r"[,;\n]+", v)]
+secrets_[:] = sorted({s for s in found + raw_ + parts_ if s}, key=len, reverse=True)
 class F(logging.Filter):
     def filter(self, r):
         r.msg = red(r.getMessage()); r.args = (); return True
 h = logging.FileHandler(root/"app.log", encoding="utf-8"); h.addFilter(F())
-h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
+class Fmt(logging.Formatter):
+    def format(self, r): return red(super().format(r))
+h.setFormatter(Fmt("%(asctime)s %(levelname)s %(name)s %(message)s"))
+class Redacted:
+    def __init__(self, s): self.s = s
+    def write(self, t): return self.s.write(red(t))
+    def __getattr__(self, n): return getattr(self.s, n)
+sys.stdout, sys.stderr = Redacted(sys.stdout), Redacted(sys.stderr)
 logging.basicConfig(level=logging.INFO, handlers=[h]); logging.getLogger("httpx").setLevel(logging.WARNING)
 from scripts import verify_assignment_pdfs as v
 from portal import ai_provider, model_tiers
@@ -149,43 +230,63 @@
                                     "unresolved": payload.get("retry"), "answer": ans}, default=str, ensure_ascii=False)) + "\n")
     return ans
 planner.provider_call = captured
-out = dict(commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), name=name, kind=kind, pages=int(pages), topic=topic, cap=cap,
-           keys=len(set(secrets_)))
+out.update(commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), keys=len(found))
 op = TestClient.post
 def post(self, url, *a, **k):
     global t0
     if not str(url).endswith("/render-pdf"): return op(self, url, *a, **k)
     if out.get("submitted"): raise RuntimeError("second submission refused")
     out["submitted"] = True
+    save()
     t0 = time.monotonic()
     r = op(self, url, *a, **k)
     out.update(status=r.status_code, seconds=round(time.monotonic()-t0, 2))
     (root/"response.json").write_text(red(r.text), encoding="utf-8")
-    d = r.json()
+    try: d = r.json()
+    except ValueError: d = None
+    if not isinstance(d, dict):
+        out["error"] = red(r.text)[:1500]; return r
     if r.status_code == 200:
         rv = d["qa"]["academicReview"]
         out["review"] = {x: rv.get(x) for x in ("status", "reviewedSections", "totalSections", "flagged")}
+        out["unresolved"] = len(rv.get("unresolved") or [])
         out["actualPages"] = d["totalPages"]
         out["under85"] = {s: q["underutilizedPages"] for s, q in d["qa"]["styles"].items()}
     else:
         out["error"] = red(json.dumps(d))[:1500]
     return r
 TestClient.post = post
-_, c = v.custom_case(name, dict(kind=kind, pages=int(pages), topic=topic, course=course, mode="topic"))
 try:
-    v.verify(root/"out", True, [name], {name: c}); out["verified"] = True
+    _, c = v.custom_case(name, dict(kind=kind, pages=int(pages), topic=topic, course=course, mode="topic"))
+    v.verify(root/"out", True, [name], {name: c})
+    rv = out.get("review") or {}
+    if out.get("status") != 200 or rv.get("status") != "passed" or out.get("unresolved") \
+            or not rv.get("totalSections") or rv.get("reviewedSections") != rv.get("totalSections"):
+        raise RuntimeError("independent review did not pass completely")
+    if out.get("actualPages") != int(pages):
+        raise RuntimeError("wrong page count")
+    out["verified"] = True
 except BaseException as e:
     out["verified"] = False; out["verifyError"] = red(repr(e))[:800]
-out.update(calls=len(calls), peak=inflight[1], statuses=dict(collections.Counter(str(c.get("status")) for c in calls)),
-           models=dict(collections.Counter(c["model"] for c in calls if c.get("status") == 200)),
-           freeTier429=sum(1 for c in calls if c.get("freeTier")), daily429=sum(1 for c in calls if c.get("daily")),
-           usage=model_tiers.usage())
-for line in (root/"app.log").read_text(encoding="utf-8").splitlines():
-    if "Assignment job metrics " in line:
-        out["metrics"] = json.loads(line.split("Assignment job metrics ", 1)[1])
-    if "Assignment stage budget " in line:
-        out["stageBudget"] = json.loads(line.split("Assignment stage budget ", 1)[1])
-out["ledger"] = attempt_ledger.read(os.environ["SRIT_ATTEMPT_LEDGER"])
-out["claim"] = grant["idempotencyKey"]
-(root/"outcome.json").write_text(json.dumps(out, indent=1))
-print(json.dumps(out, indent=1))
+finally:
+    try:
+        out.update(calls=len(calls), peak=inflight[1], statuses=dict(collections.Counter(str(c.get("status")) for c in calls)),
+                   models=dict(collections.Counter(c["model"] for c in calls if c.get("status") == 200)),
+                   freeTier429=sum(1 for c in calls if c.get("freeTier")), daily429=sum(1 for c in calls if c.get("daily")),
+                   usage=model_tiers.usage())
+        for line in (root/"app.log").read_text(encoding="utf-8").splitlines():
+            if "Assignment job metrics " in line:
+                out["metrics"] = json.loads(line.split("Assignment job metrics ", 1)[1])
+            if "Assignment stage budget " in line:
+                out["stageBudget"] = json.loads(line.split("Assignment stage budget ", 1)[1])
+        for f in ("failures.json", "summary.json", "metrics.json"):
+            p = root/"out"/f
+            if p.exists(): p.write_text(red(p.read_text(encoding="utf-8")), encoding="utf-8")
+    except Exception as e:
+        out["reportError"] = type(e).__name__
+    try:
+        out["ledger"] = attempt_ledger.read(os.environ["SRIT_ATTEMPT_LEDGER"])
+    except Exception as e:
+        out["ledger"] = {"error": type(e).__name__}; out["verified"] = False
+    print(save())
+sys.exit(0 if out["verified"] else 1)
```
