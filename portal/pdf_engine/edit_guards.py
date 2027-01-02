"""Small edits that change what a closely restated sentence says.

The checks in ``relation_guards`` stand back whenever a sentence holds a qualifying word. When the
claim keeps most of the source's wording, a qualifier that both texts share cannot explain the
difference, so these checks look only at what changed: a dropped hedge, an added or removed
negation, or two items that trade places.
"""

import re
from collections import Counter
from functools import lru_cache

from portal.claim_checks import _STOP, sentences
from . import relation_guards as rg

_TOK = re.compile(r"\d+(?:[.,]\d+)*%?|[a-z]+(?:'[a-z]+)?(?:-[a-z]+)*")
_FUNC = set("""a an the of in on at to for from by with as and or but is are was were be been being am has have had
do does did that this these those it its they their them which who whom whose there than then so also such
into onto over under among amongst between during after before about through within across per via while
whereas although though however both each either s""".split())


def _norm(text):
    t = rg._clean(text).replace("’", "'")
    t = re.sub(r"\bcan(?:no|')t\b|\bcan not\b", "can not", t, flags=re.I)
    t = re.sub(r"\bwon't\b", "will not", t, flags=re.I)
    return re.sub(r"n't\b", " not", t, flags=re.I)


_CONTENT = {"analysis", "case", "project", "report", "study", "use", "used", "uses", "using"}


@lru_cache(maxsize=8192)
def _key(w):
    if w[0].isdigit():
        return w.replace(",", "")
    w = w.removesuffix("'s")
    if w in _FUNC or w in _STOP and w not in _CONTENT or len(w) < 3:
        return ""
    s = rg._stem(rg._lemma(w))
    return s[:-1] if len(s) > 3 and s.endswith("e") else s


def _toks(text):
    return _TOK.findall(text.casefold())


def _keys(text):
    return {k for k in map(_key, _toks(text)) if k}


def _sents(text):
    return sentences(text) or [text]


def _extra(rx, text, other):
    """Matches of ``rx`` in ``text`` whose wording ``other`` does not share."""
    def form(m):
        w = m[0].casefold()
        return _key(w) or w if " " not in w else w
    held = Counter(form(m) for m in rx.finditer(other))
    out = []
    for m in rx.finditer(text):
        w = form(m)
        if held[w] > 0:
            held[w] -= 1
        else:
            out.append(m)
    return out


_CLAUSE = re.compile(r"[;:]|,\s*(?=(?:but|while|whereas|although|though|yet|which|so|and (?:the|a|an|this|"
                     r"these|it|they))\b)|\b(?:but|whereas|whilst|while|although|though|however|yet)\b", re.I)


def _around(text, a, b):
    left = _CLAUSE.split(text[:a])[-1]
    right = _CLAUSE.split(text[b:])[0]
    return left, right


# ------------------------------------------------------------------ dropped hedges

_MODAL = re.compile(
    r"\b(?:(?P<m>may|might|could)(?:\s+(?:also|well|thus|therefore|then|still|partly|partially|potentially|"
    r"possibly|conceivably|\w+ly))*\s+(?:have\s+)?(?:been\s+|be\s+)?(?P<v>[a-z]{3,})"
    r"|(?P<m2>(?:appears?|appeared|seems?|seemed)|(?:is|are|was|were)\s+(?:thought|believed|suspected|supposed|"
    r"hypothesi[sz]ed|presumed|likely|unlikely))\s+to\s+(?:have\s+)?(?:been\s+|be\s+)?(?P<v2>[a-z]{3,})"
    r"|(?P<m3>possibly|potentially|perhaps|tentatively|provisionally|presumably|putatively|conceivably|probably|"
    r"plausibly|arguably|allegedly|purportedly|speculatively),?\s+(?:(?:a|an|the)\s+)?(?P<v3>[a-z]{3,}))\b", re.I)
_FRAME_HEDGE = re.compile(
    r"\b(?:(?:it\s+is|it's|it\s+was|remains)\s+(?:\w+\s+)?(?:possible|conceivable|plausible|likely|probable)\s+that|"
    r"the\s+possibility\s+that|(?:we|authors?|researchers?|scientists|historians|economists|scholars|"
    r"investigators|archaeologists|geologists|biologists|astronomers|analysts|experts|they|some(?:\s+\w+)?)\s+(?:have\s+|had\s+)?(?:hypothesi[sz]e[ds]?|conjecture[ds]?|speculate[ds]?|suspect(?:s|ed)?|"
    r"posit(?:s|ed)?|postulate[ds]?|theori[sz]e[ds]?)\s+that|"
    r"(?:is|was|has\s+been)\s+(?:hypothesi[sz]ed|speculated|suspected|postulated|conjectured)\s+that|"
    r"(?:an?|one|the)\s+(?:\w+\s+)?hypothesis\s+(?:holds|suggests|proposes|posits|states|is)\s+that|"
    r"(?:preliminary|tentative|provisional|early|limited|weak|inconclusive|suggestive)\s+(?:and\s+\w+\s+)?"
    r"(?:data|evidence|results?|findings?|analys[ie]s|observations?|indications?|support)\s+"
    r"(?:\w+\s+){0,3}?(?:that|for)|"
    r"(?:preliminary|tentative|provisional|early|limited|inconclusive)\s+(?:data|evidence|results?|findings?)\s+"
    r"(?:suggests?|indicates?|shows?)(?=\s)|hints?\s+that|suggestive\s+of|"
    r"^\W*(?:apparently|seemingly|supposedly|ostensibly|reportedly|reputedly|allegedly|purportedly|"
    r"possibly|perhaps|presumably|probably|conceivably|plausibly|arguably|putatively)\b,?|"
    r"there\s+(?:is|remains|exists)\s+(?:an?\s+)?(?:chance|possibility|likelihood)\s+that|"
    r"there\s+is\s+(?:some|limited|weak|preliminary|tentative|suggestive)\s+evidence\s+that|"
    r"(?:appears?|seems?)\s+(?:likely\s+)?that)(?![\w])", re.I)
