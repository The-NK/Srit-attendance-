"""Deterministic checks that every section is complete and reads on its own."""

import re

# A section of prose alone needs at least this many words. Mini-project subsections are terse by design.
MIN_WORDS = {"mini": 16, "caseStudy": 25, "seminar": 25}
KEPT_WORDS = 30  # Deleting a rejected sentence must leave a section at least this developed.

_POINTER = re.compile(r"\s*(?:Figure|Table) \d+ shows the structure named in its caption\.?\s*")
_PLACEHOLDER = re.compile(
    r"\b(?:lorem ipsum|(?:content|text|details|section|citation|source) to be (?:added|completed|filled|written)|"
    r"todo:|insert (?:text|content|details|citation|source) here|insert here|content (?:goes|coming) here|"
    r"placeholder text)\b|^(?:tbd|coming soon|to be (?:added|completed|written))\W*$"
    r"|\[(?:insert|add|your|citation needed|source|placeholder|todo)[^\]]*\]|\{\{.*?\}\}|<(?:insert|your)[^>]*>",
    re.I)
_META = re.compile(r"^(?:as an ai|here is (?:the|a|your) (?:revised|rewritten|repaired|paragraph|section)|"
                   r"i (?:cannot|can't|am unable to) (?:write|provide|generate|complete))\b", re.I)
_CUT = re.compile(r"(?:[,;:\-–—(]|\b(?:and|or|the|a|an|of|with|which|that|because|such as|including|to|for|by))"
                  r"\s*(?:\.{2,}|…)?\s*$|(?:\.\.\.|…)\s*$", re.I)
_LEAD_IN = re.compile(r"\b(?:(?:is|are) as follows|as follows|(?:includes?|comprises?|covers?) the following|"
                      r"(?:are|is) (?:listed|given|summari[sz]ed) below)\s*[.:]?\s*$", re.I)
# An opening that points back at something the section never introduced.
_BACK_REFERENCE = re.compile(
    r"^(?:(?:in|with|through|under|from|by|for|beyond|despite|given|within|after)\s+)?"
    r"(?:this|these|those|such)\s+(?:(?:same|very|new|resulting|combined|overall|increased|reduced|"
    r"improved|additional|[a-z]+(?:al|ive|ed|ing|ic))\s+)?([a-z][\w-]*)", re.I)
_OWN = re.compile(
    r"\b(?:report|project|study|seminar|analysis|investigation|work|chapter|section|subsection|review|paper|"
    r"model|calculation|example|design|method|methodology|approach|system|algorithm|process|technique|protocol|"
    r"evaluation|assessment|discussion|research|topic|subject|case|framework|implementation|document|assignment|"
    r"survey|overview|context|regard|respect|way|purpose|end|stage|time|day|century|decade|field|domain|area|"
    r"technology|phenomenon|concept|chart|figure|table|diagram|graph|plot|experiment|simulation|scheme|results?|findings?|outcomes?|observations?|values)\b", re.I)
_CONTRAST = re.compile(r"^(?:however|but|also|even so|otherwise|meanwhile|finally|lastly|in turn|"
                       r"for (?:this|that|these) reasons?|because of this|due to this|despite this|in this case|"
                       r"this is why|this (?:ensures|means|allows|enables|makes|leads|results|causes|helps|reduces|"
                       r"increases|shows|indicates|suggests|implies|demonstrates|highlights|prevents|requires|"
                       r"creates))\b", re.I)
_CLOSING = re.compile(r"conclusion|summary|synthesis|abstract|sustainable development", re.I)


def _sentences(text):
    from .paragraph_repair import sentences

    return [s.strip() for s in sentences(str(text or "")) if s.strip()]


def substance(text):
    """The prose of a paragraph without generated figure pointers."""
    return " ".join(_POINTER.sub(" ", str(text or "")).split())


def _stems(text):
    return {w[:5] for w in re.findall(r"[a-z]{3,}", str(text).casefold())}


def back_reference(sentence, heading="", known=""):
    """The opening phrase of a section's first sentence that depends on missing earlier text."""
    sentence = sentence.strip()
    hit = _CONTRAST.match(sentence)
    if hit:
        return hit[0]
    hit = _BACK_REFERENCE.match(sentence)
    if not hit:
        return ""
    rest = re.sub(r"^.*?\b(?:this|these|those|such)\s+(?:an?\s+)?", "", sentence, count=1, flags=re.I)
    opening = " ".join(rest.split()[:3])
    if _OWN.search(opening) or re.match(r"(?:is|was|has|can|will|may)\b", rest, re.I):
        return ""
    if _stems(hit[0]) & (_stems(heading) | _stems(known)) - {"this", "these", "those", "such", "with", "throu",
                                                             "under", "from", "beyon", "despi", "given", "withi",
                                                             "after"}:
        return ""
    return hit[0]


