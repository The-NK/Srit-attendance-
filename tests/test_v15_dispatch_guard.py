"""The fail-closed dispatch guard, exercised on a throwaway Git repository."""
import copy
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from portal import attempt_ledger
from scripts import live_dispatch_guard as g

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2027, 1, 3, 8, 10, tzinfo=timezone.utc)
ENV = {**g.POLICY, "SRIT_MAX_PHYSICAL_ATTEMPTS": "100", "GEMINI_API_KEY": "synthetic"}
REAL_PIN = json.loads((ROOT / g.PIN).read_text(encoding="utf-8"))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def put(repo, path, text):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode() if isinstance(text, str) else text)


def history(repo, commits):
    """Build (name, parent, files) commits in one fast-import run and return their SHAs."""
    stream, marks = b"", {}
    for i, (name, parent, files) in enumerate(commits, 1):
        marks[name] = i
        stream += f"commit refs/heads/{name}\nmark :{i}\ncommitter t <t@t.invalid> 0 +0000\ndata 1\nc\n".encode()
        if parent:
            stream += f"from :{marks[parent]}\n".encode()
        for path, text in files.items():
            data = text.encode()
            stream += f"M 100644 inline {path}\ndata {len(data)}\n".encode() + data + b"\n"
    out = repo.parent / "marks"
    subprocess.run(["git", "-C", str(repo), "fast-import", "--quiet", f"--export-marks={out}"], input=stream, check=True)
    shas = dict(line.split() for line in out.read_text().splitlines())
    return {name: shas[f":{i}"] for name, i in marks.items()}


def eligible(candidate):
    pin = copy.deepcopy(REAL_PIN)
    pin.update(revision=candidate, supersedes=REAL_PIN["revision"],
               ci="https://github.com/The-NK/Srit-attendance-/actions/runs/1")
    pin["dispatch"] = dict(state="ELIGIBLE", reason="All gates passed.", candidate=candidate, guardVersion=1,
                           gates={k: "PASS" for k in g.GATES})
    return pin


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    repo = tmp_path_factory.mktemp("guard") / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    with open(repo / ".git" / "config", "a") as config:
        config.write("[core]\n\tautocrlf = false\n")
    base = history(repo, [("base", None, {
        "portal/attempt_ledger.py": "", "scripts/live_dispatch_guard.py": "", "app.py": "x = 1\n",
        ".gitignore": ".env\n", "HANDOFF.md": "old\n", g.PIN: json.dumps(REAL_PIN)})])["base"]
    pin = eligible(base)
    good = {g.PIN: json.dumps(pin), "HANDOFF.md": f"# Ready\n\nRun live9f on {base}.\n\n---\n\n# HOLD live9f\n",
            "docs/evidence.md": "ok\n"}
    variants = {"good": {}, "code": {"app.py": "x = 2\n"}, "script": {"docs/run.py": "x\n"},
                "runner": {"docs/live-verification-v15/runner/a.json": "{}"},
                "stale": {"HANDOFF.md": "# Ready\n\nlive9f\n\n---\n\n" + base},
                "held": {"HANDOFF.md": f"# HOLD live9f {base}\n"},
                "unpinned": {g.PIN: json.dumps({k: v for k, v in pin.items() if k != "dispatch"})}}
    files = {name: {**good, **extra} for name, extra in variants.items()}
    heads = history(repo, [("base", None, {
        "portal/attempt_ledger.py": "", "scripts/live_dispatch_guard.py": "", "app.py": "x = 1\n",
        ".gitignore": ".env\n", "HANDOFF.md": "old\n", g.PIN: json.dumps(REAL_PIN)}),
        *((name, "base", f) for name, f in files.items())])
    assert heads["base"] == base
    git(repo, "checkout", "-q", "--detach", base)
    return dict(repo=repo, base=base, pin=pin, heads=heads,
                digests={n: g.digest(f[g.PIN].encode()) for n, f in files.items()})


@pytest.fixture
def args(world, tmp_path):
    return dict(repo=world["repo"], head=world["heads"]["good"], owner=g.OWNER, run_id="live9f", store=tmp_path,
                ci_sha=world["base"], pin_digest=g.digest(json.dumps(world["pin"]).encode()), env=dict(ENV), now=NOW)


def held(args, match):
    with pytest.raises(g.Hold, match=match):
        g.claim(**args)
    assert not list(Path(args["store"]).glob("*.db"))


def test_claim_works_once(args, world):
    record = g.claim(**args)
    assert record["candidate"] == world["base"] and "docs/evidence.md" in record["handoffChanges"]
    assert attempt_ledger.read(record["environment"]["SRIT_ATTEMPT_LEDGER"])["remaining"] == 100
    with pytest.raises(g.Hold, match="already claimed"):
        g.claim(**args)


def test_racing_claims_admit_one(args, monkeypatch):
    decision = g.check(**args)
    assert decision["decision"] == "ELIGIBLE" and not list(args["store"].iterdir())
    monkeypatch.setattr(g, "check", lambda **kw: dict(decision))

    def race(_):
        try:
            return g.claim(**args)["decision"]
        except g.Hold:
            return "HOLD"
    with ThreadPoolExecutor(6) as pool:
        assert sorted(pool.map(race, range(6))) == ["CLAIMED"] + ["HOLD"] * 5