_SOFT = re.compile(
    r"\b(?:may|might|could|can|would|possibl\w*|perhaps|potential\w*|presum\w*|putative\w*|plausib\w*|"
    r"conceivab\w*|arguab\w*|speculat\w*|hypothes\w*|conjectur\w*|postulat\w*|tentativ\w*|preliminar\w*|"
    r"provision\w*|inconclusiv\w*|unclear|uncertain\w*|unproven|unconfirmed|unverified|untested|appear\w*|"
    r"seem\w*|thought|think\w*|believ\w*|belief|suspect\w*|suppos\w*|assum\w*|suggest\w*|likel\w*|unlikel\w*|"
    r"probab\w*|promis\w*|propos\w*|posit(?:s|ed)?|theori[sz]\w*|theor(?:y|ies|etical)|whether|if|unless|"
    r"imply|implies|implied|hint\w*|consistent with|compatible with|candidate|exploratory|expect\w*|"
    r"anticipat\w*|estimat\w*|predict\w*|project(?:ed|ion\w*)|forecast\w*|envisag\w*|intend\w*|reportedly|"
    r"allegedly|apparently|ostensibly|purportedly|supposedly|claim\w*|argu\w*|contend\w*|consider\w*|"
    r"regard\w*|interpret\w*|question\w*|debat\w*|disput\w*|unknown|doubt\w*|capable|capab\w*|abilit\w*|"
    r"able|feasible|feasib\w*|sometimes|tend\w*|often|occasionally|partial\w*|partly|some|emerging|"
    r"early|initial|limited|weak|risk of|chance|odds|prone|liable|susceptib\w*|allow\w*|enabl\w*|permit\w*|"
    r"option\w*|idea|notion|premise|explanation|view|opinion|held|holds that|maintain\w* that|"
    r"according to|in principle|in theory|associat\w*|linked|correlat\w*|related|link\w*|pending|"
    r"further|warrant\w*|should|ought|recommend\w*|advis\w*|aim\w*|seek\w*|hope\w*|offer\w*|prospect\w*|"
    r"opportun\w*|scenario\w*|simulat\w*|model(?:l)?ed|indicat\w*|point\w* to|attribut\w*|credit\w*|"
    r"ascrib\w*|deem\w*|tied|ties?|investigat\w*|explor\w*|examin\w*|capacity|hazard\w*|danger\w*|"
    r"surmis\w*|infer\w*|reckon\w*|contemplat\w*|moot\w*|purport\w*|likelihood|"
    r"stands? to|poised|implicat\w*|so-called|reput\w*|"
    r"rumou?r\w*|legend\w*|tradition\w*|guess\w*|approximat\w*|roughly|around|"
    r"about|largely|mostly|generally|usually|typically|commonly|frequently|occasional\w*|"
    r"hoped-for|meant to|designed|plan\w*|"
    r"conceiv\w*|suspic\w*|unresolved|unsettled|"
    r"equivocal|ambiguous|mixed|modest|anecdotal|circumstantial|indirect|pilot|"
    r"open|contested|controvers\w*|undetermined|"
    r"evaluat\w*|assess\w*|test\w*|stud(?:y|ies|ied|ying)|look\w* at|address\w*|concern\w*|"
    r"risk\w*|threat\w*|vulnerab\w*|expos\w*|tenden\w*|propens\w*|inclin\w*|apt|"
    r"reading|account|model\w*|theor\w*|"
    r"seen as|viewed|taken to|understood|said to|reported to|imagined|imag\w*)\b", re.I)
_PERMISSION = re.compile(
    r"(?:refer|consult|wish|choose|opt|vote|resign|petition|waive|delegate|sue|revoke|veto|appoint|grant|"
    r"apply|withdraw|enter|request|appeal|elect|select|decide|access|submit|file|terminate|cancel|renew|"
    r"exercise|inspect|borrow|use|used|employ|employed|utili[sz]e[d]?|applied|adopted|implemented|seen|"
    r"found|obtained|derived|computed|calculated|expressed|written|defined|described|viewed|considered|"
    r"regarded|noted|recalled|observed|mentioned|said|argued|asked|wondered|added|extended|generalised|"
    r"generalized|see|find|note|recall|ask|wonder|say|vary|differ|range|include|contain|comprise|take|"
    r"reach|exceed|last|occur|happen|arise|exist|appear|seem|know|want|need|like|prefer|wish|remember|"
    r"well|also|not|never|only|even|still|be|have|do|so|either|both|each|all|as|at|in|on|the|a|an)$", re.I)
_COULD_OK = re.compile(r"(?:lead|cause|help|explain|contribute|reduce|increase|improve|result|affect|play|"
                       r"represent|reflect|indicate|signal|signify|suggest|mean|become|account|stem|arise|"
                       r"drive|trigger|prevent|protect|slow|accelerate|alter|influence|mitigate|exacerbate|"
                       r"worsen|threaten|harm|damage|impair|disrupt|inhibit|promote|enhance|lower|raise|"
                       r"responsible|due|linked|associated|related|caused|driven|attributed|explained|"
                       r"implicated|involved|behind|underlie|underpin|originate|hinder|limit|benefit|"
                       r"undermine|weaken|strengthen|amplify|delay|accelerate|curb|ease|alleviate)$", re.I)
# "may" also grants permission or states a capability.
_AGENT = re.compile(r"\b(?:you|we|i|one|users?|readers?|operators?|administrators?|members?|applicants?|"
                    r"participants?|respondents?|subjects|students?|teachers?|customers?|clients?|patients?|"
                    r"employees?|employers?|workers?|staff|tenants?|landlords?|owners?|citizens?|voters?|"
                    r"part(?:y|ies)|holders?|licensees?|contractors?|bidders?|candidates?|visitors?|"
                    r"councils?|courts?|judges?|boards?|committees?|commissions?|authorit(?:y|ies)|agenc(?:y|ies)|"
                    r"ministers?|ministr(?:y|ies)|governments?|governors?|presidents?|parliaments?|states?|"
                    r"regulators?|officers?|officials?|directors?|managers?|banks?|firms?|compan(?:y|ies)|"
                    r"institutions?|universit(?:y|ies)|schools?|police|tribunals?|anyone|anybody|persons?|"
                    r"people|individuals?|he|she|they|who|devices?|systems?|software|tools?|methods?|"
                    r"approach(?:es)?|techniques?|algorithms?|models?|programs?|machines?|instruments?|"
                    r"sensors?|samples?|values?|parameters?|equations?|formulas?|procedures?|researchers?|"
                    r"practitioners?|clinicians?|physicians?|engineers?|designers?|developers?|analysts?|"
                    r"farmers?|households?|parents?|families|either|each|any)\W*$", re.I)
_EPISTEMIC = re.compile(r"(?:contribut|explain|reflect|indicat|signal|signif|suggest|stem|underl|underpin|"
                        r"originat|represent|account|caus|lead|result|affect|influenc|impair|exacerbat|worsen|"
                        r"aggravat|threaten|harm|damag|disrupt|inhibit|interfer|hinder|hamper|imped|undermin|"
                        r"predispos|mediat|modulat|regulat|play|responsible|due|linked|"
                        r"associated|related|implicated|involved|behind|attribut|driven|predat|postdat|date|"
                        r"belong|descend|evolv|spread|suffer|experienc|develop|benefit|prefer|perceive|"
                        r"overestimat|underestimat|depend|arise|arisen|emerg|persist|compound|"
                        r"confound|bias|mask|obscur|distort|skew|deter|discourag|encourag|"
                        r"alleviat|mitigat|ameliorat|protect|prevent|promot|enhanc|"
                        r"improv|reduc|increas|decreas|lower|rais|slow|accelerat|alter|trigger|induc|"
                        r"suppress|stimulat|activat|help|limit|restrict|constrain)")
_SETTLED = re.compile(r"\b(?:confirm\w*|rul\w* out|exclud\w*|reject\w*|refut\w*|disprov\w*|dismiss\w*|"
                      r"prov(?:ed|en)|establish\w*|verif\w*|validat\w*|demonstrat\w*|was wrong|false|"
                      r"test(?:ed|ing)|to test|investigat\w*|examin\w*|explor\w*|assess\w*|evaluat\w*|"
                      r"against|contrary|later|subsequent\w*|indeed|borne out|supported)\b", re.I)
_SURE_WORD = re.compile(r"\b(?:definitely|certainly|clearly|conclusively|definitively|undoubtedly|reliably|"
                        r"demonstrably|actually|indeed|in fact|proven|proved|proves?|established|confirmed|"
                        r"known|demonstrated|shown|always|undoubtedly|undeniably)\b", re.I)
_HEDGE_BLOCK = re.compile(r"\b(?:not|no|never|neither|nor|whether|if|unless|although|though|while|whereas|"
                          r"even if|however|despite|whatever|whichever|wherever|whenever|as\s+\w+\s+as|"
                          r"so that|in order that|that\s+\w+\s*$)\b", re.I)


def _hedge_msg(hedge, firm=""):
    said = f" ('{firm}')" if firm else ""
    return (f"The claim states as a certainty{said} what the supporting sentences give only as a "
            f"possibility ('{hedge.strip()}').")


