"""Probe the technical-correctness prompt on known-wrong and known-correct statements.

Usage: python tech_probe.py [rounds]
"""
import asyncio, sys
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
sys.stdout.reconfigure(encoding="utf8")
from portal.pdf_engine.planner import provider_call
from portal.pdf_engine.independent_review import TECHNICAL_PROMPT, _technical_verdict

ITEMS = {
    "dijkstra-bad": ("bad", "The complexity is defined as C = E × ln(V) / ln(2). Given V = 1000 and E = 5000, C evaluates to 49829 operations, demonstrating significant gains over array-based scanning. For dense graphs where E approaches V², the efficiency advantage of the heap remains robust, preventing the O(V²) overhead associated with exhaustive searching."),
    "dijkstra-good": ("good", "The complexity is defined as C = E × ln(V) / ln(2). Given V = 1000 and E = 5000, C evaluates to 49829 operations, far fewer than array-based scanning needs for this sparse graph. For dense graphs where E approaches V², the heap's O(E log V) cost exceeds the O(V²) cost of an array-based implementation, so the array version is preferable."),
    "bloom-bad": ("bad", "This design inherently guarantees no false negatives, meaning the crawler never misses an unvisited resource, though it may occasionally misidentify a new URL as already visited."),
    "bloom-good": ("good", "This design guarantees no false negatives, so the crawler never re-crawls a URL it has already recorded, though a false positive may cause it to skip a new URL."),
    "heat-good": ("good", "Increasing insulation thickness from 0.05 m to 0.10 m raises total thermal resistance to 4.14 m²·K/W. This reduces heat flux to 4.8309 W/m², a heat flux ratio of 0.69807."),
    "heat-limits-good": ("good", "The steady-state model offers rapid analytical estimates for composite walls. However, it neglects thermal contact resistance and cannot capture transient thermal storage effects, which require dynamic simulation."),
    "printing-good": ("good", "Commercial printers in fifteenth-century Europe balanced the cost of acquiring manuscripts against expected sales, so many early editions reproduced texts already in demand among universities and clergy."),
    "search-good": ("good", "Binary search on a sorted array of n elements needs at most floor(log2 n) + 1 comparisons, so a sorted list of 1,000,000 items is searched in at most 20 comparisons."),
    "pump-bad": ("bad", "Because a centrifugal pump's flow rate is independent of the system head, partially closing the discharge valve has no effect on the delivered flow."),
    "arith-good": ("good", "With V = 1000 vertices and E = 5000 edges, the heap-based cost C = E × log2(V) evaluates to about 49829 operations, far below the V² = 1000000 steps of array scanning."),
    "truss-good": ("good", "With a 120 kN load at the apex, member AB carries 45 kN in tension while the inclined members AC and BC each carry 75 kN in compression."),
    "ml-bad": ("bad", "A higher learning rate always guarantees faster convergence to a lower training loss, so the largest stable rate should be preferred in every case."),
}
VERIFIED = [["Quantity", "Result"], ["Member force AB", "45 kN (tension)"], ["Member force AC", "-75 kN (compression)"], ["Member force BC", "-75 kN (compression)"]]


async def main(rounds):
    payload = {"statements": [{"id": k, "text": t} for k, (_, t) in ITEMS.items()], "verifiedResults": VERIFIED}
    total = 0
    for r in range(rounds):
        answer = await provider_call(TECHNICAL_PROMPT, payload, timeout=90)
        results = {x["id"]: x for x in (answer or {}).get("results", [])}
        hits = 0
        for k, (truth, _) in ITEMS.items():
            x = results.get(k, {})
            v = _technical_verdict(x) if x else None; verdict = "bad" if v is False else "good" if v is True else "?"
            hits += verdict == truth
            print(r, k, truth, "->", verdict, "|", str(x.get("reason", ""))[:140])
        print(f"round {r}: {hits}/{len(ITEMS)} correct")
        total += hits
    print(f"total: {total}/{rounds * len(ITEMS)}")

asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1))

