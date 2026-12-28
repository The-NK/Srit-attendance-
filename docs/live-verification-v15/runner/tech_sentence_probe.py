"""Compare technical verdicts for one report paragraph sent whole and split into sentences.

Usage: python tech_sentence_probe.py <case> <kind> <block> [rounds]
"""
import asyncio, json, re, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine import checkpoints, independent_review as ir
from portal.pdf_engine.planner import provider_call

case, kind, block = sys.argv[1:4]
rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 1
outputs = json.load(open(rf"C:\tmp\srit-v15\checkpoints\{case}.json", encoding="utf8"))["outputs"]
plan = checkpoints.unpack(outputs[next(k for k in outputs if k.startswith("validated_plan"))][1])
text = next(s["blocks"][block] for s in ir.sections(plan, kind).values() if block in s["blocks"])
sentences = [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if s.strip()]
statements = [dict(id="whole", text=text)] + [dict(id=f"s{i}", text=s) for i, s in enumerate(sentences)]


async def main():
    for r in range(rounds):
        answer = await provider_call(ir.TECHNICAL_PROMPT, dict(title=plan.get("title"), statements=statements), timeout=120)
        for row in (answer or {}).get("results", []):
            print(r, row.get("id"), ir._technical_verdict(row), "|", str(row.get("reason", ""))[:150])

asyncio.run(main())
