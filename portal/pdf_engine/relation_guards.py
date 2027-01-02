"""Relation-level checks between a cited claim and its supporting sentences.

Each sentence is read as a few relations: who causes what, which side of a comparison is higher,
which group a result concerns, how sure the source is, which way a quantity moves and whether a
statement is affirmed. Synonyms share one concept, so a paraphrase is compared with its source.
A finding needs both sides to state the same relation incompatibly; silence is left to the judge.
"""

import re
from functools import lru_cache

from portal.claim_checks import _STOP, sentences

_CITE = re.compile(r"(?<!\s)\s*\[\d+(?:\s*,\s*\d+)*\]")

# ------------------------------------------------------------------ vocabulary

_GROUPS = """
cost price expense expenditure spending costly expensive
usage use consumption utilisation utilization
output yield production productivity produce
death mortality fatality fatalities die dying
speed velocity pace
income earning wage salary revenue
student pupil learner schoolchild
teacher educator instructor
child kid youngster juvenile
elderly older aged senior geriatric
worker employee labourer laborer staff workforce personnel
firm company enterprise business corporation
doctor physician clinician
patient sufferer
drug medication medicine medicament pharmaceutical
illness disease sickness ailment disorder
car automobile vehicle
purchase buy buying bought
begin start commence initiate onset
end finish terminate
make create generate produce produce manufacture fabricate synthesise synthesize
need require necessity requirement demand
help aid assist facilitate
show demonstrate reveal indicate display exhibit
find discover identify detect observe
keep maintain retain preserve sustain
remove eliminate eradicate clear strip
get obtain acquire gain receive attain
build construct assemble
choose select pick
allow permit enable let
stop halt cease
harm damage injure injury hurt impair
store storage retain hold
move transport carry convey transfer transmit
absorb uptake assimilate
release emit discharge liberate
contain include comprise hold
change alter modify vary shift adjust
affect influence impact
depend rely reliance
occur happen arise
exist presence present
solve resolve remedy
measure gauge quantify
test examine evaluate assess investigate
predict forecast anticipate
protect shield safeguard guard
support sustain underpin
soil earth ground
crop harvest
farm farmer agricultural agriculture agrarian
water aqueous
heat thermal warmth
cold chill
air atmosphere atmospheric
rain rainfall precipitation
delay latency lag
error mistake fault
failure breakdown malfunction
accuracy precision correctness
memory recall retention remembrance
learning acquisition
teaching instruction tuition pedagogy
knowledge understanding comprehension
attention focus
anxiety worry
tiredness fatigue exhaustion
weight mass
size dimension magnitude
amount quantity volume
number count
share proportion fraction percentage
likelihood probability chance odds
risk hazard danger peril
pollution contamination pollutant contaminant
waste refuse garbage rubbish
emission discharge
energy power
electricity electric electrical
building structure edifice
road highway roadway
house home dwelling residence household
city town urban municipal
village rural countryside
country nation state
government authorities state
law legislation statute act regulation
tax levy tariff duty
job employment occupation work
poverty deprivation
wealth affluence prosperity
money funds cash finance financial monetary
currency currencies forex
trade commerce commercial
market marketplace
algorithm method technique approach procedure
computer computing computational machine
data information
network networking
user customer client consumer
software program application
attack intrusion breach
security safety protection
strength robustness durability
resistance resistivity
load burden
pressure stress strain
flow stream
rate pace frequency
time duration period
area region zone territory
people person individual human population inhabitant resident citizen
woman women female
man men male
infant baby babies newborn neonate neonatal
adolescent teenager teen teenage youth
mouse mice murine
rat rodent
dog canine
cow cattle bovine
pig swine porcine
bird avian
bacteria bacterial bacterium microbe microbial
virus viral
plant vegetation flora
tree forest woodland
sea ocean marine maritime
river fluvial stream
smoke smoking tobacco cigarette
alcohol drinking
exercise workout training
diet nutrition nutritional food
obesity overweight
cancer tumour tumor malignancy neoplasm
heart cardiac
kidney renal
liver hepatic
lung pulmonary
brain cerebral neural
blood serum plasma
sugar glucose
salt sodium salinity
""".strip().splitlines()


def _stem(w):
    w = w.replace("isation", "ization").replace("ise", "ize") if len(w) > 6 else w
    w = w.replace("our", "or") if w.endswith(("our", "ours")) and len(w) > 5 else w
    for end, keep in (("ational", 4), ("ization", 4), ("iveness", 4), ("fulness", 4), ("ations", 4),
                      ("ation", 4), ("ments", 4), ("ment", 4), ("ness", 4), ("ities", 4), ("ity", 5),
                      ("ings", 3), ("ing", 3), ("ies", 3), ("ied", 3), ("ers", 4), ("ed", 3), ("es", 3),
                      ("ly", 4), ("s", 3), ("al", 5), ("ive", 4), ("e", 3)):
        if w.endswith(end) and len(w) - len(end) >= keep:
            if end == "s" and w.endswith(("ss", "us", "is")):
                break
            w = w[:-len(end)]
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls":
        w = w[:-1]
    return w[:6]


_SYN = {}
for _line in _GROUPS:
    _ws = _line.split()
    for _w in _ws:
        _SYN.setdefault(_w, _ws[0])
        _SYN.setdefault(_stem(_w), _ws[0])

_WEAK = set("""level rate rates amount number overall total significant significantly substantial substantially
marked markedly value values effect effects average mean further greatly great slight slightly notable notably
considerable considerably study studies result results system process based high low associated related
observed reported found show shown shows lead leads led cause causes caused also both such more most that this
these their there which have has had been were was with from into before after how when they them then than
thus therefore however while whereas because since about above below between through during within without
research researchers researcher author authors paper article finding findings evidence analysis report reports
according suggest suggests suggested indicate indicates indicated demonstrate demonstrates demonstrated reveal
reveals revealed conclude concluded concludes note noted notes state stated states argue argued explain
explained explains highlight highlights highlighted one two three several many much some any each every other
another same very well often usually generally typically mainly primarily largely particularly especially
approximately around nearly almost relatively comparatively somewhat highly strongly moderately new novel
proposed given present current recent recently various different certain specific particular major main key
important relevant possible potential potentially likely may might could would should will can must shall
does did doing done being its itself itself whose whom what where why whether either neither nor not never
only just even still yet too per via upon onto among amongst across along toward towards against under over
using used use make makes made making take takes took taken give gives gave given get gets got become becomes
became remain remains remained seem seems seemed appear appears appeared tend tends tended able way ways
thing things kind type types form forms part parts case cases factor factors aspect aspects role roles
increase increases increased increasing decrease decreases decreased decreasing reduce reduces reduced
reducing reduction rise rises rising rose risen fall falls falling fell fallen drop drops dropped grow grows
growing grew grown growth raise raises raised raising lower lowers lowered lowering higher greater larger
smaller fewer less better worse improve improves improved improving improvement enhance enhances enhanced
enhancing decline declines declined declining""".split())


def concept(word):
    w = word.casefold().strip("'’-")
    if w.endswith(("'s", "’s")):
        w = w[:-2]
    if w in ("use", "usage", "using") and w != "using":
        return "usage"
    if len(w) < 2 or w in _STOP or w in _WEAK:
        return ""
    if len(w) == 2 and not word.isupper():
        return ""
    s = _stem(w)
    return _SYN.get(w) or _SYN.get(s) or s


_WORD = re.compile(r"[A-Za-z][A-Za-z'’]*")


def concepts(text):
    return [c for c in (concept(w) for w in _WORD.findall(text)) if c]


@lru_cache(maxsize=4096)
def _set(text):
    return frozenset(concepts(text))


def _clean(text):
    text = _CITE.sub("", str(text or ""))
    text = text.replace("’", "'").replace("‐", "-").replace("‑", "-")
    return re.sub(r"\s*\((?:[A-Z][A-Za-z0-9-]{1,9})\)", "", " ".join(text.split()))


def _same(a, b, need=0.5):
    shared = a & b
    return bool(shared) and len(shared) / min(len(a), len(b)) >= need


def _distinct(a, b):
    """Each side names something of its own."""
    return bool(a - b) and bool(b - a)


_NEGWORD = re.compile(r"\b(?:not|no|never|neither|nor|none|nothing|nobody|cannot|without|hardly|rarely|seldom|"
                      r"barely|scarcely|fail(?:s|ed|ing|ure)?|lack(?:s|ed|ing)?|absen(?:t|ce)|unable|unlikely|"
                      r"incapable|impossible|insufficient|inadequate|negligible|little|few|minimal|free|"
                      r"independent(?:ly)?|regardless|irrespective|unaffected|unchanged|unaltered|insignificant|"
                      r"non-?significant|ineffective|ineffectual|inefficient|insensitive|inactive|inconsistent|"
                      r"inconclusive|unrelated|unassociated|unresponsive|unsuccessful|unnecessary|unavailable|"
                      r"unsupported|undetect\w*|unobserved|unproven|unclear|unknown|immune|exempt|devoid|"
                      r"zero|nil|null|avoid\w*|prevent\w*|exclud\w*|ignor\w*|resist\w*|omit\w*|den(?:y|ies|ied)|"
                      r"reject\w*|refut\w*|disprov\w*|contradict\w*|contrary|myth|misconception|mistaken\w*|"
                      r"falsely|wrongly|erroneous\w*|instead|rather|except|unless|whether)\b|n't|\bnon-|\banti-",
                      re.I)
_HYPO = re.compile(r"\b(?:whether|if|unless|until|why|question\w*|assum\w*|hypothes\w*|suppos\w*|belie\w*|"
                   r"myth|misconception|contrary|although|though|despite|expect\w*|would|should|ought|must|"
                   r"claim(?:s|ed)? that|argu\w*|alleg\w*|purport\w*|ostensibl\w*|supposedly|once thought|"
                   r"previously|traditionally|conventional wisdom|aim\w*|seek\w*|sought|attempt\w*|tr(?:y|ies|ied)|"
                   r"investigat\w*|examin\w*|test(?:s|ed|ing)?|evaluat\w*|assess\w*|explor\w*|determin\w*|"
                   r"to ensure|ensur\w*|so that|in order)\b", re.I)
_CONTRAST = re.compile(r"\b(?:but|however|whereas|while|whilst|although|though|yet|unlike|conversely|"
                       r"in contrast|by contrast|on the other hand|instead|rather than|except)\b", re.I)
_SPLIT = re.compile(r"[;:]|—|\s-\s|\(|\)|,\s*(?=(?:and|but|or|while|whereas|which|who|where|when|so|thus|"
                    r"thereby|hence|although|though|because|since|suggesting|indicating|showing|leading|"
                    r"resulting|causing|making|allowing|enabling|with|as|yet)\b)|"
                    r"\b(?:while|whilst|whereas|but|although|though|however|yet|thereby|thus|hence|therefore|"
                    r"which|who|whom|whose|where|whereas)\b", re.I)
_REPORT = re.compile(r"^.*?\b(?:found|find|finds|show(?:s|ed|n)?|showing|suggest(?:s|ed|ing)?|indicat\w*|"
                     r"demonstrat\w*|reveal\w*|report(?:s|ed|ing)?|conclud\w*|observ\w*|not(?:e|es|ed|ing)|"
                     r"stat(?:e|es|ed|ing)|argu\w*|establish\w*|confirm\w*|prov(?:e|es|ed|en)|evidence|"
                     r"highlight\w*|explain\w*|known|clear|likely|possible|plausible|believed|thought|"
                     r"hypothesi[sz]\w*|estimat\w*|document\w*|emphasi[sz]\w*|stress\w*|impl(?:y|ies|ied)|"
                     r"mean(?:s|t)?|meaning|ensure\w*)\s+that\s+", re.I)


def _clauses(text):
    out = []
    for s in sentences(text) or [text]:
        for c in _SPLIT.split(s):
            c = (c or "").strip(" ,.")
            if c:
                out.append(c)
    return out


def _core(clause):
    """The clause without its reporting frame and leading adjunct."""
    c = _REPORT.sub("", clause, count=1)
    m = re.match(r"([^,]{3,120}),\s+(.{12,})$", c)
    if m and re.match(r"(?:in|on|at|for|among|amongst|across|during|after|before|under|over|with|by|according|"
                      r"compared|relative|as|when|following|given|based|using|within|between|from|through|"
                      r"moreover|furthermore|additionally|overall|consequently|specifically|notably|importantly|"
                      r"similarly|conversely|finally|first|second|indeed|here|together|collectively|"
                      r"interestingly|surprisingly|generally|typically|historically|currently|recently|"
                      r"\w+ly)\b", m[1], re.I):
        c = m[2]
    return c


_PREP = re.compile(r"\b(?:by|through|via|due|with|from|after|before|during|under|across|among|amongst|between|"
                   r"over|for|as|along|using|following|because|when|to|at|on|and|or|than|that|into|within|"
                   r"without|despite|compared|relative|versus|owing|resulting|leading|causing|allowing|"
                   r"helping|making|thereby|in order|so|if|while|is|are|was|were|has|have|had|can|may|"
                   r"could|will|would|in)\b|,", re.I)
_AUXW = r"(?:is|are|was|were|be|been|being|has|have|had|can|could|may|might|will|would|should|must|do|does|did)"


def _np(text, limit=5):
    """The noun phrase that opens ``text``, keeping one 'of' complement."""
    t = re.sub(r"^\s*(?:(?:\w+ly|further|also|both|even|much|far|slightly|somewhat)\s+)*", "", text)
    t = re.sub(r"^(?:(?:in|of|on|to|with|for|at|from|by|upon|into|against|towards?|about)\s+)", "", t, flags=re.I)
    t = re.sub(r"^(?:(?:the|a|an)\s+)?(?:surge|rise|fall|drop|increase|decrease|decline|reduction|growth|spike)"
               r"\s+(?:in|of)\s+", "", t, flags=re.I)
    t = re.sub(r"^((?:the|a|an)\s+)?(?:(?:overall|total|average|mean|relative|absolute)\s+)?"
               r"(?:levels?|rates?|amounts?|number|degree|extent|magnitude|risk|likelihood|probability|chances?|"
               r"incidence|prevalence|occurrence|frequency|effects?|impacts?|influence|presence|use|adoption|"
               r"introduction|implementation|application|installation|exposure|concentration|quantity|"
               r"proportion|share|severity|intensity|onset|development|formation|spread)\s+(?:of|to)\s+",
               "", t, flags=re.I)
    return _PREP.split(t, maxsplit=1)[0].strip()


def _subj(text):
    """The noun phrase that closes ``text`` before a verb."""
    t = re.split(r"\b(?:that|because|since|when|and|or|as|if|so)\b|,", text, flags=re.I)[-1]
    t = re.sub(rf"(?:\s*\b(?:{_AUXW}|not|also|often|then|thus|further|still|even|both|\w+ly|tends? to|"
               r"tended to|helps? to|helped to|seems? to|appears? to|is known to|are known to|known to|"
               r"found to|shown to|seen to|observed to|reported to|likely to|able to|to)\b)+\s*$", "", t,
               flags=re.I)
    t = re.sub(r"^\s*(?:the\s+|a\s+|an\s+)?(?:(?:higher|lower|increased|decreased|greater|reduced|elevated|"
               r"high|low|more|less|excessive)\s+)?(?:levels?|rates?|amounts?|presence|"
               r"use|adoption|introduction|implementation|application|installation|exposure|installing|"
               r"using|adopting|introducing|implementing|applying|adding)\s+(?:of\s+|to\s+)?", "", t, flags=re.I)
    return " ".join(t.split()[-7:])


# ------------------------------------------------------------------ direction

_UPV = (r"increas(?:e|es|ed|ing)|rais(?:e|es|ed|ing)|rose|ris(?:e|es|en|ing)|grew|grow(?:s|n|ing)?|growth|"
        r"elevat(?:e|es|ed|ing|ion)|amplif(?:y|ies|ied|ying)|boost(?:s|ed|ing)?|escalat(?:e|es|ed|ing|ion)|"
        r"augment(?:s|ed|ing)?|maximi[sz](?:e|es|ed|ing)|climb(?:s|ed|ing)?|surg(?:e|es|ed|ing)|"
        r"soar(?:s|ed|ing)?|jump(?:s|ed|ing)?|spik(?:e|es|ed)|doubl(?:e|es|ed|ing)|tripl(?:e|es|ed|ing)|"
        r"expand(?:s|ed|ing)?|expansion|intensif(?:y|ies|ied|ying)|height(?:en|ens|ened|ening)|"
        r"uplift(?:s|ed)?|multipl(?:y|ies|ied)|accumulat(?:e|es|ed|ing)|upregulat(?:e|es|ed|ing)|"
        r"up-regulat(?:e|es|ed|ing)|prolong(?:s|ed|ing)?|lengthen(?:s|ed|ing)?|widen(?:s|ed|ing)?|"
        r"accelerat(?:e|es|ed|ing)|stimulat(?:e|es|ed|ing)|promot(?:e|es|ed|ing)|"
        r"strengthen(?:s|ed|ing)?|aggravat(?:e|es|ed|ing)|exacerbat(?:e|es|ed|ing)|"
        r"higher|greater|larger|bigger|more|additional|upward|gain(?:s)? in|uptick|upsurge|upturn")
_DOWNV = (r"decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing|tion|tions)|lower(?:s|ed|ing)?|fell|fall(?:s|en|ing)?|"
          r"declin(?:e|es|ed|ing)|drop(?:s|ped|ping)?|diminish(?:es|ed|ing)?|shrank|shrunk|shrink(?:s|ing|age)?|"
          r"lessen(?:s|ed|ing)?|minimi[sz](?:e|es|ed|ing)|curtail(?:s|ed|ing|ment)?|cut(?:s|ting)?|"
          r"slash(?:es|ed|ing)?|trim(?:s|med|ming)?|halv(?:e|es|ed|ing)|plummet(?:s|ed|ing)?|plung(?:e|es|ed|ing)|"
          r"dip(?:s|ped|ping)?|slump(?:s|ed|ing)?|dwindl(?:e|es|ed|ing)|wan(?:e|es|ed|ing)|subsid(?:e|es|ed|ing)|"
          r"abat(?:e|es|ed|ing|ement)|curb(?:s|ed|ing)?|suppress(?:es|ed|ing|ion)?|inhibit(?:s|ed|ing|ion)?|"
          r"attenuat(?:e|es|ed|ing|ion)|mitigat(?:e|es|ed|ing|ion)|alleviat(?:e|es|ed|ing|ion)|"
          r"reliev(?:e|es|ed|ing)|eas(?:e|es|ed|ing)|depress(?:es|ed|ing)?|downregulat(?:e|es|ed|ing)|"
          r"down-regulat(?:e|es|ed|ing)|dampen(?:s|ed|ing)?|damp(?:s|ed)?|shorten(?:s|ed|ing)?|"
          r"narrow(?:s|ed|ing)|decelerat(?:e|es|ed|ing)|slow(?:s|ed|ing)|weaken(?:s|ed|ing)?|"
          r"erod(?:e|es|ed|ing)|deplet(?:e|es|ed|ing|ion)|shrinking|contract(?:ed|ing)|"
          r"smaller|fewer|less|downward|downturn|loss of")
_GOODV = (r"improv(?:e|es|ed|ing|ement|ements)|enhanc(?:e|es|ed|ing|ement)|better|benefit(?:s|ed|ted|ing|ting)?|"
          r"ameliorat(?:e|es|ed|ing)|bolster(?:s|ed|ing)?|foster(?:s|ed|ing)?")
