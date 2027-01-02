"""Strict replays at other report sizes. The full set runs in scripts/replay_anchors.py --only "size-*"."""

from scripts import preflight_report_matrix as matrix
from scripts import replay_content_sizes as sizes
from scripts import replay_scenarios as sc
from scripts.replay_flow import norm


def test_smallest_size_publishes_every_style(client, second_client):
    record = sc.SIZE_SCENARIOS["size-case6"](client, second_client)
    assert record["physicalCalls"] == 0 and set(record["styles"]) == set(matrix.STYLES)
    assert all(s["claimMap"]["claims"] for s in record["styles"].values())


def test_sized_content_is_distinct_and_sourced():
    seen, topics = set(), set()
    for name in sizes.SIZES:
        spec = sizes.load(name)
        passages = {e["citation"]: e["passage"] for e in sizes.research(name)["entries"]}
        cites = {s: v for sec in spec["sections"] for s, v in sec["cites"].items()}
        assert {c for c, _ in cites.values()} == set(passages), name
        assert all(q in passages[c] and f"[{c}]" in s for s, (c, q) in cites.items()), name
        body = [norm(s) for sec in spec["sections"] for p in sec["paras"] for s in p]
        body += [norm(s) for k in ("abstract", "conclusion") for p in sizes.paras(spec[k]) for s in p]
        assert len(body) == len(set(body)) and not seen & set(body), name
        seen |= set(body)
        topics.add(spec["topic"])
    assert len(topics) == len(sizes.SIZES)
    case = dict(mode="ai", kind="mini", pages=24)
    good = dict(evidence="strict-replay", issues=[], minFill=90)
    assert matrix.verdict(case, [good]) == "VERIFIED_OFFLINE"
    assert matrix.verdict(case, [dict(good, minFill=84)]) == "FAILED"
    assert matrix.verdict(case, [dict(evidence="strict-replay", error="x")]) == "FAILED"
    assert matrix.claim_map_issues(dict(evidence="strict-replay", plan={}), b"", b"") == ["claim map: missing"]