def _find(word, text):
    k = _key(word.casefold())
    if not k:
        return None
    found = list(re.finditer(r"[A-Za-z]{3,}", text))
    return next((m for m in found if _key(m[0].casefold()) == k), None) or \
        next((m for m in found if rg._same_verb(word, m[0])), None)


def _plain_elsewhere(claim, parts, skip):
    mine = _keys(claim)
    if any(p != skip and len(mine & _keys(p)) >= 0.6 * len(mine) and _SETTLED.search(p) for p in parts):
        return True
    return any(p != skip and len(mine & _keys(p)) >= 0.6 * len(mine) and not _MODAL.search(p)
               and not _FRAME_HEDGE.search(p) for p in parts)


_FILLER = set("""therefore thus hence also indeed however moreover furthermore additionally overall consequently
accordingly similarly likewise notably specifically particularly fact""".split())


def _novel(claim, s, verb):
    """Whether the claim brings in wording that could carry the hedge in another form."""
    theirs = _keys(s)
    words = [w for w in _toks(s) if _key(w)]
    new = [w for w in _toks(claim) if _key(w) and _key(w) not in theirs and w not in _FILLER
           and w != verb.casefold() and not _SURE_WORD.fullmatch(w)
           and not any(rg._same_verb(w, v) for v in words)]
    return len(new) > 1


def dropped_hedge(claim, quote):
    claim, quote = _norm(claim), _norm(quote)
    if not (_MODAL.search(quote) or _FRAME_HEDGE.search(quote)):
        return ""
    mine = _keys(claim)
    if len(mine) < 3 or len(_sents(claim)) > 1:
        return ""
    parts = _sents(quote)
    for s in parts:
        if len(mine & _keys(s)) < 3:
            continue
        for m in _MODAL.finditer(s):
            hedge = m["m"] or m["m2"] or m["m3"]
            verb = (m["v"] or m["v2"] or m["v3"]).casefold()
            low = hedge.casefold()
            if hedge == "May" or _PERMISSION.match(verb) and not (low == "could" and verb == "arise"):
                continue
            if low == "could" and not _COULD_OK.match(verb) and " have " not in m[0].casefold() \
                    and not re.search(rf"\bwill\s+(?:\w+ly\s+)?{verb}\b", claim, re.I):
                continue
            if low.endswith("unlikely"):
                continue
            if low == "may" and " have " not in m[0].casefold() and not _EPISTEMIC.match(verb) \
                    and not _COULD_OK.match(verb):
                if _AGENT.search(s[:m.start()]) or re.search(r"\bbe\s+\w+$", m[0]) and verb.endswith(("ed", "en")):
                    continue
            if re.search(r"\b(?:in|of|since|until|by|during|from|early|late|mid|\d)\s+$", s[:m.start()], re.I) \
                    and low == "may":
                continue
            left, right = _around(s, m.start(), m.end())
            if _HEDGE_BLOCK.search(left) or re.search(r"\b(?:not|never|no)\b", m[0] + " " + right[:20], re.I):
                continue
            if re.search(r"\b(?:that|which|who|where|when|if|as)\s+(?:\w+\s+){0,3}$", left, re.I) and \
                    not re.search(r"\b(?:suggest\w*|indicat\w*|show\w*|f[oi]u?nd|believ\w*|argu\w*|conclud\w*|"
                                  r"propos\w*|mean\w*|impl\w*|speculat\w*|possibility|likely|possible|"
                                  r"hypothesi[sz]\w*|report\w*|think|thought)\s+that\b", left, re.I):
                continue  # A hedge inside a relative clause.
            if re.match(r"\s*(?:or\s+may\s+not|or\s+not)\b", right) or re.search(r"\bor not\b", right[:40]):
                continue
            hit = _find(verb, claim)
            if not hit:
                continue
            scope = _keys(right) - {_key(verb)}
            if not scope or len(scope & mine) < min(2, len(scope)) or len(scope & mine) < 0.5 * len(scope):
                continue
            subj = _keys(re.split(r"\bthat\b|,", left)[-1])
            if subj and not subj & mine:
                continue
            clause = left + m[0] + right
            if len(mine & _keys(s)) < 0.75 * len(mine) or len((mine & _keys(clause))) < 0.6 * len(mine):
                continue
            if _extra(_SOFT, claim, s) or _extra(rg._NEG_ANY, claim, s) and not _SURE_WORD.search(claim):
                continue
            if _FRAME_HEDGE.search(claim) or _novel(claim, s, hit[0]):
                continue
            if _MODAL.search(claim) and any(_find(x["v"] or x["v2"] or x["v3"], hit[0]) for x in _MODAL.finditer(claim)):
                continue
            copula = re.search(r"\bbe(?:en)?\s+\w+$", m[0]) or m["m3"]
            if re.search(r"\b(?:to|for|of|the|a|an)\s+$", claim[:hit.start()], re.I) and not copula:
                continue  # The verb became a noun or a purpose.
            if not copula and (hit[0].casefold().endswith(("ing", "tion", "sion", "ment")) and
                               not re.search(r"\b(?:is|are|was|were)\s+$", claim[:hit.start()])):
                continue
            if _plain_elsewhere(claim, parts, s):
                continue
            firm = next(iter(_extra(_SURE_WORD, claim, s)), None)
            return _hedge_msg(hedge, firm[0] if firm else "")
        for m in _FRAME_HEDGE.finditer(s):
            left, right = _around(s, m.start(), m.end())
            scope = _keys(right)
            if len(scope & mine) < 3 or len(scope & mine) < 0.6 * len(scope) or len(mine & _keys(s)) < 0.7 * len(mine):
                continue
            if re.search(r"\b(?:not|no|never|challeng\w*|contradict\w*)\b", left + " " + right[:30], re.I) \
                    or _SETTLED.search(s[:m.start()] + " " + re.sub(r"\bagainst\b", "", s[m.end():])) \
                    or _novel(claim, s, ""):
                continue
            if _extra(_SOFT, claim, s) or _MODAL.search(claim) or _FRAME_HEDGE.search(claim) \
                    or re.search(r"\b(?:hypothes\w*|possib\w*|tentative\w*|preliminar\w*|speculat\w*|suspect\w*|"
                                 r"conjectur\w*|postulat\w*|posit\w*|theori[sz]\w*|provision\w*|inconclusiv\w*|"
                                 r"plausib\w*|conceivab\w*|suggest\w*|believ\w*|thought|presum\w*)\b", claim, re.I):
                continue
            firm = next(iter(_extra(_SURE_WORD, claim, s)), None)
            if _extra(rg._NEG_ANY, claim, s) and not firm or _plain_elsewhere(claim, parts, s):
                continue
            return _hedge_msg(m[0], firm[0] if firm else "")
    return ""


# ------------------------------------------------------------------ plain negation

_AUX = r"(?:do|does|did|is|are|was|were|has|have|had|can|could|will|would|should|must|may|might)"
_VNEG = re.compile(rf"\b(?:(?P<aux>{_AUX})\s+(?:\w+ly\s+)?(?:not|never)|(?P<bare>never)|"
                   r"(?P<fail>fail(?:s|ed)?\s+to))\s+(?:(?:\w+ly|be|been|being|have|ever|yet|a|an|the)\s+)*"
                   r"(?P<v>[a-z]{3,}(?:-[a-z]+)?)\b", re.I)
_NNEG = re.compile(r"\b(?:(?P<none>none\s+of\s+(?:the\s+)?)|(?P<no>no)\s+)(?P<n>(?:[a-z-]+\s+){0,2}[a-z-]{3,})",
                   re.I)