_BADV = (r"worsen(?:s|ed|ing)?|worse|deteriorat(?:e|es|ed|ing|ion)|degrad(?:e|es|ed|ing|ation)|"
         r"impair(?:s|ed|ing|ment)?|undermin(?:e|es|ed|ing)|harm(?:s|ed|ing)?|damag(?:e|es|ed|ing)|"
         r"hinder(?:s|ed|ing)?|hamper(?:s|ed|ing)?|imped(?:e|es|ed|ing)|hurt(?:s|ing)?|compromis(?:e|es|ed|ing)|"
         r"jeopardi[sz](?:e|es|ed|ing)|disrupt(?:s|ed|ing)?|stunt(?:s|ed|ing)?")
_MOVE = re.compile(rf"(?<![\w-])(?:(?P<up>{_UPV})|(?P<down>{_DOWNV})|(?P<good>{_GOODV})|(?P<bad>{_BADV}))(?![\w-])",
                   re.I)
_INTRANS = set("""rose rise rises risen rising grew grow grows grown growing growth fell fall falls fallen falling
climb climbs climbed climbing surge surges surged surging soar soars soared soaring jump jumps jumped jumping
spike spikes spiked plummet plummets plummeted plummeting plunge plunges plunged plunging dip dips dipped
dipping slump slumps slumped slumping dwindle dwindles dwindled dwindling wane wanes waned waning subside
subsides subsided subsiding deteriorate deteriorates deteriorated deteriorating deterioration decline declines
declined declining contract contracted contracting uptick upsurge upturn downturn""".split())
_ADJ = {"higher", "greater", "larger", "bigger", "more", "additional", "smaller", "fewer", "less", "better",
        "worse", "upward", "downward", "lower"}
# Nouns for which "improve" means less.
_HARMFUL = re.compile(r"\b(?:congestion|traffic|delay|latency|error|cost|pollution|emission|pain|symptom|"
                      r"anxiety|depression|stress|inflation|unemployment|poverty|inequality|deficit|debt|"
                      r"disease|illness|infection|inflammation|hypertension|obesity|mortality|risk|waste|"
                      r"noise|defect|fatigue|crime|corrosion|wear|leak|loss|problem|issue|deficit|shortage|"
                      r"insomnia|asthma|diabetes|hypertension|headache|nausea|bleeding|swelling|damage|"
                      r"vulnerab|bottleneck|overhead|consumption|turbidity|drought|erosion|scarcity|"
                      r"disparit|gap|imbalance|instability|volatility|friction|drag|interference|bias|"
                      r"overfitting|burden|suffering|distress|loneliness|addiction|dependence|severity|risk)", re.I)
# Nouns whose rise is plainly good, so "improve" and "increase" agree.
_BENIGN = re.compile(r"\b(?:efficien|accura|perform|productiv|yield|output|qualit|strength|stabilit|reliab|"
                     r"throughput|speed|capacit|durab|resilien|safety|securit|health|well-?being|welfare|"
                     r"satisf|motivat|engag|achiev|score|grade|skill|knowledge|learn|literac|memory|cognit|"
                     r"retention|recall|attention|fertil|biodiver|diversit|profit|income|earning|revenue|"
                     r"access|coverage|transparen|trust|confiden|complian|adheren|survival|longevity|lifespan|"
                     r"fitness|mobilit|flexib|robust|precision|sensitiv|selectiv|conductiv|solubil|availab|"
                     r"uptake|absorption|recovery|employment|growth|competitiv|cooperat|cohesion|comfort|"
                     r"clarity|visibil|readab|usab|scalab|immun|resistance|tolerance|efficacy|effectiveness|"
                     r"success|attendance|enrol|participation|awareness|understanding|comprehension|fluency)",
                     re.I)
_INVERT = re.compile(r"\b(?:lack|absence|loss|removal|reduction|decrease|decline|drop|fall|shortage|scarcity|"
                     r"deficiency|deprivation|deficit|cessation|withdrawal|discontinuation|elimination|abolition|"
                     r"repeal|abandonment|termination|suspension|closure|ban|prohibition|restriction|limitation|"
                     r"avoidance|prevention|inhibition|suppression|blocking|blockade|depletion|insufficiency|"
                     r"inadequacy|failure|neglect|delay|end|ending|stopping|quitting|cutting|limiting|"
                     r"removing|eliminating|avoiding|preventing|restricting|reducing|lowering|decreasing|"
                     r"curbing|controlling|managing|treating|combating|tackling|fighting|replacing|disabling|"
                     r"deactivating|withdrawing|abandoning|abolishing|banning|lifting|relaxing|easing|"
                     r"tightening|overcoming|skipping|missing|resisting|protecting|protection|resistance|"
                     r"control|management|treatment|mitigation|relief|correction|reversal|low|lower|poor|"
                     r"poorly|weak|weaker|inadequate|insufficient|limited|scarce|few|fewer|less|little|"
                     r"minimal|reduced|decreased|diminished|impaired|denatured|inactive|untreated|"
                     r"uncontrolled|unprotected|unmanaged|unvaccinated|untrained|unregulated|non-?\w+|"
                     r"anti-?\w*|counter\w*|de-?\w*(?:regulation|forestation|activation|escalation)|"
                     r"without|no|not|never|neither|nor|cannot|free|instead|rather|unlike|offset\w*|"
                     r"compensat\w*|counteract\w*|invers\w*|opposit\w*|revers\w*|against|despit\w*)\b|n't",
                     re.I)
_OPPOSITES = [p.split("/") for p in """high/low higher/lower hot/cold heating/cooling warming/cooling warm/cool
increase/decrease expansionary/contractionary expansion/contraction tightening/easing tight/loose
appreciation/depreciation strong/weak stronger/weaker long/short large/small larger/smaller big/small
wet/dry day/night daytime/nighttime summer/winter early/late before/after above/below more/less
open/closed opening/closing public/private urban/rural rich/poor young/old younger/older import/export
imports/exports supply/demand buying/selling buy/sell addition/removal adding/removing presence/absence
activation/inhibition activator/inhibitor activators/inhibitors agonist/antagonist surplus/deficit
boom/recession inflation/deflation oxidation/reduction acidic/alkaline acid/base aerobic/anaerobic
endothermic/exothermic charging/discharging loading/unloading entry/exit immigration/emigration
centralisation/decentralisation centralization/decentralization regulation/deregulation
liberalisation/protectionism competition/monopoly abundance/scarcity excess/deficit gain/loss
rise/fall growth/decline success/failure acceptance/rejection inclusion/exclusion online/offline
upstream/downstream internal/external domestic/foreign maximum/minimum positive/negative
afforestation/deforestation reforestation/deforestation construction/destruction synthesis/degradation
absorption/emission adsorption/desorption inhalation/exhalation systole/diastole flexion/extension
sympathetic/parasympathetic anabolic/catabolic obesity/underweight overuse/underuse""".split()]
_OPP = {}
for _a, _b in _OPPOSITES:
    _OPP.setdefault(_a, set()).add(_b)
    _OPP.setdefault(_b, set()).add(_a)


def _opposed(a, b):
    wa, wb = (set(re.findall(r"[a-z]+", t.casefold())) for t in (a, b))
    for w in wa - wb:
        if _OPP.get(w, set()) & (wb - wa):
            return True
    for x, y in ((wa, wb), (wb, wa)):
        for w in x - y:
            m = re.match(r"(?:in|im|un|dis|de|ir|il|non|a|anti|counter|mal|under|over|hyper|hypo)([a-z]{4,})", w)
            if m and any(v[:5] == m[1][:5] for v in y):
                return True
    return False


def _sign(m, target):
    """(axis, sign) of a movement word applied to ``target``."""
    kind = m.lastgroup
    if kind in ("up", "down"):
        return "q", 1 if kind == "up" else -1
    s = 1 if kind == "good" else -1
    return "v", s


def _compatible(a, b):
    """+1 same, -1 opposite, 0 incomparable for two movements of one target."""
    (ax, s, t), (bx, r, u) = a, b
    if ax == bx:
        return 1 if s == r else -1
    both = f"{t} {u}"
    if _HARMFUL.search(both) or not _BENIGN.search(both):
        return 0
    return 1 if s == r else -1


@lru_cache(maxsize=2048)
def _moves(text):
    out = []
    for n, clause in enumerate(_clauses(text)):
        hits = list(_MOVE.finditer(clause))
        hits = [h for j, h in enumerate(hits) if not (
            h[0].casefold() in ("growth", "decline", "expansion", "reduction", "elevation", "deterioration",
                                "degradation", "improvement", "impairment", "depletion", "inhibition",
                                "suppression")
            and not re.match(r"\s*(?:in|of)\b", clause[h.end():], re.I)
            and (j and not clause[hits[j - 1].end():h.start()].count(",")
                 and len(clause[hits[j - 1].end():h.start()].split()) <= 3
                 or j + 1 < len(hits) and not clause[h.end():hits[j + 1].start()].strip()))]
        for i, m in enumerate(hits):
            word = m[0].casefold()
            before = clause[hits[i - 1].end() if i else 0:m.start()]
            after = clause[m.end():hits[i + 1].start() if i + 1 < len(hits) else len(clause)]
            if re.match(r"\s+(?:than|or less|or fewer)\b", after) and word in _ADJ:
                continue
            if word in ("more", "less", "better", "worse", "additional") and not re.match(r"\s+[a-z]", after):
                if not re.search(r"\b(?:is|are|was|were|became|become|becomes|got|get|gets)\s+$", before):
                    continue
            if word in ("damage", "benefit", "benefits", "harm", "compromise", "ease", "cut", "cuts", "trim",
                        "advance", "advanced", "advances", "double", "multiple", "saving", "savings", "slow",
                        "damp", "relief") and re.search(r"\b(?:the|a|an|of|its|their|this|such|no|any|"
                                                        r"\w+al|\w+ic|severe|major|cost)\s+$", before, re.I):
                continue
            if word in ("advanced", "improved", "enhanced", "optimised", "optimized", "extended", "expanded",
                        "damaged", "degraded", "impaired", "compromised", "elevated", "increased", "reduced",
                        "decreased", "lowered", "prolonged", "shortened", "weakened", "depleted") \
                    and re.search(r"\b(?:an?|the|of|with|for|using|to|on|in|by|from|its|their)\s+$", before, re.I) \
                    and m.lastgroup in ("good", "bad"):
                continue
            noun = re.match(r"\s*(?:(?:of\s+)?(?:up to\s+|about\s+|by\s+)?[\d.,]+\s*%?\s*)?(?:in|of)\b", after, re.I)
            tail = after[noun.end():] if noun else after
            tail = re.sub(r"^\s*(?:in|of)\s+", "", tail) if word.endswith((" in", " of")) else tail
            obj_t = _np(tail)
            subj_t = _subj(before)
            obj, subj = _set(obj_t), _set(subj_t)
            passive = re.search(r"\b(?:is|are|was|were|be|been|being|has|have|had|get|gets|got|became|"
                                r"become|becomes)\s+(?:\w+ly\s+)?$", before, re.I)
            if word in ("growth", "decline", "expansion", "reduction", "elevation", "deterioration",
                        "degradation", "improvement", "impairment", "depletion", "inhibition", "suppression") \
                    and not noun and (i or hits[i + 1:] and not re.match(r"\s*(?:in|of)\b", after)):
                continue  # "tumour growth fell"
            if noun and obj:
                target, tt, cause, ct = obj, obj_t, subj, subj_t
            elif (passive and not (word in _ADJ and obj and word not in ("better", "worse"))) \
                    or word in _INTRANS or not obj:
                target, tt = subj, subj_t
                agent = re.search(r"\b(?:by|with|under|following|after|due to|because of|from|through)\s+(.+)",
                                  after, re.I)
                ct = _np(agent[1]) if agent else ""
                cause = _set(ct)
            else:
                target, tt, cause, ct = obj, obj_t, subj, subj_t
            if not target and out and out[-1]["n"] == n and not obj and re.search(r"\b(?:and|or)\s*$", before):
                target, tt = out[-1]["t"], out[-1]["tt"]  # "X drops when heated and climbs when cooled"
            if not target:
                continue
            axis, s = _sign(m, tt)
            lead = not i and len(hits) > 1 and not subj and (word.endswith("ing") or word in _ADJ or bool(noun)
                                                              or word.endswith("ed")) \
                and not re.search(r"\d\s*%\s*$", before) and not re.search(r",\s*(?:and\s+)?$", after)
            out.append(dict(axis=axis, s=s, word=m[0], t=target, tt=tt, c=cause, ct=ct, n=n, clause=clause,
                            lead=lead, before=before, after=after, kind=m.lastgroup))
    return tuple(out)


def _mv(m):
    return m["axis"], m["s"], m["tt"]


_HEADLESS = {"level", "rate", "value", "amount", "level", "number", "degree", "extent", "overall"}


def _head(phrase):
    p = re.split(r"\bof\b", phrase)[0]
    cs = concepts(p)
    return cs[-1] if cs else ""


def _same_target(a, b):
    x, y = a["t"], b["t"]
    if not _same(x, y):
        return False
    if _opposed(a["tt"], b["tt"]):
        return False
    hx, hy = _head(a["tt"]), _head(b["tt"])
    if hx and hy and hx != hy and hx not in y and hy not in x:
        return False
    return True


_TARGET_OK = re.compile(r"\b(?:delay|resistance|protection|control|management|treatment|relief|end|deficit|"
                        r"shortage|deficiency|failure|loss|restriction|limitation|mitigation|prevention)\b", re.I)


def _twisted(m):
    head, tail = " ".join(m["before"].split()[-6:]), " ".join(m["after"].split()[:6])
    # "reduces resistance", "delay fell": an inverting word that is the target itself inverts nothing.
    if m["tt"] and m["tt"] in m["after"]:
        tail = _TARGET_OK.sub(" ", tail)
    elif m["tt"] and m["tt"] in m["before"]:
        head = _TARGET_OK.sub(" ", head)
    near = head + " " + tail
    return bool(_INVERT.search(near)) or bool(_NEGWORD.search(" ".join(m["before"].split()[-4:])))


_PCT = r"(\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)"


def _figure(m):
    """The percentage attached to a movement."""
    f = re.search(r"\b(?:by|of)\s+(?:(?:up to|about|around|approximately|nearly|almost|roughly|over|some|"
                  r"an? average of|an?)\s+)*" + _PCT, " ".join(m["after"].split()[:8]), re.I) \
        or re.search(_PCT + r"\s*(?:\w+\s+)?$", m["before"], re.I)
    return f[1] if f else ""


def _context_differs(a, b):
    """The two statements hold under different conditions."""
    def cond(t):
        return " ".join(re.findall(r"\b(?:in|at|on|for|among|during|under|across|within|above|below|beyond|"
                                   r"when|if|after|before|over|between|down|along|with)\s+((?:[\w-]+\s*){1,4})",
                                   t, re.I))
    x, y = cond(a), cond(b)
    if _opposed(x, y) or _opposed(a, b):
        return True
    return False


def _other_cause(a, b, claim, quote):
    x, y = a["c"] - a["t"], b["c"] - b["t"]
    if _opposed(a["ct"], b["ct"]):
        return True
    if not x or not y:
        return False
    if x & y:
        return _distinct(x, y) and max(len(x), len(y)) <= 3
    return not (x & _set(quote) or y & _set(claim))


def restated(claim, quote):
    """Whether opposite verbs restate one relation: a converse, or 'reduced growth' as 'growth fell'."""
    if converse(claim, quote) or converse_comparison(claim, quote):
        return True
    if not re.search(r"\bgrowth\b", f"{claim} {quote}", re.I):
        return False
    mine, theirs = _moves(_clean(claim)), _moves(_clean(quote))
    pairs = [_compatible(_mv(a), _mv(b)) for a in mine for b in theirs if a["t"] & b["t"]]
    return 1 in pairs and -1 not in pairs


def converse(claim, quote):
    """Whether two linked quantities both flip, as in 'A rises when B falls' and 'A falls when B rises'."""
    mine, theirs = _moves(_clean(claim)), _moves(_clean(quote))
    flips = [a for a in mine if any(_same_target(a, b) and _compatible(_mv(a), _mv(b)) == -1 for b in theirs)]
    return any(_converse(a, mine) for a in flips) and len({frozenset(a["t"]) for a in flips}) >= 2


def reversed_direction(claim, quote):
    if converse_comparison(claim, quote):
        return ""
    claim, quote = _clean(claim), _clean(quote)
    mine, theirs = _moves(claim), _moves(quote)
    if not mine or not theirs:
        return _correlation(claim, quote)
    thin = len(_set(claim) & _set(quote)) < 2
    if thin and not (_set(claim) & _set(quote) and re.search(_PCT, claim, re.I)):
        return ""
    for a in mine:
        if _twisted(a) or a["lead"]:
            continue
        for b in theirs:
            if b["lead"] or not _same_target(a, b) or _compatible(_mv(a), _mv(b)) != -1 or _twisted(b):
                continue
            if any(o is not b and o["t"] & a["t"] and _compatible(_mv(a), _mv(o)) >= 0 for o in theirs):
                continue
            if any(o is not a and o["t"] & b["t"] and _compatible(_mv(b), _mv(o)) >= 0 for o in mine):
                continue
            if a["c"] & b["t"] or b["c"] & a["t"]:
                continue
            # A converse statement flips both the driver and the outcome.
            la = [o for o in mine if o["lead"] and o["n"] == a["n"]]
            lb = [o for o in theirs if o["lead"] and o["n"] == b["n"]]
            if bool(la) != bool(lb) or any(_compatible(_mv(x), _mv(y)) != 1 for x in la for y in lb):
                continue
            fig = _figure(a)
            anchored = fig and fig == _figure(b) and a["axis"] == b["axis"] \
                and sum(_figure(o) == fig for o in theirs) == 1 and sum(_figure(o) == fig for o in mine) == 1
            if anchored and not _opposed(a["ct"], b["ct"]):
                return (f"The claim states the opposite direction ('{a['word']}') from the supporting sentences "
                        f"('{b['word']}').")
            if thin:
                continue
            if _other_cause(a, b, claim, quote) or _context_differs(a["clause"], b["clause"]):
                continue
            if _swapped_sides(a, b, claim, quote):
                continue
            if _other_condition(a, b):
                continue
            if _converse(a, mine) or _converse(b, theirs):
                pairs = [(x, y) for x in mine for y in theirs if x is not a and y is not b and _same_target(x, y)]
                if not pairs or any(_compatible(_mv(x), _mv(y)) != 1 for x, y in pairs):
                    continue
            if _pronoun_same(a, quote) or _pronoun_same(b, claim):
                continue
            if _elsewhere_same(a, b, quote) or _elsewhere_same(b, a, claim):
                continue
            return (f"The claim states the opposite direction ('{a['word']}') from the supporting sentences "
                    f"('{b['word']}').")
    return _correlation(claim, quote)


def _swapped_sides(a, b, claim, quote):
    """'A has more X than B' restated as 'B has less X than A'."""
    return any(_cmp_sign(f, p, g, q) and s != r and _same(x, w) and _same(y, v) and not x & v and not y & w
               and a["word"].casefold() in one.casefold() and b["word"].casefold() in two.casefold()
               for x, y, f, s, p, _, _, one in _comparisons(claim)
               for v, w, g, r, q, _, _, two in _comparisons(quote))


def _converse(m, moves):
    """'Rates fall when inflation declines': a second quantity in the same sentence moves too."""
    return bool(re.search(r"\b(?:when|whenever|as|if|once)\s", m["clause"], re.I)) and any(
        o is not m and o["n"] == m["n"] and not o["t"] & m["t"] for o in moves)


def _other_condition(a, b):
    def cond(m):
        rest = m["after"]
        k = re.search(r"\b(?:in|at|on|for|among|during|under|across|within|when|down|along|over|between)\s+(.+)",
                      rest, re.I)
        return _set(_np(k[1])) - m["t"] if k else frozenset()
    x, y = cond(a), cond(b)
    if x and y and not x & y:
        return True
    # "Yield increased with temperature" against "Above 80 C the yield decreased".
    rx = (r"\b(?:above|below|beyond|exceed\w*|up to|until|past|after|before|initially|then|"
          r"subsequently|eventually|later|thereafter|prior)\b")
    fa, fb = ({w.lower() for w in re.findall(rx, m["clause"], re.I)} for m in (a, b))
    return fa != fb


