"""Deterministic repairs for the findings of consistency_guards and for reversed diagram edges.

Each repair keeps the supported part of the content and withdraws or qualifies the rest. It never
writes a new figure. Whatever cannot be repaired safely is left to the model repair loop.
"""

import copy
import re

from . import claim_guards, consistency_guards as kg, evidence

_GUARD_REASON = re.compile(
    r"The claim (?:gives .+? (?:with a different unit|at a different scale|in a different currency)|"
    r"confuses percent and percentage points|changes the sign of|uses a different denominator|"
    r"gives the year \d{4}|states the opposite direction|states as a certainty|reverses the negation)")


def guarded(message):
    """Whether a finding or verdict reason comes from claim_guards."""
    return bool(_GUARD_REASON.search(str(message or "")))


def correction(sentence, old, sources):
    """Whether ``sentence`` is a supported restatement that corrects a claim the guards refused."""
    from . import entailment
    from .independent_review import _norm, citation_numbers

    if not entailment.active() or _norm(sentence) == _norm(old):
        return False
    cited = set(citation_numbers(sentence, sources))
    if not cited or cited != set(citation_numbers(old, sources)):
        return False
    before = [entailment.verdict(old, sources.get(n)) or {} for n in cited]
    after = [entailment.verdict(sentence, sources.get(n)) or {} for n in cited]
    return any(guarded(v.get("reason")) for v in before) and all(v.get("ok") for v in after)


def known_evidence(d, sources, analysis):
    from . import analysis_chain
    from .academic import example

    return "\n".join([str(d.get("notes") or ""), *(str(s.get("passage") or "") for s in (sources or {}).values()),
                      analysis_chain.evidence_text(analysis) if analysis else "",
                      example(str(d.get("input") or ""))])


# ------------------------------------------------------------------ prose

def _case(old, new):
    return new[:1].upper() + new[1:] if old[:1].isupper() else new


def trim_change(sentence):
    """Drop the miscomputed change clause and keep the stated endpoints."""
    for m in kg._CHANGE.finditer(sentence):
        if not kg.change_issue(sentence[m.start():], sentence[:m.start()]):
            continue
        end = m.end("ub") if m["ub"] else m.end("b")
        if m["ub"]:
            # Without a comma the unit pattern also swallows the words that introduce the change.
            lead = re.search(r"(?:^|\s)(?:an?|which|that|this|i|representing|corresponding|equivalent|marking|"
                             r"indicating|or|meaning)(?:\s|$)", m["ub"], re.I)
            if lead:
                end = m.start("ub") + lead.start() if lead.start() else m.end("b")
        rest = sentence[m.end():]
        if rest.startswith(")"):
            rest = rest[1:]
        if not re.match(r"\s*(?:[.!?;]|$|\s*(?:,|\[\d)|\s+(?:in|during|over|between|by|from|across|after|since|"
                        r"within|under|for|among|at)\b)", rest):
            return ""
        return sentence[:end].rstrip() + rest
    return ""


def fix_pointer(sentence, count, local):
    """Point a dangling figure number at the one figure of its page, or drop the pointer."""
    bad = [m for m in kg._FIG.finditer(sentence) if not 1 <= int(m[1]) <= count]
    if not bad:
        return sentence
    if local and len(bad) == 1:
        m = bad[0]
        return f"{sentence[:m.start(1)]}{local}{sentence[m.end(1):]}"
    out = sentence
    for m in reversed(bad):
        ref = re.escape(m[0])
        out = re.sub(rf"\s*\((?:see\s+)?{ref}\)", "", out)
        out = re.sub(rf",?\s*as\s+(?:shown|illustrated|depicted|seen|indicated|presented)\s+in\s+{ref}\s*,?", "",
                     out, flags=re.I)
        out = re.sub(rf"\s+(?:shown|illustrated|depicted|presented)\s+in\s+{ref}", "", out)
    out = out.strip()
    if out == sentence or kg._FIG.search(out) and any(not 1 <= int(m[1]) <= count for m in kg._FIG.finditer(out)):
        return ""
    return out[:1].upper() + out[1:] if len(out.split()) >= 5 else ""