@pytest.mark.parametrize("change,match", [
    ({"owner": "bc-other"}, "owner"), ({"run_id": "live9g"}, "another run"), ({"head": "main"}, "full SHA"),
    ({"head": "0" * 40}, "git show"), ({"pin_digest": ""}, "confirmed"), ({"ci_sha": ""}, "CI"),
    ({"now": NOW - timedelta(seconds=1)}, "before"), ({"now": NOW + timedelta(minutes=61)}, "passed"),
    ({"store": "relative"}, "claim directory"),
])
def test_caller_and_time_refusals(args, change, match, tmp_path):
    with pytest.raises(g.Hold, match=match):
        g.claim(**{**args, **change})
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("name,value", [
    ("SRIT_ALLOW_PAID_PROVIDERS", "1"), ("SRIT_ALLOW_PAID_PROVIDERS", ""), ("SRIT_REQUIRE_CAPABLE_MODELS", "0"),
    ("SRIT_MAX_PHYSICAL_ATTEMPTS", "101"), ("SRIT_MAX_PHYSICAL_ATTEMPTS", ""), ("SRIT_ATTEMPT_LEDGER", "x"),
    ("GEMINI_BASE_URL", "https://example.invalid"), ("SRIT_MODEL_TIERS", "0"), ("AI_PROVIDER", "openai"),
    ("GEMINI_API_KEY", ""), ("PYTHONPATH", "elsewhere"),
])
def test_environment_refusals(args, name, value):
    held({**args, "env": {**ENV, name: value}}, ".")


def mutate(pin, path, value):
    pin = copy.deepcopy(pin)
    *parents, last = path.split(".")
    target = pin
    for p in parents:
        target = target[p]
    if value is KeyError:
        del target[last]
    else:
        target[last] = value
    return pin


@pytest.mark.parametrize("path,value", [
    ("dispatch", KeyError), ("dispatch.state", "HOLD"), ("dispatch.state", "eligible"),
    ("dispatch.guardVersion", 2), ("dispatch.guardVersion", True), ("dispatch.candidate", "a" * 40),
    ("dispatch.reason", ""), ("dispatch.gates.G07", "CONTAINED_ONLY"), ("dispatch.gates.G13", KeyError),
    ("dispatch.gates.G01", True), ("dispatch.notAfter", "2027-01-03T08:09:00Z"), ("runId", "x"),
    ("scheduler.owner", "x"), ("scheduler.timers", 2), ("submissions", 2), ("maxProviderCalls", 101),
    ("notBefore", "2027-01-01T00:00:00Z"), ("environment", {}), ("revision", "abc1234"), ("ci", "none"),
    ("check", "17-page"),
])
def test_pin_refusals(world, path, value):
    pin = mutate(world["pin"], path, value)
    with pytest.raises(g.Hold):
        g._fixed(pin)
        g._window(pin, g._dispatch(pin), NOW)


def test_committed_pin_is_well_formed_and_duplicate_keys_hold():
    g._fixed(REAL_PIN)
    with pytest.raises(g.Hold):
        g.parse('{"a": 1, "a": 2}')


@pytest.mark.parametrize("name,match", [("code", "outside"), ("script", "executable"), ("runner", "executable"),
                                        ("stale", "does not name"), ("held", "hold"), ("unpinned", "no dispatch")])
def test_handoff_refusals(args, world, name, match, monkeypatch):
    monkeypatch.setattr(g, "_checkout", lambda repo, candidate: None)  # Covered by the tests around it.
    held({**args, "head": world["heads"][name], "pin_digest": world["digests"][name]}, match)


def test_checkout_refusals(world, tmp_path):
    repo = (tmp_path / "copy").resolve()
    shutil.copytree(world["repo"], repo)

    def refused(match, sha=world["base"]):
        with pytest.raises(g.Hold, match=match):
            g._checkout(repo, sha)
    refused("pinned revision", "a" * 40)
    for name, match in (("stray.txt", "not clean"), (".env", "ignored")):
        put(repo, name, "x")
        refused(match)
        os.unlink(repo / name)
    git(repo, "update-index", "--assume-unchanged", "app.py")
    refused("hides")
    put(repo, ".git/HEAD", "ref: refs/heads/base\n")
    refused("not detached")


def test_compare_and_swap(world, tmp_path):
    path = tmp_path / "pin.json"
    raw = json.dumps(REAL_PIN).encode()
    path.write_bytes(raw)
    new = g.compare_and_swap(path, g.digest(raw), world["pin"])
    assert new == g.digest(path.read_bytes())
    with pytest.raises(g.Hold, match="changed since"):
        g.compare_and_swap(path, g.digest(raw), world["pin"])
    assert g.compare_and_swap(path, new, world["pin"]) == new
    for bad in (mutate(world["pin"], "maxProviderCalls", 99), mutate(world["pin"], "revision", "b" * 40),
                mutate(world["pin"], "dispatch.state", "GO"), mutate(world["pin"], "dispatch.gates.G02", "FAILED")):
        with pytest.raises(g.Hold):
            g.compare_and_swap(path, new, bad)
    assert g.digest(path.read_bytes()) == new and [p.name for p in tmp_path.iterdir()] == ["pin.json"]


def test_cli_fails_closed(args, capsys):
    argv = ["claim", "--repo", str(args["repo"]), "--head", args["head"], "--owner", "nobody", "--run-id", "live9f",
            "--store", str(args["store"]), "--ci-sha", args["ci_sha"], "--pin-digest", args["pin_digest"]]
    assert g.main(argv) == 2 and json.loads(capsys.readouterr().out)["decision"] == "HOLD"
    source = (ROOT / "scripts" / "live_dispatch_guard.py").read_text(encoding="utf-8")
    assert not any(word in source for word in ("import httpx", "urllib", "import socket", "import requests"))