def _pronoun_same(a, text):
    for m in _MOVE.finditer(text):
        if re.match(r"\s+(?:them|it|this|these|those|the same)\b", text[m.end():]):
            if _compatible(_mv(a), (*_sign(m, a["tt"]), a["tt"])) >= 0:
                return True
    return False


_LOOSE_UP = re.compile(r"\b(?:more|gain\w*|add\w*|induc\w*|generat\w*|creat\w*|produc\w*|caus\w*|replenish\w*|"
                       r"restor\w*|build\w*|encourag\w*|driv\w*|fuel\w*|spur\w*|contribut\w*|support\w*|"
                       r"enrich\w*|exceed\w*|surpass\w*|positive\w*|high)\b", re.I)
_LOOSE_DOWN = re.compile(r"\b(?:less|fewer|absorb\w*|remov\w*|eliminat\w*|prevent\w*|avoid\w*|limit\w*|restrict\w*|"
                         r"constrain\w*|control\w*|sav\w*|conserv\w*|protect\w*|block\w*|tak\w*|took|kill\w*|"
                         r"destroy\w*|consum\w*|displac\w*|replac\w*|negative\w*|low|combat\w*|tackl\w*|"
                         r"address\w*|counter\w*|offset\w*|fight\w*|treat\w*|manag\w*|moderat\w*|contain\w*)\b",
                         re.I)


def _elsewhere_same(a, b, text):
    """Another clause of ``text`` ties a's cause to the target in a's direction."""
    own = a["c"] - a["t"]
    if not own or b["c"] - b["t"]:
        return False
    for n, clause in enumerate(_clauses(text)):
        if n != b["n"] and own & _set(clause):
            return True
    return False


_CORR = re.compile(r"\b(?P<s>positive(?:ly)?|negative(?:ly)?|inverse(?:ly)?|direct(?:ly)?)\s+"
                   r"(?:(?:and\s+)?(?:statistically\s+)?(?:significant(?:ly)?|strong(?:ly)?|moderate(?:ly)?|"
                   r"weak(?:ly)?|linear(?:ly)?)\s+)?(?:correlat\w*|associat\w*|relat\w*|link\w*|proportional|"
                   r"covar\w*)", re.I)


def _corr(text):
    out = []
    for c in _clauses(text):
        for m in _CORR.finditer(c):
            if re.search(r"\b(?:not|no|neither|nor)\s+(?:\w+\s+)?$", c[:m.start()], re.I):
                continue
            if m["s"].lower().startswith("direct") and re.search(r"relat|link|associat", m[0], re.I):
                continue  # "directly related" usually means unmediated, whatever the sign.
            s = -1 if m["s"].lower().startswith(("neg", "inv")) else 1
            out.append((s, m[0], _set(c[:m.start()] + " " + c[m.end():]), c))
    return out


def _correlation(claim, quote):
    mine, theirs = _corr(claim), _corr(quote)
    for s, w, t, c in mine:
        for r, v, u, d in theirs:
            if s != r and len(t & u) >= 2 and _same(t, u) and not any(o[0] == s for o in theirs) \
                    and not any(o[0] == r for o in mine) and not _opposed(_CORR.sub(" ", c), _CORR.sub(" ", d)):
                return f"The claim states the opposite direction ('{w}') from the supporting sentences ('{v}')."
    return ""


# ------------------------------------------------------------------ causality

_FWD = (r"caus(?:e|es|ed|ing)|(?:lead|leads|led|leading)\s+to|result(?:s|ed|ing)?\s+in|trigger(?:s|ed|ing)?|"
        r"induc(?:e|es|ed|ing)|produc(?:e|es|ed|ing)|generat(?:e|es|ed|ing)|provok(?:e|es|ed|ing)|"
        r"precipitat(?:e|es|ed)|(?:give|gives|gave|giving|given)\s+rise\s+to|(?:bring|brings|brought|bringing)"
        r"\s+about|contribut(?:e|es|ed|ing)\s+to|driv(?:e|es|en|ing)|drove|influenc(?:e|es|ed|ing)|"
        r"affect(?:s|ed|ing)?|determin(?:e|es|ed|ing)|shap(?:e|es|ed|ing)|govern(?:s|ed|ing)?|"
        r"dictat(?:e|es|ed|ing)|regulat(?:e|es|ed|ing)|modulat(?:e|es|ed|ing)|predict(?:s|ed|ing)?|"
        r"(?:is|are|was|were)\s+(?:a|an|the)?\s*(?:\w+\s+)?(?:cause|driver|determinant|predictor|source|trigger)"
        r"s?\s+of|(?:is|are|was|were)\s+responsible\s+for|responsible\s+for|"
        r"(?:has|have|had|having|exerts?|exerted)\s+(?:an?\s+)?(?:\w+\s+){0,2}(?:effect|impact|influence)s?\s+"
        r"(?:on|upon)|impact(?:s|ed|ing)?\s+on|foster(?:s|ed|ing)?|encourag(?:e|es|ed|ing)|"
        r"promot(?:e|es|ed|ing)|stimulat(?:e|es|ed|ing)|inhibit(?:s|ed|ing)?|suppress(?:es|ed|ing)?|"
        r"prevent(?:s|ed|ing)?|increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|reduc(?:e|es|ed|ing)|"
        r"rais(?:e|es|ed|ing)|lower(?:s|ed|ing)|improv(?:e|es|ed|ing)|worsen(?:s|ed|ing)?|"
        r"enhanc(?:e|es|ed|ing)|impair(?:s|ed|ing)?|boost(?:s|ed|ing)?|hinder(?:s|ed|ing)?|"
        r"elevat(?:e|es|ed)|diminish(?:es|ed|ing)?|undermin(?:e|es|ed|ing)|exacerbat(?:e|es|ed|ing)|"
        r"aggravat(?:e|es|ed|ing)|alter(?:s|ed|ing)?|damag(?:e|es|ed|ing)|kill(?:s|ed|ing)?|"
        r"attract(?:s|ed|ing)?|discourag(?:e|es|ed|ing)|accelerat(?:e|es|ed|ing)|delay(?:s|ed)|"
        r"limit(?:s|ed)|restrict(?:s|ed|ing)?|constrain(?:s|ed|ing)?|enabl(?:e|es|ed|ing)|"
        r"facilitat(?:e|es|ed|ing)|fuel(?:s|ed|led|ing|ling)?|spur(?:s|red|ring)?|spark(?:s|ed|ing)?|"
        r"prompt(?:s|ed|ing)?|elicit(?:s|ed|ing)?|evok(?:e|es|ed)|preced(?:e|es|ed)|"
        r"activat(?:e|es|ed|ing)|block(?:s|ed|ing)|degrad(?:e|es|ed)|erod(?:e|es|ed)|"
        r"weaken(?:s|ed|ing)?|strengthen(?:s|ed|ing)?|disrupt(?:s|ed|ing)?|amplif(?:y|ies|ied)")
_BWD = (r"result(?:s|ed|ing)?\s+from|stem(?:s|med|ming)?\s+from|aris(?:e|es|en|ing)\s+from|arose\s+from|"
        r"originat(?:e|es|ed|ing)\s+(?:from|in)|deriv(?:e|es|ed)\s+from|depend(?:s|ed|ing)?\s+(?:up)?on|"
        r"(?:is|are|was|were)\s+(?:\w+ly\s+)?dependent\s+(?:up)?on|hing(?:e|es|ed)\s+on|"
        r"(?:is|are|was|were)\s+(?:an?\s+|the\s+)?(?:\w+\s+)?(?:result|consequence|outcome|product|effect|"
        r"symptom|byproduct|by-product|function|manifestation)s?\s+of|"
        r"(?:is|are|was|were)\s+(?:\w+ly\s+)?(?:due|attributable|attributed|owing|owed|ascribed|traced)\s+to|"
        r"(?:is|are|was|were)\s+(?:\w+ly\s+)?(?:caused|driven|triggered|induced|produced|generated|provoked|"
        r"precipitated|influenced|affected|determined|shaped|governed|dictated|regulated|modulated|predicted|"
        r"controlled|fostered|encouraged|promoted|stimulated|inhibited|suppressed|prevented|increased|"
        r"decreased|reduced|raised|lowered|improved|worsened|enhanced|impaired|boosted|hindered|elevated|"
        r"diminished|undermined|exacerbated|aggravated|altered|damaged|killed|brought\s+about|constrained|"
        r"limited|restricted|fuelled|fueled|prompted|elicited|evoked|preceded|activated|blocked|degraded|"
        r"eroded|weakened|strengthened|disrupted|amplified|mediated|explained)\s+by|"
        r"(?:is|are|was|were)\s+contingent\s+(?:up)?on|follow(?:s|ed)?\s+from|emerg(?:e|es|ed)\s+from|"
        r"suffer(?:s|ed|ing)?\s+from|respond(?:s|ed|ing)?\s+to|(?:is|are|was|were)\s+a\s+response\s+to|"
        r"reflect(?:s|ed)?")
_LINK = (r"(?:is|are|was|were)\s+(?:\w+\s+){0,2}(?:due|attributable|owing)\s+to|due\s+to|because\s+of|"
         r"owing\s+to|as\s+a\s+(?:result|consequence)\s+of|in\s+response\s+to|on\s+account\s+of|"
         r"thanks\s+to|because|caused\s+by|driven\s+by|triggered\s+by|induced\s+by|resulting\s+from|"
         r"arising\s+from|stemming\s+from|attributable\s+to|attributed\s+to")
_CAUSAL = re.compile(rf"\b(?:(?P<b>{_BWD})|(?P<l>{_LINK})|(?P<f>{_FWD}))\b", re.I)
_EFFECT_OF = re.compile(r"\b(?:the\s+)?(?:\w+\s+)?(?:effects?|impacts?|influence|consequences?)\s+of\s+"
                        r"(?P<a>[^,;]{3,80}?)\s+(?:on|upon|for)\s+(?P<b>[^,;]{3,80})", re.I)
_MUTUAL = re.compile(r"\b(?:each other|one another|mutual\w*|reciprocal\w*|bidirectional\w*|bi-directional|"
                     r"two-way|feedback|vicious|virtuous|interact\w*|interdependen\w*|intertwin\w*|cycl\w*|"
                     r"both directions|reinforc\w*|co-?evolv\w*|simultaneous\w*|endogen\w*)\b", re.I)
_SOFT = re.compile(r"^(?:reflect|predict|determin|shap|govern|limit|delay|fuel|block|kill|attract|alter|enabl|"
                   r"facilitat|follow|respond|suffer|deriv|produc|generat|damag|preced)", re.I)


def _side(text):
    return _set(_MOVE.sub(" ", text)) or _set(text)


@lru_cache(maxsize=2048)
def _causes(text):
    """[(cause, effect, cause text, effect text, verb, soft)]"""
    out = []

    def add(a, b, verb):
        ca, cb = _side(a), _side(b)
        if ca and cb and not ca & cb:
            out.append((ca, cb, a, b, verb, bool(_SOFT.match(verb))))

    for s in sentences(text) or [text]:
        for m in _EFFECT_OF.finditer(s):
            add(_np(m["a"]), _np(m["b"]), "effect of")
        lead = re.match(r"\s*(?:because of|because|due to|owing to|as a result of|in response to|thanks to)\s+"
                        r"([^,]{3,100}),\s*(.+)", s, re.I)
        if lead:
            add(_np(lead[1]), _subj(_first_subject(lead[2])), "because")
        for clause in _clauses(s):
            c = _core(clause)
            hits = []
            for h in _CAUSAL.finditer(c):
                if hits and not c[hits[-1].end():h.start()].strip() and h[0].lower().endswith("ed"):
                    continue  # "causes elevated cortisol"
                hits.append(h)
            for i, m in enumerate(hits):
                left = c[hits[i - 1].end() if i else 0:m.start()]
                right = c[m.end():hits[i + 1].start() if i + 1 < len(hits) else len(c)]
                verb = m[0].casefold()
                if re.search(r"\b(?:not|never|no|cannot|n't|without|neither|nor)\s+(?:\w+\s+)?$", left, re.I):
                    continue
                if m.lastgroup == "f":
                    if re.search(r"\b(?:the|a|an|of|root|main|primary|major|leading|common|its|their|this|"
                                 r"underlying|potential|possible)\s+$", left, re.I):
                        continue
                    if re.match(r"\s+(?:of|in|by)\b", right) and not verb.endswith((" to", " in", " on")):
                        continue
                    if re.match(r"(?:increas|decreas|diminish|improv|worsen|accelerat)", verb) and re.match(
                            r"\s+(?:\w+ly\s+)?(?:with|as|when|after|following|under)\b", right, re.I):
                        continue  # "Earnings increase with education": the subject is what changes.
                    if re.search(r"\b(?:is|are|was|were|be|been|being)\s+(?:\w+ly\s+)?$", left, re.I):
                        continue
                    if verb.endswith("ing") and not _set(left):
                        continue
                    add(_subj(left), _np(right), verb)
                elif m.lastgroup == "b":
                    add(_np(right), _subj(left), verb)
                else:
                    head = _first_subject(left) if left.strip() else ""
                    if head:
                        add(_np(right), _subj(head), verb)
    return tuple(out)


def _first_subject(text):
    t = _core(text.strip(" ,"))
    m = re.search(rf"\b(?:{_AUXW}|occur\w*|happen\w*|rose|fell|grew|arose|declin\w*|increas\w*|decreas\w*|"
                  r"drop\w*|fail\w*|died|collaps\w*|\w+ed|\w{3,}s)\b", t[3:], re.I)
    return t[:m.start() + 3] if m and m.start() > 0 else ""


_ASSOC = re.compile(r"\b(?:correlat\w*|associat(?:ed|ion|ions)\s+(?:with|between)|(?:is|are|was|were)\s+"
                    r"(?:\w+\s+){0,2}(?:associated|linked|related|connected|coupled)\s+(?:with|to)|"
                    r"(?:association|link|relationship|connection)s?\s+(?:between|with)|co-?occur\w*|"
                    r"coincid\w*|covar\w*|accompan\w*|tends? to occur|go(?:es)? hand in hand|marker (?:of|for)|"
                    r"predictive of)\b", re.I)
_NONCAUSAL = re.compile(r"\b(?:(?:cannot|can not|can't|could not|does not|do not|did not|unable to|not)\s+"
                        r"(?:\w+\s+){0,3}(?:establish|infer|determine|prove|demonstrate|imply|show|draw|"
                        r"conclude|establish|permit|allow|support)\w*\s+(?:\w+\s+){0,3}causa\w*|"
                        r"causa\w*\s+(?:\w+\s+){0,4}(?:cannot|could not|unclear|unknown|uncertain|unproven|"
                        r"not\s+(?:be\s+)?(?:established|inferred|determined|proven|shown)|remains?)|"
                        r"no causal|not (?:necessarily )?causal|non-?causal|merely correlational|"
                        r"purely correlational|only correlational|reverse caus\w*|confound\w*)\b", re.I)
_STRONG = re.compile(r"\b(?:caus(?:e|es|ed|ing)|(?:lead|leads|led)\s+to|result(?:s|ed)?\s+in|"
                     r"trigger(?:s|ed)?|induc(?:e|es|ed)|(?:give|gives|gave)\s+rise\s+to|"
                     r"(?:bring|brings|brought)\s+about|(?:is|are|was|were)\s+(?:caused|driven|triggered|"
                     r"induced)\s+by|(?:is|are|was|were)\s+(?:a|the)\s+(?:\w+\s+)?cause\s+of|"
                     r"(?:is|are|was|were)\s+responsible\s+for|responsible\s+for|directly\s+(?:increas|reduc|"
                     r"decreas|rais|lower|improv|worsen|affect|influenc)\w*)\b", re.I)
_ANY_CAUSE = re.compile(r"\b(?:caus\w*|lead\w*|led|result\w*|effect\w*|impact\w*|influenc\w*|affect\w*|"
                        r"induc\w*|trigger\w*|due to|because|contribut\w*|driv\w*|drove|produc\w*|"
                        r"randomi[sz]\w*|intervention|treatment|treat\w*|mechanis\w*|mediat\w*|determin\w*|"
                        r"increas\w*|decreas\w*|reduc\w*|rais\w*|lower\w*|improv\w*|worsen\w*|impair\w*|"
                        r"promot\w*|inhibit\w*|prevent\w*|protect\w*|enhanc\w*|alter\w*|chang\w*|modif\w*|"
                        r"explain\w*|attribut\w*|responsib\w*|generat\w*|creat\w*|shap\w*|regulat\w*|"
                        r"stimulat\w*|suppress\w*|damag\w*|harm\w*|benefit\w*|help\w*|hinder\w*|boost\w*)\b",
                        re.I)
_MAYBE = re.compile(r"\b(?:may|might|could|possibly|perhaps|potentially|likely|probabl\w*|plausibl\w*|"
                    r"suggest\w*|hypothes\w*|speculat\w*|whether|if|appear\w*|seem\w*|presum\w*|putative\w*|"
                    r"suspect\w*|believ\w*|thought|assum\w*|theori[sz]\w*|postulat\w*|propos\w*|conjectur\w*|"
                    r"uncertain\w*|unclear|possible|possibilit\w*|candidate|tentative\w*|preliminary|"
                    r"arguably|conceivabl\w*|supposedly|allegedly|reportedly|purportedly|would|can)\b", re.I)


def reversed_cause(claim, quote, passage=""):
    claim, quote = _clean(claim), _clean(quote)
    mine, theirs = _causes(claim), _causes(quote)
    if mine and theirs and not _MUTUAL.search(claim) and not _MUTUAL.search(quote):
        for a, b, at, bt, verb, soft in mine:
            for c, d, ct, dt, said, soft2 in theirs:
                if soft and soft2:
                    continue
                if not (_same(a, d) and _same(b, c)) or a & c or b & d:
                    continue
                if any(_same(x, a) and _same(y, b) for x, y, *_ in theirs):
                    continue
                if _opposed(at, dt) or _opposed(bt, ct):
                    continue
                return (f"The claim reverses cause and effect: the supporting sentences make '{ct.strip()}' "
                        f"act on '{dt.strip()}'.")
    m = _STRONG.search(claim)
    if m and not _MAYBE.search(claim) and not _NEGWORD.search(claim) and not _HYPO.search(claim):
        whole = _clean(passage) or quote
        link = _ASSOC.search(quote)
        explicit = _NONCAUSAL.search(quote) or (_NONCAUSAL.search(whole) if link else None)
        if link and len(_set(claim) & _set(quote)) >= 2:
            rest = _NONCAUSAL.sub(" ", quote)
            rest = re.sub(r"\b(?:lower|higher|greater|increased|reduced|decreased|elevated|improved|worse|"
                          r"better|poorer|low|high)\s+(?=[a-z])", "", rest, flags=re.I)
            if explicit or (not _ANY_CAUSE.search(rest) and not _causes(rest)
                            and not re.search(r"\bcaus(?:e|es|ed|al)\b", _NONCAUSAL.sub(" ", whole), re.I)):
                return (f"The claim turns an association into a cause ('{m[0]}'); the supporting sentences "
                        f"report only '{(explicit or link)[0]}'.")
    return ""


# ------------------------------------------------------------------ comparison