_NEGISH = re.compile(
    r"\b(?:not|no|never|neither|nor|none|nothing|nobody|nowhere|without|hardly|rarely|seldom|barely|scarcely|"
    r"fail\w*|lack\w*|absen\w*|unable|unlikely|instead|rather|except|unless|whether|if|until|contrary|"
    r"unlike|only|solely|merely|few|little|zero|nil|null|free|devoid|regardless|irrespective|despite|"
    r"although|though|avoid\w*|prevent\w*|exclud\w*|den(?:y|ies|ied)|refus\w*|reject\w*|omit\w*|ignor\w*|"
    r"miss\w*|stop\w*|ceas\w*|los(?:e|es|ing|t)|loss|withh\w*|discontinu\w*|skip\w*|block\w*|surviv\w*|endur\w*|tolerat\w*|"
    r"contradict\w*|continu\w*|confin\w*|restrict\w*|abandon\w*|declin\w*|oppos\w*|neglect\w*|"
    r"overlook\w*|bypass\w*|escap\w*|forgo\w*|forgone|abstain\w*|refrain\w*|waiv\w*|violat\w*|"
    r"breach\w*|disregard\w*|disobey\w*|distrust\w*|mistrust\w*|dislik\w*|disagre\w*|disapprov\w*|"
    r"apart|aside|besides|beyond|outside|other than|barring|otherwise|else|alone|"
    r"exclusively|purely|strictly|opposite|inverse\w*|revers\w*|prohibit\w*|forbid\w*|ban\w*|impossible|insufficient|"
    r"negligible|minimal|unaffected|unchanged|unaltered|unrelated|unknown|unavailable|independent\w*|"
    r"immune|exempt\w*|false|myth|wrong\w*|mistaken\w*|erroneous\w*|doubt\w*|disput\w*|refut\w*|"
    r"non-?\w+|un(?!it|if|ivers|ion|der|ique)[a-z]{4,}|in(?:effective|adequate|capable|active|sensitive|"
    r"significant|valid|efficient|complete|accessible|compatible|soluble|distinguishable)|"
    r"im(?:permeable|mobile|practical)|\w{3,}less|remain\w*|stay\w*|stable|constant|similar|same|equal\w*|"
    r"identical|intact|preserv\w*|retain\w*|resist\w*|withst\w*|immune)\b", re.I)
_FRAME = re.compile(r"\b(?:whether|if|unless|until|why|assum\w*|hypothes\w*|belie\w*|myth|misconception|"
                    r"contrary|expect\w*|ensur\w*|so that|in order|suppos\w*|provided|as long as|in case|"
                    r"den(?:y|ies|ied)|doubt\w*|disput\w*|refut\w*|disprov\w*|false|untrue|incorrect|wrong|"
                    r"claim\w* that|argu\w* that|even|not that|it is not|is it)\b", re.I)
_VSKIP = set("""only just merely solely simply always necessarily fully completely entirely all every each any
both well too very more less much many enough least longer exceed surpass the this that these those one
clear known sure certain possible likely able aware uncommon unusual surprising negligible trivial
insignificant unexpected unreasonable unheard infrequent rare rarely limited restricted confined
exclusively strictly purely totally wholly absolutely quite particularly especially especially
mention forget overlook underestimate overstate ignore deny doubt exclude rule discount dismiss
least later earlier sooner fewer greater higher lower better worse than""".split())
_NSKIP = re.compile(r"^(?:longer|more|less|fewer|later|earlier|sooner|doubt|matter|one|other|wonder|means|"
                    r"exception|surprise|different|differen\w*|worse|better|higher|lower|greater|smaller|"
                    r"larger|further|farther|significant\w*|clear|consensus|single|simple|easy|need|"
                    r"reason|way|time|end|limit\w*|cost|charge|risk|harm|objection|problem\w*|issue\w*|"
                    r"question|choice|alternative|stranger|accident|coincidence|small|mean|ordinary|"
                    r"shortage|lack|scarcity|delay|loss|barrier\w*|restriction\w*|constraint\w*|"
                    r"difficult\w*|obstacle\w*|bias|conflict\w*|error\w*|side|adverse|prior|previous|"
                    r"formal|explicit|specific|particular|special|additional|extra|new|net|real)\b", re.I)


def _neg_msg(mine, theirs):
    return f"The claim reverses the negation of the supporting sentences ('{mine.strip()}' against '{theirs.strip()}')."


def _close(a, b, need=0.75):
    shared = a & b
    return len(shared) >= 3 and len(shared) >= need * min(len(a), len(b))


def _sides(neg_l, neg_r, pos_l, pos_r):
    """Whether subject and object agree across the two clauses."""
    a, b = _keys(" ".join(neg_l.split()[-8:])), _keys(" ".join(neg_r.split()[:10]))
    c, d = _keys(pos_l), _keys(pos_r)
    if a and not _close(a, c, 0.6) and not (a & c and len(a & c) >= 0.6 * len(a)):
        return False
    if b and len(b & d) < 0.6 * len(b):
        return False
    if not a and len(b & d) < 3:
        return False
    if rg._opposed(neg_l + " " + neg_r, pos_l + " " + pos_r):
        return False
    # A different qualifier on each side names a different case.
    if (a - c - d) and (c - a - b) or (b - d - c) and (d - b - a):
        return False
    return True


def _verb_flip(negated, plain):
    for s in _sents(negated):
        for m in _VNEG.finditer(s):
            verb, aux = m["v"].casefold(), (m["aux"] or "").casefold()
            if verb in _VSKIP or aux in ("would", "should", "must", "may", "might") or verb in _FUNC:
                continue
            if re.search(r"\b(?:not|never)\s+(?:only|just|merely|solely|simply|necessarily|always|fully|"
                         r"completely|entirely)\b", m[0], re.I):
                continue
            if re.match(r"(?:un|in|im|ir|il|dis|non-?)(?:\w{3,})", verb) and (
                    any(verb[k:] in rg._ANTONYM for k in (2, 3)) or _NEGISH.fullmatch(verb)
                    or re.match(r"(?:un(?!der|i[tf]|ivers)|non|dis(?:agree|like|trust|appear|regard|allow|able)|"
                                r"im(?:poss|prob|plaus|prop|pract|mob|perm)|in(?:eff|ad|acc|act|cap|comp|con|"
                                r"sig|val|dep|sens|stab|suff|dist|ev|freq|tol|vis|sol|exp|app|att|elig|aud)|"
                                r"ir(?:rel|reg|rev|resp|rat)|il(?:leg|log|lic))", verb)):
                continue
            copular = re.search(r"\s(?:a|an|the)\s+\S+$", m[0])
            if copular and aux not in ("is", "are", "was", "were"):
                continue
            if _FRAME.search(s[:m.start()]):
                continue
            left, right = _around(s, m.start(), m.end())
            left = re.sub(r"\([^)]*\)|,[^,]{2,80},\s*$", " ", left).strip()
            left = re.split(r"\b(?:that|because|since|when|where|which|who)\b|,", left, flags=re.I)[-1]
            if not _keys(left) and re.search(r"\b(?:that|which|who)\s*$", s[:m.start()]):
                left = re.split(r"\b(?:that|which|who)\s*$", s[:m.start()])[0]
            right = re.split(r",|\b(?:because|since|which|when|so|and (?:is|are|was|were|do|does|did|has|have|"
                             r"can))\b", right, flags=re.I)[0]
            if re.search(r"\b(?:not|no|never|nor|neither|only|until|unless|except)\b", left + " " + right,
                         re.I):
                continue
            if not _keys(left):
                continue
            for t in _sents(plain):
                t = re.sub(r"\([^)]*\)", " ", t)
                if _FRAME.search(t) and not _FRAME.search(s) or _extra(_FRAME, t, s) or \
                        not _close(_keys(left + " " + right), _keys(t), 0.7):
                    continue
                hits = [n for n in re.finditer(r"[A-Za-z]{3,}(?:-[a-z]+)?", t) if _key(n[0].casefold()) == _key(verb)]
                if len(hits) > 1:
                    hits = [n for n in hits if _keys(left) & _keys(t[:n.start()])
                            and not _keys(left) <= _keys(t[n.end():])]
                if len(hits) != 1:
                    continue
                n = hits[0]
                pl, pr = _around(t, n.start(), n.end())
                if copular:
                    art = re.search(r"\b(?:a|an|the)\s+$", pl, re.I)
                    if not art:
                        continue
                    pl = pl[:art.start()]
                if re.search(r"\b(?:not|no|never|nor|neither|cannot)\b", pl + " " + pr, re.I):
                    continue
                if re.search(r"\b(?:the|a|an|of|its|their|this|these|such|for|in|on|with)\s+$", pl, re.I):
                    continue
                if re.search(r"\bto\s+$", pl, re.I) and not re.search(
                        r"\b(?:able|known|shown|found|tends?|tended)\s+to\s+$", pl, re.I):
                    continue
                if _extra(_NEGISH, t, s):
                    continue
                if aux in ("is", "are", "was", "were") and not re.search(
                        r"\b(?:is|are|was|were|be|been|being|remains?|remained)\s+(?:\w+ly\s+)?$", pl, re.I):
                    continue
                if _sides(left, right, pl, pr):
                    return m[0], n[0]
    return None


