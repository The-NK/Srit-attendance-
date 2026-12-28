"""Probe a focused absolute-claim prompt on known-wrong and known-correct sentences.

Usage: python absolute_probe.py [rounds]
"""
import asyncio, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine.planner import provider_call
from portal.pdf_engine import independent_review as ir

ITEMS = {
    "bloom-bad": ("bad", "This design inherently guarantees no false negatives, meaning the crawler never misses an unvisited resource, though it may occasionally misidentify a new URL as already visited."),
    "bloom-good": ("good", "This design guarantees no false negatives, so the crawler never re-crawls a URL it has already recorded, though a false positive may occasionally cause it to skip a new URL."),
    "sort-bad": ("bad", "Quicksort always completes in O(n log n) time, although it may occasionally degrade to quadratic time on already sorted input."),
    "sort-good": ("good", "Merge sort always completes in O(n log n) time, although it may need O(n) additional memory for merging."),
    "tcp-bad": ("bad", "Because TCP guarantees ordered delivery, IP packets never arrive out of order at the receiver's network layer, though routers may occasionally reorder them in transit."),
    "fuse-good": ("good", "A correctly rated fuse always opens before the cable insulation overheats, though it may occasionally blow during a harmless inrush current."),
    "cache-bad": ("bad", "A write-back cache never loses data on power failure, although dirty lines that have not yet been written back may be lost if power fails."),
    "crc-good": ("good", "A CRC-32 check never misses a single-bit error, though it can occasionally miss some longer burst errors."),
}


async def main(rounds):
    payload = {"statements": [{"id": k, "text": t} for k, (_, t) in ITEMS.items()]}
    total = 0
    for r in range(rounds):
        answer = await provider_call(ir.ABSOLUTE_PROMPT, payload, timeout=90)
        results = {x.get("id"): x for x in (answer or {}).get("results", [])}
        hits = 0
        for k, (truth, _) in ITEMS.items():
            v = ir._technical_verdict(results.get(k, {})) if k in results else None
            verdict = "bad" if v is False else "good" if v is True else "?"
            hits += verdict == truth
            print(r, k, truth, "->", verdict, "|", str(results.get(k, {}).get("reason", ""))[:130])
        print(f"round {r}: {hits}/{len(ITEMS)}")
        total += hits
    print(f"total: {total}/{rounds * len(ITEMS)}")

asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1))