_AXES = {
    "size": ("higher greater larger bigger more heavier taller longer wider broader deeper thicker denser "
             "costlier pricier richer hotter warmer louder brighter steeper harder stronger tougher stiffer "
             "older later", "lower smaller lesser less fewer lighter shorter narrower shallower thinner "
             "cheaper poorer colder cooler quieter darker flatter softer weaker younger earlier"),
    "speed": ("faster quicker sooner speedier", "slower"),
    "merit": ("better superior preferable safer healthier cleaner easier simpler smarter",
              "worse inferior unhealthier dirtier"),
}
_CMP = {}
for _ax, (_hi, _lo) in _AXES.items():
    for _w in _hi.split():
        _CMP[_w] = 1
    for _w in _lo.split():
        _CMP[_w] = -1
# Words compared only within one family, so "cheaper" never meets "larger".
_FAMILY = {}
for _fam in """higher/greater/more/lower/less/fewer/lesser larger/bigger/smaller heavier/lighter
taller/longer/shorter wider/broader/narrower deeper/shallower thicker/thinner richer/poorer
hotter/warmer/colder/cooler stronger/tougher/stiffer/harder/weaker/softer older/younger later/earlier
costlier/pricier/cheaper faster/quicker/sooner/speedier/slower better/superior/preferable/worse/inferior
safer healthier/unhealthier cleaner/dirtier easier/simpler denser louder/quieter brighter/darker
steeper/flatter smarter""".split():
    for _w in _fam.split("/"):
        _FAMILY[_w] = _fam.split("/")[0]

_THAN = re.compile(r"\b(?:(?P<deg>more|less|fewer|greater|higher|lower|larger|smaller)\s+(?P<mid>(?:[\w-]+\s+){0,5}?)"
                   r"|(?P<adj>" + "|".join(sorted(_CMP, key=len, reverse=True)) + r")\s+(?P<mid2>(?:[\w-]+\s+){0,4}?))"
                   r"than\b", re.I)
_BEATS = re.compile(r"\b(?:(?P<w>outperform(?:s|ed|ing)?|outpac(?:e|es|ed|ing)|outstrip(?:s|ped|ping)?|"
                    r"outnumber(?:s|ed|ing)?|outweigh(?:s|ed|ing)?|outcompet(?:e|es|ed|ing)|outlast(?:s|ed|ing)?|"
                    r"outscor(?:e|es|ed|ing)|outclass(?:es|ed)?|surpass(?:es|ed|ing)?|exceed(?:s|ed|ing)?|"
                    r"beat(?:s|en)?|defeat(?:s|ed)?|dominat(?:e|es|ed)|eclips(?:e|es|ed)|"
                    r"(?:is|are|was|were|proved|proves|prove|remains?|remained)\s+(?:\w+\s+)?(?:superior|"
                    r"preferable)\s+to|(?:is|are|was|were)\s+preferred\s+(?:to|over)|superior\s+to|"
                    r"preferable\s+to|ahead\s+of)"
                    r"|(?P<l>underperform(?:s|ed|ing)?|(?:is|are|was|were|proved|proves|prove|remains?|remained)"
                    r"\s+(?:\w+\s+)?inferior\s+to|inferior\s+to|(?:lag|lags|lagged|lagging|trail|trails|trailed|"
                    r"fall|falls|fell|falling)\s+behind|(?:is|are|was|were|been)\s+(?:outperformed|surpassed|"
                    r"exceeded|beaten|defeated|outpaced|outnumbered|outweighed|outcompeted|dominated|eclipsed)"
                    r"\s+by|(?:trail|trails|trailed)))\b", re.I)
_VERSUS = re.compile(r"\b(?:compared\s+(?:with|to)|in\s+comparison\s+(?:with|to)|relative\s+to|versus|vs\.?|"
                     r"as\s+opposed\s+to|vis-à-vis|when\s+compared\s+(?:with|to)|over)\b", re.I)
_CMP_VERB = re.compile(r"(?!\w*(?:ers?|ors?|ants?|ees?)\b)\b(?:is|are|was|were|be|been|has|have|had|ha[sd]|perform\w*|achiev\w*|show\w*|"
                       r"exhibit\w*|produc\w*|yield\w*|deliver\w*|provid\w*|offer\w*|report\w*|receiv\w*|"
                       r"earn\w*|gain\w*|obtain\w*|attain\w*|scor\w*|consum\w*|us(?:e|es|ed)|requir\w*|need\w*|"
                       r"cost(?:s|ed)?|took|tak(?:e|es)|ran|run(?:s)?|grew|grow(?:s)?|work(?:s|ed)?|learn(?:s|ed|t)?|"
                       r"experienc\w*|suffer\w*|emit\w*|generat\w*|absorb\w*|retain\w*|stor(?:e|es|ed)|"
                       r"contain\w*|carr(?:y|ies|ied)|spent|spend(?:s)?|pa(?:y|ys|id)|made|mak(?:e|es)|"
                       r"gave|giv(?:e|es)|found|find(?:s)?|remain\w*|seem\w*|appear\w*|prov(?:e|es|ed)|"
                       r"became|becom(?:e|es)|live(?:s|d)?|last(?:s|ed)?|react(?:s|ed)?|respond\w*|"
                       r"recover\w*|converg\w*|spread(?:s)?|travel\w*|mov(?:e|es|ed)|flow(?:s|ed)?|"
                       r"dissolv\w*|conduct\w*|expand\w*|declin\w*|increas\w*|decreas\w*|rose|fell|"
                       r"develop\w*|surviv\w*|die[ds]?|attract\w*|invest\w*|sav(?:e|es|ed)|sold|sell(?:s)?|"
                       r"bought|buy(?:s)?|tend(?:s|ed)?|can|could|may|might|will|would|did|do|does|"
                       r"display\w*|demonstrat\w*|record\w*|reach\w*|incur\w*|face[ds]?|faced|enjoy\w*|"
                       r"possess\w*|held|hold(?:s)?|releas\w*|transmit\w*|reflect\w*|resist\w*|"
                       r"degrad\w*|melt(?:s|ed)?|boil(?:s|ed)?|cool(?:s|ed)?|heat(?:s|ed)?|charg\w*|"
                       r"\w{4,}(?<!e)ed)\b", re.I)


def _entity(text):
    t = re.sub(r"^\s*(?:that|those|this|these)\s+(?:of|in|for|from|with|on|at)\s+", "", text, flags=re.I)
    t = re.sub(r"^\s*(?:do|does|did|is|are|was|were|in|for|among|with|at|on|under|when|during)\s+", "", t,
               flags=re.I)
    return _np(t)


def _left(text):
    t = _core(text)
    t = re.split(r"\b(?:that|because|since|and|but)\b|,", t, flags=re.I)[-1] if "," in t or " that " in t else t
    m = _CMP_VERB.search(t, 2)
    if m and re.match(r"(?:runs|costs|needs|flows|yields|gains|returns|holds|records|reports|uses|results|"
                      r"changes|increases|declines|stores|charges|faces|lives|works|savings|pays)\b", t[m.start():], re.I):
        later = re.search(r"\b(?:is|are|was|were|has|have|had)\b", t[m.end():], re.I)
        if later and later.start() < 60:
            m = _CMP_VERB.search(t, m.end() + later.start())
    if m and re.search(r"\b(?:in|among|for|on|at|under|with)\s", t[:m.start()], re.I):
        return t[:m.start()].strip()  # "Runs in restored streams were larger than in ..."
    return _entity(t[:m.start()]) if m else _entity(" ".join(t.split()[-6:]))


def _degree(word, mid):
    word = word.casefold()
    mid = mid.strip().casefold()
    if word in ("more", "less") and mid:
        first = mid.split()[0]
        if re.search(r"(?:ive|ous|ful|ent|ant|able|ible|al|ic|ly|ed|ing|ile|ar|id|y)$", first) and first not in (
                "money", "energy", "study", "body", "city", "supply", "funding", "spending", "training",
                "housing", "offspring", "capital", "material", "metal", "fuel"):
            fam = {"efficiently": "efficient", "effectively": "effective", "quickly": "faster",
                   "rapidly": "faster", "slowly": "faster", "expensive": "costlier", "costly": "costlier",
                   "accurately": "accurate", "reliable": "reliable", "reliably": "reliable",
                   "frequently": "frequent", "commonly": "common", "often": "frequent",
                   "strongly": "stronger", "heavily": "heavier", "easily": "easier", "safely": "safer",
                   "effectual": "effective"}.get(first, _stem(first))
            s = _CMP[word] * (-1 if first == "slowly" else 1)
            return fam, s, ""
    if word in ("more", "less", "fewer", "greater", "higher", "lower", "larger", "smaller"):
        return "amount", _CMP[word], mid
    return _FAMILY.get(word, word), _CMP[word], mid


@lru_cache(maxsize=2048)
def _comparisons(text):
    """[(left, right, family, sign, property, left text, right text, phrase)]"""
    out = []

    def add(a, b, fam, s, prop, phrase):
        ca, cb = _set(a), _set(b)
        if ca and cb and ca != cb:
            out.append((ca - cb or ca, cb - ca or cb, fam, s, _set(prop), a, b, phrase))

    for s in sentences(text) or [text]:
        for clause in re.split(r";|\b(?:whereas|while|but|although|though)\b", s, flags=re.I):
            if not clause.strip():
                continue
            for m in _THAN.finditer(clause):
                left = clause[:m.start()]
                if re.search(r"\b(?:not|no|never|n't|neither|nor|hardly)\s+(?:\w+\s+){0,3}$", left, re.I):
                    continue
                right = clause[m.end():]
                if re.match(r"\s*(?:[\d$€£₹]|one\b|two\b|three\b|half\b|twice\b|ever\b|expected\b|usual\b|"
                            r"before\b|anticipated\b|predicted\b|average\b|normal\b|necessary\b)", right, re.I):
                    continue
                fam, sg, prop = _degree(m["deg"] or m["adj"], m["mid"] or m["mid2"] or "")
                add(_left(left), _entity(right), fam, sg, prop, m[0])
            for m in _BEATS.finditer(clause):
                left = clause[:m.start()]
                if re.search(r"\b(?:not|no|never|n't|cannot|neither|nor|to)\s+(?:\w+\s+)?$", left, re.I):
                    continue
                w = m[0].casefold()
                fam = "amount" if re.search(r"exceed|outnumber|outweigh|outstrip", w) else \
                    "faster" if "outpac" in w else "better"
                add(_left(left) if m.lastgroup == "w" or "inferior" in w or " by" in w else _subj(left),
                    _entity(clause[m.end():]), fam, 1 if m.lastgroup == "w" else -1, "", m[0])
            v = re.search(r"\b(?:compared\s+(?:with|to)|in\s+comparison\s+(?:with|to)|relative\s+to|versus|"
                          r"vs\.?)\s+", clause, re.I)
            if v and not _THAN.search(clause):
                if not _set(clause[:v.start()]):
                    parts = clause[v.end():].split(",", 1)
                    if len(parts) < 2:
                        continue
                    other, body = _entity(parts[0]), parts[1]
                else:
                    other, body = _entity(clause[v.end():]), clause[:v.start()]
                d = re.search(r"\b(more|less|fewer|greater|higher|lower|larger|smaller|" +
                              "|".join(sorted(_CMP, key=len, reverse=True)) + r")\b\s*((?:[\w-]+\s*){0,3})",
                              body, re.I)
                if d and not re.search(r"\b(?:not|no)\s+$", body[:d.start()]):
                    fam, sg, prop = _degree(d[1], _np(d[2]) if d[2] else "")
                    add(_left(body[:d.start()]), other, fam, sg, prop, d[0].strip())
    return tuple(out)


def _cmp_sign(f1, p1, f2, p2):
    """Whether two comparison families measure the same thing."""
    if f1 == f2:
        if f1 == "amount" and p1 and p2 and not p1 & p2:
            return False
        return True
    return {f1, f2} <= {"amount", "larger"} and not (p1 and p2 and not p1 & p2)


_SIDE_END = re.compile(r",|\b(?:because|since|after|before|during|across|throughout|despite|following|"
                       r"even|when|once|so|thus|hence|suggesting|indicating|which (?:suggests|indicates|means)|"
                       r"and (?:also|this|that|the gap|they))\b", re.I)
_VERSUS_ONLY = re.compile(r"\b(?:when\s+)?(?:compared\s+(?:with|to)|in\s+comparison\s+(?:with|to)|relative\s+to)\s+",
                          re.I)
_DEGREE_WORD = re.compile(r"\b(more|less|fewer|greater|higher|lower|larger|smaller|"
                          + "|".join(sorted(_CMP, key=len, reverse=True)) + r")\b\s*((?:[\w-]+\s*){0,3})", re.I)
_DENIED = re.compile(r"\b(?:not|no|never|neither|nor|hardly|cannot|rather|other)\s+(?:\w+\s+){0,3}$|n't", re.I)


@lru_cache(maxsize=2048)
def _full_comparisons(text):
    """[(left, right, family, sign, property)] keeping the modifiers that tell two like things apart."""
    out = []

    def add(left, right, word, mid):
        if _DENIED.search(left) or re.match(r"\s*(?:[\d$€£₹]|ever\b|expected\b|usual\b|before\b)", right):
            return
        fam, sign, prop = _degree(word, mid)
        a, b = _set(_REPORT.sub("", left, count=1)), _set(_SIDE_END.split(right, maxsplit=1)[0])
        if a - b and b - a:
            out.append((a - b, b - a, fam, sign, _set(prop), f"{word} {mid}".strip()))

    for s in sentences(text) or [text]:
        for clause in re.split(r";|:|\b(?:whereas|while|whilst|but|although|though)\b", s, flags=re.I):
            hits = list(_THAN.finditer(clause))
            if len(hits) > 1:
                continue
            if hits:
                m = hits[0]
                add(clause[:m.start()], clause[m.end():], m["deg"] or m["adj"], m["mid"] or m["mid2"] or "")
                continue
            v = _VERSUS_ONLY.search(clause)
            if not v:
                continue
            if _set(clause[:v.start()]):
                body, other = clause[:v.start()], clause[v.end():]
            else:
                other, _, body = clause[v.end():].partition(",")
            found = list(_DEGREE_WORD.finditer(body))
            if len(found) == 1 and not _DENIED.search(body[:found[0].start()]):
                d = found[0]
                add(body[:d.start()] + " " + _SIDE_END.split(d[2])[0], other, d[1], _np(d[2]) if d[2] else "")
    return tuple(out)


def converse_comparison(claim, quote):
    """Whether the claim states the quoted comparison from the other side: 'B is lower than A' for
    'A is higher than B'."""
    claim, quote = _clean(claim), _clean(quote)
    if not _BASELINE.search(claim) or not _BASELINE.search(quote):
        return False
    turned = False
    for a, b, f, s, p, _ in _full_comparisons(claim):
        for c, d, g, r, q, _ in _full_comparisons(quote):
            if not _cmp_sign(f, p, g, q):
                continue
            # The verb and the measured property sit on the left of both statements.
            shared = (a & c) | p | q
            a1, b1, c1, d1 = a - shared, b - shared, c - shared, d - shared
            straight, crossed = len(a1 & c1) + len(b1 & d1), len(a1 & d1) + len(b1 & c1)
            if not (straight or crossed):
                continue
            if crossed > straight and not straight and a1 & d1 and b1 & c1 and s != r:
                turned = True
            elif (crossed > straight) == (s == r) or crossed == straight:
                return False
    # Any other change stated in the claim is still judged.
    return turned and all(m[0].casefold() in _CMP for m in _MOVE.finditer(claim))


def _full_reversal(claim, quote):
    """A reversed comparison between two like things told apart only by their modifiers."""
    mine, theirs = _full_comparisons(claim), _full_comparisons(quote)
    if len(mine) != 1 or len(theirs) != 1 or _HYPO.search(claim) or _NEGWORD.search(claim):
        return ""
    (a, b, f, s, p, w), (c, d, g, r, q, v) = mine[0], theirs[0]
    if not _cmp_sign(f, p, g, q) or (p and not p & (q | c)) or (q and not q & (p | a)):
        return ""
    shared = (a & c) | p | q
    a1, b1, c1, d1 = a - shared, b - shared, c - shared, d - shared
    crossed = _same(a1, d1) and _same(b1, c1) and not b1 & d1
    straight = _same(a, c) and _same(b, d) and not a & d and not b & c
    if (crossed and s == r) or (straight and s != r):
        return f"The claim reverses the comparison ('{w}') made in the supporting sentences ('{v}')."
    return ""


_BASELINE = re.compile(r"\b(?:than|compared\s+(?:with|to)|in\s+comparison\s+(?:with|to)|relative\s+to|versus|"
                       r"vs\.?|outperform(?:s|ed|ing)?|surpass(?:es|ed|ing)?|superior\s+to|inferior\s+to|"
                       r"exceed(?:s|ed|ing)?)\s+", re.I)
_ANY_CMP = re.compile(r"\b(?:than|compar\w*|versus|vs|relative|outperform\w*|surpass\w*|exceed\w*|superior|"
                      r"inferior|control\w*|placebo|baseline|benchmark\w*|against|over|whereas|while|unlike|"
                      r"differ\w*|between|among|advantage\w*|better|worse|best|worst|most|least|highest|"
                      r"lowest|fastest|slowest|largest|smallest|greatest|outpac\w*|beat\w*|prefer\w*|"
                      r"alternativ\w*|conventional|traditional|standard|usual|other|compet\w*|rival\w*|"
                      r"respect|counterpart\w*|peers?|untreated|sham|instead|replac\w*|substitut\w*|"
                      r"previous\w*|prior|earlier|existing|state-of-the-art|twice|fold|times|ratio|"
                      r"match\w*|similar\w*|equivalen\w*|parity|equal\w*|contrast\w*|gain\w*|sav\w*|"
                      r"improv\w*|reduc\w*|increas\w*|decreas\w*|higher|lower|more|less|fewer|greater)\b|%|>|<",
                      re.I)
_GENERIC_BASE = re.compile(r"\b(?:control|controls|placebo|baseline|baselines|benchmark\w*|conventional|"
                           r"traditional|standard|usual|typical|normal|average|expected|existing|other|others|"
                           r"alternative\w*|counterpart\w*|peers?|competitor\w*|competing|previous|prior|"
                           r"earlier|before|untreated|unexposed|those|that|this|it|them|they|what|ever|"
                           r"rest|remainder|non\w*|un\w+|without|not|no|absence|comparison|comparator|"
                           r"reference|state-of-the-art|current|classical|classic|ordinary|regular|common|"
                           r"general|else|elsewhere|otherwise|necessary|needed|required|anticipated|"
                           r"predicted|estimated|reported|observed|measured|one|once|twice|half|double|"
                           r"method\w*|model\w*|approach\w*|technique\w*|algorithm\w*|system\w*|group\w*|"
                           r"treatment\w*|intervention\w*|condition\w*|participant\w*|patient\w*|people|"
                           r"individual\w*|subject\w*|user\w*|student\w*)\b", re.I)


def _baselines(text):
    out = []
    for m in _BASELINE.finditer(text):
        if re.search(r"\b(?:rather|other|instead)\s+$", text[:m.start()], re.I):
            continue
        if m[0].lower().startswith("v") and re.search(r"trade-?offs?|balanc|between|choice|weigh|debat|tension|"
                                                      r"dilemma|versus.*,|,\s*$", text[:m.start()], re.I):
            continue
        rest = text[m.end():]
        if re.match(r"\s*(?:[\d$€£₹]|[a-z]+ing\b|to\b|when\b|if\b|is\b|was\b|would\b|could\b|might\b)", rest):
            continue
        e = _entity(rest)
        if e:
            out.append((e, m))
    return out


