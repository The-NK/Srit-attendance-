"""Run the absolute-claim check, without saved verdicts, on the candidates of saved case plans.

Usage: python absolute_cases_probe.py <case,case,...> [trials]
"""
import asyncio, json, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine import checkpoints, independent_review as ir
from portal.pdf_engine.planner import provider_call

KINDS = {"caseStudy": "Case Study", "mini": "Mini Project", "seminar": "Seminar"}
custom = json.load(open(r"C:\tmp\srit-v15\custom.json", encoding="utf8"))
statements, owner = {}, {}
for case in sys.argv[1].split(","):
    outputs = json.load(open(rf"C:\tmp\srit-v15\checkpoints\{case}.json", encoding="utf8"))["outputs"]
    plan = checkpoints.unpack(outputs[next(k for k in outputs if k.startswith("validated_plan"))][1])
    kind = KINDS.get((custom.get(case) or {}).get("kind", "mini"), "Mini Project")
    for section in ir.sections(plan, kind).values():
        for block, text in section["blocks"].items():
            if isinstance(text, str) and len(text.split()) >= 8:
                statements[f"{case}:{block}"], owner[f"{case}:{block}"] = text, section


async def call(prompt, payload):
    return await provider_call(prompt, payload, timeout=120)


async def main(trials):
    for t in range(trials):
        found = await ir.absolute_claim_findings({"title": "probe"}, {}, call, statements, owner, None)
        print(f"trial {t}: flagged {sorted(f['block'] for f in found)}")

asyncio.run(main(int(sys.argv[2]) if len(sys.argv) > 2 else 1))