_BASE = {"demonstrates": "demonstrate", "demonstrated": "demonstrate", "shows": "show", "showed": "show",
         "shown": "show", "confirms": "confirm", "confirmed": "confirm", "proves": "prove", "proved": "prove",
         "proven": "prove", "reveals": "reveal", "revealed": "reveal", "establishes": "establish",
         "established": "establish", "observed": "observe", "measured": "measure", "found": "find",
         "recorded": "record"}


def conditional(sentence):
    """Restate an observed result of proposed work as an expected one."""
    def fix(m):
        words = m[0].split()
        verb = words[-1].casefold()
        return " ".join([*words[:-1], "would", _BASE.get(verb, verb)])
    return kg._FOUND.sub(fix, sentence)


def _infinitive(verb):
    v = verb.casefold()
    fixed = {"is": "be", "are": "be", "has": "have", "does": "do", "goes": "go", "was": "be", "were": "be"}
    if v in fixed:
        return fixed[v]
    if v.endswith("ies"):
        return v[:-3] + "y"
    if re.search(r"(?:ss|sh|ch|x|z|o)es$", v):
        return v[:-2]
    if v.endswith("s") and not v.endswith(("ss", "us", "is")):
        return v[:-1]
    return v if not v.endswith("ed") else ""


def soften(sentence):
    """Return an overstated conclusion to the strength of the hedged finding behind it."""
    m = claim_guards.CERTAIN.search(sentence)
    if not m:
        return ""
    word, head, tail = m[0], sentence[:m.start()], sentence[m.end():]
    low = word.casefold()
    if low.endswith("certain to"):
        return f"{head}{_case(word, 'may')}{tail}"
    if low.startswith("prov"):
        return f"{head}{_case(word, 'suggests' if low == 'proves' else 'suggested' if low == 'proved' else 'suggest')}{tail}" \
            if low != "proven" else ""
    nxt = re.match(r"\s+([A-Za-z]+)\b", tail)
    prev = re.search(r"\b(is|are|was|were|has|have|will|can|shall|does|do)\s+$", head, re.I)
    if low.endswith("ly") and re.search(r"\b(?:should|must|would|ought|to|be|been|being|did|had|and|or|"
                                        r"that)\s+$|,\s*$", head, re.I):
        return ""
    if prev and low.endswith("ly"):
        aux = prev[1].casefold()
        swap = {"is": "may be", "are": "may be", "was": "may have been", "were": "may have been",
                "has": "may have", "have": "may have", "will": "may", "can": "may"}.get(aux)
        return f"{head[:prev.start()]}{_case(prev[1], swap)}{tail}" if swap else ""
    if nxt and low.endswith("ly") and head.strip():
        after = nxt[1].casefold()
        if after in ("can", "will", "do", "does"):
            return f"{head}may{tail[nxt.end():]}" if re.match(r"\s+(?!not\b|so\b)[a-z]", tail[nxt.end():]) else ""
        if after in ("should", "must", "would", "shall", "ought", "need", "did", "had", "not", "no", "never",
                     "the", "a", "an", "this", "that", "these", "those", "it", "they", "we", "more", "most",
                     "less", "very", "so", "too", "one", "all", "some", "in", "on", "at", "for", "of", "to",
                     "with", "as", "than", "and", "or", "be", "been", "being") or after.endswith("ly"):
            return ""
        verb = _infinitive(nxt[1])
        return f"{head}may {verb}{tail[nxt.end():]}" if verb else ""
    return ""


# ------------------------------------------------------------------ tables, captions, edges