def _noun_flip(negated, plain):
    for s in _sents(negated):
        for m in _NNEG.finditer(s):
            phrase = m["n"]
            if _NSKIP.match(phrase) or _FRAME.search(s[:m.start()]):
                continue
            left, right = _around(s, m.start(), m.start("n"))
            if re.search(r"\b(?:not|no|never|without|nor|neither|or|only|until|unless|except|with|almost|"
                         r"virtually|practically|little|few)\s*$", left, re.I) or \
                    re.search(r"\b(?:not|no|never|without|nor|neither|only|until|unless|except|other than)\b",
                              left + " " + right, re.I):
                continue
            words = [w for w in phrase.split() if _key(w.casefold())]
            if not words:
                continue
            first = words[0].casefold()
            if m["no"] and not _keys(left) and not re.match(r"\s*$", left):
                continue
            for t in _sents(plain):
                if _FRAME.search(t) or not _close(_keys(left + " " + right), _keys(t), 0.75):
                    continue
                if re.search(r"\b(?:not|no|never|without|nor|neither|none)\b", t, re.I):
                    continue
                if _extra(_NEGISH, t, s):
                    continue
                hits = [n for n in re.finditer(r"[A-Za-z-]{3,}", t) if _key(n[0].casefold()) == _key(first)]
                if len(hits) != 1:
                    continue
                n = hits[0]
                pl, pr = t[:n.start()], t[n.start():]
                if re.search(r"\b(?:for|against|from|about|of|beyond|instead of|free of)\s+(?:the\s+|any\s+)?$",
                             pl, re.I) and not m["none"]:
                    continue
                a, c = _keys(left), _keys(pl)
                b, d = _keys(right), _keys(pr)
                if a and len(a & c) < 0.7 * len(a) or len(b & d) < 0.7 * len(b):
                    continue
                if not a and len(c) > 3:
                    continue
                if (a | b) - (c | d) and (c | d) - (a | b):
                    continue
                if len((c | d) - (a | b) - _keys(s)) > 1:
                    continue
                if rg._opposed(s, t):
                    continue
                return m[0], n[0]
    return None


def _affirmed_elsewhere(claim, quote, verb):
    mine = _keys(claim)
    return any(not (_VNEG.search(s) or _NNEG.search(s)) and _key(verb.casefold()) in _keys(s)
               and len(mine & _keys(s)) >= 0.7 * len(mine) for s in _sents(quote))


def _labels(text):
    """Short identifiers such as "influenza A", "p53" or "Zn" that the word keys drop."""
    return {w for w in re.findall(r"[A-Za-z0-9]+", text)
            if len(w) < 3 and w != "I" and (w.isupper() or w.isdigit())
            or re.search(r"\d", w) and re.search(r"[A-Za-z]", w)}


def plain_negation(claim, quote):
    claim, quote = _norm(claim), _norm(quote)
    if len(_keys(claim) & _keys(quote)) < 3:
        return ""
    mine, theirs = _labels(claim), _labels(quote)
    if mine - theirs and theirs - mine:
        return ""
    for negated, plain, adds in ((claim, quote, True), (quote, claim, False)):
        if not re.search(r"\b(?:not|never|no|none|fail\w*)\b", negated, re.I):
            continue
        hit = _verb_flip(negated, plain) or _noun_flip(negated, plain)
        if hit and not adds and _affirmed_elsewhere(claim, quote, hit[1]):
            continue
        if hit:
            return _neg_msg(*(hit if adds else hit[::-1]))
    return ""


# ------------------------------------------------------------------ items that trade places

_YEAR = re.compile(r"(?<![\d.,$£€₹-])(1[0-9]{3}|20[0-9]{2})(?![\d%]|[.,]\d|\s*(?:%|percent|kg|km|m\b|mm|cm|"
                   r"tonnes|tons|people|patients|participants|students|households|units|MW|kW|W\b|ha|"
                   r"hectares|metres|meters|respondents|samples|deaths|cases|rupees|dollars|pupils|"
                   r"residents|inhabitants|workers|children|women|men|adults|individuals|employees))")
_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*%?")
_MONTHS = "january february march april may june july august september october november december".split()
_ORD = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
        "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth").split()
_WHEN = re.compile(
    r"\b(?:(?P<day>\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?)?(?P<mon>(?-i:January|February|March|April|May|June|July|"
    r"August|September|October|November|December))(?:\s+(?P<day2>\d{1,2})(?![\d%]))?(?:,?\s+(?P<yr>\d{4}))?"
    r"|(?P<dec>1\d{2}0|20[0-2]0)s"
    r"|(?P<cent>(?:twenty-)?(?:" + "|".join(_ORD) + r")|\d{1,2}(?:st|nd|rd|th))[\s-]century"
    r"|(?P<wd>(?-i:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday))"
    r"|(?P<sea>spring|summer|autumn|winter))\b", re.I)
_SPLIT = (r"[;:]|,\s*(?:and|but|while|whereas|whilst|although|though|yet|then|compared|versus|vs|"
          r"followed|against|as opposed)\b|\b(?:but|while|whereas|whilst|although|though|"
          r"versus|vs\.?|compared (?:with|to)|as opposed to|followed by|then|after|before|yet)\b|"
          r",(?=\s*(?:in|by|during|from|among|for)\b)")
_SEG = re.compile(_SPLIT + r"|\band\b", re.I)
_HARD = re.compile(_SPLIT, re.I)
_HEDGES = re.compile(r"\b(?:may|might|could|possibly|perhaps|probably|likely|potentially|presumably|"
                     r"tentatively|provisionally|appears? to|seems? to|appeared to|seemed to|"
                     r"(?:is|are|was|were) (?:thought|believed|suspected) to|suggests? that)\b", re.I)
