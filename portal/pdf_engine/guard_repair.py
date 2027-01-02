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
    r"gives the year \d{4}|states the opposite direction|states as a certainty|reverses the negation|"
    r"reverses cause and effect|turns an association into a cause|reverses the comparison|"
    r"changes the comparator|adds a comparison|changes the group studied|widens the group studied|"
    r"conflicts with the source on)")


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
    if v.endswith("s") and not v.endswith(("ss", "us", "is", "ias", "gas", "canvas")):
        return v[:-1]
    return v if not v.endswith("ed") else ""


def soften(sentence):
    """Return an overstated conclusion to the strength of the hedged finding behind it."""
    m = claim_guards.CERTAIN.search(sentence)
    if not m or not claim_guards.certainty(sentence):
        m = kg.firmness(sentence) or m
    if not m:
        return ""
    word, head, tail = m[0], sentence[:m.start()], sentence[m.end():]
    low = word.casefold()
    if low.startswith("it is "):
        return f"{head}{_case(word, 'it is possible that')}{tail}"
    if low in ("in all cases", "in every case", "without exception"):
        if head.rstrip().endswith(",") and re.match(r"\s*(?:[,.;!]|$)", tail):
            head, tail = head.rstrip()[:-1], re.sub(r"^\s*,", "", tail)  # Drop the pair of commas.
        out = re.sub(r"\s+,", ",", f"{head.rstrip()} {tail.lstrip()}").strip()
        out = re.sub(r"\s+([.;])", r"\1", out).replace(",,", ",")
        return out[:1].upper() + out[1:] if head.strip() else ""
    if low == "always":
        low = "invariably"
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
        noun = re.match(r"(observations?|measurements?|readings?)\s+\w+\s+(\w+)$", text, re.I)
        if noun:
            return f"{_case(text, word)} values" + (" for" if noun[2].casefold() == "by" else f" {noun[2]}")
        if kg._physical(m.string, m):
            return text
        found = re.match(r"(?:field|site|on-?site|in[- ]situ|laboratory|lab|survey|trial|our|my)\s+"
                         r"((?:survey |test )?(?:results?|findings))$", text, re.I)
        if found:
            return _case(text, f"{word} {found[1].casefold()}")
        if re.search(r"\s(?:observations?|measurements?|readings?|recordings?)$", text, re.I) \
                and not re.match(r"(?:measured|observed|recorded|actual)\s", text, re.I):
            return _case(text, f"{word} values")
        tail = re.match(r"(outcomes?|results?|data|values?|readings?)\s+(?:measured|observed|recorded|collected|obtained)$", text, re.I)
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

_ROMAN_LABEL = re.compile(rf"^(\s*(?:[Cc]hapter|CHAPTER)\s+)({kg._ROMAN})\b")
_ROMAN_LIST = rf"{kg._ROMAN}(?:\s*(?:,|and|&|or)\s*{kg._ROMAN})*"
_ANY_ROMAN = re.compile(rf"\b([Cc]hapters?)(\s+)({_ROMAN_LIST})\b")
_NUMBERED = re.compile(r"^(\s*(?:chapter\s+)?)(\d{1,2})((?:[.):]?\s+|$)(?=\D|$))", re.I)
_LABEL = re.compile(r"^(\s*chapter\s+)(\d{1,2})\b", re.I)
_CONTINUED = re.compile(r"\s*\(continued\)\s*$", re.I)
_BACK = re.compile(r"^(?:references?|bibliography|works cited|appendi\w*|annex\w*|glossary|index)\b", re.I)
_LIST = r"\d{1,2}(?:\s*(?:,|and|&|or)\s*\d{1,2})*"
_ANY_FIG = re.compile(rf"\b(Figures?|Figs?\.)(\s?)({_LIST})(?![\d]|\.\d)")
_ANY_CHAPTER = re.compile(rf"\b([Cc]hapters?)(\s+)({_LIST})(?![\d]|\.\d|\s*:\s*\d)")
_ANY_SECTION = re.compile(r"\b((?:[Ss]ub)?[Ss]ections?\s+)(\d{1,2}(?:\.\d{1,2})+(?:\s*(?:,|and|&|or)\s*"
                          r"\d{1,2}(?:\.\d{1,2})+)*)")
# "Section 3.2 of the Act", "Chapter 4 of [2]": the reference belongs to another work.
_ELSEWHERE = re.compile(r"\s*(?:of|in)\s+(?:the\s+)?(?:\[\d|[A-Z][\w'’]*\s+(?:[A-Z]\w*\s+)*(?:Act|Code|Standard|"
                        r"Manual|Handbook|Constitution|Treaty|Regulation|Rules|Guidelines?)\b|"
                        r"(?:cited|original|source|standard|code|act|manual|handbook|textbook|paper|book|"
                        r"constitution|treaty|regulation)\b)|[^.]{0,40}\b(?:Act|Code|ISO|IEEE|IS)\b")
_SUBHEAD = re.compile(r"(\s*)(\d{1,2})((?:\.\d+)+)")