def fix_table(rows):
    """Rows without a miscomputed Total row or a row that divides by zero; None when too little remains."""
    rows = [list(r) for r in rows]
    if kg.total_issue(rows):
        rows = rows[:-1]
    rows = rows[:1] + [r for r in rows[1:] if not any(kg.zero_division(c) for c in r)]
    return rows if len(rows) >= 3 else None


def fix_caption(caption, proposed):
    word = "expected" if proposed else "calculated"

    def fix(m):
        text = m[0]
        tail = re.match(r"(\w+)\s+(?:measured|observed|recorded|collected|obtained)$", text, re.I)
        if tail:
            return f"{_case(tail[1], word)} {tail[1].casefold()}"
        noun = re.match(r"(?:measured|observed|recorded|experimental|empirical|actual)\s+(.+)$", text, re.I)
        return _case(text, f"{word} {noun[1]}" if noun else word)
    out = kg._OBSERVED_CAPTION.sub(fix, caption)
    out = re.sub(r"\b(expected|calculated)\s+measurements\b", r"\1 values", out, flags=re.I)
    return re.sub(r"\b(an?)\s+(expected|calculated)\b",
                  lambda m: _case(m[1], "an" if m[2] == "expected" else "a") + " " + m[2], out, flags=re.I)


def _flip(edge):
    if isinstance(edge, dict):
        a, b = ("from", "to") if "from" in edge else ("source", "target")
        return dict(edge, **{a: edge[b], b: edge[a]})
    row = [edge[1], edge[0], *edge[2:]]
    return tuple(row) if isinstance(edge, tuple) else row


def fix_edges(data, caption, context):
    """The graph with each edge that contradicts its caption or text turned around, or None."""
    from . import diagram_semantics as ds

    view = ds._view("architecture", data)
    if not view:
        return None
    issues = ds.diagram_issues("architecture", data, caption, *context)
    flips = [e["i"] for e in view["edges"] if any(
        ds._name(view, e) in i and ("runs the other way" in i or "runs in the opposite direction" in i)
        for i in issues)]
    if not flips:
        return None
    out = copy.deepcopy(data)
    rows = [_flip(e) if i in flips else e for i, e in enumerate(out["edges"])]
    out["edges"] = tuple(rows) if isinstance(out["edges"], tuple) else rows
    return out if len(ds.diagram_issues("architecture", out, caption, *context)) < len(issues) else None


# ------------------------------------------------------------------ chapter order

_NUMBERED = re.compile(r"^(\s*(?:chapter\s+)?)(\d{1,2})((?:[.):]?\s+|$)(?=\D|$))", re.I)
_BACK = re.compile(r"^(?:references?|bibliography|works cited|appendi\w*|annex\w*|glossary|index)\b", re.I)
_ANY_FIG = re.compile(r"\b(Figures?|Figs?\.)(\s?)(\d{1,2}(?:\s*(?:,|and|&|or)\s*\d{1,2})*)(?![\d]|\.\d)")


def _page(page, title=None, label=None, blocks=None):
    row = [page[0] if title is None else title, page[1] if label is None else label,
           page[2] if blocks is None else blocks, *page[3:]]
    return tuple(row) if isinstance(page, tuple) else row


def _set(block, *head):
    row = [*head, *block[len(head):]]
    return tuple(row) if isinstance(block, tuple) else row


def _renumber(pages):
    """Number chapters consecutively in reading order, carrying subsection numbers along."""
    mapping, count = {}, [0]

    def top(title):
        m = _NUMBERED.match(title)
        if not m:
            return title
        count[0] += 1
        mapping[m[2]] = str(count[0])
        return f"{m[1]}{count[0]}{title[m.end(2):]}"

    count[0] = min((int(m[2]) for p in pages for m in [_NUMBERED.match(str(p[0]))] if m), default=1) - 1
    out, last = [], (None, None)
    for p in pages:
        title = str(p[0])
        new = last[1] if title == last[0] else top(title)
        last = (title, new)
        blocks = []
        for b in p[2]:
            if b and b[0] == "h":
                h = str(b[1])
                sub = re.match(r"(\s*)(\d{1,2})(\.\d)", h)
                if sub and sub[2] in mapping:
                    h = f"{sub[1]}{mapping[sub[2]]}{h[sub.end(2):]}"
                elif not sub:
                    h = top(h)
                b = _set(b, "h", h)
            blocks.append(b)
        out.append(_page(p, title=new, blocks=blocks))
    return out


