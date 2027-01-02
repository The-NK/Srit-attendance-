"""Clause-aligned checks for a reversed direction or a flipped negation in a cited sentence.

The verb and the thing it acts on are aligned between claim and quote, so a contrast elsewhere
in either sentence neither hides a reversal nor causes a false alarm.
"""

import re

from portal.claim_checks import concept_tokens, sentences

_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")

_UP = (r"increas(?:e|es|ed|ing)|rais(?:e|es|ed|ing)|rose|ris(?:e|es|en|ing)|grew|grow(?:s|n|ing)?|growth|"
       r"elevat(?:e|es|ed|ing)|amplif(?:y|ies|ied|ying)|boost(?:s|ed|ing)?|higher|escalat(?:e|es|ed|ing)|"
       r"augment(?:s|ed|ing)?|maximi[sz](?:e|es|ed|ing)")
_DOWN = (r"decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing|tion|tions)|lower(?:s|ed|ing)?|fell|fall(?:s|en|ing)?|"
         r"declin(?:e|es|ed|ing)|drop(?:s|ped|ping)?|diminish(?:es|ed|ing)?|shrank|shrunk|shrink(?:s|ing)?|"
         r"lessen(?:s|ed|ing)?|minimi[sz](?:e|es|ed|ing)|curtail(?:s|ed|ing)?")
_DIR = re.compile(rf"\b(?:(?P<up>{_UP})|(?P<down>{_DOWN}))\b", re.I)
# Wording that may carry the same direction in other words; its presence nearby vetoes a finding.
_SAME = {
    1: re.compile(r"(?:(?<!\w)(?:increas|rais|ris(?:e|ing|en)|rose|grow|grew|elevat|higher|more|great|larger|amplif|enhanc|gain|"
                  r"boost|improv|positive|accelerat|expan|promot|stimulat|induc|upregulat|exceed|above|maximi|"
                  r"strengthen|augment|escalat|accumul|longer|faster|doubl|tripl|intensif|aggravat|exacerbat|"
                  r"worsen|add|extend|prolong|heav|widen|surpass|outperform|superior|benefit))", re.I),
    -1: re.compile(r"(?:(?<!\w)(?:decreas|reduc|lower|less|fewer|fall|fell|declin|drop|diminish|shr[aiu]nk|smaller|loss|lost|"
                   r"lose|cut|negative|inhibit|suppress|attenuat|mitigat|alleviat|minimi|sav|slow|below|"
                   r"downregulat|weaken|curb|limit|prevent|shorten|shorter|halv|remov|deplet|degrad|deteriorat|"
                   r"relie|eas(?:e|ed|ing)|abat|depress|curtail|conserv|avoid|control|restrict|constrain|"
                   r"dampe|damp|erod|eros|impair|hind|hamper|improv|optimi))", re.I),
}
_BREAK = re.compile(r"[;:()]|—|,\s|\b(?:while|whilst|whereas|but|although|though|however|yet|because|since|"
                    r"thereby|thus|which|who|when|where|leading|resulting|compared|than|versus|vs|relative|"
                    r"unlike|despite|instead|rather)\b|\band\s+(?=(?:\w+ly\s+)?(?:" + _UP + "|" + _DOWN + r")\b)",
                    re.I)
_TWIST = re.compile(r"\b(?:not|no|never|neither|nor|without|cannot|hardly|fail\w*|lack\w*|absen\w*|prevent\w*|"
                    r"avoid\w*|limit\w*|stop\w*|inhibit\w*|curb\w*|counter\w*|offset\w*|whether|if|unless|"
                    r"invers\w*|opposit\w*|revers\w*|remov\w*|loss|fewer|less|deficien\w*|depriv\w*|shortage|"
                    r"instead|rather|unlike|protect\w*|resist\w*|against|slow\w*|halt\w*|block\w*|suppress\w*|"
                    r"mitigat\w*|eliminat\w*|risk of|need for|unlikely|difficult|hard to)\b|n't", re.I)
_STOP_AFTER = re.compile(r"\b(?:by|through|via|due|with|from|after|before|during|under|across|among|between|"
                         r"over|for|as|using|following|because|to|at|on|and|or|allowing|helping|making|causing|"
                         r"in(?!\s*$))(?!\w)", re.I)