_DOUBT = re.compile(r"\b(?:uncertain\w*|unclear|unknown|unproven|unconfirmed|unresolved|unsettled|untested|"
                    r"inconclusive|tentative\w*|preliminary|speculative|debat\w*|disputed|contested|"
                    r"equivocal|hypothetical|conjectur\w*|possibl[ey]|possibilit\w*|suspected|"
                    r"hypothesi[sz]ed|doubtful|questionable|open question|remains to be|alleged(?:ly)?|purported(?:ly)?|"
                    r"supposed(?:ly)?|putative|presumed|rumou?red|assumed|conjectured|postulated|unlikely|"
                    r"improbable|whether)\b|" + _HEDGES.pattern,
                    re.I)
_NEGS = re.compile(r"\b(?:not|no|never|neither|nor|without|none|unaffected|unchanged|unaltered|failed to|"
                   r"fails? to|lacks?|lacked|ineffective|absent)\b", re.I)
_MORE_GROUPS = re.compile(r"\b(?:boys|girls|mothers|fathers|husbands|wives|sons|daughters|nurses|doctors|"
                          r"physicians|surgeons|teachers|students|novices|experts|beginners|veterans|smokers|"
                          r"non-?smokers|vegetarians|omnivores|renters|owners|homeowners|tenants|buyers|sellers|"
                          r"employers|employees|managers|workers|graduates|undergraduates|postgraduates|"
                          r"immigrants|natives|migrants|residents|patients|controls|placebo|"
                          r"younger|older|married|unmarried|widowed|"
                          r"treated|untreated|vaccinated|unvaccinated|trained|untrained|exposed|unexposed|"
                          r"coastal|inland|northern|southern|eastern|western|"
                          r"online|offline|in-person|public|private|domestic|foreign|"
                          r"low-income|high-income|middle-income|diabetic|obese)\b", re.I)
_COUPLED = re.compile(r"\b(?:than|when|whenever|as|if|respectively|the (?:more|less|higher|lower|greater))\b",
                      re.I)


def _segments(text, rx=_SEG):
    out, at = [], 0
    for m in rx.finditer(text):
        out.append(text[at:m.start()])
        at = m.end()
    out.append(text[at:])
    return [s.strip(" ,.") for s in out if s.strip(" ,.")]


def _groups(text):
    found = []
    for k, groups in rg._POP_RE.items():
        for g, rx in groups.items():
            for m in rx.finditer(text):
                found.append((m.start(), m.end(), f"{k}:{g}", m[0]))
    for m in rg._PLACE_RE.finditer(text):
        found.append((m.start(), m.end(), "place:" + rg._PLACE_OF[m[1].casefold()], m[0]))
    for m in _MORE_GROUPS.finditer(text):
        found.append((m.start(), m.end(), "g:" + m[0].casefold(), m[0]))
    found.sort(key=lambda f: (f[0], -(f[1] - f[0])))
    out = []
    for f in found:
        if not out or f[0] >= out[-1][1]:
            out.append(f)
    return out


def _bind(text, marks):
    """{item: keys of the clause that holds only that item}."""
    out, dup = {}, set()
    for seg in _segments(text):
        found = marks(seg)
        ids = {f[2] for f in found}
        if len(ids) != 1:
            continue
        i = ids.pop()
        rest = seg
        for a, b, *_ in reversed(found):
            rest = rest[:a] + " " + rest[b:]
        if i in out:
            dup.add(i)
        out[i] = (_keys(rest), found[0][3], seg)
    return {i: v for i, v in out.items() if i not in dup}


def _crossed(mine, theirs):
    """Two items whose distinct contexts are exchanged between the texts."""
    both = [i for i in mine if i in theirs]
    for x in range(len(both)):
        for y in range(x + 1, len(both)):
            i, j = both[x], both[y]
            a, b, c, d = mine[i][0], mine[j][0], theirs[i][0], theirs[j][0]
            a, b, c, d = a - b, b - a, c - d, d - c
            if not (a and b and c and d):
                continue
            if a & d and b & c and not a & c and not b & d:
                return i, j
    return None


def _years(seg):
    return [(m.start(), m.end(), m[1], m[1]) for m in _YEAR.finditer(seg)]


def _whens(seg):
    """Dates written in words: months, days, decades, centuries, weekdays and seasons."""
    out = []
    for m in _WHEN.finditer(seg):
        if m["mon"]:
            if m["mon"] == "May" and not (m["day"] or m["day2"] or m["yr"] or re.search(
                    r"\b(?:in|during|since|until|by|of|early|late|mid|from|to|and|before|after)\s+$",
                    seg[:m.start()], re.I)):
                continue
            day = re.sub(r"\D", "", m["day"] or m["day2"] or "")
            i = f"m:{m['mon'].casefold()}:{day}:{m['yr'] or ''}"
        elif m["cent"]:
            c = m["cent"].casefold()
            i = "c:" + (str(_ORD.index(c) + 1) if c in _ORD else c)
        else:
            i = f"{m.lastgroup}:{m[0].casefold()}"
        out.append((m.start(), m.end(), i, m[0]))
    return out


def _date_msg(mine, theirs, what=""):
    y = _YEAR.search(mine)
    if y and not re.search(r"\d{4}s", mine):
        return f"The claim gives the year {y[1]}{what} where the supporting sentences give {theirs}."
    return f"The claim conflicts with the source on date. It gives '{mine}'{what} where the supporting sentences give '{theirs}'."


def _pairs(text):
    """{year: value} for clauses that tie one year to one other figure."""
    out = {}
    for seg in re.split(r"[;]|\b(?:and|to|but|while|whereas|compared|versus|vs|against|from)\b|,(?!\d)", text,
                        flags=re.I):
        ys = _YEAR.findall(seg)
        vals = [m[0].replace(",", "") for m in _NUMBER.finditer(_YEAR.sub(" ", seg))]
        if len(ys) == 1 and len(vals) == 1:
            if ys[0] in out:
                return {}
            out[ys[0]] = vals[0]
    return out


def _symmetric(text):
    return re.search(r"\b(?:respectively|between|either|neither|both|each|versus|vs|than|or)\b", text, re.I)


def _windows(quote):
    parts = _sents(quote)
    return parts + [a + "; " + b for a, b in zip(parts, parts[1:])]


def swapped_dates(claim, quote):
    claim, quote = _norm(claim), _norm(quote)
    if len(_whens(claim)) >= 2 and len(_whens(quote)) >= 2 and not re.search(
            r"\b(?:between|respectively|from)\b", claim, re.I):
        mine = _bind(claim, _whens)
        for s in _windows(quote):
            if re.search(r"\b(?:between|respectively|from)\b", s, re.I):
                continue
            theirs = _bind(s, _whens)
            hit = _crossed(mine, theirs)
            if hit and hit[0].split(":")[0] == hit[1].split(":")[0]:
                return _date_msg(mine[hit[0]][1], theirs[hit[1]][1])
    if len(set(_YEAR.findall(claim))) < 2 or len(set(_YEAR.findall(quote))) < 2:
        return ""
    p, q = _pairs(claim), _pairs(quote)
    both = [y for y in p if y in q]
    for x, i in enumerate(both):
        for j in both[x + 1:]:
            if p[i] != p[j] and p[i] == q[j] and p[j] == q[i] and len(_keys(claim) & _keys(quote)) >= 1:
                return (f"The claim gives the year {i} for {p[i]}, which the supporting sentences tie to {j}.")
    if re.search(r"\b(?:between|respectively)\b|\d{4}\s*(?:[-–]|to|and)\s*\d{4}", claim + " " + quote, re.I):
        return ""
    mine = _bind(claim, _years)
    for s in _windows(quote):
        theirs = _bind(s, _years)
        hit = _crossed(mine, theirs)
        if hit:
            i, j = hit
            return (f"The claim gives the year {i} where the supporting sentences give {j} "
                    f"('{theirs[j][2][:80]}').")
    return ""