def _chapters(body):
    out = []
    for i, p in enumerate(body):
        if out and str(body[out[-1][0]][0]) == str(p[0]):
            out[-1].append(i)
        else:
            out.append([i])
    return out


def reorder(plan):
    """Restore chapter order in place. Returns whether the plan changed."""
    if not kg.order_issue(plan):
        return False
    body = list(plan.get("body") or [])
    chapters = _chapters(body)
    names = [str(body[c[0]][0]) for c in chapters]
    titles = [kg._title(n) for n in names]
    intro = next((i for i, t in enumerate(titles) if re.match(r"introduction\b", t, re.I)), None)
    close = next((i for i, t in enumerate(titles) if re.match(r"conclusions?\b", t, re.I)), None)
    order = list(range(len(chapters)))
    if intro is not None and close is not None and close < intro:
        nums = [m[2] for n in names for m in [_NUMBERED.match(n)] if m]
        if len(nums) == len(names) and len(set(nums)) == len(nums):
            order.sort(key=lambda i: int(_NUMBERED.match(names[i])[2]))
        if order.index(close) < order.index(intro):
            order = list(range(len(chapters)))
            order.remove(intro)
            order.insert(close, intro)
            order.remove(close)
            end = len(order)
            while end and _BACK.match(titles[order[end - 1]]):
                end -= 1
            order.insert(end, close)
    index = [i for c in order for i in chapters[c]]
    abstract = plan.get("abstract")
    pages = [_page(body[i], blocks=list(body[i][2])) for i in index]

    if index != sorted(index):
        # A reference list closes the report whichever chapter carried it.
        for k, p in enumerate(pages[:-1]):
            cut = next((j for j, b in enumerate(p[2]) if b and b[0] == "ref"), None)
            if cut is None:
                continue
            if cut and p[2][cut - 1][0] == "h" and _BACK.match(kg._title(p[2][cut - 1][1])):
                cut -= 1
            if cut and all(b[0] == "ref" for b in p[2][cut + 1:]):
                pages[-1] = _page(pages[-1], blocks=[*pages[-1][2], *p[2][cut:]])
                pages[k] = _page(p, blocks=p[2][:cut])
        old, n = {}, 0
        for i, p in enumerate(body):
            old[i] = [n := n + 1 for b in p[2] if b and b[0] == "fig"]
        moved = {o: new for new, o in enumerate((o for i in index for o in old[i]), 1)}
        if any(o != new for o, new in moved.items()):
            def renum(text):
                return _ANY_FIG.sub(lambda m: m[1] + m[2] + re.sub(
                    r"\d+", lambda x: str(moved.get(int(x[0]), x[0])), m[3]), str(text))
            pages = [_page(p, blocks=[_set(b, "p", renum(b[1])) if b and b[0] == "p" else b for b in p[2]])
                     for p in pages]
            if abstract:
                abstract = [_set(b, "p", renum(b[1])) if b and b[0] == "p" else b for b in abstract]
    if kg.order_issue({"body": pages}):
        pages = _renumber(pages)
    if kg.order_issue({"body": pages}):
        return False
    plan["body"] = pages
    if abstract:
        plan["abstract"] = abstract
    where = {o: new for new, o in enumerate(index)}
    academic = plan.get("academicPlan")
    for row in (academic.get("sections") or []) if isinstance(academic, dict) else []:
        if isinstance(row, dict) and isinstance(row.get("page"), int) and row["page"] in where:
            row["page"] = where[row["page"]]
    return True


# ------------------------------------------------------------------ entry points

