"""Recovery behaviour of stateful guards in generated examples.

A guard that trips only after several adverse events (a circuit breaker, a lockout, a health
monitor) must, once it has returned to its initial state, again tolerate that many events.
Leftover counters or history make the next single event trip it at once. The check executes
the example; the repair clears that leftover evidence on the recovering transition.
"""

import ast
import collections
import copy
import re
import time


LIMIT = 24
FAR = 200  # Furthest probe, used only when the code names a larger bound and a counter is still moving.
FAR_SECONDS = 0.4
_STRONG = re.compile(r"\b(?:breaker|trip|tripped|trips|circuit|fail\w*|fault\w*|err|errs|errors?|lock|locked|"
                     r"lockout|unlock\w*|block\w*|ban|banned|retr(?:y|ies)|strikes?|health\w*|unhealthy|alarm\w*|"
                     r"quarantin\w*|isolat\w*|suspend\w*|degrad\w*|outage|reject\w*|violat\w*|recover\w*|"
                     r"half|halfopen|cooldown|fuse|guard)\b", re.I)


def _mode_slots(holders):
    for h, holder in holders.items():
        if isinstance(holder, dict):
            for k, v in holder.items():
                if type(v) in (str, bool):
                    yield (h, k)


def _get(holders, slot):
    return holders[slot[0]][slot[1]]


def _constants(node):
    return list(dict.fromkeys(c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and type(c.value) is str))


def _events(node, calls, i):
    seen = [c["args"][i] for c in calls if type(c["args"][i]) in (bool, str, int)]
    if not seen or len(seen) != len(calls):
        return []
    if all(type(v) is bool for v in seen):
        return [False, True]
    if all(type(v) in (bool, int) and v in (0, 1) for v in seen) and (
            any(type(v) is bool for v in seen) or len(set(seen)) == 2):
        return [0, 1] if not any(type(v) is bool for v in seen) else [False, True]
    seen = list(dict.fromkeys(seen))
    if all(type(v) is str for v in seen) and len(seen) == 2:
        return seen
    return []


class _World:
    def __init__(self, call, runner):
        self.runner = runner
        self.fn, self.args = runner.fresh()
        self.holders = {("arg", i): a for i, a in enumerate(self.args) if isinstance(a, (dict, list, collections.deque))}
        for k in call["env"]:
            v = self.fn.env.get(k)
            if isinstance(v, (dict, list, collections.deque)) and not any(v is a for a in self.args):
                self.holders[("env", k)] = v

    def step(self, i, event, clock=None):
        self.args[i] = event
        if clock:
            j, gap = clock
            self.args[j] += gap
        return self.runner.run(self.fn, self.args)


def _trip(world, i, event, slot, clock, limit=LIMIT):
    start = _get(world.holders, slot)
    for n in range(1, limit + 1):
        world.step(i, event, clock)
        if _get(world.holders, slot) != start:
            return n
    return 0


def _clock(call, calls):
    from .code_boundaries import _clocklike, _params
    for j, name in enumerate(_params(call["fn"].node)):
        vals = [c["args"][j] for c in calls if type(c["args"][j]) in (int, float)]
        if _clocklike(name) and vals and len(vals) == len(calls):
            return j, max(vals) - min(vals)
    return None


def _guarded(node, slot):
    words = [node.name] + [a.arg for a in node.args.args] + _constants(node)
    words += [n.id for n in ast.walk(node) if isinstance(n, ast.Name)]
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", " ".join(words)).replace("_", " ")
    return bool(_STRONG.search(text))


class _Path(tuple):
    """Keys leading to a counter inside nested containers."""


def _changed(old, new, path=()):
    for k, v in (old.items() if isinstance(old, dict) else enumerate(old)):
        if (k not in new) if isinstance(old, dict) else (k >= len(new)):
            continue
        w = new[k]
        if type(v) in (int, float) and type(w) in (int, float) and w != v:
            yield path + (k,), v
        elif isinstance(v, (list, collections.deque)):
            if v and isinstance(w, (list, collections.deque)) and all(isinstance(x, dict) for x in v) and len(v) == len(w) and len(path) < 3:
                yield from _changed(v, w, path + (k,))
            elif list(v) != list(w):
                yield path + (k,), v
        elif isinstance(v, dict) and isinstance(w, dict) and len(path) < 3:
            yield from _changed(v, w, path + (k,))


def _accumulators(before, after, slot):
    """Counters and histories that changed while the guard was tripping."""
    out = []
    for h, old in before.items():
        new = after[h]
        if isinstance(old, (list, collections.deque)):
            if list(old) != list(new):
                out.append(((h, None), old))
            continue
        for path, v in _changed(old, new):
            if len(path) == 1:
                if (h, path[0]) != slot:
                    out.append(((h, path[0]), v))
            else:
                out.append(((h, _Path(path)), v))
    return out