def reversed_comparison(claim, quote, passage=""):
    claim, quote = _clean(claim), _clean(quote)
    mine, theirs = _comparisons(claim), _comparisons(quote)
    turned = converse_comparison(claim, quote)
    for a, b, f, s, p, at, bt, w in mine if not turned else ():
        for c, d, g, r, q, ct, dt, v in theirs:
            if not _cmp_sign(f, p, g, q):
                continue
            straight = _same(a, c) and _same(b, d) and not a & d and not b & c
            crossed = _same(a, d) and _same(b, c) and not a & c and not b & d
            if (straight and s != r) or (crossed and s == r):
                return (f"The claim reverses the comparison ('{w.strip()}') made in the supporting sentences "
                        f"('{v.strip()}').")
    found = "" if turned else _full_reversal(claim, quote)
    if found:
        return found
    whole = _clean(passage) or quote
    known = _set(whole) | _set(quote)
    for e, m in _baselines(claim):
        ce = _set(e)
        if not ce or ce & known or _GENERIC_BASE.search(e) or _HYPO.search(claim[:m.start()][-40:]):
            continue
        if re.search(r"\b(?:not|no|never|cannot|n't)\b", claim[max(0, m.start() - 40):m.start()], re.I):
            continue
        if len(_set(claim) & _set(quote)) < 2:
            continue
        others = [o for o, _ in _baselines(quote) if _set(o) and not _set(o) & _set(claim)]
        if others and not any(_GENERIC_BASE.search(o) and not _set(o) for o in others):
            return (f"The claim changes the comparator to '{e.strip()}'; the supporting sentences compare "
                    f"with '{others[0].strip()}'.")
        explicit = re.match(r"(?:outperform|surpass|superior|inferior|compared|in comparison|relative|versus|vs)",
                            m[0], re.I)
        if explicit and not _ANY_CMP.search(whole) and not _ANY_CMP.search(quote):
            return (f"The claim adds a comparison with '{e.strip()}' that the supporting sentences do not make.")
    return ""


# ------------------------------------------------------------------ population

_POPS = {
    "age": {"child": r"child(?:ren|hood)?|kids?|p(?:a)?ediatric|schoolchildren|school-?age[d]?|youngsters?|"
                     r"juveniles?|boys|girls|pupils",
            "infant": r"infants?|infancy|newborns?|neonat\w*|babies|baby|toddlers?",
            "adolescent": r"adolescen\w*|teen(?:s|age|agers?)?|youths?",
            "adult": r"adults?|adulthood|grown-?ups?|middle-aged|working-age",
            "elderly": r"elderly|older (?:adults?|people|persons?|patients?|individuals?|women|men|workers?)|"
                       r"geriatric|seniors|senior citizens|aged (?:65|70|75|80)|octogenarians?|pensioners|"
                       r"retirees|old(?:er)? age"},
    "sex": {"female": r"wom[ae]n|females?|mothers?|maternal|girls?|wives|wife|pregnan\w*",
            "male": r"m[ae]n|males?|fathers?|paternal|boys?|husbands?"},
    "setting": {"rural": r"rural|villages?|villagers|countryside|agrarian",
                "urban": r"urban|cities|city|metropolitan|metropolis|inner-city|megacit\w*"},
    "species": {"human": r"humans?|human beings?|patients?|people|participants|volunteers|clinical|"
                         r"men|women|adults|children|individuals",
                "rodent": r"mice|mouse|murine|rats?|rodents?|hamsters?|guinea pigs?",
                "primate": r"monkeys?|macaques?|primates?|chimpanzees?|baboons?|apes",
                "dog": r"dogs?|canines?", "cat": r"cats|felines?",
                "livestock": r"cattle|cows?|bovine|pigs?|swine|porcine|sheep|ovine|goats?|livestock|"
                             r"poultry|chickens?|broilers?",
                "fish": r"fish|zebrafish|salmon|trout|tilapia",
                "insect": r"insects?|drosophila|fruit fl(?:y|ies)|bees|honeybees?|mosquito(?:es)?|beetles?|"
                          r"ants|butterfl(?:y|ies)|aphids?",
                "bird": r"birds?|avian|songbirds?|seabirds?",
                "cell": r"in vitro|cell cultures?|cell lines?|cultured cells|petri dish\w*|"
                        r"test tubes?|organoids?",
                "worm": r"c\. elegans|nematodes?|earthworms?|roundworms?",
                "yeast": r"yeasts?|saccharomyces"},
    "income": {"low-income": r"low-income|lower-income|poor (?:households|families|countries|nations|"
                             r"communities|people|neighbourhoods|neighborhoods)|developing (?:countries|"
                             r"nations|economies|world)|impoverished|disadvantaged|least developed",
               "high-income": r"high-income|higher-income|wealthy|affluent|rich (?:households|families|"
                              r"countries|nations)|developed (?:countries|nations|economies|world)|"
                              r"industrialized (?:countries|nations)|industrialised (?:countries|nations)|"
                              r"advanced economies"},
    "school": {"primary": r"primary[- ]schools?|elementary(?:[- ]schools?)?|kindergarten|preschool\w*|"
                          r"grade[- ]school",
               "secondary": r"secondary[- ]schools?|high[- ]schools?|middle[- ]schools?",
               "tertiary": r"universit(?:y|ies)|colleges?|undergraduates?|postgraduates?|graduate students|"
                           r"higher education|tertiary"},
    "scale": {"small firm": r"small (?:and medium(?:-sized)? )?(?:firms|businesses|enterprises|companies|farms|"
                            r"banks|manufacturers)|smes?|smallholders?|start-?ups|microenterprises?|"
                            r"small-scale (?:farms?|farmers|firms|businesses)",
              "large firm": r"large (?:firms|businesses|enterprises|companies|corporations|farms|banks|"
                            r"manufacturers|multinationals)|multinationals?|large-scale (?:farms?|farmers|"
                            r"firms|corporations)"},
    "sector": {"public": r"public[- ]sector|public (?:schools?|hospitals?|institutions?|universities|banks)|"
                         r"state-owned|government (?:schools?|hospitals?|employees|workers)",
               "private": r"private[- ]sector|private (?:schools?|hospitals?|institutions?|universities|banks|"
                          r"firms|companies)|privately[- ]owned"},
    "health": {"healthy": r"healthy (?:adults|volunteers|participants|individuals|subjects|controls|people|"
                          r"men|women|children|young)",
               "diabetic": r"diabetics?|diabetic (?:patients|adults|individuals|people)|"
                           r"(?:patients|adults|people|individuals|those) with (?:type [12] )?diabetes",
               "hypertensive": r"hypertensives?|hypertensive (?:patients|adults|individuals)|"
                               r"(?:patients|adults|people) with hypertension",
               "obese": r"obese (?:patients|adults|individuals|people|children|subjects)|"
                        r"(?:patients|adults|people) with obesity",
               "cancer": r"cancer (?:patients|survivors)|(?:patients|people) with cancer|oncology patients"},
    "water": {"freshwater": r"freshwater|fresh water|lakes?|rivers?|ponds?",
              "marine": r"marine|seawater|saltwater|salt water|oceans?|oceanic|seas?|offshore"},
    "climate": {"tropical": r"tropical|tropics|equatorial", "temperate": r"temperate",
                "arctic": r"arctic|antarctic|polar|tundra|boreal", "arid": r"arid|deserts?|semi-arid"},
    "crop": {"wheat": r"wheat", "rice": r"rice|paddy", "maize": r"maize|corn", "soybean": r"soy(?:a)?beans?|soy",
             "barley": r"barley", "potato": r"potato(?:es)?", "cotton": r"cotton", "tomato": r"tomato(?:es)?"},
    "material": {"steel": r"steel", "concrete": r"concrete", "timber": r"timber|wood(?:en)?",
                 "aluminium": r"alumini?um", "copper": r"copper", "masonry": r"masonry|brick\w*",
                 "titanium": r"titanium", "glass": r"glass"},
    "mode": {"simulation": r"simulat(?:ion|ions|ed)|in silico|numerical (?:model\w*|experiments?|stud\w*)|"
                           r"computer model\w*|synthetic data|theoretical(?:ly)?",
             "field": r"field (?:trials?|experiments?|stud(?:y|ies)|tests?|conditions|measurements?|"
                      r"observations?|data)|real-world|in the wild|in practice|operational (?:use|deployment)|"
                      r"commercial(?:ly)? (?:deployed|deployments?|plants?|operation\w*)|full-scale"},
    "role": {"novice": r"novices?|beginners?|inexperienced|lay(?:people|persons?| users)|non-?experts?|"
                       r"amateurs?|junior",
             "expert": r"experts?|experienced|professionals?|specialists?|veterans?|skilled"},
    "employment": {"employed": r"employed (?:adults|people|workers|individuals|women|men)|full-time workers",
                   "unemployed": r"unemployed|jobless"},
    "hand": {"smoker": r"(?<!non-)(?<!non)(?<!never )smokers", "nonsmoker": r"non-?smokers|never[- ]smokers"},
}
_POP_RE = {k: {g: re.compile(rf"(?<![\w-])(?:{p})(?![\w-])", re.I) for g, p in v.items()} for k, v in _POPS.items()}
# Groups that overlap in ordinary use.
_OVERLAP = [{"child", "infant"}, {"child", "adolescent"}, {"adult", "elderly"}, {"adolescent", "adult"}]
_LOOSE_POPS = {"material", "mode", "role", "water", "crop", "climate", "sector", "health"}

_PLACES = r"""afghanistan:afghan albania:albanian algeria:algerian argentina:argentinian|argentine australia:australian
austria:austrian bangladesh:bangladeshi belgium:belgian bolivia:bolivian brazil:brazilian cambodia:cambodian
cameroon:cameroonian canada:canadian chile:chilean china:chinese colombia:colombian cuba:cuban
denmark:danish egypt:egyptian ethiopia:ethiopian finland:finnish france:french germany:german ghana:ghanaian
greece:greek hungary:hungarian india:indian indonesia:indonesian iran:iranian iraq:iraqi ireland:irish
israel:israeli italy:italian japan:japanese jordan:jordanian kenya:kenyan korea:korean malaysia:malaysian
mexico:mexican morocco:moroccan mozambique:mozambican myanmar:burmese nepal:nepali|nepalese
netherlands:dutch nigeria:nigerian norway:norwegian pakistan:pakistani peru:peruvian philippines:filipino|philippine
poland:polish portugal:portuguese romania:romanian russia:russian rwanda:rwandan senegal:senegalese
singapore:singaporean spain:spanish sweden:swedish switzerland:swiss syria:syrian taiwan:taiwanese
tanzania:tanzanian thailand:thai turkey:turkish uganda:ugandan ukraine:ukrainian venezuela:venezuelan
vietnam:vietnamese zambia:zambian zimbabwe:zimbabwean
britain:british|england|english|scotland|scottish|wales|welsh|uk|united_kingdom
america:american|usa|united_states|u\.s\.|new_england|new_mexico
australia:new_south_wales
punjab:punjabi kerala:keralite gujarat:gujarati bengal:bengali bihar:bihari maharashtra:maharashtrian
karnataka:kannada rajasthan:rajasthani haryana:haryanvi assam:assamese odisha:orissa telangana:telangana
california:californian texas:texan florida:floridian""".replace("\\.", ".")
_PLACE_OF = {}
for _item in _PLACES.split():
    _k, _v = _item.split(":")
    for _w in [_k, *_v.split("|")]:
        _PLACE_OF[_w.replace("_", " ")] = _k
_PLACE_RE = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, _PLACE_OF), key=len, reverse=True))
                       + r")(?![\w-])", re.I)
_INDIAN = set("punjab kerala gujarat bengal bihar maharashtra karnataka rajasthan haryana assam odisha "
              "telangana".split())
_US = {"california", "texas", "florida"}
_REGION = {"india": _INDIAN, "america": _US}


def _places(text):
    out = {}
    for m in _PLACE_RE.finditer(text):
        w = m[1].casefold()
        if w in ("english", "polish", "jordan", "turkey", "welsh", "french", "german", "spanish", "chinese",
                 "arabic", "russian", "japanese", "korean", "dutch", "greek", "italian", "portuguese",
                 "swedish", "thai", "vietnamese", "bengali", "kannada", "gujarati", "punjabi", "irish") \
                and (not m[1][0].isupper() or re.match(r"\s+(?:language|speakers?|speaking|translat\w*|texts?|"
                                                       r"proficiency|learners?|medium|literature|words?|"
                                                       r"as a|classes|course|instruction)", text[m.end():], re.I)
                     or re.search(r"(?:speak\w*|learn\w*|in|into|from|teach\w*)\s+$", text[:m.start()], re.I)
                     and w not in ("jordan", "turkey")
                     and not re.match(r"\s+(?:adults?|adolescents?|children|patients?|women|men|workers?|"
                                      r"households?|students?|farmers?|firms?|companies|cities|villages|"
                                      r"schools?|hospitals?|participants|cohorts?|populations?|infants?|"
                                      r"consumers?|voters?|banks?|universities)\b", text[m.end():], re.I)):
            continue
        if w in ("america", "american") and re.search(r"(?:latin|south|central|north)\s+$", text[:m.start()], re.I):
            continue
        if w == "guinea":
            continue
        if w in ("indian", "indians") and re.search(r"(?:american|native)\s+$", text[:m.start()], re.I):
            continue
        out.setdefault(_PLACE_OF[w], m[1])
    return out


def _place_clash(a, b):
    for x in a:
        for y in b:
            if x == y or y in _REGION.get(x, ()) or x in _REGION.get(y, ()):
                return False
    return bool(a) and bool(b)


# An animal named as food, a pest, a pet or a device is not the population studied.
_NOT_SUBJECT = re.compile(
    r"\b(?:fish|salmon|tuna|chicken|poultry|cow'?s?|goat'?s?|swine|insect|dog|cats?|bird|mosquito|rat|mouse)"
    r"[- ](?:consumption|intake|oil|oils|nets?|ownership|owners?|owning|bites?|repellents?|control|milk|meat|"
    r"products?|allerg\w*|dander|clicks?|clicking|pointers?|cursors?|buttons?|movements?|input|events?|"
    r"eggs?|soup|broth|manure|dung|farmers?|keepers?|walkers?|walking|handlers?)\b|"
    r"\b(?:eat\w*|ate|eaten|consum\w*|intake of|own\w*|keep\w*|walk\w*|click\w*|bitten by|bites? (?:of|from|by))"
    r"\s+(?:(?:a|an|the|more|less|oily|fatty|fresh|their|of)\s+)*"
    r"(?:fish|salmon|chicken|poultry|insects?|dogs?|cats|mosquito(?:es)?)\b|"
    r"\b(?:computer|optical|wireless|keyboard and|keyboard or|with a|using a|use a|uses a|used a)\s+mouse\b|"
    r"\bmouse\s+(?:and|or)\s+keyboard\b", re.I)


def _pops(text):
    out = {}
    text = _NOT_SUBJECT.sub(" ", text)
    for k, groups in _POP_RE.items():
        for g, rx in groups.items():
            m = rx.search(text)
            if m:
                out.setdefault(k, {})[g] = m[0]
    return out


_GENERAL = re.compile(r"\b(?:in general|generally speaking|across (?:all|the board|populations|species|ages|"
                      r"age groups|countries|settings|contexts|the population|society)|"
                      r"(?:the )?(?:general|whole|entire|wider|broader|overall|global|world(?:'s)?) population|"
                      r"population[- ]wide|for (?:everyone|everybody|anyone|anybody|all people|people generally|"
                      r"humans generally|all humans|all patients|all adults|all ages|all groups)|"
                      r"(?:people|humans|patients|individuals|adults|populations|organisms|animals|societies|"
                      r"countries|economies|firms|students|users|crops|ecosystems) (?:in general|generally|"
                      r"everywhere|worldwide|globally|universally|at large|of all ages|of any age|"
                      r"regardless)|regardless of (?:age|sex|gender|species|setting|context|location|country|"
                      r"population|income)|irrespective of (?:age|sex|gender|species|setting|context|location|"
                      r"country|population|income)|universally|in all (?:populations|species|settings|contexts|"
                      r"countries|age groups|cases|patients|humans|people)|worldwide|globally|"
                      r"around the world|across the (?:world|globe)|throughout the world|society as a whole|"
                      r"humanity|humankind|mankind|anyone|anybody)\b", re.I)
_BROAD = re.compile(r"\b(?:general\w*|universal\w*|global\w*|world\w*|international\w*|all|every\w*|any\w*|"
                    r"regardless|irrespective|across|throughout|broad\w*|wide\w*|overall|population|"
                    r"human\w*|people|society|countries|nations|everywhere|common\w*|typical\w*|usual\w*|"
                    r"most|many|various|diverse|multiple|several|meta-analy\w*|systematic review)\b", re.I)
_NARROW = re.compile(r"\b(?:in (?:a|one|this|the present|our) (?:single|small|pilot|case|laboratory|lab|"
                     r"single-cent(?:er|re)|cohort|sample|village|district|hospital|school|city|region)|"
                     r"single[- ](?:cent(?:er|re)|site|institution|country|village|hospital|school|city|"
                     r"cohort|case)|case study|pilot (?:study|trial|project)|small (?:sample|cohort|trial|study)|"
                     r"this (?:cohort|sample|village|district|region|population|hospital|school|community)|"
                     r"(?:only|solely|exclusively|specifically) (?:in|among|for)|limited to|restricted to|"
                     r"confined to|specific to)\b", re.I)


def swapped_population(claim, quote, passage=""):
    claim, quote = _clean(claim), _clean(quote)
    whole = (_clean(passage) + " " + quote) if passage else quote
    shared = _set(claim) & _set(quote)
    if len(shared) < 2:
        return ""
    if bool(_NEGWORD.search(claim)) != bool(_NEGWORD.search(quote)):
        return ""  # "Children cannot consent" beside "Adults can consent".
    signs = [{(m["axis"], m["s"]) for m in _moves(t)} for t in (claim, quote)]
    if signs[0] and signs[1] and not signs[0] & signs[1]:
        return ""
    mine, theirs = _pops(claim), _pops(quote)
    if mine and theirs:
        known = _pops(whole)
        for k, groups in mine.items():
            other = theirs.get(k)
            if not other or set(groups) & set(known.get(k, {})):
                continue
            if any(g in o and h in o for g in groups for h in other for o in _OVERLAP):
                continue
            if k == "species":
                if "human" in other and set(other) == {"human"} and not re.search(
                        r"\b(?:patients?|humans?|participants|volunteers|clinical|men|women|children)\b",
                        quote, re.I):
                    continue
                if set(other) == {"cell"} or set(groups) == {"cell"}:
                    if not re.search(r"\b(?:in vitro|cell cultures?|cell lines?|cultured cells|organoids?)\b",
                                     claim + " " + quote, re.I):
                        continue
                if "human" in groups and not re.search(r"\b(?:humans?|human beings?|patients?|people|"
                                                       r"in human|clinical)\b", claim, re.I):
                    continue
            if k in _LOOSE_POPS:
                g = next(iter(groups.values()))
                if len(shared) < 3 or not re.search(
                        rf"\b(?:in|among|amongst|for|on|across|within|of|to)\s+(?:[\w-]+\s+){{0,3}}{re.escape(g)}|"
                        rf"^{re.escape(g)}|\b{re.escape(g)}\s+(?:\w+\s+)?(?:crops?|plants?|fields?|yields?|"
                        r"farmers|structures?|bridges?|beams?|frames?|buildings?|species|fish|ecosystems?|"
                        r"environments?|regions?|climates?|forests?|zones?|waters?|soils?|trials?|conditions|"
                        r"users?|workers?|programmers?|developers?|drivers?|nurses?|teachers?|settings?|"
                        r"deployments?|studies|data)\b", claim, re.I):
                    continue
                if k == "mode" and not re.search(r"simulat|in silico|numerical", quote + claim, re.I):
                    continue
                if k == "material" and not re.search(r"\b(?:structures?|bridges?|beams?|frames?|buildings?|"
                                                     r"pipes?|columns?|joints?|panels?)\b", claim, re.I):
                    continue
            if k == "setting" and re.search(r"\bmigra\w*|\bmoved?\b|\bmoving\b|\bexodus\b|urbani[sz]",
                                            claim + " " + quote, re.I):
                continue  # Leaving villages and arriving in cities is one movement.
            if k == "age" and re.search(r"\b(?:later in life|later life|in later|decades later|years later|"
                                        r"life[- ]?course|longitudinal|grown up|grow up|as adults)\b",
                                        claim + " " + quote, re.I):
                continue  # The same people at two ages.
            if k == "sex" and re.search(r"\b(?:maternal|paternal)\b", " ".join([*groups.values(), *other.values()]),
                                        re.I):
                continue
            if _CONTRAST.search(claim) and _NEGWORD.search(claim):
                continue
            g, h = next(iter(groups.values())), next(iter(other.values()))
            return (f"The claim changes the group studied to '{g}'; the supporting sentences concern '{h}'.")
    pa = _places(claim)
    if pa:
        pb = _places(quote)
        if pb and _place_clash(pa, _places(whole)) and len(shared) >= 3:
            return (f"The claim changes the group studied to '{next(iter(pa.values()))}'; the supporting "
                    f"sentences concern '{next(iter(pb.values()))}'.")
    gen = _GENERAL.search(claim)
    if gen and not _BROAD.search(whole) and not _GENERAL.search(whole) and not _MAYBE.search(claim) \
            and not _NEGWORD.search(claim):
        narrow = _NARROW.search(quote)
        specific = next((v for k in ("species", "age", "health", "setting", "school", "income", "scale")
                         for g, v in theirs.get(k, {}).items() if g not in ("human", "adult")), "")
        specific = specific or (narrow[0] if narrow else "") or next(iter(_places(quote).values()), "")
        if specific and not (mine and any(set(mine[k]) & set(theirs.get(k, {})) for k in mine)):
            return (f"The claim widens the group studied ('{gen[0]}'); the supporting sentences concern "
                    f"'{specific}'.")
    return ""


