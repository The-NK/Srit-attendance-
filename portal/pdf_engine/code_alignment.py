"""Agreement between what a planned example does when executed and the analysis beside it.

`code_parameters` compares named constants. This module runs the example in the restricted
interpreter and measures its behaviour: how many adverse events trip a guard, and whether
intervening successes are forgotten. It also describes transitions that the test script forces
from outside the implementation, and collects weaker matches for the reviewer.
"""

import ast
import collections
import json
import re
import time
from functools import lru_cache

from . import code_parameters, code_recovery, duty_model
from .code_evidence import Interpreter, check_code

MAX_EVENTS = 200
DEFAULT_LABEL = "Illustrative implementation"
_ADVERSE = re.compile(r"\b(?:fail\w*|error\w*|fault\w*|timeout\w*|miss\w*|strike\w*|violat\w*|reject\w*|"
                      r"unsuccessful|invalid|wrong|bad|lost|dropped|trip\w*)\b", re.I)
_TRIGGER = re.compile(r"\b(?:threshold|limit|max\w*|tolerat\w*|allowed|permitted|before|until|to\s+(?:open|trip|"
                      r"trigger|lock|block|ban)|trip\w*|trigger\w*|needed|required|cutoff|consecutive)\b", re.I)
_NOT_TRIGGER = re.compile(r"\b(?:retr(?:y|ies)|nodes?|servers?|replicas?|components?|machines?|users?|clients?|"
                          r"bits?|bytes?|parity|checksum|hamming|correct\w*|detect\w*|window|sample|observed|total|per\s+(?:second|minute|hour|day))\b", re.I)
_BLOCKED = re.compile(r"block|reject|denied|deny|open|trip|lock|drop|refus|throttl|banned|limited|short", re.I)


def _thresholds(analysis):
    """Count inputs that say how many adverse events trip the mechanism."""
    model = duty_model.find(analysis)
    rows = [r for r in analysis.get("inputs") or [] if isinstance(r, dict) and type(r.get("value")) in (int, float)]
    used = set()
    for s in analysis.get("steps") or []:
        used |= set(re.findall(r"[A-Za-z]\w*", str(s.get("expression") or "")))
    out = []
    for r in rows:
        meaning = str(r.get("meaning") or "")
        if r["symbol"] not in used or not float(r["value"]).is_integer() or r["value"] < 1:
            continue
        if code_parameters.Param(r).kind != "count" and not (model and r["symbol"] == model.k):
            continue
        if _ADVERSE.search(meaning) and _TRIGGER.search(meaning) and not _NOT_TRIGGER.search(meaning):
            out.append(r)
        elif model and r["symbol"] == model.k and _TRIGGER.search(meaning) and not _NOT_TRIGGER.search(meaning):
            out.append(r)
    return out, model


def _calls(source):
    from .code_boundaries import _Recorder, _harness

    tree = ast.parse(source)
    rec = _Recorder(_harness(tree))
    rec.block(tree.body, {})
    groups = collections.defaultdict(list)
    for c in rec.calls:
        groups[c["fn"].name].append(c)
    return list(groups.values())


def _events(node, group, i):
    events = code_recovery._events(node, group, i)
    if events:
        return events
    seen = [c["args"][i] for c in group]
    if all(type(v) is int and v in (0, 1) for v in seen):
        return [0, 1]
    return []


def _watchers(world):
    """Ways to tell that the guard has tripped: a mode slot, or a latching refusal."""
    for slot in code_recovery._mode_slots(world.holders):
        start = code_recovery._get(world.holders, slot)
        yield ("mode", slot, start)
    if world.holders:
        yield ("latch", None, None)


def _drive(world, i, seq, watch, tick):
    """Number of events in `seq` after which the guard has tripped, or 0."""
    kind, slot, start = watch
    first = None
    for n, event in enumerate(seq, 1):
        out = world.step(i, event, tick)
        if kind == "mode":
            if code_recovery._get(world.holders, slot) != start:
                return n
        else:
            if n == 1:
                first = out
            elif out != first and isinstance(out, str) and _BLOCKED.search(out) and not _BLOCKED.search(str(first)):
                return n - 1
    return 0