def _reach(first, node):
    """How many events to try: LIMIT, or a little past the largest bound the guard can see."""
    seen = [c.value for c in ast.walk(node) if isinstance(c, ast.Constant)]
    stack = list(first["args"]) + list(first["env"].values())
    while stack and len(seen) < 400:
        v = stack.pop()
        if isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, collections.deque) and v.maxlen:
            seen.append(v.maxlen)
        else:
            seen.append(v)
    top = max((v for v in seen if type(v) in (int, float) and LIMIT <= v <= FAR), default=0)
    return min(int(top) + 2, FAR + 2) if top else LIMIT


def _far_trip(world, i, event, slot, tick, reach, until):
    """Continue a probe past LIMIT while some counter keeps moving."""
    start, done = _get(world.holders, slot), LIMIT
    while done < reach:
        if time.monotonic() > until:
            return 0
        before, n = _snapshot(world), min(LIMIT, reach - done)
        k = _trip(world, i, event, slot, tick, n)
        if k:
            return done + k
        if _get(world.holders, slot) != start or not _accumulators(before, world.holders, slot):
            return 0
        done += n
    return 0


def _value(holders, slot):
    h, k = slot
    v = holders[h]
    for key in (k if isinstance(k, _Path) else (k,)):
        v = v[key]
    return v


def _drains(first, runner, i, event, other, slot, start, tick, k, way, stale, limit):
    """Whether recovery unwinds a level step by step, as in a thermostat or a leaky bucket.

    Such a level is meant to rest between its thresholds; further quiet events bring it back.
    """
    levels = [(s, v) for s, v in stale if type(v) in (int, float)]
    if way[0] != "direct" or not levels:
        return False
    try:
        world = _World(first, runner)
        _trip(world, i, event, slot, tick, k)
        top = {s: _value(world.holders, s) for s, _ in levels}
        if _recover(world, i, other, slot, start, way, tick, limit) is None:
            return False
        now = {s: _value(world.holders, s) for s, _ in levels}
        moving = [(s, v) for s, v in levels if min(v, top[s]) < now[s] < max(v, top[s])]
        for _ in range(max(limit, 2 * k) if moving else 0):
            world.step(i, other, tick)
            later = {s: _value(world.holders, s) for s, _ in moving}
            if any((later[s] - v) * (top[s] - v) <= 1e-9 * (top[s] - v) ** 2 for s, v in moving):
                return True
            if all(later[s] == now[s] for s, _ in moving):
                return False
            now = later
    except Exception:
        return False
    return False


def _snapshot(world):
    from .code_boundaries import _clone
    return {h: _clone(v) for h, v in world.holders.items()}


def find(calls, deadline):
    """The first guard whose recovery leaves stale evidence, as a dict, or None."""
    from .code_boundaries import _Runner

    by = collections.defaultdict(list)
    for c in calls:
        by[c["fn"].name].append(c)
    for group in by.values():
        first = group[0]
        node = first["fn"].node
        if first["steps"] > 3000 or not _guarded(node, None):
            continue
        runner = _Runner(first, deadline)
        try:
            found = _examine(first, group, node, runner, deadline)
        except Exception:
            found = None
        if found:
            return found
    return None


def _examine(first, group, node, runner, deadline):
    probe = _World(first, runner)
    slots = list(_mode_slots(probe.holders))
    if not slots:
        return None
    clock = _clock(first, group)
    tick = (clock[0], 0) if clock else None
    reach, until = _reach(first, node), min(deadline, time.monotonic() + FAR_SECONDS)
    for i in range(len(first["args"])):
        events = _events(node, group, i)
        for event in events:
            other = next(e for e in events if e != event)
            for slot in slots:
                if time.monotonic() > deadline:
                    return None
                world = _World(first, runner)
                start = _get(world.holders, slot)
                before = _snapshot(world)
                try:
                    k = _trip(world, i, event, slot, tick)
                    if not k and reach > LIMIT and _accumulators(before, world.holders, slot):
                        k = _far_trip(world, i, event, slot, tick, reach, until)
                except Exception:
                    continue
                if k < 2:
                    continue
                tripped = _get(world.holders, slot)
                stale = _accumulators(before, world.holders, slot)
                if not stale:
                    continue
                for way in _ways(node, start, tripped, clock, _forced(group, slot)):
                    world = _World(first, runner)
                    _trip(world, i, event, slot, tick, k)
                    try:
                        came = _recover(world, i, other, slot, start, way, tick, max(LIMIT, reach if k > LIMIT else 0))
                    except Exception:
                        came = None
                    if came is None:
                        continue
                    again = _trip(world, i, event, slot, tick, k)
                    if again and again < k:
                        if _drains(first, runner, i, event, other, slot, start, tick, k, way, stale,
                                   max(LIMIT, reach if k > LIMIT else 0)):
                            break
                        return dict(node=node, slot=slot, start=start, came=came, tripped=tripped, k=k,
                                    again=again, stale=stale, event=event)
                    break
    return None