_GENERIC = {"level", "rate", "rates", "amoun", "numbe", "overa", "total", "signi", "subst", "marke", "value",
            "effec", "avera", "mean", "furth", "great", "sligh", "notab", "consi", "study", "resul", "syste",
            "proce", "use", "using", "based", "high", "low", "assoc", "relat", "obser", "repor", "found",
            "show", "shown", "achie", "exper", "repor", "that", "this", "these", "their", "there",
            "which", "have", "been", "were", "with", "from", "into", "befor", "after", "how", "when", "they", "lead", "leads", "led", "cause", "caus", "also", "both", "such", "more", "most"}


def _stems(text):
    return [t[:5] for t in concept_tokens(text) if len(t) >= 3 and t[0].isalpha() and t[:5] not in _GENERIC]


def _clauses(text):
    return [c.strip() for s in sentences(text) for c in _BREAK.split(s) if c and c.strip()]


def _moves(text):
    """(direction, word, object stems, subject stems, clause) for each stated change."""
    out = []
    for clause in _clauses(text):
        hits = list(_DIR.finditer(clause))
        for i, m in enumerate(hits):
            before = clause[hits[i - 1].end() if i else 0:m.start()]
            after = clause[m.end():hits[i + 1].start() if i + 1 < len(hits) else len(clause)]
            before = re.split(r"\b(?:and|or|from|that)\b", before)[-1] if before.strip() else before
            word = m[0].casefold()
            tail = re.sub(r"^\s*(?:(?:significantly|substantially|sharply|markedly|considerably|greatly|"
                          r"slightly|rapidly|steadily|further|overall)\s+)*(?:(?:in|of)\s+)?", "", after, flags=re.I)
            obj = _stems(_STOP_AFTER.split(tail)[0])[:4]
            subj = _stems(before)[-4:]
            passive = re.search(r"\b(?:is|are|was|were|be|been|being|has|have|had)\s+(?:\w+ly\s+)?$", before, re.I)
            intrans = word in ("rose", "rise", "rises", "risen", "rising", "grew", "grow", "grows", "grown",
                               "growing", "growth", "fell", "fall", "falls", "fallen", "falling")
            noun = re.match(r"\s*(?:in|of)\b", after, re.I)
            if noun:
                target, cause = obj, subj
            elif passive or intrans or not obj:
                target, cause = subj, obj
            else:
                target, cause = obj, subj
            if target:
                near = " ".join(before.split()[-6:]) + " " + m[0] + " " + " ".join(
                    re.split(r"\band\b", after)[0].split()[:8])
                out.append((1 if m["up"] else -1, m[0], set(target), set(cause), near))
    return out


def _aligned(a, b):
    shared = a & b
    return bool(shared) and len(shared) / min(len(a), len(b)) >= 0.5


def reversed_change(claim, quote):
    claim, quote = _CITE.sub(" ", str(claim)), str(quote)
    mine, theirs = _moves(claim), _moves(quote)
    if not mine or not theirs:
        return ""
    whole = set(_stems(claim))
    if len(whole & set(_stems(quote))) < 2:
        return ""
    for d, word, target, cause, clause in mine:
        if _TWIST.search(clause):
            continue
        for e, said, other, agent, there in theirs:
            if e == d or not _aligned(target, other) or _TWIST.search(there):
                continue
            # The same thing moves the same way somewhere in the quote, or both ways in the claim.
            if any(x == d and (t & target) for x, _, t, _, _ in theirs) or any(
                    x == e and (t & target) for x, _, t, _, _ in mine):
                continue
            if _SAME[d].search(there) or _SAME[e].search(clause):
                continue
            # "A raises B" against "B lowers A" is a different relation.
            if cause & other or agent & target:
                continue
            return (f"The claim states the opposite direction ('{word}') from the supporting sentences "
                    f"('{said}').")
    return ""


# ------------------------------------------------------------------ negation

_AUX = r"(?:do|does|did|is|are|was|were|has|have|had|can|could|will|would|may|might|should|must)"
_NEG = re.compile(rf"\b(?:(?P<aux>{_AUX})\s+(?:not|never)|cannot|(?P<c>do|does|did|is|are|was|were|has|have|had|"
                  r"could|would|should|ca|wo)n['’]t)\s+(?:(?:\w+ly|be|been|being|have|significantly)\s+)*"
                  r"(?P<verb>[a-z]{3,})\b", re.I)