# ------------------------------------------------------------------ uncertainty

_SOFTEN = re.compile(r"\b(?:may|might|could|possibly|perhaps|potentially|presumably|putative(?:ly)?|"
                     r"plausibl[ey]|conceivabl[ey]|arguably|speculat\w*|hypothesi[sz]\w*|conjectur\w*|"
                     r"postulat\w*|tentative(?:ly)?|preliminary|inconclusive|unclear|uncertain(?:ty)?|"
                     r"unproven|unconfirmed|unverified|it is possible|possible that|possibilit(?:y|ies)|"
                     r"(?:appears?|appeared|seems?|seemed) to|(?:is|are|was|were) (?:thought|believed|"
                     r"suspected|hypothesi[sz]ed|supposed|assumed) to|(?:we|authors?|researchers?) "
                     r"(?:suspect|believe|propose|posit|theori[sz]e)|suggest(?:s|ed|ing)? that|"
                     r"suggestive|likely|probabl[ey]|promising|warrants? further|further (?:research|stud\w*|"
                     r"investigation|work|trials?)|remains? to be|yet to be|not yet|limited evidence|"
                     r"weak evidence|mixed evidence|insufficient evidence|early evidence|emerging evidence|"
                     r"some evidence|pilot)\b", re.I)
_EPISTEMIC = re.compile(r"\b(?:may|might|could|possibly|perhaps|potentially|presumably|putative(?:ly)?|"
                        r"plausibl[ey]|conceivabl[ey]|speculat\w*|hypothesi[sz]\w*|conjectur\w*|postulat\w*|"
                        r"tentative(?:ly)?|preliminary|inconclusive|unclear|uncertain|unproven|unconfirmed|"
                        r"unverified|it is possible|possible that|the possibility|"
                        r"(?:is|are|was|were) (?:thought|believed|suspected|supposed|assumed) to|"
                        r"(?:we|authors?|researchers?) (?:suspect|posit|theori[sz]e)|suggestive|"
                        r"remains? to be|yet to be|limited evidence|weak evidence|insufficient evidence|"
                        r"whether)\b", re.I)
_KEEPS = re.compile(r"\b(?:may|might|could|can|would|should|possibl\w*|perhaps|potential\w*|presum\w*|putative|"
                    r"plausib\w*|conceivab\w*|arguab\w*|speculat\w*|hypothes\w*|conjectur\w*|postulat\w*|"
                    r"tentativ\w*|preliminar\w*|inconclusiv\w*|unclear|uncertain\w*|unproven|unconfirmed|"
                    r"unverified|appear\w*|seem\w*|thought|believ\w*|belief|suspect\w*|suppos\w*|assum\w*|"
                    r"suggest\w*|likel\w*|unlikel\w*|probab\w*|promis\w*|propos\w*|posit\w*|theori[sz]\w*|"
                    r"theor(?:y|ies|etical)|whether|if|whether|indicat\w*|imply|implies|implied|hint\w*|"
                    r"point(?:s|ed|ing)? (?:to|toward)|consistent with|compatible with|in line with|"
                    r"candidate|explor\w*|investigat\w*|examin\w*|stud(?:y|ied|ying) (?:how|the)|test\w*|"
                    r"evaluat\w*|assess\w*|aim\w*|seek\w*|sought|expect\w*|anticipat\w*|estimat\w*|"
                    r"predict\w*|project\w*|forecast\w*|envisag\w*|envision\w*|intend\w*|plan\w*|"
                    r"hope\w*|offer\w*|opportun\w*|prospect\w*|emerging|early|initial|limited|some|"
                    r"partial\w*|partly|often|sometimes|tend\w*|generally|typically|usually|largely|"
                    r"mostly|reportedly|allegedly|apparently|ostensibly|purportedly|supposedly|"
                    r"according to|claim\w*|argu\w*|contend\w*|maintain\w* that|view\w*|consider\w*|"
                    r"regard\w*|interpret\w*|attribut\w*|associat\w*|linked|link|relat\w*|correlat\w*|"
                    r"further|future|need\w*|requir\w*|warrant\w*|question\w*|debat\w*|controvers\w*|"
                    r"disput\w*|contest\w*|unknown|doubt\w*|capable|capab\w*|abilit\w*|able|"
                    r"permit\w*|permission|entitled|authori[sz]ed|capacity to|stands? to|surmis\w*|"
                    r"infer(?:s|red|ring)?|inference|tied to|chance|"
                    r"allow\w*|enabl\w*|help\w*|support\w*|contribut\w*|feasible|feasib\w*|viable|"
                    r"model\w*|simulat\w*|scenario\w*|recommend\w*|advis\w*|encourag\w*|call\w* for|"
                    r"urg\w*|to (?:determine|understand|identify|clarify|verify|confirm|validate)|"
                    r"research\w* (?:on|into)|evidence (?:is|remains)|remains?|ongoing|under|"
                    r"approximately|about|around|roughly|nearly|almost|up to|or so|idea|notion|"
                    r"premise|proposition|framework|approach|avenue|direction|option|alternative|"
                    r"mechanism|explanation|account|rationale|motivat\w*|inspir\w*|inform\w*)\b", re.I)
_FIRM = re.compile(r"\b(?:definitely|certainly|conclusively|definitively|undoubtedly|undeniably|unquestionably|"
                   r"indisputably|unequivocally|irrefutably|incontrovertibly|categorically|decisively|"
                   r"unambiguously|surely|assuredly|clearly|obviously|evidently|invariably|inevitably|"
                   r"necessarily|beyond (?:any |all |reasonable )?doubt|without (?:a |any )?doubt|"
                   r"no doubt|there is no question|for certain|with certainty|"
                   r"(?:is|are|was|were|has been|have been|been) (?:well[- |firmly |clearly |now )?"
                   r"(?:established|confirmed|proven|proved|demonstrated|settled|verified|validated|"
                   r"conclusive|definitive|certain|clear|undeniable|indisputable|unequivocal|decisive|"
                   r"unambiguous|irrefutable|compelling|overwhelming|incontrovertible)|"
                   r"(?:establish|confirm|demonstrat|verif|validat|settl|cement)(?:s|es|ed|ing)?\s+"
                   r"(?:that|beyond|conclusively|definitively)|"
                   r"(?:conclusive|definitive|decisive|irrefutable|incontrovertible|unequivocal|compelling|"
                   r"overwhelming|unambiguous|firm|solid|strong|clear|robust|convincing|ample|abundant|"
                   r"extensive|substantial)\s+(?:evidence|proof|confirmation|support|demonstration)|"
                   r"(?:well|firmly|widely)[- ](?:established|known|documented|accepted|proven|recognised|"
                   r"recognized)|it is (?:a )?(?:known|fact|accepted|established|clear|evident|obvious)|"
                   r"(?:is|are) known to|(?:known|shown|found|proven) to (?:cause|prevent|cure|reduce|"
                   r"increase|improve)|(?:has|have) been shown to|(?:shows?|showed|shown) that|"
                   r"(?:an? |the )?(?:established|confirmed|proven|definite|settled|undisputed) "
                   r"(?:fact|cause|link|effect|benefit|cure|treatment|mechanism|finding|result|conclusion)|"
                   r"guarantee[sd]?|ensures? that|will (?:definitely |certainly )?(?:cause|prevent|cure|"
                   r"eliminate|reduce|increase|improve|lead|result))\b".replace("well[- |", "well[- ]|"), re.I)
_VERY_FIRM = re.compile(r"definitely|certainly|conclusiv|definitiv|undoubtedly|undeniabl|unquestionabl|"
                        r"indisputabl|unequivocal|irrefutabl|incontrovertibl|categorically|decisiv|"
                        r"unambiguous|surely|assuredly|invariably|inevitably|doubt|no question|certain|"
                        r"proven|proved|proof|settled|established|establish|confirm|compelling|overwhelming|"
                        r"undisputed|definite\b|guarantee|well[- ](?:known|documented|accepted)|"
                        r"firmly|is a fact|is fact", re.I)
_SOURCED_FIRM = re.compile(r"\b(?:prov(?:e|es|ed|en|ing)|proof|demonstrat\w*|confirm\w*|establish\w*|"
                           r"conclusiv\w*|definit\w*|certain\w*|clear(?:ly)?|show(?:s|ed|n|ing)?|found|"
                           r"reveal\w*|verif\w*|validat\w*|well[- ]known|known|widely|strong\w*|robust|"
                           r"compelling|convincing|substantial|significant\w*|consistent\w*|evidence "
                           r"(?:that|of|for)|conclu\w*|determin\w*|identif\w*|observ\w*|document\w*|"
                           r"guarantee\w*|ensur\w*|will|must|always|inevitabl\w*|obvious\w*|evident\w*)\b",
                           re.I)
_DOUBTS = re.compile(r"\b(?:not|no|never|cannot|can't|whether|if|yet|unproven|neither|nor|without(?! (?:a |any )?"
                     r"doubt)|hardly|unlikely|need\w*|requir\w*|to be|would|should|until|unless|lack\w*|"
                     r"insufficient|inconclusive|difficult|hard|impossible|unable|fail\w*|before|once|"
                     r"pending|awaiting|sought|seek\w*|aim\w*|attempt\w*|tr(?:y|ies|ied|ying)|hoped?|"
                     r"little|few|scant|scarce|limited|absence|absent|unclear|uncertain|disput\w*|"
                     r"question\w*|challeng\w*|doubt(?:ed|ful|s)|claims? to|purport\w*|supposedly|"
                     r"allegedly|assum\w*)\b|n't", re.I)


def _hedged_part(sentence):
    """(hedge, the content it qualifies) for an epistemic hedge in a source sentence."""
    for m in _EPISTEMIC.finditer(sentence):
        w = m[0].casefold()
        before, after = sentence[:m.start()], sentence[m.end():]
        if w == "may" and m[0] == "May" and before.strip():
            continue
        if w == "could" and not re.match(r"\s+(?:be|have|lead|cause|help|explain|contribute|reduce|increase|"
                                         r"improve|result|affect|play|represent|reflect|indicate|provide|"
                                         r"offer|serve|become|potentially|also|therefore|thus)\b", after, re.I):
            continue
        if w == "whether":
            continue
        if w == "may" and re.match(r"\s+(?:also\s+)?(?:refer to (?:the )?(?:appendix|section|chapter|table|figure|supplement)|"
                                   r"consult|wish to|choose to|opt to|vote|resign|petition|waive|delegate|sue|"
                                   r"revoke|veto|appoint|grant|apply for|apply to the|withdraw from|enter into)\b", after, re.I):
            continue  # A permission or an option, which states no doubt.
        if w in ("preliminary", "tentative", "tentative") and not re.match(
                r"\s+(?:\w+\s+)?(?:evidence|results?|findings?|data|stud\w*|analys\w*|indications?|"
                r"conclusions?|observations?|trials?|investigations?|work|support|links?|associations?)",
                after, re.I):
            continue
        if w in ("uncertain", "unclear") and not re.search(r"\b(?:is|are|was|were|remains?|remained|be|"
                                                           r"still|largely|currently)\s+$", before, re.I):
            continue
        if w == "the possibility" and not re.match(r"\s+(?:that|of)\b", after):
            continue
        if w == "potentially" and re.match(r"\s+(?:harmful|toxic|hazardous|dangerous|avoidable|preventable|"
                                           r"inappropriate|relevant|eligible|available|modifiable|"
                                           r"confounding|infectious|pathogenic|lethal|fatal|life)", after, re.I):
            continue
        return m[0], sentence
    return "", ""


def inflated_certainty(claim, quote):
    claim, quote = _clean(claim), _clean(quote)
    parts = sentences(quote) or [quote]
    mine = _set(claim)
    if len(mine) < 2:
        return ""
    best = max(parts, key=lambda p: len(mine & _set(p)))
    shared = mine & _set(best)
    if len(shared) < 2:
        return ""
    firm = next((f for f in _FIRM.finditer(claim) if _VERY_FIRM.search(f[0])), None) or _FIRM.search(claim)
    near = claim
    if firm:
        near = re.split(r"[;,]|\b(?:but|while|whereas|although|though|and)\b", claim[:firm.start()])[-1] \
            + firm[0] + re.split(r"[;,]|\b(?:but|while|whereas|although|though)\b", claim[firm.end():])[0]
        if len(near.split()) < 5:
            near = claim
        local = _set(claim[max(0, firm.start() - 80):firm.end() + 120])
        cand = max(parts, key=lambda p: (bool(_SOFTEN.search(p)) and len(local & _set(p)) >= 2, len(local & _set(p))))
        if len(local & _set(cand)) >= 2:
            best, shared = cand, mine & _set(cand)
    if firm and not _DOUBTS.search(near.replace("no doubt", "").replace("there is no question", "")) \
            and not _SOFTEN.search(near) and not re.search(r"\b(?:may|might|could|can)\b", near):
        very = bool(_VERY_FIRM.search(firm[0]))
        hedge, _ = _hedged_part(best)
        if not hedge and very:
            h = _SOFTEN.search(best)
            if h and not re.match(r"pilot|promising|likely|probabl", h[0], re.I):
                hedge = h[0]
            elif h and re.search(r"\b(?:is|are|was|were|be)\s+(?:\w+\s+)?likely\b|\blikely to\b|\bprobably\b",
                                 best, re.I):
                hedge = h[0]
        if hedge:
            others = " ".join(p for p in parts if p != best and len(mine & _set(p)) >= 2)
            rest = best
            if very:
                blocking = re.search(r"\b(?:prov(?:e|es|ed|en)|proof|demonstrat\w*|confirm\w*|establish\w*|"
                                     r"conclusiv\w*|definit\w*|certain\w*|clearly|well[- ]known)\b",
                                     rest + " " + others, re.I)
                # "was not confirmed" and "to confirm" do not make the source firm.
                if blocking and re.search(r"\b(?:to|not|be|yet|further|whether)\s+(?:\w+\s+)?$",
                                          (rest + " " + others)[:blocking.start()], re.I):
                    blocking = None
                if not blocking:
                    # The source itself uses the word, outside the reach of the hedge.
                    root = _VERY_FIRM.search(firm[0])[0].casefold()[:6]
                    cut = rest.find(hedge)
                    for own in re.finditer(rf"\b{re.escape(root)}", rest, re.I):
                        apart = own.start() < cut or re.search(r"[,;]|\b(?:but|while|whereas|although)\b",
                                                               rest[cut:own.start()], re.I)
                        lead_in = rest[max(0, own.start() - 30):own.start()]
                        if apart and not _DOUBTS.search(lead_in) and not re.search(r"\bto\s+$", lead_in, re.I):
                            blocking = own
                            break
            else:
                blocking = _SOURCED_FIRM.search(rest + " " + others)
                if re.search(r"\bwhether\b", rest, re.I):
                    blocking = None
            if not blocking and len(shared) >= min(3 if not very and not re.search(r"\bwhether\b", rest, re.I)
                                                   else 2, len(mine)) \
                    and (very or len(shared) >= 0.5 * len(mine)):
                return (f"The claim states as a certainty ('{firm[0]}') what the supporting sentences give "
                        f"only as a possibility ('{hedge}').")
        return ""
    # A plain assertion of what the source only entertains.
    if firm or _KEEPS.search(claim) or _NEGWORD.search(claim) or _HYPO.search(claim) \
            or re.search(r"\bprov(?:e|es|ed|en|ing)\b", claim, re.I):
        return ""
    hedge, _ = _hedged_part(best)
    if not hedge or re.match(r"could|potentially|preliminary|tentative|limited|weak|insufficient|remains?|"
                             r"yet|the possibility|suggestive|unclear|uncertain|inconclusive", hedge, re.I):
        return ""
    if _SOURCED_FIRM.search(best) or len(_EPISTEMIC.findall(best)) > 2:
        return ""
    if any(p != best and len(mine & _set(p)) >= 2 and not _EPISTEMIC.search(p) for p in parts):
        return ""
    at = best.find(hedge)
    scope = _set(best[at:])
    if len(mine & scope) < min(2, len(scope)) or not scope or len(shared) < 3 or len(shared) < 0.6 * len(mine):
        return ""
    verb = re.match(r"\s*(?:(?:\w+ly|also|not|have|be|been)\s+)*([a-z]{3,})", best[at + len(hedge):], re.I)
    kept = verb and any(_same_verb(verb[1], w) for w in _WORD.findall(claim))
    if not kept and not re.search(r"\b(?:caus\w*|lead\w*|led|result\w*|increas\w*|decreas\w*|reduc\w*|"
                                  r"rais\w*|lower\w*|improv\w*|worsen\w*|prevent\w*|protect\w*|cur(?:e|es|ed)|"
                                  r"treat\w*|explain\w*|driv\w*|drove|trigger\w*|induc\w*|inhibit\w*|"
                                  r"promot\w*|enhanc\w*|impair\w*|damag\w*|harm\w*|sustain\w*|maintain\w*|"
                                  r"slow\w*|accelerat\w*|boost\w*|originat\w*|kill\w*|destroy\w*|"
                                  r"eliminat\w*|block\w*|alter\w*|affect\w*|influenc\w*|determin\w*|"
                                  r"reflect\w*|stem\w*|aris\w*|arose|due to|because|responsible|"
                                  r"effective|beneficial|harmful|safe|superior|outperform\w*|spread\w*|"
                                  r"regulat\w*|modulat\w*|suppress\w*|stimulat\w*|disrupt\w*|"
                                  r"underl\w*|underpin\w*|shap\w*|govern\w*|control\w*|produc\w*|"
                                  r"generat\w*|creat\w*|form\w*|evolv\w*|emerg\w*|deriv\w*|"
                                  r"is|are|was|were)\b", claim, re.I):
        return ""
    return (f"The claim states as a certainty what the supporting sentences give only as a possibility "
            f"('{hedge}').")


