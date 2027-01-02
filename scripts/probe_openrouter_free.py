#!/usr/bin/env python3
"""List verified free OpenRouter models. With --live and a configured key, send at most two tiny requests.

Output holds model ids, public catalog facts and fixed reason codes only.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["SRIT_ALLOW_PAID_PROVIDERS"] = "0"

import httpx  # noqa: E402

from portal import model_tiers, openrouter_free as free, providers  # noqa: E402

STAGES = {"planning": "ACADEMIC PREWRITING PLAN", "writing": '"pages":[{"pageId"',
          "technical-check": "TECHNICAL CORRECTNESS CHECK", "entailment-check": "CITATION ENTAILMENT CHECK",
          "repair": "TARGETED ACADEMIC REPAIR", "classification": "classify the academic subject",
          "research-plan": "RESEARCH SEARCH PLAN"}


async def probe(live):
    router = free.ROUTER
    report = {"keyCount": len(providers.discover_keys("openrouter"))}
    async with httpx.AsyncClient() as client:
        await router.discover(client, 30.0)
        report["models"] = [{"id": m.id, "tier": m.tier, "context": m.context, "maxOutput": m.output,
                             "structuredOutputs": m.structured, "score": round(m.score, 1), "uptime30m": m.uptime}
                            for m in router.models.values()]
        report["rejected"] = dict(sorted(router.rejected.items()))
        report["stages"] = {s: [m.id for m in router.candidates(*model_tiers.classify(t))] for s, t in STAGES.items()}
        report["live"] = "skipped-no-credentials" if not report["keyCount"] else "not-requested"
        if live and report["keyCount"]:
            report["live"] = []
            for stage in ("technical-check", "classification"):
                with model_tiers.scope(STAGES[stage]):
                    out = await router.generate(client, STAGES[stage] + '. Return {"sum": <2+3>}.', "Compute it.",
                                                60.0, max_attempts=1)
                report["live"].append({"stage": stage, "model": out.model, "ok": out.answer == {"sum": 5},
                                       "reason": out.reason})
        report["routing"] = router.diagnostics()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    print(json.dumps(asyncio.run(probe(parser.parse_args().live)), indent=2))