def _forced(group, slot):
    """States that the test script writes into an argument between two calls, whatever their name."""
    (where, i), key = slot
    if where != "arg":
        return []
    out = []
    for a, b in zip(group, group[1:]):
        left, now = a["after"][i], b["args"][i]
        if isinstance(left, dict) and isinstance(now, dict) and key in left and key in now \
                and type(now[key]) is str and now[key] != left[key] and now[key] not in out:
            out.append(now[key])
    return out


def _ways(node, start, tripped, clock, forced=()):
    yield ("direct", None)
    if clock:
        yield ("wait", (clock[0], max(clock[1], 1) * 2 + 1000))
    if type(start) is str:
        for c in _constants(node):
            if c not in (start, tripped) and (
                    c in forced or re.search(r"half|prob|trial|test|recover|cool|reset|check", c, re.I)):
                yield ("force", c)


def _recover(world, i, other, slot, start, way, tick, limit=LIMIT):
    kind, arg = way
    holder, key = world.holders[slot[0]], slot[1]
    if kind == "force":
        holder[key] = arg
    for n in range(limit if kind == "direct" else 3):
        came = holder[key]
        world.step(i, other, arg if kind == "wait" else tick)
        if holder[key] == start:
            return came
    return None


def message(found):
    from .code_boundaries import PREFIX
    name = found["node"].name
    return (PREFIX + f"`{name}` needs {found['k']} events to leave state {found['start']!r} at first, but only "
            f"{found['again']} after recovering to it, because the earlier failure count or history is kept. "
            f"Clear that count or history when the state returns to {found['start']!r}. "
            "No extra assertion is needed; the server re-runs this check.")


# ------------------------------------------------------------------ repair

def _holder_text(found, h):
    from .code_boundaries import _params
    return _params(found["node"])[h[1]] if h[0] == "arg" else h[1]


def _slot_text(found, slot):
    base = _holder_text(found, slot[0])
    if isinstance(slot[1], _Path):
        return base + "".join(f"[{k!r}]" for k in slot[1])
    return base if slot[1] is None else f"{base}[{slot[1]!r}]"


def _reset(found, slot, value):
    text = _slot_text(found, slot)
    if isinstance(value, (list, collections.deque)):
        return f"{text}.clear()" if not value else None
    return f"{text} = {value!r}"


def _assigns(stmt, target, start):
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1 or ast.unparse(stmt.targets[0]) != target:
        return None
    v = stmt.value
    if isinstance(v, ast.Constant) and v.value == start:
        return "always"
    if isinstance(v, ast.IfExp) and any(isinstance(b, ast.Constant) and b.value == start for b in (v.body, v.orelse)):
        return "maybe"
    return None


def repairs(tree, found):
    """Candidate trees that clear leftover evidence, most direct first."""
    resets = [_reset(found, s, v) for s, v in found["stale"]]
    if not resets or None in resets:
        return
    for mode in ("recover", "trip", "held"):
        out = _repair(tree, found, resets, mode)
        if out is not None:
            yield out


def _repair(tree, found, resets, mode):
    tree = copy.deepcopy(tree)
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == found["node"].name), None)
    target = ast.unparse(ast.parse(_slot_text(found, found["slot"]), mode="eval").body)
    done = []

    def walk(nodes):
        for idx, stmt in enumerate(list(nodes)):
            how = _assigns(stmt, target, found["tripped"] if mode == "trip" else found["start"])
            if mode == "held":
                # Clear the evidence while the guard holds its tripped state.
                if isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body) == 1 \
                        and isinstance(stmt.body[0], ast.Return) and ast.unparse(stmt.test) == ast.unparse(
                            ast.parse(f"{target} == {found['tripped']!r}", mode="eval").body):
                    stmt.body[:0] = ast.parse("\n".join(resets)).body
                    done.append(1)
                how = None
            if mode == "trip" and how != "always":
                how = None
            if how:
                code = "\n".join(resets)
                at = nodes.index(stmt) + 1
                if how == "maybe":
                    v = stmt.value
                    first = isinstance(v.body, ast.Constant) and v.body.value == found["start"]
                    test = ast.unparse(v.test)
                    simple = isinstance(v.test, ast.Name)
                    if simple and not any(r.startswith(test) for r in resets):
                        test, at = (test if first else f"not {test}"), at - 1
                    else:
                        test = f"{target} == {found['start']!r}"
                    code = f"if {test}:\n" + "\n".join(" " + r for r in resets)
                nodes[at:at] = ast.parse(code).body
                done.append(1)
            for field in ("body", "orelse"):
                inner = getattr(stmt, field, None)
                if isinstance(inner, list) and not isinstance(stmt, ast.FunctionDef):
                    walk(inner)
    walk(fn.body)
    return ast.fix_missing_locations(tree) if done else None
