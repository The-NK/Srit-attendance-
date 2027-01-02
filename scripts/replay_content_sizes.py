"""Authored content for strict replays at the other report sizes.

Each size has its own subject, calculation and prose. Sources are short verbatim excerpts of
captured research ledgers, kept in tests/fixtures/preflight_sizes_research.json.
"""

import copy
import importlib
import json
import re

from scripts.replay_content import FIXTURES

RESEARCH = json.loads((FIXTURES / "preflight_sizes_research.json").read_text(encoding="utf-8"))

# name -> (report kind, pages)
SIZES = {"case6": ("caseStudy", 6), "mini12": ("mini", 12), "mini17": ("mini", 17),
         "mini24": ("mini", 24), "case18": ("caseStudy", 18)}


def research(name):
    return copy.deepcopy(RESEARCH[name]["ledger"])


def chain(assumptions, inputs, steps, checks=(), sensitivity=None):
    spec = dict(type="chain", assumptions=assumptions,
                inputs={k: dict(value=v, unit=u, meaning=m) for k, (v, u, m) in inputs.items()},
                steps=[dict(symbol=k, label=l, expression=e, unit=u) for k, l, e, u in steps],
                checks=[dict(label=l, left=a, relation=r, right=b) for l, a, r, b in checks])
    if sensitivity:
        spec["sensitivity"] = dict(output=sensitivity[0], inputs=list(sensitivity[1:]))
    return spec


def flow(nodes, caption):
    return dict(diagram=dict(type="flow", nodes=list(nodes)), caption=caption, nodes=list(nodes))


def compare(left, left_points, right, right_points, caption):
    return dict(diagram=dict(type="compare", leftTitle=left, rightTitle=right, leftPoints=list(left_points),
                             rightPoints=list(right_points)), caption=caption, nodes=[])


def graph(title, labels, edges, caption, kind="flow"):
    ids = "abcdefgh"[:len(labels)]
    return dict(diagram=dict(type="architecture", title=title,
                             nodes=[dict(id=i, label=l) for i, l in zip(ids, labels)],
                             edges=[{"from": ids[a], "to": ids[b], "type": kind} for a, b in edges]),
                caption=caption, nodes=list(labels))


def table(title, *rows):
    return dict(title=title, rows=[[c.strip() for c in r.split("|")] for r in rows])


def split(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[])", " ".join(text.split())) if s.strip()]


def paras(text):
    """Blank lines separate paragraphs."""
    return [split(p) for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]


def section(req, heading, objective, text, cites=(), figure=None, tbl=None, example="", scale=1.0):
    """`cites` holds (sentence, citation, excerpt); each cited sentence opens one paragraph in turn."""
    body = paras(text)
    for i, (s, _, _) in enumerate(cites):
        body[i % len(body)].insert(0, s)
    return dict(req=req, heading=heading, objective=objective, paras=body,
                cites={s: (c, q) for s, c, q in cites}, figure=figure, table=tbl, example=example, scale=scale)


def load(name):
    return importlib.import_module(f"scripts.replay_sizes_{name}").SPEC


def name_for(kind, pages):
    return next((n for n, v in SIZES.items() if v == (kind, pages)), None)