def paragraph_issue(text, last=False):
    """Why one paragraph is unfinished, or ''."""
    body = substance(text)
    if not body:
        return ""
    if _PLACEHOLDER.search(body) or _META.match(body):
        return "This paragraph contains placeholder or drafting text. Replace it with finished academic prose."
    if "=" not in body and not body.rstrip().endswith((".", "!", "?", ")", '"', "”", "]")) and _CUT.search(body) \
            and not (body.rstrip().endswith(":") and not last):
        return "This paragraph breaks off mid-sentence. Complete the thought."
    if re.search(r"(?:\.\.\.|…)\s*$", body) and "=" not in body:
        return "This paragraph trails off. Complete the thought."
    if last and _LEAD_IN.search(body):
        return "This paragraph announces material that the section does not provide. State that material."
    return ""


def floor(kind):
    return MIN_WORDS.get(kind, 20)


def section_issue(paragraphs, kind="caseStudy"):
    """Why a section made only of prose is incomplete, or ''."""
    body = " ".join(substance(p) for p in paragraphs).strip()
    count = len(body.split())
    if not body:
        return "This section has no content of its own. Develop the point its heading names."
    if count < floor(kind):
        return (f"This section holds only {count} words and does not develop its heading. Explain the point "
                "with a specific mechanism, condition or consequence in connected sentences.")
    return ""


def keeps_enough(plan, key, text):
    """Whether shortening paragraph ``key`` to ``text`` leaves its section developed."""
    from .independent_review import _locate

    group, index = _locate(plan, key)
    lo = max([i for i in range(index) if group[i] and group[i][0] == "h"], default=-1)
    hi = min([i for i in range(index + 1, len(group)) if group[i] and group[i][0] == "h"], default=len(group))
    total = 0
    for i in range(lo + 1, hi):
        block = group[i]
        if not block or block[0] in ("ref", "photo_slot"):
            continue
        if block[0] != "p":
            return True
        total += len(substance(text if i == index else block[1]).split())
    return total >= KEPT_WORDS


def findings(plan, inventory, protected=(), kind="caseStudy"):
    from . import evidence
    from .independent_review import _finding, _locate

    out = []
    groups = {g: (name, blocks) for g, name, blocks in evidence.blocks(plan)}
    order = list(inventory.values())
    for n, section in enumerate(order):
        keys = list(section["blocks"])
        group_no = int(keys[0].split(".")[0])
        prose, other = [], False
        for key in keys:
            group, index = _locate(plan, key)
            if group[index][0] == "p":
                prose.append((key, str(group[index][1])))
            else:
                other = True
        if not prose:
            continue
        name, blocks = groups[group_no]
        opens = section["id"] == f"s{group_no}.0" and blocks and blocks[0][0] != "h"
        # Text at the top of a page continues the previous page of the same chapter.
        continued = opens and group_no > 1 and groups.get(group_no - 1, ("",))[0] == name
        following = order[n + 1] if n + 1 < len(order) else None
        runs_on = bool(following) and following["id"] == f"s{group_no + 1}.0" and following["chapter"] == name \
            and groups[group_no + 1][1][0][0] != "h"
        heading = f"{section['section']} {section['chapter']}"
        for i, (key, text) in enumerate(prose):
            if key in protected:
                continue
            issue = paragraph_issue(text, last=key == keys[-1] and not runs_on)
            if issue:
                out.append(_finding(section, key, "incomplete section", "major", issue, text))
        first, text = prose[0]
        if first == keys[0] and first not in protected and not continued and not _CLOSING.search(section["section"]):
            parts = _sentences(substance(text))
            ref = back_reference(parts[0], heading, plan.get("title") or "") if parts else ""
            if ref:
                out.append(_finding(section, first, "dangling reference", "major",
                                    f'The section opens with "{ref}", which refers to something the section has '
                                    "not introduced. Name the subject directly.", parts[0]))
        if not other and not continued and not runs_on and not any(k in protected for k, _ in prose):
            issue = section_issue([t for _, t in prose], kind)
            if issue:
                key, text = prose[-1]
                out.append(_finding(section, key, "incomplete section", "major", issue, text))
    return out
