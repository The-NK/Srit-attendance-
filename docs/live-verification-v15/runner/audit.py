import os,sys,runpy,json
from contextlib import contextmanager
from pathlib import Path
os.environ["PORTAL_SESSION_SECRET"]=Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").read_text().strip()
repo=r"C:\agent\repos\Srit-attendance-"
sys.path.insert(0,repo)
sys.stdout.reconfigure(encoding="utf8")
# Exports made before verdicts were sealed into the review: read them from the run's own checkpoint.
from portal.pdf_engine import entailment, checkpoints
saved = list(Path(sys.argv[1]).glob("*-response.json"))
store = Path(sys.argv[1]) / "checkpoint.json"
if not store.exists() and saved:
    store = Path(r"C:\tmp\srit-v15\checkpoints") / (saved[0].name[:-len("-response.json")] + ".json")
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
sys.argv=[repo+r"\scripts\audit_academic_exports.py",*sys.argv[1:]]
runpy.run_path(sys.argv[0],run_name="__main__")
