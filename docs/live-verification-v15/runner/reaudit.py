"""Apply the current substance audit to the latest earlier export of every case.

usage: reaudit.py <repo> <out.json> [first excluded run]
Recorded evidence is read even when its signature is from another secret; that is screening only.
"""
import gzip, json, os, subprocess, sys
from pathlib import Path

os.environ["PORTAL_SESSION_SECRET"] = Path(r"C:\cursor\stores\self\srit-v15\verification-session-secret").read_text().strip()
repo, out = Path(sys.argv[1]), Path(sys.argv[2])
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 133
sys.path.insert(0, str(repo))
from portal.pdf_engine import evidence, substance_audit

root = repo / "docs" / "live-verification-v15"
earlier = json.loads((root / "milestone38" / "earlier-exports-scan-4b05a5b.json").read_text(encoding="utf8"))["cases"]
latest = {}
for f in sorted(root.glob("run*/*-response.json.gz"), key=lambda p: int(p.parent.name[3:])):
    if int(f.parent.name[3:]) >= limit:
        continue
    d = json.loads(gzip.decompress(f.read_bytes()))
    if d["status"] == 200:
        latest[f.name[:-len("-response.json.gz")]] = (f.parent.name, d["response"]["reportPlan"])
cases = {}
for case, (run, plan) in sorted(latest.items()):
    raw = plan.get("evidenceContract")
    signed = evidence.trusted(raw)
    contract = signed or (raw.get("payload") or raw.get("data") or raw if isinstance(raw, dict) else {})
    flaws = substance_audit.audit(plan, contract)
    prior = earlier.get(case) or {}
    cases[case] = dict(run=run, signatureValid=bool(signed),
                       earlierScreenFindings=len(prior.get("findings") or []) if prior.get("run") == run else None,
                       findings=[dict(category=k, penalty=p, finding=m) for k, v in flaws.items() for p, m in v],
                       reusable=False)
commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=repo, text=True).strip()
out.write_text(json.dumps(dict(
    commit=commit, exports=len(cases), flagged=sum(bool(c["findings"]) for c in cases.values()),
    note="Deterministic re-audit. No earlier export has fresh independent verification, so none is reused.",
    cases=cases), indent=1, ensure_ascii=False), encoding="utf8")
print(len(cases), sum(bool(c["findings"]) for c in cases.values()),
      [c for c, v in cases.items() if not v["findings"] and not v["earlierScreenFindings"]])
