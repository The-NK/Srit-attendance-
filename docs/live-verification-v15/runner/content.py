import sys,json
sys.path.insert(0,r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from pathlib import Path
from portal.pdf_engine import checkpoints, independent_review
for case in sys.argv[1:]:
 d=json.loads((Path(r"C:\tmp\srit-v15\checkpoints")/(case+".json")).read_text(encoding="utf8"))
 v=checkpoints.unpack(d["outputs"]["validated_plan"][1])
 print("=====",case,v.get("title"),json.dumps(d["input"],ensure_ascii=False)[:1500])
 inp=d["input"]
 kind=inp.get("kind","caseStudy") if isinstance(inp,dict) else "caseStudy"
 inv=independent_review.sections(v,kind)
 for sid,s in inv.items():
  print("--",sid,s["page"],s["section"])
  for b,c in s["blocks"].items():
   print(b,json.dumps(c,ensure_ascii=False))