def _page(page, title=None, label=None, blocks=None):
    row = [page[0] if title is None else title, page[1] if label is None else label,
           page[2] if blocks is None else blocks, *page[3:]]
    return tuple(row) if isinstance(page, tuple) else row


def _set(block, *head):
    row = [*head, *block[len(head):]]
    return tuple(row) if isinstance(block, tuple) else row


def _base(title):
    return _CONTINUED.sub("", str(title))


def _roman_of(page):
    r = kg.roman_match(page[0])
    if r:
        return r[1]
    m = _ROMAN_LABEL.match(str(page[1] or ""))
    return m[2] if m else None


def _uses_roman(pages):
    titles = [str(p[0]) for p in pages]
    if kg.roman_numbered(list(dict.fromkeys(_base(t) for t in titles))):
        return True
    labels = {m[2] for p in pages for m in [_ROMAN_LABEL.match(str(p[1] or ""))] if m}
    return len(labels) >= 2 and not any(_NUMBERED.match(t) for t in titles)


def _number(page, roman=False):
    """The chapter number carried by a page's title or by its 'Chapter N' label."""
    if roman:
        r = _roman_of(page)
        return str(kg.roman_value(r)) if r else None
    m = _NUMBERED.match(str(page[0])) or _LABEL.match(str(page[1] or ""))
    return m[2] if m else None


def _retext(block, fn):
    """Apply ``fn`` to the prose, captions and table titles of a block."""
    if not block:
        return block
    at = {"p": 1, "fig": 2, "table": 3}.get(block[0])
    if at is None or len(block) <= at or not isinstance(block[at], str):
        return block
    new = fn(block[at])
    return block if new == block[at] else _set(block, *block[:at], new)


def _renumber(pages, groups):
    """Number chapters consecutively in reading order, carrying subsection numbers along.

    Returns the pages and the {old: new} chapter numbers.
    """
    roman = _uses_roman(pages)
    numbers = [int(n) for g in groups for n in [_number(pages[g[0]], roman)] if n]
    if not numbers:
        return pages, {}
    mapping, count, out = {}, min(numbers), list(pages)
    for g in groups:
        old = _number(pages[g[0]], roman)
        new = str(count) if old else None
        if old:
            mapping.setdefault(old, new)
            count += 1
        for i in g:
            p = pages[i]
            title, label = str(p[0]), p[1]
            if roman:
                r = kg.roman_match(title)
                if old and r:
                    title = f"{r[0]}{kg.roman(int(new))}{title[r[2]:]}"
                m = _ROMAN_LABEL.match(str(label or ""))
                if old and m:
                    label = f"{m[1]}{kg.roman(int(new))}{label[m.end(2):]}"
            else:
                m = _NUMBERED.match(title)
                if old and m:
                    title = f"{m[1]}{new}{title[m.end(2):]}"
                m = _LABEL.match(str(label or ""))
                if old and m:
                    label = f"{m[1]}{new}{label[m.end(2):]}"
            blocks = []
            for b in p[2]:
                if b and b[0] == "h" and old:
                    h = str(b[1])
                    sub = _SUBHEAD.match(h)
                    if sub and sub[2] == old:
                        b = _set(b, "h", f"{sub[1]}{new}{h[sub.end(2):]}")
                blocks.append(b)
            out[i] = _page(p, title=title, label=label, blocks=blocks)
    return out, mapping


def _repoint(text, mapping, sections, roman=False):
    """Carry chapter and section references in prose to their new numbers."""
    def numerals(m):
        if _ELSEWHERE.match(m.string, m.end()):
            return m[0]
        return m[1] + m[2] + re.sub(r"[IVX]+", lambda x: kg.roman(int(mapping[str(kg.roman_value(x[0]))]))
                                    if str(kg.roman_value(x[0])) in mapping else x[0], m[3])

    def chapters(m):
        if _ELSEWHERE.match(m.string, m.end()):
            return m[0]
        return m[1] + m[2] + re.sub(r"\d+", lambda x: mapping.get(x[0], x[0]), m[3])

    def subs(m):
        if _ELSEWHERE.match(m.string, m.end()):
            return m[0]

        def one(x):
            head, _, rest = x[0].partition(".")
            return f"{mapping[head]}.{rest}" if x[0] in sections and head in mapping else x[0]
        return m[1] + re.sub(r"\d{1,2}(?:\.\d{1,2})+", one, m[2])
    return _ANY_SECTION.sub(subs, _ANY_ROMAN.sub(numerals, text) if roman else _ANY_CHAPTER.sub(chapters, text))


def _chapters(body):
    out = []
    for i, p in enumerate(body):
        if out and _base(body[out[-1][0]][0]) == _base(p[0]):
            out[-1].append(i)
        else:
            out.append([i])
    return out


