"""Run the technical check without saved verdicts on a case's validated plan and report its findings.

Usage: python tech_batch_probe.py <case> <kind> [rounds]
"""
import asyncio, json, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine import checkpoints
from portal.pdf_engine.planner import provider_call
from portal.pdf_engine.independent_review import technical_findings

case, kind = sys.argv[1], sys.argv[2]
rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 1
outputs = json.load(open(rf"C:\tmp\srit-v15\checkpoints\{case}.json", encoding="utf8"))["outputs"]
plan = checkpoints.unpack(outputs[next(k for k in outputs if k.startswith("validated_plan"))][1])


async def call(prompt, payload):
    return await provider_call(prompt, payload, timeout=120)


async def main():
    for r in range(rounds):
        found = await technical_findings(plan, {"kind": kind, "input": plan.get("title", "")}, call)
        print(f"round {r}: {len(found)} findings")
        for f in found:
            print("  -", f["block"], "|", f["message"][:160], "|", f["evidence"][:160])

asyncio.run(main())