def swapped_groups(claim, quote):
    claim, quote = _norm(claim), _norm(quote)
    if len(_groups(claim)) < 2 or _symmetric(claim):
        return ""
    mine = _bind(claim, _groups)
    if len(mine) < 2:
        return ""
    for s in _windows(quote):
        if _symmetric(s):
            continue
        theirs = _bind(s, _groups)
        hit = _crossed(mine, theirs)
        if hit:
            i, j = hit
            return (f"The claim changes the group studied to '{mine[i][1]}' where the supporting sentences "
                    f"concern '{theirs[j][1]}'.")
    return ""


def _marked(text, rx, split):
    """(index, clauses, marker) when exactly one clause carries the marker."""
    segs = _segments(text, split)
    hits = [bool(rx.search(s)) for s in segs]
    if len(segs) < 2 or sum(hits) != 1:
        return None
    k = hits.index(True)
    return k, segs, rx.search(segs[k])[0]


def _moved_marker(claim, quote, rx):
    for split in (_SEG, _HARD):
        a = _marked(claim, rx, split)
        if not a:
            continue
        for s in _sents(quote):
            b = _marked(s, rx, split)
            if not b or len(a[1]) != len(b[1]) or a[0] != b[0] and len(a[1]) > 2:
                continue
            if len(_keys(claim) ^ _keys(s)) > 2:
                continue
            ca = [_keys(rx.sub(" ", x)) for x in a[1]]
            cb = [_keys(rx.sub(" ", x)) for x in b[1]]
            on_a, on_b = ca[a[0]], cb[b[0]]
            off_a = set().union(*(c for n, c in enumerate(ca) if n != a[0]))
            off_b = set().union(*(c for n, c in enumerate(cb) if n != b[0]))
            x, y = on_a - off_a, off_a - on_a
            u, v = on_b - off_b, off_b - on_b
            if not (x and y and u and v) or x & u or y & v or not (x & v and y & u):
                continue
            # "X may cause A and B": the unmarked later clause must stand alone.
            if split is _SEG and not re.search(r"\b(?:but|while|whereas|whilst|although|though)\b|;", s, re.I):
                if any(k + 1 < len(segs) and not _own_predicate(segs[k + 1], segs[k], rx) for k, segs, _ in (a, b)):
                    continue
            return a[2], b[2]
    return None


_AUXW = re.compile(r"(?:is|are|was|were|has|have|had|does|do|did|can|will|remains?|remained)$", re.I)


def _own_predicate(later, first, rx):
    words = later.split()
    if len(words) < 2:
        return False
    m = rx.search(first)
    after = _toks(first[m.end():]) if m else []
    w = words[0].casefold()
    if _AUXW.match(w) or after and (_key(w) and _key(w) == _key(after[0]) or rg._same_verb(w, after[0])):
        return True
    if any(_AUXW.match(t) for t in words[1:5]):
        return True
    if rg._MOVE.fullmatch(w) or rg._lemma(w) in rg._VERBS and w != rg._lemma(w):
        return True
    return len(w) > 4 and w.endswith("ed") and words[1].casefold() in _FUNC | {"the"}


def moved_hedge(claim, quote):
    claim, quote = _norm(claim), _norm(quote)
    if not _DOUBT.search(claim) or not _DOUBT.search(quote):
        return ""
    for rx in (_HEDGES, _DOUBT):
        hit = _moved_marker(claim, quote, rx)
        if hit:
            return _hedge_msg(hit[1])
    return ""


_SIGNED = re.compile(r"\b(?:(?P<p>positive(?:ly)?|gain(?:s|ed)?|accept(?:s|ed)?|approv(?:e|es|ed)|"
                     r"support(?:s|ed)?|succe(?:ed|eds|eded|ss)|effective|present|pass(?:es|ed)?|won|win(?:s)?|"
                     r"agree(?:s|d)?|allow(?:s|ed)?|activat(?:e|es|ed)|encourag(?:e|es|ed)|attract(?:s|ed)?|"
                     r"prefer(?:s|red)?|favou?r(?:s|ed)?|higher|above|surplus|profit(?:s)?|prais(?:e|es|ed)|"
                     r"welcom(?:e|es|ed)|endors(?:e|es|ed)|benefit(?:s|ed|ted)?|common|frequent|abundant|"
                     r"facilitat(?:e|es|ed)|enabl(?:e|es|ed)|open(?:s|ed)?|heat(?:s|ed)?|warm(?:s|ed)?|"
                     r"absorb(?:s|ed)?|import(?:s|ed)?|admit(?:s|ted)?|retain(?:s|ed)?)|"
                     r"(?P<n>negative(?:ly)?|los(?:e|es|t)|reject(?:s|ed)?|oppos(?:e|es|ed)|fail(?:s|ed|ure)?|"
                     r"ineffective|absent|disagree(?:s|d)?|prohibit(?:s|ed)?|deactivat(?:e|es|ed)|"
                     r"discourag(?:e|es|ed)|repel(?:s|led)?|avoid(?:s|ed)?|lower|below|deficit|loss(?:es)?|"
                     r"condemn(?:s|ed)?|criticis(?:e|es|ed)|criticiz(?:e|es|ed)|denounc(?:e|es|ed)|"
                     r"harm(?:s|ed)?|rare|infrequent|scarce|hinder(?:s|ed)?|block(?:s|ed)?|disabl(?:e|es|ed)|"
                     r"clos(?:e|es|ed)|cool(?:s|ed)?|releas(?:e|es|ed)|emit(?:s|ted)?|export(?:s|ed)?|"
                     r"expel(?:s|led)?|discard(?:s|ed)?))\b",
                     re.I)


def _dirs(text):
    out = []
    for m in rg._MOVE.finditer(text):
        w = m[0].casefold()
        if w in ("more", "less", "additional", "growth", "better", "worse", "cut", "cuts") or \
                m.lastgroup in ("good", "bad") and w.startswith(("benefit", "harm", "damag")):
            continue
        axis, sign = rg._sign(m, "")
        out.append((m.start(), m.end(), (axis, sign), m[0]))
    return out


def _signs(text):
    return [(m.start(), m.end(), ("s", 1 if m["p"] else -1), m[0]) for m in _SIGNED.finditer(text)]


def swapped_polarity(claim, quote):
    claim, quote = _norm(claim), _norm(quote)
    if len(_keys(claim) & _keys(quote)) < 3:
        return ""
    if _NEGS.search(claim) and _NEGS.search(quote):
        hit = _moved_marker(claim, quote, _NEGS)
        if hit:
            return _neg_msg(hit[0], hit[1])
    if _COUPLED.search(claim):
        return ""
    for marks in (_dirs, _signs):
        if len(marks(claim)) < 2:
            continue
        mine = _bind(claim, marks)
        if len(mine) != 2:
            continue
        (ax, s1), (bx, s2) = list(mine)
        if ax != bx or s1 == s2:
            continue
        for s in _windows(quote):
            if _COUPLED.search(s) or marks is _dirs and (
                    rg._NEGWORD.search(rg._MOVE.sub(" ", s)) or rg._NEGWORD.search(rg._MOVE.sub(" ", claim))):
                continue
            theirs = _bind(s, marks)
            hit = _crossed(mine, theirs) if len(theirs) == 2 else None
            if hit:
                return (f"The claim states the opposite direction ('{mine[hit[0]][1]}') from the supporting "
                        f"sentences ('{theirs[hit[1]][1]}').")
    return ""


# ------------------------------------------------------------------ exact transpositions