_ANY_NEG = re.compile(r"\b(?:not|no|never|neither|nor|none|nothing|without|cannot|hardly|rarely|seldom|barely|"
                      r"fail\w*|lack\w*|absen\w*|unable|unlikely|insufficient|negligible|little|few|free|"
                      r"independent|regardless|irrespective|unaffected|unchanged|insignificant|nonsignificant|"
                      r"non-significant|instead|rather|except|only|unless|whether|if|although|though|despite|"
                      r"however|but|yet|whereas|while|contrary|unclear|unknown|limited|minimal|poor\w*|"
                      r"in(?:effective|adequate|dependent|capable|consistent|significant|sensitive|active|valid|"
                      r"efficient|complete|direct\w*)|un\w{4,}|dis\w{4,}|im(?:possible|practical|mune)|"
                      r"ir\w{4,}|non-?\w+|avoid\w*|prevent\w*|exclud\w*|ignor\w*|resist\w*|remain\w*|"
                      r"stable|constant|similar|comparable|equal\w*|same|zero|0)\b|n['’]t", re.I)
_LIGHT = {"only", "just", "merely", "solely", "simply", "always", "necessarily", "fully", "completely", "entirely",
          "exceed", "surpass", "differ", "vary", "change", "alter", "affect", "influence", "impact", "depend",
          "require", "need", "have", "been", "being", "known", "well", "clear", "possible", "able", "likely",
          "appear", "seem", "show", "shown", "find", "found", "observe", "observed", "report", "reported",
          "exist", "occur", "available", "present", "significant", "significantly", "associated", "related",
          "correlated", "different", "statistically", "considered", "included", "include", "address",
          "addressed", "examined", "investigated", "studied", "evaluated", "tested", "measured", "discussed"}
_FRAME = re.compile(r"\b(?:whether|if|unless|until|why|question|assum\w*|hypothes\w*|belie\w*|claim\w*|argu\w*|"
                    r"myth|misconception|contrary|although|though|despite|whereas|expect\w*)\b", re.I)


def _root(verb):
    v = verb.casefold()
    for end in ("ing", "ies", "ied", "ed", "es", "s", "e"):
        if v.endswith(end) and len(v) - len(end) >= 3:
            v = v[:-len(end)]
            break
    return v[:6]


def _around(s, a, b):
    head = re.sub(r"\s*\([^)]{1,12}\)", "", s[:a])
    head = re.split(r"\b(?:that|because|since)\b", _BREAK.split(head)[-1])[-1]
    tail = _BREAK.split(s[b:])[0]
    tail = re.sub(r"^\s*(?:by|to|in|on|for|with|as|from|of|at|that|into)\s+", "", tail)
    return set(_stems(head)[-5:]), set(_stems(_STOP_AFTER.split(tail)[0])[:4])


def _negations(text):
    for s in sentences(text):
        for m in _NEG.finditer(s):
            verb = m["verb"].casefold()
            if verb in _LIGHT:
                continue
            if re.search(r"\b(?:not|never)\s+(?:only|just|merely|solely|simply|necessarily|always|fully|"
                         r"completely|entirely|significantly|statistically|well)\b", m[0], re.I):
                continue
            yield s, m[0], _root(verb), *_around(s, m.start(), m.end())


def _affirmed(text, root, subj, obj):
    for s in sentences(text):
        if _ANY_NEG.search(s) or re.search(r"\b(?:whether|if|unless|until|why)\b", s, re.I):
            continue
        for m in re.finditer(r"\b[a-z]{3,}\b", s, re.I):
            if _root(m[0]) != root:
                continue
            a, b = _around(s, m.start(), m.end())
            if not (subj & a):
                continue
            if (obj or b) and not _aligned(obj, b):
                continue
            if not obj and len(subj & a) < min(2, len(subj)):
                continue
            return m[0]
    return ""


def flipped_negation(claim, quote):
    claim, quote = _CITE.sub(" ", str(claim)), str(quote)
    for negated, plain, side in ((claim, quote, "adds"), (quote, claim, "drops")):
        for s, phrase, root, subj, obj in _negations(negated):
            if not subj or _FRAME.search(s[:s.find(phrase)]):
                continue
            if any(r == root for _, _, r, _, _ in _negations(plain)):
                continue
            said = _affirmed(plain, root, subj, obj)
            if said:
                mine, theirs = (phrase, said) if side == "adds" else (said, phrase)
                return (f"The claim reverses the negation of the supporting sentences ('{mine}' against "
                        f"'{theirs}').")
    return ""
