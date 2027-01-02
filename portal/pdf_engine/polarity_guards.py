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
                    r"disabl\w*|deactivat\w*|discontinu\w*|withdraw\w*|cessation|quitting|un(?:treated|protected|controlled|managed|filtered|shaded|covered|insulated|regulated|vaccinated|trained|secured|encrypted|cached)|mitigat\w*|eliminat\w*|risk of|need for|unlikely|difficult|hard to)\b|n't", re.I)
_STOP_AFTER = re.compile(r"\b(?:by|through|via|due|with|from|after|before|during|under|across|among|between|"
                         r"over|for|as|along|using|following|because|to|at|on|and|or|allowing|helping|making|causing|"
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
    for n, clause in enumerate(_clauses(text)):
        hits = list(_DIR.finditer(clause))
        # "tumour growth fell": growth is the quantity that moves.
        hits = [h for j, h in enumerate(hits) if not (
            h[0].casefold() == "growth" and j + 1 < len(hits) and not clause[h.end():hits[j + 1].start()].strip())]
        for i, m in enumerate(hits):
            before = clause[hits[i - 1].end() if i else 0:m.start()]
            after = clause[m.end():hits[i + 1].start() if i + 1 < len(hits) else len(clause)]
            before = re.split(r"\b(?:and|or|from|that)\b", before)[-1] if before.strip() else before
            word = m[0].casefold()
            tail = re.sub(r"^\s*(?:(?:significantly|substantially|sharply|markedly|considerably|greatly|"
                          r"slightly|rapidly|steadily|further|overall)\s+)*(?:(?:in|of)\s+)?", "", after, flags=re.I)
            phrase = _STOP_AFTER.split(tail)[0]
            obj = _stems(phrase)[:4]
            subj = _stems(before)[-4:]
            passive = re.search(r"\b(?:is|are|was|were|be|been|being|has|have|had)\s+(?:\w+ly\s+)?$", before, re.I)
            intrans = word in ("rose", "rise", "rises", "risen", "rising", "grew", "grow", "grows", "grown",
                               "growing", "growth", "fell", "fall", "falls", "fallen", "falling")
            noun = re.match(r"\s*(?:in|of)\b", after, re.I)
            about, by = phrase, before
            driver = not i and len(hits) > 1 and not _stems(before) and (
                word.endswith("ing") or word in ("lower", "higher") or bool(noun))
            if noun:
                target, cause = obj, subj
            elif passive or intrans or not obj:
                target, cause, about, by = subj, obj, before, ""
            else:
                target, cause = obj, subj
            if target:
                near = " ".join(before.split()[-6:]) + " " + m[0] + " " + " ".join(
                    re.split(r"\band\b", after)[0].split()[:8])
                out.append((1 if m["up"] else -1, m[0], set(target), set(cause), near, n, _head(about), (by, clause, driver)))
    return out


def _aligned(a, b):
    shared = a & b
    return bool(shared) and len(shared) / min(len(a), len(b)) >= 0.5


_FILLER = {"the", "a", "an", "its", "their", "this", "these", "those", "that", "has", "have", "had", "is", "are",
           "was", "were", "be", "been", "being", "will", "can", "could", "may", "might", "would", "should", "also",
           "then", "further", "overall", "total", "level", "levels", "rate", "rates", "value", "values", "amount",
           "amounts", "number", "degree", "extent", "magnitude", "significant", "substantial", "it", "they"}
_SAME_HEAD = {"use": "usage", "usage": "usage", "consumption": "usage", "utilization": "usage",
              "utilisation": "usage", "cost": "cost", "costs": "cost", "price": "cost", "prices": "cost",
              "expense": "cost", "expenses": "cost", "expenditure": "cost", "expenditures": "cost",
              "spending": "cost", "output": "output", "yield": "output", "yields": "output",
              "production": "output", "productivity": "output", "deaths": "death", "mortality": "death",
              "speed": "speed", "velocity": "speed", "emissions": "emission", "emission": "emission",
              "emitted": "emission"}


def _head(phrase):
    """(modifier stems, head word) of a noun phrase such as 'fuel economy of trucks'."""
    phrase = re.split(r"\b(?:of|in|into|among|along)\b", re.sub(r"^\s*(?:the\s+)?(?:\w+\s+)?(?:levels?|rates?|"
                      r"amounts?|number|degree|extent|magnitude|effects?|impacts?|influence)\s+of\b", "", phrase, flags=re.I), flags=re.I)[0]
    words = [w for w in re.findall(r"[a-z]+", phrase.casefold()) if w not in _FILLER and not w.endswith("ly")]
    if len(words) < 2:
        return set(), ""
    return set(_stems(" ".join(words[:-1]))), _SAME_HEAD.get(words[-1], words[-1][:5])


def _other_property(a, b):
    """Two properties of one thing: 'fuel economy' against 'fuel consumption'."""
    return bool(a[1] and b[1] and a[1] != b[1] and a[0] & b[0] and a[1] not in b[0] and b[1] not in a[0])


def _background(cause, quote, n, target, said):
    """The quote moves the target on its own and names the claim's agent in a later clause."""
    if not re.fullmatch(r"(?:in|de)creas(?:e|es|ed)|rose|rises?|grew|grows?|fell|falls?|declin(?:e|es|ed)|drops?|"
                        r"dropped", said, re.I):
        return False
    clauses = _clauses(quote)
    own = cause - set(_stems(clauses[n])) - target
    later = next((s[s.find(clauses[n]) + len(clauses[n]):] for s in sentences(quote) if clauses[n] in s), "")
    return bool(own) and bool(own & set(_stems(later)))


def _led(moves):
    """Whether a change leads as the cause: 'Raising the price ceiling increases supply'."""
    return any(m[7][2] for m in moves)


def restated(claim, quote):
    """Whether opposite verbs in the two texts may describe different things."""
    mine, theirs = _moves(claim), _moves(quote)
    if _led(mine) or _led(theirs):
        return True  # Left to the clause-aligned check, which recognises converse statements.
    pairs = [(a, b) for a in mine for b in theirs if a[0] != b[0]]
    if pairs and not any(a[2] & b[2] for a, b in pairs):
        return True
    for (d, _, target, cause, _, _, head, by), (e, said, other, agent, _, k, face, via) in pairs:
        if _other_property(head, face) or (not agent and _background(cause, quote, k, target, said)):
            return True
        if target & other and (_other_agent(cause, agent, by, via) or _pronoun(d, quote)
                               or _other_target(target, other)):
            return True
    return False


_QUALIFIER = re.compile(r"\b(?:low|lower|poor|poorly|inadequate|insufficient|excess\w*|weak\w*|denatured|"
                        r"inactiv\w*|impaired|untreated|uncontrolled|non-?\w+|anti-\w+|"
                        r"(?:control|controll|manag|treat|cur|tackl|combat|fight|cut|cutt|restrict|regulat|replac|abandon|"
                        r"abolish|ban|bann|end|ceas|quit|quitt|lift|eas|relax|tighten|overcom|overus|underus|"
                        r"misus|neglect|delay|skip|miss)(?:ing|t)?|cessation|abolition|deregulation|repeal|abandonment|termination|suspension|closure|demise|collapse|end of|relief of|treatment of|management of|correction of)\b", re.I)


def _opposed(a, b):
    """'inactivity' against 'activity'."""
    wa, wb = (set(re.findall(r"[a-z]{4,}", t.casefold())) for t in (a, b))
    for x, y in ((wa, wb), (wb, wa)):
        for w in x - y:
            m = re.match(r"(?:in|im|un|dis|de|ir|il|non|a|anti|counter|mal)([a-z]{4,})", w)
            if m and any(v[:5] == m[1][:5] for v in y):
                return True
    return False


def _other_agent(a, b, x, y):
    """The two changes are attributed to different or opposed causes."""
    (x, cx, _), (y, cy, _) = x, y
    qa, qb = ({m[0].casefold() for m in _QUALIFIER.finditer(t)} for t in (x, y))
    if qa != qb or _opposed(x, y):
        return True
    if not a or not b or max(len(a), len(b)) > 3:
        return False
    if a & b:
        return bool(a - b and b - a)
    return not (a & set(_stems(cy)) or b & set(_stems(cx)))


def _other_target(a, b):
    return max(len(a), len(b)) <= 3 and bool(a - b and b - a)


def _pronoun(d, text):
    """'..., while liberalisation lowers them.'"""
    return any((1 if m["up"] else -1) == d and re.match(r"\s+(?:them|it|this|these|those)\b", text[m.end():])
               for m in _DIR.finditer(text))


def reversed_change(claim, quote):
    claim, quote = _CITE.sub(" ", str(claim)), str(quote)
    mine, theirs = _moves(claim), _moves(quote)
    if not mine or not theirs:
        return ""
    if _led(mine) != _led(theirs):
        return ""
    whole = set(_stems(claim))
    if len(whole & set(_stems(quote))) < 2:
        return ""
    for d, word, target, cause, clause, n, head, by in mine:
        if _TWIST.search(clause):
            continue
        for e, said, other, agent, there, k, face, via in theirs:
            if e == d or not _aligned(target, other) or _TWIST.search(there):
                continue
            # The same thing moves the same way somewhere in the quote, or both ways in the claim.
            if any(x == d and (t & target) for x, _, t, *_ in theirs) or any(
                    x == e and (t & target) for x, _, t, *_ in mine):
                continue
            if _SAME[d].search(there) or _SAME[e].search(clause):
                continue
            # "A raises B" against "B lowers A" is a different relation.
            if cause & other or agent & target:
                continue
            # "Less A raises B" restates "more A lowers B".
            if any(i == n and (t - target) and any(j == k and y != x and _aligned(t, u) and not u & target
                                                   for y, _, u, _, _, j, *_ in theirs)
                   for x, _, t, _, _, i, *_ in mine):
                continue
            if _other_agent(cause, agent, by, via) or _pronoun(d, quote) or _pronoun(e, claim):
                continue
            if _other_target(target, other):
                continue
            if _other_property(head, face) or (not agent and _background(cause, quote, k, target, said)):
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


def _context(s, a, b):
    """Subject, object and the condition that follows, as written."""
    head = re.split(r"\b(?:that|because|since)\b", _BREAK.split(re.sub(r"\s*\([^)]{1,12}\)", "", s[:a]))[-1])[-1]
    tail = re.sub(r"^\s*(?:by|to|in|on|for|with|as|from|of|at|that|into)\s+", "", _BREAK.split(s[b:])[0])
    parts = _STOP_AFTER.split(tail, maxsplit=1)
    return head, parts[0], parts[1] if len(parts) > 1 else ""


def _contrast(a, b):
    """Each side names something the other does not: 'viral infections' against 'bacterial infections'."""
    for i, (x, y) in enumerate(zip(a, b)):
        if i == 2:
            x, y = (re.split(r"\b(?:and|or|to|using|via|by)\b", t)[0] for t in (x, y))
        sx, sy = set(_stems(x)), set(_stems(y))
        if max(len(sx), len(sy)) <= 4 and sx - sy and sy - sx:
            return True
        if _opposed(x, y):
            return True
        lx, ly = ({w for w in re.findall(r"(?<=[a-z] )([A-Z]|[IVX]+|\d+)\b", t)} for t in (x, y))
        if lx and ly and not lx & ly:
            return True
        for u, v in (("long", "short"), ("high", "low"), ("above", "below"), ("more", "less")):
            wx, wy = (set(re.findall(r"[a-z]+", t.casefold())) for t in (x, y))
            if (u in wx and v in wy) or (v in wx and u in wy):
                return True
        for u in re.findall(r"\b[A-Z]{2,}\b", x):
            for v in re.findall(r"\b[A-Z]{2,}\b", y):
                if u != v and (u.startswith(v) or v.startswith(u)):
                    return True
    return False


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
            yield s, m[0], _root(verb), *_around(s, m.start(), m.end()), _context(s, m.start(), m.end())


def _affirmed(text, root, subj, obj, context):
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
            if _contrast(context, _context(s, m.start(), m.end())):
                continue
            return m[0]
    return ""


def flipped_negation(claim, quote):
    claim, quote = _CITE.sub(" ", str(claim)), str(quote)
    for negated, plain, side in ((claim, quote, "adds"), (quote, claim, "drops")):
        for s, phrase, root, subj, obj, context in _negations(negated):
            if not subj or _FRAME.search(s[:s.find(phrase)]):
                continue
            if any(row[2] == root for row in _negations(plain)):
                continue
            said = _affirmed(plain, root, subj, obj, context)
            if said:
                mine, theirs = (phrase, said) if side == "adds" else (said, phrase)
                return (f"The claim reverses the negation of the supporting sentences ('{mine}' against "
                        f"'{theirs}').")
    return ""