def _transposed(a, b):
    """The two spans exchanged when ``a`` and ``b`` differ only by that exchange."""
    if len(a) != len(b) or a == b or Counter(a) != Counter(b):
        return None
    i = next(n for n in range(len(a)) if a[n] != b[n])
    j = next(n for n in range(len(a) - 1, -1, -1) if a[n] != b[n]) + 1
    x, y = a[i:j], b[i:j]
    for p in range(1, min(6, len(x))):
        for q in range(1, min(6, len(x) - p)):
            mid = x[p:len(x) - q]
            if mid and x[len(x) - q:] + mid + x[:p] == y:
                return x[:p], x[len(x) - q:], mid
    return None


_SYM = re.compile(r"\b(?:either|neither|both|mix\w*|combin\w*|together|along|alongside|as well as|plus|sum|"
                  r"total|ratio|respectively|each other|one another|mutual\w*|reciprocal\w*|interchang\w*|"
                  r"trade-?off|or)\b", re.I)
_COHORT = re.compile(r"\b(?:group|groups|arm|cohort|participants|patients|subjects|students|workers|households|"
                     r"residents|children|adults|users|farmers|respondents|pupils|employees|mice|rats|"
                     r"population|sample|speakers|learners|consumers|voters|women|men)\b", re.I)


def _kind(span, s):
    t = " ".join(span)
    if _YEAR.fullmatch(t) or t in _MONTHS or _WHEN.fullmatch(t) or re.fullmatch(r"\d{3}0s", t):
        return "date"
    if t in _ORD and re.search(rf"\b{t}[\s-]century", s, re.I):
        return "date"
    if len(span) > 1:
        g = _groups(t)
        return "group" if len(g) == 1 and len(span) <= 3 and not set(span) & _FUNC else ""
    if _NUMBER.fullmatch(t):
        return "number"
    if _dirs(t) or _NEGS.fullmatch(t) or _SIGNED.fullmatch(t) or t in ("high", "low"):
        return "polarity"
    if _DOUBT.fullmatch(t) or t in ("conclusive", "established", "confirmed", "certain", "proven", "known",
                                    "clear", "strong", "weak", "robust", "certainly", "definitely", "undoubtedly", "surely",
                                    "confident", "sure", "conclusively", "demonstrably", "verified"):
        return "hedge"
    if _groups(t):
        return "group"
    return ""


_JOINS = {"and", "but", "while", "whereas", "whilst", "although", "though", "yet", "unlike", "than"}
_FIRM_W = set("conclusive conclusively established confirmed certain certainly proven proved known clear "
              "definitely undoubtedly surely confident sure demonstrated demonstrably verified shown "
              "documented settled".split())
_FIRM = re.compile(r"\b(?:" + "|".join(sorted(_FIRM_W)) + r")\b", re.I)


def _reordered(x, y):
    """Whether each exchanged span carries its own context, as when whole clauses trade places."""
    if len(x) < 2 or len(y) < 2:
        return False
    diff = [(u, v) for u, v in zip(x, y) if u != v] if len(x) == len(y) else None
    if diff is not None and len(diff) > 1:
        return len(x) > 2 or bool(set(x) & _FUNC)
    if diff is None:
        return bool(set(x + y) & _FUNC)
    return False


def _holder(segs, t):
    return [n for n, g in enumerate(segs) if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", g, re.I)]


def transposed(claim, quote):
    """An otherwise identical sentence in which two items exchange places."""
    claim, quote = _norm(claim), _norm(quote)
    a = _toks(claim)
    for s in _sents(quote):
        b = _toks(s)
        hit = _transposed(a, b)
        if not hit:
            continue
        x, y, mid = hit
        tx, ty, gap = " ".join(x), " ".join(y), " ".join(mid)
        if not any(_key(w) for w in mid) and not (_NEGS.search(gap) or _DOUBT.search(gap)):
            continue  # "x and y" for "y and x".
        if _SYM.search(s) or set(x + y) & {"and", "or", "but", "while", "whereas"}:
            continue
        kx, ky = _kind(x, s), _kind(y, s)
        doubt = _DOUBT.search(s)
        if doubt and _FIRM.search(s) and len(x) <= 4 and len(y) <= 4 and \
                any(_DOUBT.fullmatch(w) for w in x + y) and \
                all(any(w in _FIRM_W or _DOUBT.fullmatch(w) for w in z) for z in (x, y)):
            return _hedge_msg(doubt[0])
        if not {kx, ky} & {"date", "number"} and _reordered(x, y):
            continue
        if kx == ky == "date" or {kx, ky} <= {"date", "number"} and (_YEAR.search(s) or _whens(s)):
            if re.search(r"\bbetween\b", s, re.I) and kx == ky == "date":
                continue
            if kx == "number" and ky == "number":
                when = (_YEAR.findall(s) or [w[3] for w in _whens(s)])[0]
                lead = f"The claim gives the year {when}" if _YEAR.fullmatch(when) else \
                    f"The claim conflicts with the source on date. It pairs '{when}'"
                return f"{lead} with '{tx}' where the supporting sentences give '{ty}'."
            return _date_msg(tx, ty) if kx == "date" else _date_msg(ty, tx)
        if kx == ky == "polarity":
            if _COUPLED.search(s):
                continue
            return f"The claim states the opposite direction ('{tx}') from the supporting sentences ('{ty}')."
        if kx == ky == "group" or "group" in (kx, ky) and not {kx, ky} - {"group", ""}:
            if not set(mid) & _JOINS and not (len(mid) > 1 and (_NEGS.search(gap) or _SIGNED.search(gap)
                                                              or _DOUBT.search(gap))):
                continue
            return f"The claim changes the group studied to '{tx}' where the supporting sentences concern '{ty}'."
        if {kx, ky} & {"date", "number"}:
            continue
        # Two plain nouns exchanged across clauses that carry opposed markers.
        for split in (_SEG, _HARD):
            segs = _segments(s, split)
            where, other = _holder(segs, tx), _holder(segs, ty)
            if len(where) != 1 or len(other) != 1 or where == other:
                continue
            g1, g2 = segs[where[0]], segs[other[0]]
            if bool(_NEGS.search(g1)) != bool(_NEGS.search(g2)):
                return _neg_msg(tx, ty)
            for marks in (_dirs, _signs):
                d1, d2 = marks(g1), marks(g2)
                if d1 and d2 and d1[0][2] != d2[0][2] and not _COUPLED.search(s):
                    return (f"The claim states the opposite direction ('{d1[0][3]}') from the supporting "
                            f"sentences ('{d2[0][3]}').")
            h = _DOUBT.search(g1) or _DOUBT.search(g2)
            if h and bool(_DOUBT.search(g1)) != bool(_DOUBT.search(g2)):
                return _hedge_msg(h[0])
            for marks in (_years, _whens):
                y1, y2 = [w[3] for w in marks(g1)], [w[3] for w in marks(g2)]
                if y1 and y2 and y1 != y2:
                    return _date_msg(y1[0], y2[0], f" for '{ty}'")
            if (_groups(g1) and _groups(g2)) or _COHORT.search(g1) and _COHORT.search(g2) or all(
                    re.search(rf"\b(?:in|among|amongst|for)\s+(?:the\s+)?{re.escape(t)}\b", s, re.I)
                    for t in (tx, ty)):
                return (f"The claim changes the group studied to '{tx}' where the supporting sentences "
                        f"concern '{ty}'.")
    return ""


CHECKS = (swapped_dates, swapped_groups, swapped_polarity, moved_hedge, transposed, plain_negation,
          dropped_hedge)


def conflict(claim, quote):
    if not claim or not quote:
        return ""
    for check in CHECKS:
        found = check(claim, quote)
        if found:
            return found
    return ""