def _measure(source, limit):
    """Measured guards: [dict(name, k, policy, latch)]."""
    from .code_boundaries import _Runner

    found = []
    deadline = time.monotonic() + 1.5
    for group in _calls(source):
        first = group[0]
        node = first["fn"].node
        if first["steps"] > 3000 or not code_recovery._guarded(node, None):
            continue
        runner = _Runner(first, deadline)
        clock = code_recovery._clock(first, group)
        tick = (clock[0], 0) if clock else None

        def run(i, seq, watch):
            try:
                return _drive(code_recovery._World(first, runner), i, seq, watch, tick)
            except Exception:
                return 0

        watchers = list(_watchers(code_recovery._World(first, runner)))
        hit = None
        for watch in watchers:
            for i in range(len(first["args"])):
                events = _events(node, group, i)
                for event in events:
                    other = next(e for e in events if e != event)
                    k = run(i, [event] * limit, watch)
                    if k < 2 or run(i, [other] * k, watch):
                        continue
                    hit = (watch, i, event, other, k)
                    break
                if hit:
                    break
            if hit:
                break
        if not hit:
            continue
        watch, i, event, other, k = hit
        policy = "accumulate"
        if not run(i, [event] * (k - 1) + [other, event], watch):
            policy = "consecutive"
        elif not run(i, [event] * (k - 1) + [other] * min(4 * k + 20, 400) + [event], watch):
            policy = "window"
        found.append(dict(name=node.name, k=k, policy=policy, latch=watch[0] == "latch"))
    return found


@lru_cache(maxsize=128)
def _assess(source, key):
    analysis = json.loads(key)
    out = {"issue": ""}
    thresholds, model = _thresholds(analysis)
    if not thresholds:
        return out
    from .analysis_chain import input_fmt

    top = max(r["value"] for r in thresholds)
    guards = _measure(source, int(min(max(top + 2, 30), MAX_EVENTS)))
    if not guards:
        return out
    g = guards[0]
    shown = lambda r: f"{r.get('meaning')} {r['symbol']} = {input_fmt(r['value'])}"
    # Without a mode slot the refusal may come on the tripping call or on the next one.
    seen = {g["k"], g["k"] + 1} if g["latch"] else {g["k"]}
    match = next((r for r in thresholds if r["value"] in seen), None)
    if match is None:
        r = thresholds[0]
        out["issue"] = (
            f"When executed, `{g['name']}` trips after {g['k']} adverse events, but the verified analysis uses "
            f"{shown(r)} for the same mechanism. Align them: make the code trip after exactly "
            f"{input_fmt(r['value'])} events with the same counting rule (repeat calls in a comprehension to stay "
            "short), or correct the analysis input if it was chosen freely. Keep every assertion.")
        return out
    if model is not None and match["symbol"] == model.k and g["policy"] != "accumulate" and model.p() < 1:
        what = ("counts only consecutive failures and forgets them after one success" if g["policy"] == "consecutive"
                else "forgets older failures, as a sliding window does")
        out["issue"] = (
            f"When executed, `{g['name']}` {what}, but the verified analysis computes {model.up} = {model.k} / "
            f"({model.rate} * {model.share}), the mean time to accumulate {input_fmt(match['value'])} failures "
            "with no expiry, for the same mechanism. Align them: accumulate failures in the code until recovery, "
            "or derive the expected time for the rule the code implements.")
    return out


def _key(analysis):
    return json.dumps(dict(type="chain", assumptions=analysis.get("assumptions"), inputs=analysis.get("inputs"),
                           steps=[{k: s.get(k) for k in ("symbol", "label", "expression", "unit", "value")}
                                  for s in analysis.get("steps") or [] if isinstance(s, dict)]), sort_keys=True)


def assess(source, analysis):
    empty = {"issue": ""}
    if not isinstance(analysis, dict) or analysis.get("type") != "chain" or not isinstance(source, str):
        return empty
    try:
        if not _thresholds(analysis)[0]:
            return empty
        text = source
        if len(text) > 1500:
            text = ast.unparse(ast.parse(text))
        if check_code(text).get("language") != "Python":
            return empty
        return _assess(text, _key(analysis))
    except Exception:
        return empty  # A probe that cannot run is not evidence of a contradiction.


def issue(source, analysis):
    return assess(source, analysis)["issue"]


def review_notes(source, analysis):
    """Weaker associations between code values and analysis inputs, for a reviewer to judge."""
    if not isinstance(analysis, dict) or analysis.get("type") != "chain":
        return []
    from .analysis_chain import input_fmt

    rows = {r.get("symbol"): r for r in analysis.get("inputs") or [] if isinstance(r, dict)}
    notes = []
    try:
        found = code_parameters.assess(source, analysis)["ambiguous"]
    except Exception:
        return []
    for a in found:
        r = rows.get(a["symbol"])
        if not r:
            continue
        what = f"sets {a['name']} = {a['value']}" if a["kind"] == "binding" else f"repeats a loop {a['value']} times"
        notes.append(f"The code {what}; the analysis uses {r.get('meaning')} {a['symbol']} = "
                     f"{input_fmt(r['value'])}. Check whether both describe the same parameter.")
    return list(dict.fromkeys(notes))[:4]


# ------------------------------------------------------------------ forced transitions

_TIMED = re.compile(r"half|prob|trial|cool|recover|timeout|expir|retry|wake|test", re.I)


def _slot(node):
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return node.slice.value
    return None