def candidate_issues(plan, d, key, text, analysis, protected, known):
    """Guard findings that installing ``text`` at ``key`` would raise."""
    from .independent_review import _locate

    group, index = _locate(plan, key)
    held = group[index]
    group[index] = ("p", text, *held[2:])
    try:
        return [f"{m} Sentence: {e[:160]}" for k, c, m, e in kg.scan(plan, d, analysis, protected, known)
                if k == key and c != "section order"]
    finally:
        group[index] = held


def _figure_numbers(plan):
    out, n = {}, 0
    for g, _, blocks in evidence.blocks(plan):
        for b in blocks:
            if b and b[0] == "fig":
                n += 1
                out.setdefault(g, []).append(n)
    return out, n


def _repair_sentence(s, category, plan, key):
    if category == "arithmetic":
        return "" if kg.zero_division(s) else trim_change(s)
    if category == "cross-reference":
        local, count = _figure_numbers(plan)
        here = local.get(int(key.split(".")[0]), [])
        return fix_pointer(s, count, here[0] if len(here) == 1 else None)
    if category == "proposed work":
        return conditional(s)
    if category == "overstated conclusion":
        return soften(s)
    return ""


def settle(plan, d, sources, analysis, protected=(), shift=True):
    """Apply every safe repair in place. Returns the keys of changed blocks.

    With ``shift`` false no block is removed, so block keys stay valid."""
    from . import paragraph_repair as pr, section_integrity
    from .content_recovery import missing_figure_references
    from .independent_review import _diagram_context, _leaves_gap, _locate

    known = known_evidence(d, sources, analysis)
    changed = []
    for g, _, blocks in evidence.blocks(plan):
        for j, b in enumerate(blocks):
            key = f"{g}.{j}"
            if b and b[0] == "fig" and len(b) > 3 and b[1] == "architecture" and key not in protected:
                fixed = fix_edges(b[3], str(b[2]), _diagram_context(plan, blocks, d.get("input")))
                if fixed:
                    blocks[j] = _set(b, "fig", b[1], b[2], fixed)
                    changed.append(key)
    stuck, drop = set(), []
    for _ in range(40):
        todo = [f for f in kg.scan(plan, d, analysis, protected, known)
                if f[1] != "section order" and (f[0], f[3]) not in stuck and f[0] not in drop]
        if not todo:
            break
        key, category, _, proof = todo[0]
        group, j = _locate(plan, key)
        b = group[j]
        stuck.add((key, proof))
        if b[0] == "fig":
            group[j] = _set(b, "fig", b[1], fix_caption(str(b[2]), category == "proposed work"))
        elif b[0] == "table":
            rows = fix_table(b[1])
            if rows is None:
                continue
            group[j] = _set(b, "table", rows)
        elif b[0] == "eq":
            if shift and len(group) > 1:
                drop.append(key)
            continue
        else:
            text = str(b[1])
            whole = next((s for s in pr.sentences(text) if proof in s), proof)
            new = _repair_sentence(whole, category, plan, key)
            if new and new != whole:
                group[j] = _set(b, "p", text.replace(whole, new, 1))
                if not any(k == key and e in new for k, _, _, e in kg.scan(plan, d, analysis, protected, known)):
                    changed.append(key)
                    continue
                group[j] = b
            left = " ".join(s for s in pr.sentences(text) if s != whole)
            left, _ = pr.mend(text, left, floor=0)
            if len(left.split()) < 12 or _leaves_gap(text, left) or not section_integrity.keeps_enough(plan, key, left):
                continue
            gaps = missing_figure_references(plan)
            group[j] = _set(b, "p", left)
            if missing_figure_references(plan) != gaps:
                group[j] = b
                continue
        changed.append(key)
    for key in sorted(drop, key=lambda k: tuple(map(int, k.split("."))), reverse=True):
        group, j = _locate(plan, key)
        del group[j]
        changed.append(key)
    return list(dict.fromkeys(changed))