# ------------------------------------------------------------------ negation

_NEGATOR = re.compile(
    rf"\b(?:(?:{_AUXW})\s+(?:\w+ly\s+)?(?:not|never)|cannot|can\s+not|(?:do|does|did|is|are|was|were|has|have|"
    r"had|could|would|should|ca|wo|must|need)n't|never|fail(?:s|ed|ing)?\s+to|"
    rf"(?:is|are|was|were|be|been)\s+(?:unable|incapable)\s+(?:to|of)|(?:unable|incapable)\s+(?:to|of))"
    r"\s+(?:(?:\w+ly|be|been|being|have|ever|yet|also|even|necessarily)\s+)*(?P<verb>[a-z]{3,})\b", re.I)
_NULL = re.compile(
    r"\b(?:(?:ha(?:s|ve|d)|show(?:s|ed|n)?|exhibit(?:s|ed)?|exert(?:s|ed)?|produc(?:e|es|ed)|yield(?:s|ed)?|"
    r"f(?:i|ou)nd|found|observ(?:e|es|ed)|detect(?:s|ed)?|reveal(?:s|ed)?|report(?:s|ed)?|provid(?:e|es|ed)|"
    r"offer(?:s|ed)?|there (?:is|are|was|were)|with|saw|see|sees|made|mak(?:e|es)|led to|lead(?:s)? to|"
    r"result(?:s|ed)? in|caus(?:e|es|ed)|confer(?:s|red)?|gave|giv(?:e|es)|brought|bring(?:s)?)\s+"
    r"(?:no|little or no|little to no|negligible|zero|minimal)\s+(?:(?:statistically|clinically|measurable|"
    r"detectable|observable|discernible|appreciable|significant|clear|real|meaningful|notable|apparent|"
    r"consistent|overall|direct|causal|net|such|any|major|substantial)\s+)*"
    r"(?P<what>effects?|impacts?|influence|benefits?|improvements?|differences?|changes?|associations?|"
    r"relationships?|correlations?|links?|connections?|evidence|reductions?|increases?|decreases?|gains?|"
    r"advantages?|protection|bearing|role|alterations?)"
    r"|(?P<what2>unaffected|unchanged|unaltered|unrelated|independent|ineffective|inefficacious|"
    r"ineffectual|insensitive|unresponsive|not (?:statistically )?significant|non-?significant|"
    r"insignificant|negligible|no different|indistinguishable|comparable|similar)"
    r"|(?:did|do|does|could|can)\s*(?:not|n't)\s+(?:\w+ly\s+)?(?P<what3>affect|influence|alter|change|impact|"
    r"improve|reduce|increase|decrease|lower|raise|differ|vary|modify|help|benefit|prevent|protect|enhance|"
    r"impair|depend|matter|predict|correlate|outperform|work)"
    r"|(?:was|were|is|are|has|have|had)\s*(?:not|n't)\s+(?:been\s+)?(?:\w+ly\s+)?(?P<what4>associated|"
    r"related|linked|correlated|affected|influenced|altered|changed|improved|reduced|increased|different|"
    r"effective|beneficial|dependent|superior|better|predictive|found|observed|detected|shown)"
    r"|(?:absence|lack) of (?:an? |any )?(?:\w+ )?(?P<what5>effect|association|correlation|relationship|"
    r"evidence|benefit|difference|link|improvement)"
    r"|fail(?:s|ed)? to (?P<what6>affect|influence|alter|change|improve|reduce|increase|decrease|lower|"
    r"raise|show|demonstrate|find|detect|prevent|protect|enhance|produce|replicate|confirm))\b", re.I)
_EFFECT = re.compile(
    r"\b(?:(?:significant(?:ly)?|substantial(?:ly)?|marked(?:ly)?|strong(?:ly)?|clear(?:ly)?|considerabl[ey]|"
    r"notabl[ey]|meaningful(?:ly)?|dramatic(?:ally)?|sharp(?:ly)?|great(?:ly)?|major|positive(?:ly)?|"
    r"negative(?:ly)?|direct(?:ly)?|causal(?:ly)?|important|pronounced|sizeable|sizable|modest(?:ly)?|"
    r"measurable|beneficial|protective|adverse|detrimental|harmful)\s+(?:\w+\s+)?"
    r"(?:effects?|impacts?|influence|benefits?|improv\w*|differ\w*|chang\w*|associat\w*|relat\w*|correlat\w*|"
    r"link\w*|reduc\w*|increas\w*|decreas\w*|rais\w*|lower\w*|affect\w*|alter\w*|enhanc\w*|higher|lower|"
    r"greater|better|worse|gains?|role|boost\w*|declin\w*|drop\w*)"
    r"|(?:affect|influenc|alter|chang|impact|improv|reduc|increas|decreas|lower|rais|enhanc|boost|impair|"
    r"worsen|modif|diminish|elevat|inhibit|suppress|prevent|protect|benefit|promot|hinder|outperform|"
    r"depend|predict|caus|determin|shap|driv)(?:e|es|s|ed|d|ing|ies|ied)?"
    r"|(?:is|are|was|were)\s+(?:\w+ly\s+)?(?:associated|related|linked|correlated|affected|influenced|"
    r"effective|beneficial|dependent|superior|better|higher|lower|greater|predictive|responsible)"
    r"|(?:has|have|had|exerts?|exerted|shows?|showed|produces?|produced|yields?|yielded|leads? to|led to|"
    r"results? in|resulted in|found|provides?|provided|confers?|conferred)\s+(?:an?\s+)?(?:\w+\s+)?"
    r"(?:effect|impact|influence|benefit|improvement|difference|change|association|relationship|"
    r"correlation|link|reduction|increase|decrease|gain|advantage|protection|evidence)s?"
    r"|differ(?:s|ed)?|var(?:y|ies|ied)|correlat(?:e|es|ed)|(?:leads?|led) to|results? in|resulted in)\b",
    re.I)
_NULLISH = re.compile(r"\b(?:not|no|never|neither|nor|none|nothing|cannot|without|hardly|rarely|seldom|barely|"
                      r"fail\w*|lack\w*|absen\w*|unable|unlikely|insufficient|negligible|little|few|minimal\w*|"
                      r"marginal\w*|modest|slight\w*|small|minor|weak\w*|limited|trivial|free|independent\w*|"
                      r"regardless|irrespective|unaffected|unchanged|unaltered|unrelated|insignificant|"
                      r"non-?\w+|ineffective|ineffectual|insensitive|unresponsive|inconsistent|inconclusive|"
                      r"null|nil|zero|stable|stabili[sz]\w*|constant|steady|similar\w*|comparable|equal\w*|"
                      r"equivalent|same|identical|indistinguishable|unchang\w*|remain\w*|persist\w*|"
                      r"maintain\w*|preserv\w*|retain\w*|kept|keep\w*|held|hold\w*|stay\w*|immune|"
                      r"resilient|robust|insensitive|neutral|mixed|unclear|uncertain|whether|if|unless|"
                      r"despite|although|though|however|but|yet|whereas|while|except|only|instead|rather|"
                      r"contrary|despite|even|regardless|irrespective|avoid\w*|resist\w*|tolerat\w*|"
                      r"withst\w*|surviv\w*|investigat\w*|examin\w*|evaluat\w*|assess\w*|test\w*|stud(?:y|ied)|"
                      r"explor\w*|analy[sz]\w*|measur\w*|compar\w*|estimat\w*|determin\w* (?:the|whether)|"
                      r"effect of|effects of|impact of|impacts of|influence of|role of|relationship between|"
                      r"association between|aim\w*|expect\w*|assum\w*|hypothes\w*|would|should|could|might|"
                      r"may|question\w*|doubt\w*|disput\w*|challeng\w*|contradict\w*|refut\w*|reject\w*|"
                      r"contrary|myth|belie\w*|claim\w*|argu\w*|supposed\w*|purported\w*|perceiv\w*|"
                      r"diminish\w* returns|attenuat\w*|disappear\w*|vanish\w*|eliminat\w*|remov\w*|"
                      r"adjust\w*|controll\w*|confound\w*|account\w* for)\b|n't", re.I)
_SKIPV = {"only", "just", "merely", "solely", "simply", "always", "necessarily", "fully", "completely",
          "entirely", "exceed", "surpass", "have", "been", "being", "known", "well", "clear", "possible",
          "able", "likely", "appear", "seem", "the", "all", "any", "every", "this", "that", "these", "those",
          "least", "less", "more", "much", "many", "enough", "yet", "even", "such", "one", "longer",
          "considered", "addressed", "address", "examined", "investigated", "studied", "evaluated", "tested",
          "measured", "discussed", "explored", "assessed", "covered", "cover", "mention", "mentioned",
          "specified", "specify", "reported", "report", "describe", "described", "discussed", "discuss",
          "focus", "focused", "account", "accounted", "consider", "include", "included", "includes"}
_ANTONYM = {}
for _pair in """increase/decrease raise/lower rise/fall grow/shrink improve/worsen accept/reject allow/forbid
allow/prohibit allow/prevent permit/prohibit permit/forbid permit/prevent enable/disable enable/prevent
include/exclude succeed/fail pass/fail gain/lose win/lose keep/lose retain/lose retain/release keep/discard
preserve/destroy protect/expose protect/harm help/hinder help/hurt promote/inhibit promote/suppress
activate/inhibit stimulate/inhibit encourage/discourage support/oppose agree/disagree confirm/refute
confirm/deny confirm/contradict support/contradict support/refute support/undermine strengthen/weaken
accelerate/slow accelerate/delay speed/slow expand/contract open/close start/stop begin/end absorb/release
absorb/emit attract/repel bind/release join/leave enter/exit arrive/depart appear/disappear
remember/forget trust/distrust like/dislike comply/violate obey/violate follow/violate adhere/violate
respect/violate satisfy/violate meet/violate meet/exceed exceed/fall survive/die live/die persist/disappear
persist/vanish remain/disappear remain/leave stay/leave continue/stop continue/cease exist/lack
present/absent presence/absence effective/ineffective efficient/inefficient sufficient/insufficient
adequate/inadequate possible/impossible able/unable capable/incapable likely/unlikely dependent/independent
sensitive/insensitive active/inactive stable/unstable soluble/insoluble reversible/irreversible
permeable/impermeable consistent/inconsistent significant/insignificant safe/unsafe safe/dangerous
safe/harmful beneficial/harmful useful/useless necessary/unnecessary necessary/optional required/optional
mandatory/optional available/unavailable reliable/unreliable accurate/inaccurate valid/invalid
complete/incomplete direct/indirect equal/unequal similar/different same/different identical/different
constant/variable fixed/variable common/rare frequent/rare frequent/infrequent often/rarely always/never
usual/unusual typical/atypical known/unknown clear/unclear certain/uncertain related/unrelated
affected/unaffected changed/unchanged altered/unaltered changed/stable vary/remain change/remain
change/persist differ/agree differ/match differ/resemble vary/agree advantage/disadvantage
benefit/drawback benefit/harm success/failure successful/unsuccessful true/false correct/incorrect
legal/illegal legitimate/illegitimate fair/unfair just/unjust moral/immoral rational/irrational
responsible/irresponsible relevant/irrelevant compatible/incompatible accessible/inaccessible
eligible/ineligible visible/invisible flexible/rigid flexible/inflexible mobile/immobile
mature/immature pure/impure organic/inorganic finite/infinite formal/informal voluntary/involuntary
tolerant/intolerant toxic/nontoxic toxic/harmless harmful/harmless expensive/cheap costly/cheap
difficult/easy hard/easy complex/simple complicated/simple strong/weak robust/fragile durable/fragile
permanent/temporary abundant/scarce plentiful/scarce rich/poor healthy/ill healthy/sick
resistant/susceptible resistant/vulnerable immune/susceptible susceptible/immune vulnerable/protected
conductive/insulating hydrophilic/hydrophobic endothermic/exothermic aerobic/anaerobic
transparent/opaque converge/diverge integrate/separate combine/separate unite/divide connect/disconnect
attach/detach assemble/disassemble encode/decode encrypt/decrypt compress/decompress
import/export buy/sell borrow/lend hire/fire employ/dismiss approve/reject approve/disapprove ratify/reject enact/reject
adopt/abandon adopt/reject adopt/abandon grant/deny grant/refuse admit/deny acknowledge/deny
reveal/conceal reveal/hide expose/conceal disclose/conceal disclose/withhold provide/withhold
give/withhold supply/withhold pay/withhold fund/defund invest/divest centralize/decentralize
regulate/deregulate inflate/deflate appreciate/depreciate escalate/deescalate
facilitate/hinder facilitate/impede facilitate/obstruct facilitate/hamper aid/hinder assist/hinder
foster/hinder foster/stifle advance/hinder advance/impede ease/worsen alleviate/aggravate
alleviate/exacerbate mitigate/exacerbate relieve/aggravate reduce/exacerbate cure/cause prevent/cause
prevent/induce prevent/trigger prevent/promote avert/cause avoid/cause avoid/seek seek/avoid
attract/deter deter/encourage deter/attract inhibit/induce suppress/induce suppress/stimulate
suppress/activate suppress/enhance block/activate block/allow block/enable restrict/allow restrict/expand
limit/expand limit/extend constrain/free constrain/enable ban/allow ban/legalize prohibit/legalize
abolish/establish abolish/introduce repeal/enact remove/add remove/introduce eliminate/introduce
eliminate/create destroy/create destroy/build demolish/build""".split():
    _x, _y = _pair.split("/")
    for _u, _v in ((_x, _y), (_y, _x)):
        _ANTONYM.setdefault(_u, set()).add(_v)


def _lemma(w):
    w = w.casefold().replace("ise", "ize").replace("isation", "ization")
    cands = [w]
    for end, rep in (("ies", "y"), ("ied", "y"), ("ing", ""), ("ing", "e"), ("ed", ""), ("ed", "e"),
                     ("es", ""), ("s", ""), ("d", "")):
        if w.endswith(end) and len(w) - len(end) >= 3:
            b = w[:-len(end)] + rep
            cands.append(b)
            if len(b) > 3 and b[-1] == b[-2]:
                cands.append(b[:-1])
    irr = {"rose": "rise", "risen": "rise", "fell": "fall", "fallen": "fall", "grew": "grow", "grown": "grow",
           "shrank": "shrink", "won": "win", "lost": "lose", "kept": "keep", "held": "hold", "led": "lead",
           "made": "make", "took": "take", "taken": "take", "gave": "give", "given": "give", "found": "find",
           "shown": "show", "known": "know", "knew": "know", "seen": "see", "saw": "see", "began": "begin",
           "begun": "begin", "became": "become", "built": "build", "bought": "buy", "sold": "sell",
           "paid": "pay", "spent": "spend", "sent": "send", "left": "leave", "met": "meet", "meant": "mean",
           "brought": "bring", "thought": "think", "taught": "teach", "caught": "catch", "sought": "seek",
           "chose": "choose", "chosen": "choose", "drove": "drive", "driven": "drive", "wrote": "write",
           "written": "write", "broke": "break", "broken": "break", "spoke": "speak", "spoken": "speak",
           "drew": "draw", "drawn": "draw", "threw": "throw", "thrown": "throw", "flew": "fly",
           "forgot": "forget", "forgotten": "forget", "hid": "hide", "hidden": "hide", "understood": "understand",
           "overcame": "overcome", "underwent": "undergo", "undergone": "undergo", "withdrew": "withdraw",
           "withheld": "withhold", "upheld": "uphold", "forbade": "forbid", "forbidden": "forbid",
           "bound": "bind", "fed": "feed", "fled": "flee", "sank": "sink", "struck": "strike", "arose": "arise",
           "arisen": "arise", "bore": "bear", "borne": "bear", "lay": "lie", "lain": "lie", "ran": "run",
           "came": "come", "went": "go", "gone": "go", "got": "get", "gotten": "get", "died": "die",
           "dying": "die", "lying": "lie", "lent": "lend", "dealt": "deal", "felt": "feel", "heard": "hear"}
    if w in irr:
        return irr[w]
    if w.endswith("s") and w[:-1] in _VERBS or w.endswith("s") and w[:-1] in _ANTONYM:
        return w[:-1]
    for c in cands:
        if c in _ANTONYM or c in _SYN or c in _VERBS:
            return c
    return cands[1] if len(cands) > 1 else w


_VGROUPS = """use utilize employ apply adopt deploy implement
need require necessitate demand
produce generate create make yield form synthesize manufacture fabricate
cause induce trigger provoke elicit
contain include comprise incorporate hold possess feature carry bear
store retain hold keep preserve
remove eliminate clear strip extract purge
absorb uptake assimilate
release emit discharge liberate secrete excrete
transmit transfer convey carry transport conduct propagate deliver pass spread
detect identify recognize discern sense spot
find discover locate uncover
show demonstrate reveal indicate display exhibit illustrate
affect influence impact alter modify change shift modulate
depend rely hinge rest
occur happen arise appear emerge manifest
exist persist survive endure last
prevent avert preclude forestall inhibit block stop halt impede hinder hamper obstruct
allow permit enable let authorize
help aid assist facilitate support
improve enhance boost ameliorate
reduce decrease lower diminish lessen cut curb mitigate alleviate attenuate suppress
increase raise elevate boost amplify augment heighten
treat cure heal remedy
kill destroy eradicate
damage harm injure impair hurt
protect shield safeguard guard defend
bind attach adhere bond dock
dissolve solubilize
react interact combine
conduct transmit
reach attain achieve accomplish realize
obtain acquire gain get secure procure
provide supply offer furnish afford deliver
explain account clarify elucidate
predict forecast anticipate foresee
measure quantify gauge assess evaluate
solve resolve fix address tackle
comply conform adhere abide obey follow
vary differ fluctuate
converge stabilize settle
participate engage partake attend join
accept embrace welcome
reject refuse decline dismiss
respond react reply
recover recuperate rebound
consume ingest eat devour
remember recall recollect retain
learn acquire master grasp
understand comprehend grasp
know recognize
cross traverse penetrate permeate pass enter
accumulate build collect gather amass
degrade decompose decay deteriorate break
corrode rust oxidize
expand swell dilate
shrink contract
melt thaw liquefy
freeze solidify
evaporate vaporize
burn combust ignite
flow circulate
move travel migrate shift
choose select pick opt prefer
buy purchase
sell vend
pay compensate reimburse remunerate
earn make gain
own possess hold
control regulate govern manage oversee
replace substitute supplant displace supersede
outperform surpass exceed beat excel
match equal rival
exceed surpass overshoot
replicate reproduce reproduce repeat
confirm corroborate verify validate substantiate
reflect mirror
represent denote signify symbolize
constitute comprise form
contribute add
lead result
promote foster encourage advance further
attract draw lure
avoid evade shun eschew
resist withstand tolerate endure
adapt adjust acclimate acclimatize
express voice articulate
encode code
compute calculate
scale generalize extend transfer
apply hold generalize extend
work function operate perform run
suit fit befit
suffice satisfy meet fulfill fulfil
guarantee ensure assure
capture trap seize catch
filter screen sieve
convert transform turn translate
separate isolate segregate divide split
combine merge integrate fuse unite join mix blend
connect link couple
distinguish differentiate discriminate discern
classify categorize group sort
allocate assign distribute apportion
share exchange
communicate convey relay
access retrieve fetch read
record log register document
monitor track observe watch
""".strip().splitlines()
_VERBS = {}
for _i, _line in enumerate(_VGROUPS):
    for _w in _line.split():
        _VERBS.setdefault(_w, set()).add(_i)


def _same_verb(a, b):
    x, y = _lemma(a), _lemma(b)
    if x == y or _stem(x) == _stem(y):
        return True
    return bool(_VERBS.get(x, set()) & _VERBS.get(y, set()))


