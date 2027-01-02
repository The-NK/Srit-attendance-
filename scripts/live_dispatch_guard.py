"""Fail-closed dispatch check for the single scheduled live run. It never contacts a provider.

  check  Verify everything and claim nothing.
  claim  Verify everything, then atomically claim the run and create its attempt ledger.
         Start the run only after exit code 0, with the returned `environment` applied.
  cas    Replace the pin only if it still has the expected digest.

The pin and HANDOFF.md are read from the handoff commit, while the checkout must be detached at the
candidate commit. Any doubt ends in HOLD with exit code 2. A claim is never released or reused.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

GUARD_VERSION = 1
PIN = "docs/live-verification-v15/accelerated/scheduled-live-pin.json"
RUN_ID = "live9f"
OWNER = "bc-aada8aed-76ca-4523-93e2-8f1bf70798a1"
NOT_BEFORE = "2027-01-03T08:00:00Z"
SCHEDULED_FOR = "2027-01-03T08:10:00Z"
MAX_LATE = timedelta(minutes=60)
MAX_ATTEMPTS = 100
CHECK = "one fresh 9-page case study"
POLICY = {"SRIT_ALLOW_PAID_PROVIDERS": "0", "SRIT_REQUIRE_CAPABLE_MODELS": "1"}
GATES = tuple(f"G{i:02d}" for i in range(1, 14))
PASSED = frozenset({"PASS", "PASSED", "VERIFIED_OFFLINE"})
IMMUTABLE = ("check", "runId", "notBefore", "scheduledFor", "checkout", "submissions", "scheduler",
             "environment", "maxProviderCalls", "forbidden")
SHA = re.compile(r"[0-9a-f]{40}")
CI = re.compile(r"https://github\.com/The-NK/Srit-attendance-/actions/runs/\d+")
# Settings that would move an endpoint, widen routing or switch off the verified pipeline.
FORBIDDEN_ENV = re.compile(r"(GEMINI|OPENAI|ANTHROPIC|XAI|GROQ|DEEPSEEK|MISTRAL|OPENROUTER)_BASE_URL|"
                           r"AI_FALLBACK_PROVIDERS|PYTHONPATH|PYTHONSTARTUP|SRIT_REVIEW_CALL_BUDGET|GROQ_API_KEY.*")
MUST_STAY_ON = ("SRIT_MODEL_TIERS", "SRIT_ACADEMIC_PIPELINE")
# Under docs/, only inert records may change after the candidate was verified.
INERT = (".md", ".json", ".csv", ".txt")
PROTECTED_DOCS = ("docs/live-verification-v15/runner/", "docs/live-verification-v15/benchmark/")


class Hold(Exception):
    pass


def need(condition, reason):
    if not condition:
        raise Hold(reason)


def _ledger():
    spec = importlib.util.spec_from_file_location(
        "attempt_ledger", Path(__file__).resolve().parent.parent / "portal" / "attempt_ledger.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(repo, *args, ok=(0,)):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, env=env, timeout=60)
    need(done.returncode in ok, f"git {args[0]} failed")
    return done


def _out(repo, *args):
    return _git(repo, *args).stdout.decode("utf-8", "replace").strip()


def parse(raw):
    def unique(pairs):
        out = dict(pairs)
        need(len(out) == len(pairs), "pin has duplicate keys")
        return out
    try:
        pin = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise Hold("pin is not valid JSON") from None
    need(isinstance(pin, dict), "pin is not an object")
    return pin


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _time(value):
    need(isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value), "bad timestamp")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _fixed(pin):
    need(pin.get("runId") == RUN_ID, "pin names another run")
    scheduler = pin.get("scheduler")
    need(isinstance(scheduler, dict) and scheduler.get("owner") == OWNER, "pin names another owner")
    need(scheduler.get("timers") == 1, "pin must allow exactly one timer")
    need(type(pin.get("submissions")) is int and pin["submissions"] == 1, "pin must allow one submission")
    need(pin.get("check") == CHECK, "pin names another scenario")
    need(pin.get("checkout") == "pinned detached worktree", "pin must require a detached checkout")
    need(pin.get("notBefore") == NOT_BEFORE and pin.get("scheduledFor") == SCHEDULED_FOR, "schedule changed")
    need(pin.get("environment") == POLICY, "pin policy changed")
    cap = pin.get("maxProviderCalls")
    need(type(cap) is int and 0 < cap <= MAX_ATTEMPTS, "pin cap is invalid")
    need(isinstance(pin.get("revision"), str) and SHA.fullmatch(pin["revision"]), "revision is not a full SHA")
    need(isinstance(pin.get("ci"), str) and CI.fullmatch(pin["ci"]), "CI link is invalid")


def _dispatch(pin):
    d = pin.get("dispatch")
    need(isinstance(d, dict), "pin has no dispatch decision")
    need(d.get("state") == "ELIGIBLE", f"dispatch state is {str(d.get('state'))[:20]}")
    need(type(d.get("guardVersion")) is int and d["guardVersion"] == GUARD_VERSION, "unknown guard version")
    need(isinstance(d.get("reason"), str) and d["reason"].strip(), "dispatch has no reason")
    need(d.get("candidate") == pin["revision"], "dispatch candidate differs from the pinned revision")
    gates = d.get("gates")
    need(isinstance(gates, dict) and set(gates) == set(GATES), "gates G01-G13 are not all present")
    unmet = [g for g in GATES if not isinstance(gates[g], str) or gates[g] not in PASSED]
    need(not unmet, "unmet gates: " + ", ".join(unmet))
    return d


def _window(pin, d, now):
    start = max(_time(pin["notBefore"]), _time(pin["scheduledFor"]))
    end = _time(pin["scheduledFor"]) + MAX_LATE
    if "notAfter" in d:
        end = min(end, _time(d["notAfter"]))
    need(now.tzinfo is not None, "clock has no timezone")
    need(now >= start, "before the scheduled time")
    need(now <= end, "the scheduled window has passed")


def _environment(env, cap):
    upper = {}
    for name, value in env.items():
        need(name.upper() not in upper, "duplicate environment name")
        upper[name.upper()] = str(value)
    for name, value in POLICY.items():
        need(upper.get(name) == value, f"{name} must be {value}")
    for name, value in upper.items():
        need(not (value.strip() and FORBIDDEN_ENV.fullmatch(name)), f"{name} must be unset")
    for name in MUST_STAY_ON:
        need(upper.get(name, "1") == "1", f"{name} must stay on")
    need(upper.get("AI_PROVIDER", "auto") in ("", "auto"), "AI_PROVIDER must be auto")
    need(upper.get("SRIT_MAX_PHYSICAL_ATTEMPTS") == str(cap), f"SRIT_MAX_PHYSICAL_ATTEMPTS must be {cap}")
    need(not upper.get("SRIT_ATTEMPT_LEDGER"), "SRIT_ATTEMPT_LEDGER is assigned by the claim")
    need(any(v.strip() and re.fullmatch(r"(GEMINI|GOOGLE|OPENROUTER)_API_KEYS?(_\d+)?", k) for k, v in upper.items()),
         "no eligible provider credential is configured")


def handoff_diff(repo, candidate, head):
    """Paths changed between the candidate and the handoff head. Holds on any executable change."""
    need(_git(repo, "merge-base", "--is-ancestor", candidate, head, ok=(0, 1)).returncode == 0,
         "handoff head does not descend from the candidate")
    raw = _git(repo, "diff", "--raw", "-z", "--no-renames", "--no-ext-diff", candidate, head).stdout
    parts = [p.decode("utf-8", "replace") for p in raw.split(b"\0") if p]
    need(len(parts) % 2 == 0, "unreadable diff")
    paths = []
    for meta, path in zip(parts[::2], parts[1::2]):
        old, new = meta.lstrip(":").split()[:2]
        need(path == "HANDOFF.md" or path.startswith("docs/"), f"change outside the handoff scope: {path}")
        need({old, new} <= {"000000", "100644"}, f"non-regular file in handoff: {path}")
        need(path.lower().endswith(INERT) and not path.startswith(PROTECTED_DOCS),
             f"executable or verification input changed: {path}")
        paths.append(path)
    return paths


def _handoff(text, candidate):
    top = re.split(r"\r?\n---\r?\n", text, maxsplit=1)[0]
    need(candidate in top and RUN_ID in top, "latest handoff entry does not name this candidate and run")
    need(not re.search(r"\bHOLD\b", top), "latest handoff entry records a hold")


def _checkout(repo, candidate):
    top, sha, ref = _out(repo, "rev-parse", "--show-toplevel", "HEAD", "--symbolic-full-name", "HEAD").splitlines()
    need(Path(top).resolve() == repo, "checkout is not a repository root")
    need(ref == "HEAD", "checkout is not detached")
    need(sha == candidate, "checkout is not at the pinned revision")
    status = _out(repo, "status", "--porcelain", "--ignored", "--untracked-files=all",
                  "--ignore-submodules=none").splitlines()
    need(all(line.startswith("!! ") for line in status), "checkout is not clean")
    need(all("__pycache__/" in line or line.endswith(".pyc") for line in status), "checkout holds ignored files")
    need(all(line.startswith("H ") for line in _out(repo, "ls-files", "-v").splitlines()),
         "checkout hides tracked changes")
    for required in ("portal/attempt_ledger.py", "scripts/live_dispatch_guard.py"):
        need((repo / required).is_file(), f"candidate lacks {required}")


def _store(store, repo):
    store = Path(store)
    need(store.is_absolute() and store.is_dir(), "claim directory must be an existing absolute path")
    store = store.resolve()
    need(store != repo and repo not in store.parents, "claim directory must be outside the checkout")
    return store


def check(*, repo, head, owner, run_id, store, ci_sha, pin_digest, env=None, now=None):
    """Return the verified decision or raise Hold. Writes nothing."""
    env = os.environ if env is None else env
    now = now or datetime.now(timezone.utc)
    need(owner == OWNER, "caller is not the designated owner")
    need(run_id == RUN_ID, "caller names another run")
    need(isinstance(head, str) and SHA.fullmatch(head), "handoff head is not a full SHA")
    repo = Path(repo).resolve()
    store = _store(store, repo)
    claim = store / f"{RUN_ID}.claim.json"
    need(not os.path.lexists(claim), "run was already claimed")
    raw = _git(repo, "show", f"{head}:{PIN}").stdout
    need(digest(raw) == pin_digest, "pin differs from the one the owner confirmed")
    pin = parse(raw)
    _fixed(pin)
    d = _dispatch(pin)
    candidate, cap = pin["revision"], pin["maxProviderCalls"]
    need(ci_sha == candidate, "confirmed CI does not cover the candidate")
    _window(pin, d, now)
    _environment(env, cap)
    _checkout(repo, candidate)
    changed = handoff_diff(repo, candidate, head)
    _handoff(_git(repo, "show", f"{head}:HANDOFF.md").stdout.decode("utf-8", "replace"), candidate)
    ledger = store / f"{RUN_ID}.attempts.db"
    need(not os.path.lexists(ledger), "an attempt ledger already exists for this run")
    return dict(decision="ELIGIBLE", runId=RUN_ID, owner=OWNER, candidate=candidate, handoff=head,
                pinDigest=pin_digest, ci=pin["ci"], guardVersion=GUARD_VERSION, checkedAt=now.isoformat(),
                handoffChanges=changed, claim=str(claim),
                environment={**POLICY, "SRIT_MAX_PHYSICAL_ATTEMPTS": str(cap), "SRIT_ATTEMPT_LEDGER": str(ledger)})


def _exclusive(path, data):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _sync_dir(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def claim(**kwargs):
    """Verify, then durably claim the single run. A failure after the claim leaves it claimed."""
    decision = check(**kwargs)
    record = dict(decision, decision="CLAIMED", idempotencyKey=f"{RUN_ID}-{decision['candidate']}")
    path = Path(decision["claim"])
    try:
        _exclusive(path, json.dumps(record, indent=1).encode())
    except FileExistsError:
        raise Hold("run was already claimed") from None
    _sync_dir(path.parent)
    env = decision["environment"]
    _ledger().create(env["SRIT_ATTEMPT_LEDGER"], int(env["SRIT_MAX_PHYSICAL_ATTEMPTS"]))
    return record


def compare_and_swap(path, expected, new):
    """Atomically replace the pin if its current digest equals `expected`. Returns the new digest."""
    path = Path(path)
    lock = path.with_name(path.name + ".lock")
    try:
        _exclusive(lock, str(os.getpid()).encode())
    except FileExistsError:
        raise Hold("another pin update is in progress") from None
    try:
        raw = path.read_bytes()
        need(digest(raw) == expected, "pin changed since it was read")
        old = parse(raw)
        _fixed(new)
        need(all(old.get(k) == new.get(k) for k in IMMUTABLE), "update changes a fixed term of the run")
        if new["revision"] != old.get("revision"):
            need(new.get("supersedes") == old.get("revision"), "update must record the superseded revision")
            need(new["ci"] != old.get("ci"), "a new revision needs its own CI run")
        else:
            need(new.get("supersedes") == old.get("supersedes"), "update rewrites the superseded revision")
        d = new.get("dispatch")
        need(isinstance(d, dict) and d.get("state") in ("HOLD", "ELIGIBLE"), "update needs a dispatch decision")
        if d["state"] == "ELIGIBLE":
            _dispatch(new)
        if new == old:
            return expected
        data = (json.dumps(new, indent=2) + "\n").encode()
        fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".pin-")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        _sync_dir(path.parent)
        return digest(data)
    finally:
        os.unlink(lock)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "claim"):
        c = commands.add_parser(name)
        c.add_argument("--repo", required=True, help="detached checkout of the candidate")
        c.add_argument("--head", required=True, help="full SHA of the current handoff head")
        c.add_argument("--owner", required=True)
        c.add_argument("--run-id", required=True)
        c.add_argument("--store", required=True, help="durable directory for the single-use claim")
        c.add_argument("--ci-sha", required=True, help="full SHA the owner confirmed CI passed on")
        c.add_argument("--pin-digest", required=True, help="sha256 of the pin the owner confirmed")
    c = commands.add_parser("cas")
    c.add_argument("--pin", required=True)
    c.add_argument("--expected", required=True)
    c.add_argument("--new", required=True)
    c = commands.add_parser("digest")
    c.add_argument("--repo", required=True)
    c.add_argument("--head", required=True)
    args = vars(parser.parse_args(argv))
    command = args.pop("command")
    try:
        if command == "cas":
            result = {"pinDigest": compare_and_swap(args["pin"], args["expected"],
                                                    parse(Path(args["new"]).read_bytes()))}
        elif command == "digest":
            need(SHA.fullmatch(args["head"]), "handoff head is not a full SHA")
            result = {"pinDigest": digest(_git(args["repo"], "show", f"{args['head']}:{PIN}").stdout)}
        else:
            result = (claim if command == "claim" else check)(**args)
    except Hold as exc:
        result = {"decision": "HOLD", "reason": str(exc)}
    except Exception as exc:  # Anything unforeseen holds.
        result = {"decision": "HOLD", "reason": f"guard error: {type(exc).__name__}"}
    print(json.dumps(result, indent=1))
    return 2 if result.get("decision") == "HOLD" else 0


if __name__ == "__main__":
    sys.exit(main())
