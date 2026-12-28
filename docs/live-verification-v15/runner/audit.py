import os,sys,runpy
from pathlib import Path
os.environ["PORTAL_SESSION_SECRET"]=Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").read_text().strip()
repo=r"C:\agent\repos\Srit-attendance-"
sys.path.insert(0,repo)
sys.stdout.reconfigure(encoding="utf8")
sys.argv=[repo+r"\scripts\audit_academic_exports.py",*sys.argv[1:]]
runpy.run_path(sys.argv[0],run_name="__main__")
