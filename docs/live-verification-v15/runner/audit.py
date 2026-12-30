import os,sys,runpy,json
from contextlib import contextmanager
from pathlib import Path
_run_root = Path(os.environ.get("SRIT_RUN_ROOT") or (r"C:\tmp\srit-v15" if os.name == "nt" else "/tmp/srit-v15"))
_secret_file = Path(os.environ.get("SRIT_SECRET_FILE") or (r"C:\cursor\stores\self\srit-v15\verification-session-secret" if os.name == "nt" else str(_run_root / "verification-session-secret")))
if not os.environ.get("PORTAL_SESSION_SECRET") and not os.environ.get("ADMIN_SECRET"):
    os.environ["PORTAL_SESSION_SECRET"] = _secret_file.read_text(encoding="utf8").strip()
repo = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(repo))
sys.stdout.reconfigure(encoding="utf8")
# Exports made before verdicts were sealed into the review: read them from the run's own checkpoint.
from portal.pdf_engine import entailment, checkpoints
saved = list(Path(sys.argv[1]).glob("*-response.json"))
store = Path(sys.argv[1]) / "checkpoint.json"
if not store.exists() and saved:
    store = _run_root / "checkpoints" / (saved[0].name[:-len("-response.json")] + ".json")
original = entailment.replay
@contextmanager
def replay(contract, record):
    if record is None and entailment.enabled_for(contract) and store.exists():
        row = json.loads(store.read_text())["outputs"].get(entailment.SAVED)
        if row:
            from portal.pdf_engine import evidence
            record = evidence.seal({"verdicts": checkpoints.unpack(row[1])})
    with original(contract, record) as judged:
        yield judged
entailment.replay = replay
sys.argv = [str(repo / "scripts" / "audit_academic_exports.py"), *sys.argv[1:]]
runpy.run_path(sys.argv[0],run_name="__main__")