def _writes(stmt):
    """(target, constant) pairs a top-level assignment writes directly."""
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1:
        return []
    t, v = stmt.targets[0], stmt.value
    pairs = list(zip(t.elts, v.elts)) if isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple) \
        and len(t.elts) == len(v.elts) else [(t, v)]
    return [(x, y.value) for x, y in pairs if isinstance(y, ast.Constant) and type(y.value) is str]


def _compared(fn):
    """{parameter index: string constants that parameter is compared with}."""
    params = [a.arg for a in fn.args.args]
    out = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Compare):
            sides = [n.left, *n.comparators]
            words = {c.value for side in sides for c in (side.elts if isinstance(side, (ast.Tuple, ast.List, ast.Set))
                                                         else [side])
                     if isinstance(c, ast.Constant) and type(c.value) is str}
            for side in sides:
                if isinstance(side, ast.Name) and side.id in params and words:
                    out.setdefault(params.index(side.id), set()).update(words)
    return out


@lru_cache(maxsize=256)
def forced(source):
    """((from, to), ...) state changes that the test script writes directly into a state machine."""
    try:
        if check_code(source).get("language") != "Python":
            return ()
        tree = ast.parse(source)
        defs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        written, tested = set(), set()
        for fn in defs.values():
            for n in ast.walk(fn):
                if isinstance(n, ast.Assign):
                    for t in n.targets:
                        for x in (t.elts if isinstance(t, ast.Tuple) else [t]):
                            if _slot(x) is not None:
                                written.add(_slot(x))
                if isinstance(n, ast.Compare):
                    for side in [n.left, *n.comparators]:
                        if _slot(side) is not None:
                            tested.add(_slot(side))
                        if isinstance(side, ast.Constant) and type(side.value) is str:
                            tested.add(("value", side.value))
        machine = {s for s in written if s in tested}
        compared = {name: _compared(fn) for name, fn in defs.items()}
        if not machine and not any(compared.values()):
            return ()
        interp, env, used, out = Interpreter(), {}, set(), []
        carried = {}  # Variables that hold a state returned by a function and fed back into it.
        for stmt in tree.body:
            for t, v in _writes(stmt):
                before = None
                if _slot(t) in machine and isinstance(t.value, ast.Name) and t.value.id in used \
                        and ("value", v) in tested:
                    holder = env.get(t.value.id)
                    before = holder.get(_slot(t)) if isinstance(holder, dict) else None
                elif isinstance(t, ast.Name) and v in carried.get(t.id, ()):
                    before = env.get(t.id)
                if type(before) is str and before != v:
                    out.append((before, v))
            interp.block([stmt], env)
            for c in ast.walk(stmt):
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in defs \
                        and not isinstance(stmt, ast.FunctionDef):
                    used |= {a.id for a in c.args if isinstance(a, ast.Name)}
                    if isinstance(stmt, ast.Assign) and stmt.value is c:
                        stored = {x.id for t in stmt.targets for x in ast.walk(t) if isinstance(x, ast.Name)}
                        for i, words in compared[c.func.id].items():
                            if i < len(c.args) and isinstance(c.args[i], ast.Name) and c.args[i].id in stored:
                                carried.setdefault(c.args[i].id, set()).update(words)
        return tuple(dict.fromkeys(out))
    except Exception:
        return ()


def _plain(state):
    return " ".join(re.sub(r"[^A-Za-z0-9 -]+", " ", state).split())[:20]


def forced_note(source):
    moves = forced(str(source or ""))
    if not moves:
        return ""
    parts = []
    for before, after in moves[:2]:
        who = ("an external timer or scheduler" if _TIMED.search(after) else "an actor outside the function")
        parts.append(f"the test script sets the state from {_plain(before)} to {_plain(after)} directly, standing "
                     f"in for {who} that the code does not implement")
    text = "; ".join(parts)
    return text[0].upper() + text[1:] + "."


def label(code):
    """The heading printed above the listing in both exports (at most 64 characters)."""
    language = str(code.get("language") or "Python")
    moves = forced(str(code.get("source") or "")) if code.get("note") else ()
    if not moves:
        return f"{language} · {DEFAULT_LABEL}"
    target = _plain(moves[0][1])
    who = "external timer" if _TIMED.search(target) else "outside actor"
    for text in (f"{language} · {who} supplies the {target} transition",
                 f"{language} · {who} sets {target}", f"{language} · {who} forces a state change"):
        if len(text) <= 64:
            return text
    return f"{language} · {DEFAULT_LABEL}"


def annotate(code, analysis):
    """The checked code with its forced-transition note and review notes, when there are any."""
    if code.get("language") != "Python":
        return code
    note = forced_note(code["source"])
    if note:
        code["note"] = note
    review = review_notes(code["source"], analysis)
    if review:
        code["review"] = review
    return code