def _mark_continuations(pages, groups):
    """Only the first page of a chapter opens it; the others are marked continued."""
    out = list(pages)
    for g in groups:
        titled = any(_CONTINUED.search(str(pages[i][0])) for i in g)
        for k, i in enumerate(g):
            title, label = str(pages[i][0]), pages[i][1]
            if titled:
                title = _base(title) + (" (continued)" if k else "")
            m = _LABEL.match(str(label or "")) or _ROMAN_LABEL.match(str(label or ""))
            if m and re.fullmatch(r"\s*(?:/\s*continued)?\s*", label[m.end():], re.I):
                label = label[:m.end()] + (" / continued" if k else "")
            out[i] = _page(pages[i], title=title, label=label)
    return out


def _misnumbered(pages, groups):
    roman = _uses_roman(pages)
    nums = [int(n) for g in groups for n in [_number(pages[g[0]], roman)] if n]
    return any(b <= a for a, b in zip(nums, nums[1:]))


def reorder(plan):
    """Restore chapter order in place. Returns whether the plan changed."""
    if not kg.order_issue(plan):
        return False
    body = list(plan.get("body") or [])
    chapters = _chapters(body)
    names = [_base(body[c[0]][0]) for c in chapters]
    titles = [kg._title(n) for n in names]
    roman = _uses_roman(body)
    nums = [_number(body[c[0]], roman) for c in chapters]
    intro = next((i for i, t in enumerate(titles) if re.match(r"introduction\b", t, re.I)), None)
    close = next((i for i, t in enumerate(titles) if re.match(r"conclusions?\b", t, re.I)), None)
    order = list(range(len(chapters)))
    labels = [body[c[0]][1] for c in chapters]
    keep = kg.main_chapters(names, labels)
    distinct = len([n for n in nums[:keep] if n]) == len({n for n in nums[:keep] if n})
    if intro is not None and close is not None and close < intro:
        numbered = [i for i in order[:keep] if nums[i]]
        if distinct and nums[intro] and nums[close]:
            # Unnumbered chapters, such as front matter or references, keep their slots.
            for slot, c in zip(numbered, sorted(numbered, key=lambda i: int(nums[i]))):
                order[slot] = c
        if order.index(close) < order.index(intro):
            order = list(range(len(chapters)))
            order.remove(intro)
            order.insert(close, intro)
            order.remove(close)
            end = len(order)
            while end and _BACK.match(titles[order[end - 1]]):
                end -= 1
            order.insert(end, close)
    for _ in range(2):
        wrong = kg.misplaced([names[c] for c in order], [labels[c] for c in order])
        if not wrong:
            break
        i, side, j = wrong
        moved_c, anchor = order[i], order[j]
        order.remove(moved_c)
        order.insert(order.index(anchor) + (side == "close"), moved_c)
    index = [i for c in order for i in chapters[c]]
    groups, at = [], 0
    for c in order:
        groups.append(list(range(at, at + len(chapters[c]))))
        at += len(chapters[c])
    abstract = plan.get("abstract")
    pages = _mark_continuations([_page(body[i], blocks=list(body[i][2])) for i in index], groups)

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
            pages = [_page(p, blocks=[_retext(b, renum) for b in p[2]]) for p in pages]
            if abstract:
                abstract = [_retext(b, renum) for b in abstract]
    main = groups[:keep]  # Appendices keep their own numbering.
    if kg.order_issue({"body": pages}) or _misnumbered(pages, main):
        sections = {m[2] + m[3] for p in pages for b in p[2] if b and b[0] == "h"
                    for m in [_SUBHEAD.match(str(b[1]))] if m}
        pages, mapping = _renumber(pages, main)
        # With a repeated number a reference in prose is ambiguous, so it stays as written.
        if distinct and any(o != n for o, n in mapping.items()):
            pages = [_page(p, blocks=[_retext(b, lambda t: _repoint(t, mapping, sections, roman)) for b in p[2]])
                     for p in pages]
            if abstract:
                abstract = [_retext(b, lambda t: _repoint(t, mapping, sections, roman)) for b in abstract]
    if kg.order_issue({"body": pages}):
        return False
    plan["body"] = pages
    if abstract:
        plan["abstract"] = abstract
    where = {o: new for new, o in enumerate(index)}
    academic = plan.get("academicPlan")
    for row in (academic.get("sections") or []) if isinstance(academic, dict) else []:
        if isinstance(row, dict) and isinstance(row.get("page"), int) and row["page"] in where:
            was, row["page"] = row["page"], where[row["page"]]
            m = re.fullmatch(rf"{was}(\.\d+)", str(row.get("id") or ""))
            if m:
                row["id"] = f"{row['page']}{m[1]}"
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


def _repair_sentence(s, category, plan, key, analysis=None, known=""):
    if category == "unsupported claim" and analysis:
        wrong = kg.spelled_units.mismatch(s, analysis, known)
        return f"{s[:wrong[0]]}{wrong[2]}{s[wrong[1]:]}" if wrong else ""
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
            new = _repair_sentence(whole, category, plan, key, analysis, f"{d.get('input') or ''} {d.get('notes') or ''} {known}")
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