def _antonym(a, b):
    x, y = _lemma(a), _lemma(b)
    return y in _ANTONYM.get(x, ()) or x in _ANTONYM.get(y, ())


def _frame(s, a, b):
    """Subject, object and trailing condition around a verb."""
    app = re.search(r",\s*(?:as|which|who|a|an|the)\b[^,]{3,80},\s*$", s[:a])
    if app and _set(s[:app.start()]):
        s, a, b = s[:app.start()] + " " + s[a:], app.start() + 1, b - (a - app.start() - 1)
    s0 = re.sub(r"\b(\w+ed)\s+and\s+(?=\w+ed\b)", lambda m: " " * len(m[0]), s[:b])[:a]
    head = re.split(r"\b(?:that|because|since|and|so)\b|[,;:]|\b(?:while|whereas|but|although|though|which|"
                    r"who|when|where)\b", s0, flags=re.I)[-1]
    s1 = re.sub(r"^\s+and\s+\w+ed\b", "", s[b:])
    tail = re.split(r"[;:]|,\s|\b(?:while|whereas|but|although|though|because|since|which|who|so that|"
                    r"thereby|thus|and (?:is|are|was|were|does|do|did|can|has|have))\b", s1, flags=re.I)[0]
    tail = re.sub(r"^\s*(?:(?:\w+ly|readily|well|easily)\s+)?(?:(?:by|to|in|on|for|with|as|from|of|at|that|"
                  r"into|upon|against|through|across|within|towards?|about|between|among|under|over)\s+)?",
                  "", tail, flags=re.I)
    parts = re.split(r"\b(?:by|through|via|due|with|from|after|before|during|under|across|among|between|"
                     r"over|for|as|along|using|when|if|to|at|on|in|within|without|unless|until|even|"
                     r"despite|and|or)\b", tail, maxsplit=1, flags=re.I)
    return head, parts[0], parts[1] if len(parts) > 1 else ""


def _clash(x, y):
    """Whether two frames describe different subjects, objects or conditions."""
    for i in range(3):
        a, b = x[i], y[i]
        if _opposed(a, b):
            return True
        sa, sb = _set(a), _set(b)
        if sa and sb and _distinct(sa, sb) and (i < 2 or not sa & sb):
            if max(len(sa), len(sb)) <= 4 or not sa & sb:
                return True
        if i == 2 and sa and sb and _distinct(sa, sb) and max(len(sa), len(sb)) <= 3:
            return True
        la, lb = (set(re.findall(r"(?<=[A-Za-z] )([A-Z]|[IVX]+|\d+)\b", t.strip())) for t in (a, b))
        if la and lb and not la & lb:
            return True
        aa, ab = set(re.findall(r"\b[A-Z][A-Z0-9]+\b", a)), set(re.findall(r"\b[A-Z][A-Z0-9]+\b", b))
        if aa and ab and not aa & ab:
            return True
        pa, pb = _pops(a), _pops(b)
        if any(k in pb and not set(pa[k]) & set(pb[k]) for k in pa):
            return True
    return False


_NEG_ANY = re.compile(r"\b(?:not|no|never|neither|nor|none|nothing|nobody|nowhere|without|cannot|hardly|rarely|"
                      r"seldom|barely|scarcely|fail\w*|lack\w*|absen\w*|unable|unlikely|insufficient|negligible|"
                      r"little|few|free|independent\w*|regardless|irrespective|unaffected|unchanged|unaltered|"
                      r"insignificant|non-?\w+|instead|rather|except|unless|whether|if|contrary|unclear|"
                      r"unknown|limited|minimal|poor\w*|in(?:effective|adequate|capable|consistent|sensitive|"
                      r"active|valid|efficient|complete|direct\w*|accurate|accessible|compatible|soluble|"
                      r"conclusive|ability|eligible|appropriate|correct|frequent|sufficient|toleran\w*|"
                      r"distinguishable|applicable|operable|feasible)|im(?:possible|practical|mune|permeable|"
                      r"mobile|precise|proper|balance\w*|plausible)|ir(?:relevant|reversible|regular|"
                      r"respective|rational|responsible)|il(?:legal|legible|logical|literate)|"
                      r"un(?!it|if|ivers|ion|der|ique|anim|anim|iax|ic|ilateral|iform|ison)[a-z]{3,}|"
                      r"dis(?:agree|appear|allow|approv|advantag|connect|continu|regard|trust|like|satisf|"
                      r"similar|engag|incentiv|courage|able|obey|qualif|prove|credit|own|loyal|honest|"
                      r"proportion|interest|inclin|miss|rupt|solv)\w*|\w+less|avoid\w*|prevent\w*|exclud\w*|"
                      r"ignor\w*|resist\w*|omit\w*|neglect\w*|overlook\w*|den(?:y|ies|ied|ial)|refus\w*|"
                      r"reject\w*|declin(?:e|ed|es) to|refut\w*|contradict\w*|prohibit\w*|forbid\w*|forbade|"
                      r"ban(?:s|ned)?|block\w*|preclud\w*|hinder\w*|imped\w*|hamper\w*|inhibit\w*|suppress\w*|"
                      r"stop\w*|ceas\w*|halt\w*|los(?:e|es|t|ing|s)|miss\w*|skip\w*|waiv\w*|exempt\w*|"
                      r"bypass\w*|circumvent\w*|eliminat\w*|remov\w*|dispens\w*|obviat\w*|spare\w*|"
                      r"remain\w*|stay\w*|stable|constant|steady|similar|comparable|equal\w*|identical|same|"
                      r"zero|nil|null|myth|misconception|false\w*|wrong\w*|mistaken\w*|erroneous\w*|"
                      r"difficult\w*|hard to|challeng\w*|struggl\w*|reluctan\w*|hesita\w*|seldom|"
                      r"only|solely|merely|alone|sole|exclusively|despite|although|though|however|but|yet|"
                      r"whereas|while|doubt\w*|question\w*|debat\w*|disput\w*|sceptic\w*|skeptic\w*|"
                      r"otherwise|alternatively|conversely|unlike|beyond|outside|apart|aside|save for|"
                      r"devoid|bereft|short of|shortage|scarce|scarcity|deficien\w*|deficit|gap|gaps|"
                      r"barrier\w*|obstacle\w*|constrain\w*|restrict\w*|limit\w*|curb\w*|deter\w*|"
                      r"discourag\w*|undermin\w*|impair\w*|weaken\w*|delay\w*|slow\w*)\b|n't|(?<![\d.])0(?![\d.])",
                      re.I)
_NEG_FRAME = re.compile(r"\b(?:whether|if|unless|until|why|question\w*|assum\w*|hypothes\w*|belie\w*|"
                        r"claim(?:s|ed)? that|argu\w*|myth|misconception|contrary|expect\w*|ensur\w*|"
                        r"so that|in order|to make sure|guarantee\w*|suppos\w*|provided|as long as|"
                        r"in case|even|not that|it is not|isn't|den(?:y|ies|ied)|doubt\w*|disput\w*|"
                        r"refut\w*|reject\w*|disprov\w*|false|untrue|incorrect|wrong)\b", re.I)


def _negations(text):
    for s in sentences(text) or [text]:
        for m in _NEGATOR.finditer(s):
            verb = m["verb"].casefold()
            if verb in _SKIPV or re.search(r"\b(?:not|never)\s+(?:only|just|merely|solely|simply|necessarily|"
                                           r"always|fully|completely|entirely|well|all|every|as|so|too|"
                                           r"very|more|less)\b", m[0], re.I):
                continue
            if re.match(r"(?:should|must|need|would)", m[0], re.I):
                continue
            pre = re.split(r"[;:]", s[:m.start()])[-1]
            if _NEG_FRAME.search(pre) or len(re.findall(r"\b(?:not|no|never|without|cannot)\b|n't",
                                                        pre[-60:], re.I)):
                continue
            fr = _frame(s, m.start(), m.end())
            if re.search(r"\b(?:not|no|without|un\w{4,}|in(?:effective|significant|dependent)|only)\b",
                         fr[1], re.I) or re.match(r"(?:un|in|im|ir|dis|non)(?=[a-z]{4})", verb) and any(
                    verb[k:] in _ANTONYM for k in (2, 3)):
                continue
            yield s, m, verb, fr


def _affirmed(text, verb, fr):
    subj, obj = _set(fr[0]), _set(fr[1])
    for s in sentences(text) or [text]:
        for m in re.finditer(r"\b[a-z]{3,}\b", s, re.I):
            w = m[0].casefold()
            if w in _STOP or w in ("the", "and", "that", "with", "for", "from", "this", "are", "was", "were",
                                   "has", "have", "can", "been", "which", "their"):
                continue
            if not _same_verb(verb, w):
                continue
            g = _frame(s, m.start(), m.end())
            local = f"{g[0]} {g[1]} {g[2]}"
            clause = re.split(r"[;]", s[:m.start()])[-1] + re.split(r"[;]", s[m.start():])[0]
            if _NEG_ANY.search(clause) or _NEG_FRAME.search(clause) or _NEG_ANY.search(local):
                continue
            if re.search(r"\b(?:the|a|an|of|its|their|this|these|such|to)\s+$", s[:m.start()], re.I) \
                    and not re.search(r"\b(?:able|known|shown|found|tends?|tended|helps?|used|designed|"
                                      r"continues?|continued|begins?|began|starts?|started)\s+to\s+$",
                                      s[:m.start()], re.I):
                continue
            a, b = _set(g[0]), _set(g[1])
            if subj and a:
                if not subj & a:
                    continue
            elif subj or a:
                # A pronoun or elided subject: rely on the object and the wider sentence.
                if not (obj & b) or len(_set(" ".join(fr)) & _set(s)) < 2:
                    continue
                if (subj or a) and not re.search(r"\b(?:it|they|this|these|which|that|who)\s*(?:\w+\s*){0,2}$",
                                                 (g[0] if subj else fr[0]).strip() + " ", re.I) \
                        and (g[0] if subj else fr[0]).strip():
                    continue
            if obj or b:
                if not _same(obj, b):
                    if obj and b or not (len(subj & a) >= 1 and (obj | b) <= _set(s if obj else " ".join(fr))):
                        continue
            elif len(subj & a) < min(2, max(1, len(subj))):
                continue
            if _clash(fr, g):
                continue
            return m[0]
    return ""


def _null_effect(neg_text, pos_text):
    for s in sentences(neg_text) or [neg_text]:
        for m in _NULL.finditer(s):
            what = next(v for v in m.groups() if v).casefold()
            if what in ("comparable", "similar", "independent", "negligible") and not re.search(
                    r"\b(?:is|are|was|were|remained?|remains?|be|been|largely|statistically|essentially|"
                    r"virtually|nearly|almost)\s+$", s[:m.start()], re.I):
                continue
            if what in ("comparable", "similar"):
                continue
            pre = re.split(r"[;:]", s[:m.start()])[-1]
            if _NEG_FRAME.search(pre):
                continue
            seg_l = re.split(r"[;:]|\b(?:but|whereas|while|although|though|however|yet)\b", pre, flags=re.I)[-1]
            seg_r = re.split(r"[;:]|\b(?:but|whereas|while|although|though|however|yet)\b", s[m.end():],
                             flags=re.I)[0]
            left, right = _set(_core(seg_l) if seg_l.strip() else ""), _set(seg_r)
            scope = left | right
            if len(scope) < 2:
                continue
            for t in sentences(pos_text) or [pos_text]:
                if _NULLISH.search(t) or _NULL.search(t):
                    continue
                e = _EFFECT.search(t)
                if not e:
                    continue
                other = _set(t)
                shared = scope & other
                if len(shared) < 2 or len(shared) < 0.6 * min(len(scope), len(other)):
                    continue
                if left and not left & other or right and not right & other:
                    continue
                if _opposed(seg_l + " " + seg_r, t):
                    continue
                if _distinct(scope, other) and len(shared) < 3:
                    continue
                if _clash((seg_l, seg_r, ""), (t[:e.start()], t[e.end():], "")) and not (
                        what in ("effect", "effects", "impact", "impacts", "influence", "evidence")):
                    continue
                # "no effect on X" against "an effect on Y".
                ro = _set(_np(re.sub(r"^\s*(?:of|on|in|between|for|with|to|by|from)\s+", "", seg_r)))
                if ro and not ro & other:
                    continue
                pa, pb = _pops(s), _pops(t)
                if any(k in pb and not set(pa[k]) & set(pb[k]) for k in pa):
                    continue
                return m[0], e[0]
    return None


def _antonym_flip(claim, quote):
    """'X is effective' against 'X is ineffective', 'X accepts Y' against 'X rejects Y'."""
    for s in sentences(claim) or [claim]:
        if _NEG_FRAME.search(re.sub(r"\breject\w*", "", s, flags=re.I)) or _CONTRAST.search(s):
            continue
        for m in re.finditer(r"\b[a-z]{3,}\b", s, re.I):
            lem = _lemma(m[0])
            if lem not in _ANTONYM or _MOVE.fullmatch(m[0]) or lem in _LOOSE_ANT:
                continue
            fr = _frame(s, m.start(), m.end())
            neg_a = bool(re.search(r"(?:\bnot|\bnever|n't|\bcannot|\bno)\s+(?:\w+ly\s+)?(?:be\s+|been\s+)?$",
                                   s[:m.start()], re.I))
            if not neg_a and _NEGWORD.search(s[:m.start()] + s[m.end():]):
                continue
            for t in sentences(quote) or [quote]:
                if _NEG_FRAME.search(re.sub(r"\breject\w*", "", t, flags=re.I)) or _CONTRAST.search(t):
                    continue
                for n in re.finditer(r"\b[a-z]{3,}\b", t, re.I):
                    if not _antonym(m[0], n[0]) or _lemma(n[0]) in _LOOSE_ANT:
                        continue
                    neg_b = bool(re.search(r"(?:\bnot|\bnever|n't|\bcannot|\bno)\s+(?:\w+ly\s+)?(?:be\s+|"
                                           r"been\s+)?$", t[:n.start()], re.I))
                    if neg_a != neg_b:
                        continue
                    if not neg_b and _NEGWORD.search(t[:n.start()] + t[n.end():]):
                        continue
                    g = _frame(t, n.start(), n.end())
                    a, b, c, d = _set(fr[0]), _set(fr[1]), _set(g[0]), _set(g[1])
                    if not _same(a, c) or (b or d) and not _same(b, d):
                        continue
                    if len((a & c) | (b & d)) < 2 or _clash(fr, g):
                        continue
                    # The same predicate elsewhere in the other text.
                    if any(_lemma(w) == lem for w in _WORD.findall(quote)) or any(
                            _lemma(w) == _lemma(n[0]) for w in _WORD.findall(claim)):
                        continue
                    return (f"The claim reverses the negation of the supporting sentences ('{m[0]}' against "
                            f"'{n[0]}').")
    return ""


_LOOSE_ANT = set("""same different constant variable fixed change vary remain persist differ agree match resemble
direct indirect common rare frequent often always never usual typical clear certain known related affected
changed altered rich poor strong weak hard easy difficult complex simple expensive cheap costly long short
start stop begin end open close join leave enter exit live die exist lack present keep lose gain win pass
fail meet exceed fall follow respect support help hurt hold stay continue include remove add create build
cause prevent promote allow free limit expand extend restrict release bind absorb attract seek avoid
import export buy sell give pay fund advance ease reduce benefit advantage success true correct complete
safe healthy mature pure organic finite formal mobile flexible public major minor appear remember like
trust speed delay""".split())


_HARD_NEG = re.compile(r"\b(?:not|no|never|neither|nor|none|nothing|nobody|without|cannot|hardly|rarely|seldom|"
                       r"barely|fail\w*|lack\w*|absen\w*|unable|unlikely|unavailable|impossible|instead|rather|"
                       r"except|unless|whether|if|until|contrary|unlike|but|although|though|despite|however|"
                       r"whereas|only|avoid\w*|prevent\w*|exclud\w*|den(?:y|ies|ied)|reject\w*)\b|n't", re.I)


def _near_copy(negated, plain):
    """The same clause with only a 'not' between the two."""
    for s in sentences(negated) or [negated]:
        for m in re.finditer(rf"\b(?:(?:{_AUXW})\s+not|cannot)\s+([a-z]{{3,}})\b", s, re.I):
            if m[1].casefold() in ("only", "just", "merely", "solely", "simply", "always", "necessarily", "fully",
                                   "completely", "entirely", "all", "every", "well", "too", "very", "more", "less"):
                continue
            pre = re.split(r"[;:,]|\b(?:that|because|and|but|while|whereas|although|though)\b", s[:m.start()],
                           flags=re.I)[-1]
            post = re.split(r"[;:,]|\b(?:because|but|while|whereas|although|though|which)\b", s[m.end():],
                            flags=re.I)[0]
            if _HARD_NEG.search(pre + " " + post) or _NEG_FRAME.search(s[:m.start()]):
                continue
            a, b = _set(pre), _set(post)
            if not a or len(a | b) < 3:
                continue
            for t in sentences(plain) or [plain]:
                if _HARD_NEG.search(t) or _NEG_FRAME.search(t):
                    continue
                for n in re.finditer(rf"\b{re.escape(m[1])}\b", t, re.I):
                    left = re.split(r"[;:]|\b(?:that|because)\b", t[:n.start()], flags=re.I)[-1]
                    right = re.split(r"[;:]|\b(?:because)\b", t[n.end():], flags=re.I)[0]
                    c, d = _set(" ".join(left.split()[-12:])), _set(" ".join(right.split()[:len(post.split()) + 3]))
                    if a <= c and len(b & d) >= 0.8 * len(b) and len(c - a) <= 4 \
                            and not _opposed(pre + post, left + right) and not _clash((pre, post, ""),
                                                                                       (left, right, "")) \
                            and not re.search(r"\b(?:to|for|of)\s+$", t[:n.start()], re.I):
                        return m[0], n[0]
    return None


def flipped_negation(claim, quote):
    claim, quote = _clean(claim), _clean(quote)
    if len(_set(claim) & _set(quote)) < 2:
        return ""
    for negated, plain, adds in ((claim, quote, True), (quote, claim, False)):
        hit = _near_copy(negated, plain)
        if hit:
            mine, theirs = hit if adds else hit[::-1]
            return f"The claim reverses the negation of the supporting sentences ('{mine}' against '{theirs}')."
    for negated, plain, adds in ((claim, quote, True), (quote, claim, False)):
        for s, m, verb, fr in _negations(negated):
            if any(_same_verb(verb, v) for _, _, v, _ in _negations(plain)):
                continue
            if _context_differs(s, plain):
                continue
            said = _affirmed(plain, verb, fr)
            if said:
                mine, theirs = (m[0], said) if adds else (said, m[0])
                return (f"The claim reverses the negation of the supporting sentences ('{mine}' against "
                        f"'{theirs}').")
        hit = _null_effect(negated, plain)
        if hit:
            mine, theirs = hit if adds else hit[::-1]
            return f"The claim reverses the negation of the supporting sentences ('{mine}' against '{theirs}')."
    return _antonym_flip(claim, quote)


# ------------------------------------------------------------------ entry points

CHECKS = (("direction", reversed_direction), ("negation", flipped_negation),
          ("causality", reversed_cause), ("comparator", reversed_comparison),
          ("population", swapped_population), ("uncertainty", inflated_certainty))


def findings(claim, quote, passage=""):
    """{dimension: message} for every relation the claim gets wrong."""
    out = {}
    for name, check in CHECKS:
        msg = check(claim, quote, passage) if name in ("causality", "comparator", "population") \
            else check(claim, quote)
        if msg:
            out[name] = msg
    return out


def conflict(claim, quote, passage=""):
    for name, check in CHECKS:
        msg = check(claim, quote, passage) if name in ("causality", "comparator", "population") \
            else check(claim, quote)
        if msg:
            return msg
    return ""
