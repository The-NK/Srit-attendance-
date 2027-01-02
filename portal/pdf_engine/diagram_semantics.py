"""Keep diagram edges and labels consistent with the method the report describes."""

import copy
import re

# Wording that describes an actual return of output to an earlier stage.
_LOOP = re.compile(
    r"\b(?:feedback|feed(?:s|ing)? back|fed back|closed[- ]loop|control loops?|recirculat\w*|re-?queue\w*|"
    r"iterat(?:e|es|ed|ing|ion|ions|ive|ively)|until (?:it )?converg\w*|adaptive|actuated|real[- ]time adjust\w*|"
    r"corrective action|homeosta\w*|self[- ]regulat\w*|recycl\w* back|returns? (?:back )?to the|"
    r"converg(?:e|es|ed|ence|ing)|reorder\w*|replenish\w*|reinforc\w* loop|retrain\w*|recurren\w*|"
    r"back-?propagat\w*|closed cycle|circulat\w*|recirculat\w*|loop(?:s)? until|repeat(?:s|ed)? until|"
    r"thermostat\w*|regulat(?:es|or|ory) (?:loop|mechanism))\b", re.I)
_NEGATED = re.compile(r"\b(?:no|not|without|lacks?|lacking|unlike|instead of|rather than|nor|never|absence of|"
                      r"as opposed to|in contrast to|compar\w* (?:with|to|against)|against|versus|cannot|"
                      r"before (?:any|considering|introducing|adding|applying))\b[^.;]{0,50}$", re.I)
_OWN_METHOD = re.compile(r"\b(?:this|the present|the proposed|our) (?:study|case study|analysis|model|method|"
                         r"approach|report|project|framework|design|scheme|system)\b", re.I)
_OPEN_LOOP = re.compile(r"\b(?:open[- ]loop|fixed[- ]time|pre-?timed|static (?:timing|schedule|plan)|"
                        r"feed-?forward|one[- ]pass|single[- ]pass|non-?iterative)\b", re.I)
_CLOSED_LOOP = re.compile(r"\b(?:closed[- ]loop|feedback|adaptive|actuated|iterative)\b", re.I)
_STRUCTURAL = re.compile(r"\b(?:foundations?|beams?|columns?|slabs?|truss(?:es)?|girders?|superstructure|"
                         r"substructure|isolators?|bearings?|piers?|abutments?|footings?|shear walls?|retaining walls?|bridge deck|"
                         r"brac(?:e|es|ing)|dampers?|roof|soil)\b", re.I)
_FLUID = re.compile(r"\b(?:water|fluid|air|gas|pipe\w*|pump\w*|tank|drain\w*|channel|heat|steam|oil|flow|laser|light|optical|electron|data|signal|database|table|packet|network|distillation|chromatograph\w*|cash|income|information)\b", re.I)
_PLACEHOLDER = re.compile(r"^(?:system |process )?(?:input|output|start|end|process|step \d*|stage \d*|result|"
                          r"outcome|safe operation|success|final output)$", re.I)
_LOOP_CLAIM = re.compile(r"feedback|closed[- ]loop|\bloop\b|feeds? back|fed back", re.I)


def _sentences(text):
    return re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split()))


# Refilling at a preset rate, or independently of consumption, carries nothing back upstream.
_PRESET_REFILL = re.compile(
    r"\b(?:constant|fixed|preset|pre-?set|predetermined|steady|uniform|periodic|regular|static)\b[^.;]{0,40}"
    r"\b(?:replenish\w*|refill\w*|rate|interval|schedule)|\b(?:replenish\w*|refill\w*)\b[^.;]{0,40}"
    r"\b(?:constant|fixed|preset|periodic\w*|regular|steady|independently|regardless)\b|"
    r"\bdecoupl\w*|\bindependent(?:ly)? of\b|\bregardless of\b|\bopen[- ]loop\b", re.I)
_REFILL = re.compile(r"replenish", re.I)


def _preset_refill(text):
    return any(re.search(r"replenish|refill|fill", s, re.I) and _PRESET_REFILL.search(s) for s in _sentences(text))


def describes_loop(text, preset_refill=None):
    """Whether text affirms a return path, ignoring negated or merely contrasted mentions."""
    if preset_refill is None:
        preset_refill = _preset_refill(text)
    for sentence in _sentences(text):
        for m in _LOOP.finditer(sentence):
            if preset_refill and _REFILL.match(m.group(0)):
                continue
            if not _NEGATED.search(sentence[:m.start()]):
                return True
    return False


def loop_supported(subject, method, prose):
    """A feedback edge needs a loop in the subject, the planned method or the page's own prose."""
    frame = f"{subject}. {method}"
    if _OPEN_LOOP.search(frame) and not (_CLOSED_LOOP.search(str(subject)) and describes_loop(subject)):
        return False
    preset = _preset_refill(f"{frame}. {prose}")
    if describes_loop(frame, preset):
        return True
    # The page itself may declare that the report's own method has no return path.
    if any(_OWN_METHOD.search(s) and _OPEN_LOOP.search(s) and not describes_loop(s, preset)
           for s in _sentences(prose)):
        return False
    return describes_loop(prose, preset)


def correct_edges(data, subject, method, prose):
    """(graph, loop_removed) with unsupported feedback removed and structural links typed as loads."""
    from .academic import graph

    out = copy.deepcopy(data)
    labels = {n.get("id"): str(n.get("label", "")) for n in out.get("nodes", []) if isinstance(n, dict)}
    removed = False
    loops = [i for i, e in enumerate(out.get("edges", [])) if e.get("type") == "feedback"]
    if loops and loop_supported(subject, method, prose):
        view = _view("architecture", out)
        loops = [i for i, _ in _misdirected_loops(view, subject, method, prose)] if view else []
    if loops:
        trial = copy.deepcopy(out)
        trial["edges"] = [e for i, e in enumerate(trial["edges"]) if i not in loops]
        try:
            out = graph(trial)
        except ValueError:
            for i in loops:
                out["edges"][i]["type"] = "relation"
            out = graph(out)
        removed = True
    for e in out.get("edges", []):
        ends = f"{labels.get(e.get('from'), '')} {labels.get(e.get('to'), '')}"
        if e.get("type") == "flow" and not _FLUID.search(ends) and all(
                _STRUCTURAL.search(labels.get(e.get(side), "")) for side in ("from", "to")):
            e["type"] = "load"
    out, _, _ = normalize_diagram("architecture", out, "", subject, method, prose)
    return out, removed


def caption_without_loop(caption, data):
    if not _LOOP_CLAIM.search(str(caption)):
        return caption
    labels = [str(n.get("label", "")) for n in data.get("nodes", [])][:4]
    return f"Relationship between {', '.join(labels[:-1])} and {labels[-1]}." if len(labels) > 1 else caption


def label_issue(labels):
    empty = [str(x) for x in labels if _PLACEHOLDER.match(str(x).strip())]
    if empty:
        return (f"Replace the generic diagram labels {', '.join(empty)} with specific components or steps "
                "of this subject.")
    return ""


_CHECK_LABEL = re.compile(r"^(?P<what>[\w\s-]{3,40}?)\s+(?:checks?|verification)$", re.I)
_ANY_CHECK = re.compile(r"^(?:final|design|consistency|sanity|safety|limit|limits|bounds?|range|validity|validation|"
                        r"results?|model|code|compliance|acceptance|adequacy|performance|criteria|criterion|"
                        r"constraints?|all|state|status|data|inputs?|outputs?|values?|quality|error|sanity|units?|feasibility|overall|the|and|for|of|with|against|explicit|simple|clear|built)$", re.I)
_OWN_SIDE = re.compile(r"\b(?:advantages?|benefits?|strengths?|merits?|pros|this (?:study|model|method|analysis)|"
                       r"proposed|present (?:study|model|method))\b", re.I)


def _stems(text):
    return {w[:5] for w in re.findall(r"[a-z]{3,}", str(text).casefold()) if not _ANY_CHECK.match(w)}


def unperformed_check(kind, data, analysis):
    """A diagram entry that shows a check the verified calculation never makes."""
    if not isinstance(analysis, dict) or analysis.get("type") != "chain":
        return ""
    if kind == "flow" and isinstance(data, (list, tuple)):
        labels = list(data)
    elif kind == "architecture" and isinstance(data, dict):
        labels = [n.get("label", "") for n in data.get("nodes") or [] if isinstance(n, dict)] + [
            e.get("label", "") for e in data.get("edges") or [] if isinstance(e, dict) and e.get("label")
        ]
    elif kind == "compare" and isinstance(data, dict):
        _limit_side = re.compile(r"\b(?:limitations?|drawbacks?|weakness(?:es)?|cons|gaps?|exclu\w*|omitted|not\s+(?:covered|performed|checked)|future|outside\s+scope)\b", re.I)
        labels = [
            p
            for side in ("left", "right")
            if not _limit_side.search(str(data.get(side + "Title") or ""))
            for p in data.get(side + "Points") or []
        ]
    else:
        return ""
    checks = " ".join(map(str, analysis.get("checks") or []))
    if checks and not _stems(checks) - {"check"}:
        return ""  # An unnamed check could be the one drawn.
    used = set(re.findall(r"[A-Za-z]\w*", checks))
    checks += " " + " ".join(str(r.get("label") or r.get("meaning") or "")
                             for r in (analysis.get("steps") or []) + (analysis.get("inputs") or [])
                             if r.get("symbol") in used)
    if analysis.get("sensitivity"):
        checks += " sensitivity parametric"
    named = _stems(checks)
    for label in map(str, labels):
        match = _CHECK_LABEL.match(label.strip())
        if not match or re.search(r"\b(?:no|without|lacks?|omits?|needs?|requires?|future)\b", label, re.I):
            continue
        what = _stems(match["what"])
        if what and not what & named:
            done = "; ".join(map(str, analysis.get("checks") or [])) or "none"
            return (f'The diagram shows "{label}", but the worked analysis makes no such check. '
                    f"Checks performed: {done[:200]}. Show only steps the analysis performs.")
    return ""


_CONTRAST_ATTR = re.compile(
    r"\bfixed\s+(?:horizontal\s+|lateral\s+|effective\s+|equivalent\s+|dynamic\s+|shear\s+|axial\s+)?(?P<prop>stiffness|damping|viscosity|modulus|resistance|impedance|frequency)\b",
    re.I,
)


def contradicted_compare_points(data, prose, analysis=None):
    """Return comparison bullets claiming a property is 'fixed' when the model/prose defines it as effective/variable."""
    if not isinstance(data, dict):
        return []
    hay = str(prose or "")
    if isinstance(analysis, dict):
        hay += " " + " ".join(str(r.get("label") or r.get("meaning") or "")
                              for r in (analysis.get("steps") or []) + (analysis.get("inputs") or []))
    out = []
    for side in ("left", "right"):
        heading = str(data.get(side + "Title") or "")
        for pt in data.get(side + "Points") or []:
            m = _CONTRAST_ATTR.search(str(pt))
            if not m:
                continue
            prop = re.escape(m.group("prop"))
            if re.search(rf"\b(?:effective|equivalent|variable|nonlinear|non-linear|amplitude-dependent|frequency-dependent|temperature-dependent)\s+(?:\w+\s+)?{prop}\b", hay, re.I):
                out.append(f'"{pt}" ({heading}) claims fixed {m.group("prop")} while the report defines a variable or effective {m.group("prop")}.')
    return out


# ---------------------------------------------------------------- general accuracy checks

def _words(spec):
    return re.compile(r"\b(?:" + "|".join(spec.split()) + r")\b", re.I)


_INFO = _words(
    r"tokens? requests? responses? api rest http https tcp udp dns urls? quer(?:y|ies) databases? dbms sql "
    r"datasets? data metadata records? cach(?:e|es|ing) queues? schedulers? schedul(?:e|ing) dispatchers? "
    r"hash(?:es|ing|map)? algorithms? algorithmic formulas? formulae equations? calculations? computations? "
    r"comput(?:e|ed|ing) logic software programs? code compilers? parsers? lexer interpreters? middleware "
    r"microservices? services? clients? browsers? frontend backend front-end back-end users? sessions? "
    r"authenticat\w* authoriz\w* credentials? passwords? encrypt\w* decrypt\w* cipher\w* plaintext "
    r"messages? packets? protocols? logs? logger logging events? handlers? counters? counts? states? "
    r"status errors? exceptions? metrics? scores? parameters? variables? values? indices indexes? indexing "
    r"lookups? search(?:es)? sort(?:ing)? stacks? heaps? graphs? trees? lists? strings? text documents? "
    r"files? web websites? apps? applications? ui dashboards? reports? analytics predictions? classifiers? "
    r"inference embeddings? features? training validation evaluation estimation estimates? analysis "
    r"decisions? polic(?:y|ies) rules? thresholds? quotas? limiter throttl\w* rate-limit\w* transactions? "
    r"ledgers? blockchain consensus threads? mutex(?:es)? locks? semaphores? functions? methods? objects? "
    r"schemas? tables? repositories repository payloads? json xml html prompts? llm chatbots? "
    r"recommendations? recommender notifications? alerts? payments? invoices? billing orders? "
    r"information knowledge statistics probabilities probability ratios? coefficients? vectors? matrix "
    r"matrices gradients? weights? optimizers? solvers? simulat\w* heuristics? planners? workflows? "
    r"tasks? jobs? workers? brokers? proxy proxies firewalls? load-balancer gateways? endpoints? "
    r"results? outcomes? timestamps? ids? identifiers? keys? bits? bytes? "
    r"images? pixels? videos? audio speech sentences? words? corpus labels? annotations? "
    r"available valid allowed rejected accepted denied approved pending")
# Hardware that may legitimately take electrical power even in a computing diagram.
_DEVICE = _words(r"servers? cpus? gpus? tpus? processors? microcontrollers? mcus? fpgas? chips? computers? "
                 r"routers? switches switchboards? sensors? devices? racks? disks? drives? displays? monitors? "
                 r"cameras? radios? antennas? modems? hardware boards? nodes? clusters? datacenters? "
                 r"data-cent(?:er|re)s? controllers? actuators? robots? drones? phones? smartphones? laptops?")
_ABSTRACT = _words(
    r"governments? parliament\w* politic\w* legislation laws? statutes? regulations? reforms? elections? "
    r"voters? citizens? society social cultur\w* religio\w* faith ideolog\w* narratives? literature "
    r"literary authors? readers? characters? themes? movements? protests? campaigns? institutions? "
    r"communities community stakeholders? customers? consumers? employees? students? teachers? learners? "
    r"patients? farmers? investors? households? psycholog\w* behavio\w* attitudes? beliefs? perceptions? "
    r"motivations? emotions? literacy education learning curricul\w* pedagogy trust awareness opinions? "
    r"prices? pricing costs? revenues? profits? incomes? wages? taxes? taxation inflation debts? "
    r"indebtedness savings? investments? budgets? markets? marketing brands? strateg(?:y|ies) incentives? "
    r"econom\w* financ\w* fiscal monetary trade tariffs? employment unemployment poverty inequality "
    r"management leadership governance ethics ethical privacy rights? justice courts? treaties treaty "
    r"wars? empires? colonial\w* histor\w* theor(?:y|ies) concepts? hypothes[ie]s arguments? evidence "
    r"interpretations? causes? consequences? impacts? effects? benefits? risks? satisfaction engagement "
    r"nudges? choices? preferences? norms? traditions? identity migration urbani[sz]ation")
_ENERGY = _words(
    r"power electricity electric\w* electro\w* energy energies voltage voltages amps? "
    r"watts? kw mw kwh mwh ac dc hv lv grid grids microgrids? mains supply supplies utilit(?:y|ies) "
    r"batter(?:y|ies) cells? chargers? charging discharg\w* inverters? converters? rectifiers? "
    r"transformers? alternators? dynamos? motors? engines? turbines? rotors? stators? windings? coils? "
    r"inductors? capacitors? resistors? diodes? transistors? mosfets? igbts? thyristors? relays? breakers? "
    r"fuses? bus busbars? feeders? substations? transmission cables? wires? wiring circuits? pwm vfd mppt "
    r"ups psu smps solar pv photovoltaic\w* panels? wind hydro\w* tidal geothermal nuclear fuel fuels? "
    r"combustion boilers? burners? furnaces? heaters? heating heat thermal thermo\w* steam radiators? "
    r"chillers? compressors? pumps? fans? lamps? lights? lighting leds? sunlight sun photons? photonic "
    r"lasers? radiation microwave rf amplifiers? oscillators? drivetrains? gearbox(?:es)? shafts? "
    r"appliances? loads? atp glucose metabol\w* mitochondria\w* photosynth\w* calories? kinetic")
_MECH = _words(
    r"loads? loading forces? torques? stress(?:es)? strains? moments? shear bending flexur\w* tension "
    r"compression thrust weights? mass masses gravity seismic earthquakes? vibration\w* impacts? "
    r"structures? structural frames? truss(?:es)? beams? columns? slabs? walls? decks? girders? joints? "
    r"members? chords? struts? ties supports? foundations? footings? piles? piers? abutments? bearings? "
    r"isolators? dampers? springs? bolts? welds? rivets? anchors? cables? ropes? axles? shafts? gears? "
    r"gearbox(?:es)? drivetrains? rotors? blades? wheels? tyres? tires? chassis vehicles? bridges? "
    r"buildings? towers? roofs? floors? ground soil earth rock concrete steel reinforcement rebar "
    r"cranes? hoists? pistons? levers? linkages? actuators? suspension brakes? sediment pollutants? "
    r"nutrients? nitrogen contaminants? snow")
_MATTER = _words(
    r"water rainwater wastewater stormwater groundwater sewage effluent sludge fluids? liquids? gases? "
    r"air steam vapou?r refrigerants? coolants? oil crude brine rivers? canals? pipes? "
    r"pipelines? ducts? valves? tanks? reservoirs? cisterns? aquifers? drains? sewers? sediment silt "
    r"ore ores coal cement sand gravel grain grains crops? feedstock materials? raw materials? "
    r"conveyors? hoppers? silos? crushers? furnaces? kilns? reactors? distill\w* evaporators? condensers? "
    r"blood plasma nutrients? waste goods cargo freight pallets? warehouses? suppliers? inventory stock "
    r"shipments? trucks? products? ingredients? chemicals? reagents? solvents? solutions? samples? "
    r"tissue exhaust smoke pollutants? runoff leachate")
_SENSE = _words(r"sensors? meters? gauges? probes? detectors? monitors? monitoring controllers? control "
                r"scada plc telemetry models? model(?:l)?ing simulat\w* analys[ie]s estimat\w* calculat\w* "
                r"comput\w* design assess\w* forecast\w* predict\w* data digital software")
_SOFT_SUBJECT = _words(
    r"algorithms? algorithmic software databases? sql nosql api apis microservices? programming compilers? "
    r"caching caches? hashing hash encryption cryptography authentication blockchain consensus "
    r"rate-limit\w* throttling token-bucket machine-learning deep-learning neural-networks? "
    r"web websites? e-commerce operating-systems? data-structures? sorting compression tcp http dns "
    r"concurrency deadlocks? scheduling-algorithms? information-retrieval recommendation-systems? "
    r"chatbots? cybersecurity malware firewalls?")
_SOCIAL_SUBJECT = _words(
    r"histor\w* politic\w* literature literary novels? poetry poems? sociolog\w* psycholog\w* "
    r"philosoph\w* economics economic monetary inflation marketing governance legislation "
    r"colonial\w* revolution independence pedagogy education\w* linguistics religio\w* anthropology")

_TYPE_ALIASES = {
    "power": "power", "energy": "energy", "electric": "energy", "electrical": "energy",
    "electricity": "energy", "heat": "heat", "thermal": "heat", "current": "energy",
    "fluid": "fluid", "liquid": "fluid", "water": "fluid", "gas": "fluid", "hydraulic": "fluid",
    "material": "material", "materials": "material", "mass": "material", "matter": "material",
    "goods": "material", "physical": "material",
    "load": "load", "force": "load", "mechanical": "load", "torque": "load", "stress": "load",
    "data": "data", "information": "data", "info": "data", "signal": "data", "message": "data",
    "control": "data", "communication": "data",
    "flow": "flow", "sequence": "flow", "process": "flow",
    "relation": "relation", "relationship": "relation", "association": "relation",
    "dependency": "relation", "influence": "relation", "causal": "relation",
    "feedback": "feedback",
}
_CANONICAL = {"power": "power", "energy": "power", "heat": "flow", "fluid": "flow", "material": "flow",
              "load": "load", "data": "data", "flow": "flow", "relation": "relation", "feedback": "feedback"}
# Phrases whose physical-sounding words are figurative.
_FIGURATIVE = re.compile(
    r"\b(?:load[- ]balanc\w*|work[- ]?loads?|page load|data load|load (?:data|test\w*)|payloads?|"
    r"power (?:method|iteration|law|dynamics|relations?|structures?|struggles?|balance of)|"
    r"(?:political|soft|hard|market|bargaining|purchasing|computing|computational|statistical|buying) power|"
    r"supply chains?|money supply|labou?r supply|data supply|token supply|current (?:state|value|node|user|"
    r"count|index|balance|price|request|account|position|step|item|time|window|token\w*)|"
    r"(?:message|event|data|software|service) bus|cell (?:value|reference)|table cells?|"
    r"(?:user|control|admin|dashboard) panels?|decision trees?|search trees?|binary trees?|"
    r"(?:bwt|vision|bert) transformers?|transformer (?:model|encoder|decoder|architecture|block|layer)s?|"
    r"(?:search|inference|rules?|game|rendering|recommendation|query|execution|policy|pricing|matching|"
    r"analytics|workflow|template) engines?|stress test\w*|(?:psychological|mental|financial|fiscal|work) stress|"
    r"market forces?|driving forces?|labou?r force|work ?force|task force|social (?:structures?|support|impact)|"
    r"(?:data|organi[sz]ational|market|cost|capital|narrative|social|power) structures?|"
    r"(?:customer|technical|user|social|public|decision|vector) support|support (?:vector|tickets?|desk|team|agent)s?|"
    r"(?:team|group|class) members?|mass media|model weights?|attention weights?|class weights?|"
    r"(?:cognitive|mental|tax|debt|financial|economic|environmental|social|health) impacts?|"
    r"(?:database|db|sql|spreadsheet|hash|routing|lookup|truth|symbol) (?:tables?|columns?)|"
    r"(?:event|data|byte|bit|video|audio|input|output|click|log) streams?|"
    r"(?:software|digital|data) (?:products?|solutions?)|(?:optimal|feasible|software) solutions?|"
    r"(?:training|test|data|random) samples?|sample (?:data|size)|stock (?:prices?|market|returns?)|"
    r"(?:social|peer|political|public|market|inflationary|competitive) pressure|"
    r"(?:social|political|social-media) movements?|key[- ]value|primary key|foreign key|"
    r"heat ?maps?|(?:light|heavy)weight|ground truth|background|frames? per second|video frames?|"
    r"(?:ethernet|network|data|stack) frames?|grid search|search grid|layout grid|"
    r"(?:transmission control)|tcp transmission|data transmission|packet transmission|message transmission|"
    r"(?:token|random|code|test|number|id|key|report|text|image|password|otp|hash|address|traffic|"
    r"request|event|data|signal|seed|nonce|content|prompt|response|invoice|ticket|schedule|candidate|"
    r"sequence|pattern|music)(?: number)? generators?)", re.I)


def _text(value):
    if isinstance(value, dict):
        value = next((value[k] for k in ("label", "name", "text", "title") if value.get(k)), "")
    return " ".join(str(value).split()) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _list(value):
    return list(value) if isinstance(value, (list, tuple)) else []


def _singular(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and re.search(r"(?:ss|x|ch|sh)es$", word):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _norm(text):
    """Comparison key that ignores case, spacing, punctuation, plurals and leading step numbers."""
    s = re.sub(r"\[\d+(?:[,\s–-]*\d+)*\]", " ", _text(text).casefold())
    s = re.sub(r"^(?:(?:step|stage|phase)\s*)?\d{1,2}\s*[.):]\s+(?=\D)", "", s)
    s = s.replace("&", " and ")
    s = re.sub(r"(?<=\w)[-_/](?=\w)", " ", s)
    tokens = re.findall(r"[^\W_]+(?:\.\d+)?|[<>≤≥=+−±%°²³]|-(?=\d)", s)
    return " ".join(_singular(t) for t in tokens)


def _content(text):
    return {t for t in _norm(text).split() if t not in _STOP}


_STOP = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "with", "by", "is", "are", "at", "from",
         "as", "it", "its", "be", "has", "have", "via", "into", "that", "this"}


def _same_point(a, b):
    x, y = _norm(a), _norm(b)
    if not x or not y:
        return False
    if x == y:
        return True
    cx, cy = _content(a), _content(b)
    return len(cx) >= 2 and cx == cy


def _domain_text(text):
    return re.sub(r"\s+", " ", str(text or ""))


def _has(pattern, text):
    return bool(pattern.search(text) or pattern.search(text.replace(" ", "-")))


def _node_class(label):
    raw = _domain_text(label)
    figurative = bool(_FIGURATIVE.search(raw))
    bare = _FIGURATIVE.sub(" ", raw)
    # A measured quantity or record about a physical thing is itself information.
    head = re.sub(r"\s*\([^)]*\)", "", raw).strip().casefold()
    if re.search(r"\b(?:data|dataset|records?|logs?|readings?|measurements?|metrics?|estimates?|estimation|"
                 r"forecasts?|predictions?|calculations?|computations?|analysis|formulas?|equations?|"
                 r"algorithms?|dashboard|reports?|database|api|quer(?:y|ies)|requests?|parameters?|"
                 r"statistics|index|score|model|software|app|status|count|counter|state|schedule|policy|"
                 r"price|prices|costs?|tariffs?|bill|billing|revenue|history|theory)$", head) \
            and not re.search(r"\b(?:steady|solid|liquid|gaseous|excited|ground|charge|physical)[- ]state$|"
                              r"\bstate of charge$", head):
        return "abstract" if _ABSTRACT.search(head.split()[-1]) and not _INFO.search(head.split()[-1]) else "info"
    classes = {name for name, pat in (("energy", _ENERGY), ("mech", _MECH), ("matter", _MATTER)) if _has(pat, bare)}
    if classes:
        return classes
    if _DEVICE.search(bare):
        return "device"
    if _has(_INFO, raw) or figurative:
        return "info"
    if _has(_ABSTRACT, bare):
        return "abstract"
    return "unknown"


def _domain(view, subject):
    classes = {i: _node_class(label) for i, label in view["nodes"].items()}
    kinds = list(classes.values())
    physical = set().union(*[c for c in kinds if isinstance(c, set)]) if kinds else set()
    frame = _FIGURATIVE.sub(" ", _domain_text(f"{subject}. {view['title']}"))
    info, abstract = kinds.count("info"), kinds.count("abstract")
    soft = _has(_SOFT_SUBJECT, f"{subject}. {view['title']}")
    social = _has(_SOCIAL_SUBJECT, f"{subject}. {view['title']}")
    neutral = "relation" if (abstract > info or (social and not soft and info < 2)) else "data"
    intangible = (info + abstract) >= 2 or soft or social
    return dict(classes=classes, physical=physical, frame=frame, neutral=neutral, intangible=intangible,
                soft=soft, social=social)


_NEEDS = {"power": ("energy", _ENERGY), "energy": ("energy", _ENERGY), "heat": ("energy", _ENERGY),
          "load": ("mech", _MECH), "fluid": ("matter", _MATTER), "material": ("matter", _MATTER)}


def _retype(edge, view, dom):
    """The canonical type this edge should carry, or None when its type already fits."""
    raw = edge["type"]
    family = _TYPE_ALIASES.get(raw)
    if family is None:
        return None
    target = _CANONICAL[family]
    a, b = dom["classes"].get(edge["a"], "unknown"), dom["classes"].get(edge["b"], "unknown")
    ends = (a, b)
    soft_ends = sum(c in ("info", "abstract") for c in ends)
    if family in _NEEDS:
        need, lexicon = _NEEDS[family]
        accepted = {"energy", "matter"} if family == "heat" else {need}
        if family == "load":
            accepted = {"mech", "matter"}  # Pollutant, demand and transport loads.
        if family in ("fluid", "material"):
            accepted = {"matter", "mech", "energy"}
        carries = any(isinstance(c, set) and c & accepted for c in ends)
        label = _FIGURATIVE.sub(" ", edge["label"])
        if not carries and not (label and _has(lexicon, label)):
            graph_has = bool(dom["physical"] & accepted)
            frame_has = _has(lexicon, dom["frame"])
            wrong = False
            if soft_ends == 2:
                wrong = True
            elif soft_ends == 1:
                other = b if a in ("info", "abstract") else a
                if other == "unknown":
                    wrong = dom["intangible"] and not graph_has
                elif other == "device":
                    wrong = dom["intangible"] and not graph_has and not frame_has
            elif not graph_has and not frame_has and not dom["physical"]:
                wrong = dom["intangible"] and (dom["soft"] or dom["social"])
            if wrong:
                target = "relation" if "abstract" in ends and "info" not in ends else dom["neutral"]
    elif family == "data" and all(isinstance(c, set) and c == {"matter"} for c in ends):
        context = " ".join([*view["nodes"].values(), view["title"], edge["label"]])
        if not _SENSE.search(context) and not any(c in ("info", "device") for c in dom["classes"].values()):
            target = "flow"
    return target if target != raw else None


# ---------------------------------------------------------------- tolerant graph view

_SHAPES = {"architecture": ("nodes", "edges"), "state": ("states", "transitions"), "er": ("entities", "relationships")}


def _view(kind, data):
    if kind not in _SHAPES or not isinstance(data, dict):
        return None
    nkey, ekey = _SHAPES[kind]
    raw_nodes, raw_edges = _list(data.get(nkey)), _list(data.get(ekey))
    if len(raw_nodes) < 2:
        return None
    nodes, lookup, meta = {}, {}, {}
    for i, n in enumerate(raw_nodes):
        label = _text(n)
        if not label:
            return None
        nodes[i] = label
        meta[i] = n if isinstance(n, dict) else {}
        lookup.setdefault(label.casefold(), i)
    for i, n in enumerate(raw_nodes):
        if isinstance(n, dict) and _text(n.get("id")):
            lookup[_text(n.get("id")).casefold()] = i
    edges = []
    for idx, e in enumerate(raw_edges):
        if isinstance(e, dict):
            a, b = e.get("from", e.get("source")), e.get("to", e.get("target"))
            etype, label, card = _text(e.get("type")).casefold(), _text(e.get("label")), _text(e.get("cardinality"))
        elif isinstance(e, (list, tuple)) and len(e) >= 2:
            a, b = e[0], e[1]
            etype, label, card = (_text(e[2]).casefold() if len(e) > 2 else ""), "", ""
        else:
            return None
        ends = []
        for end in (a, b):
            if type(end) is int and end in nodes:
                ends.append(end)
            elif isinstance(end, str) and _text(end).casefold() in lookup:
                ends.append(lookup[_text(end).casefold()])
        if len(ends) != 2:
            return None  # Malformed endpoints belong to the schema validator.
        edges.append(dict(i=idx, a=ends[0], b=ends[1], type=etype, label=label, card=card.upper().replace(" ", "")))
    return dict(kind=kind, nodes=nodes, meta=meta, edges=edges, title=_text(data.get("title")), ekey=ekey)


def _reach(edges, start, goal, skip=()):
    stack, seen = [start], {start}
    while stack:
        cur = stack.pop()
        for e in edges:
            if e["a"] == cur and e["i"] not in skip and e["a"] != e["b"]:
                if e["b"] == goal:
                    return True
                if e["b"] not in seen:
                    seen.add(e["b"])
                    stack.append(e["b"])
    return False


def _connected(view, edges):
    ids = list(view["nodes"])
    seen, stack = {ids[0]}, [ids[0]]
    while stack:
        cur = stack.pop()
        for e in edges:
            for x, y in ((e["a"], e["b"]), (e["b"], e["a"])):
                if x == cur and y not in seen:
                    seen.add(y)
                    stack.append(y)
    return len(seen) == len(ids)


def _name(view, e):
    return f'"{view["nodes"][e["a"]]}" -> "{view["nodes"][e["b"]]}"'


# ---------------------------------------------------------------- feedback targets

_EXOGENOUS = re.compile(
    r"^(?:(?:incoming|arriving|external|exogenous|initial|assumed|given|fixed|constant|preset|static|"
    r"annual|ambient|raw|original)\b.*\b(?:requests?|inputs?|arrivals?|traffic|demand|guess|conditions?|"
    r"parameters?|assumptions?|constants?|data|dataset|values?|load|loads|signal|text|events?|packets?|queries)|"
    r"(?:user|client|customer) (?:requests?|inputs?|queries)|assumptions?|constants?|"
    r"ground motion|earth motion|earthquake|sunlight|solar irradiance|rainfall|weather)$", re.I)
_SOURCE = re.compile(r"\b(?:generator|source|producer|emitter|refill\w*|replenish\w*|clock|timer|ticker|"
                     r"supplier|origin)\b", re.I)
_RETURNS = re.compile(r"\b(?:feedback|feeds? back|fed back|adjust\w*|adapt\w*|regulat\w*|modulat\w*|"
                      r"throttl\w*|controls?|signals?|notif\w*|informs?|updates?|triggers?|influenc\w*|"
                      r"back-?pressure|retr(?:y|ies)|acknowledg\w*|reorder\w*|replenish\w*|refill\w*|"
                      r"returns?|sends?|responds?)\b", re.I)


def _keys(label):
    return {w[:5] for w in re.findall(r"[a-z]{4,}", label.casefold())} - {"incom", "initi", "exter", "annua"}


def _misdirected_loops(view, subject, method, prose):
    """Feedback edges that return to an input the described method treats as given."""
    if not view or view["kind"] != "architecture":
        return []
    text = f"{subject}. {method}. {prose}"
    forward = [e for e in view["edges"] if e["type"] != "feedback"]
    found = []
    for e in view["edges"]:
        if e["type"] != "feedback":
            continue
        src, dst = view["nodes"][e["a"]], view["nodes"][e["b"]]
        if any(f["b"] == e["b"] for f in forward):
            continue  # A stage inside the chain can take a correction.
        shared = _keys(src) & _keys(dst)
        ks, kd = _keys(src) - shared, _keys(dst) - shared
        stated = any(_RETURNS.search(s) and ks & _keys(s) and kd & _keys(s) and not _PRESET_REFILL.search(s)
                     for s in _sentences(text))
        if _EXOGENOUS.match(dst.strip()) and not stated:
            found.append((e["i"], f'Feedback edge {_name(view, e)} returns to an input the method takes as given. '
                                  "Remove it or point it at the stage that is actually adjusted."))
        elif _SOURCE.search(dst) and not stated and (
                _preset_refill(text) or not describes_loop(text, True)):
            found.append((e["i"], f'Feedback edge {_name(view, e)} returns to an independent source. '
                                  "Remove it or point it at the state that the output actually changes."))
    return found


# ---------------------------------------------------------------- graph findings

_OPPOSITES = [("increase", "decrease"), ("increases", "decreases"), ("raises", "lowers"), ("enables", "disables"),
              ("enable", "disable"), ("activates", "inhibits"), ("activate", "inhibit"), ("promotes", "inhibits"),
              ("promotes", "suppresses"), ("stimulates", "inhibits"), ("allows", "blocks"), ("allow", "block"),
              ("allows", "denies"), ("accepts", "rejects"), ("opens", "closes"), ("starts", "stops"),
              ("adds", "removes"), ("add", "remove"), ("produces", "consumes"), ("causes", "prevents"),
              ("heats", "cools"), ("charges", "discharges"), ("fills", "drains"), ("supports", "opposes"),
              ("strengthens", "weakens"), ("accelerates", "slows"), ("yes", "no"), ("true", "false")]
_OPPOSED = {frozenset(p) for p in _OPPOSITES}


def _opposed(x, y):
    a, b = set(re.findall(r"[a-z]+", x.casefold())), set(re.findall(r"[a-z]+", y.casefold()))
    if any(p & a and p & b and not p & a & b and not (p <= a or p <= b) for p in _OPPOSED):
        return (a - b) and len(a - b) == 1 and len(b - a) == 1
    neg = {"not", "no", "never", "cannot"}
    return bool(a and b) and (a ^ b) and (a ^ b) <= neg | {"does", "do", "is"} and bool((a ^ b) & neg)


_CARD = {"1:M": "1:N", "M:1": "N:1", "M:N": "N:M"}


def _card(c, flip=False):
    c = _CARD.get(c, c)
    return ":".join(reversed(c.split(":"))) if flip else c


_DECISION = re.compile(r"\?\s*$|^(?:is|are|has|have|does|do|can|should|whether|if)\s+\w|"
                       r"\bdecision(?:\s+(?:node|point|gate|step))?$|^(?:check|test|verify)\s+(?:if|whether)\b", re.I)
_YES = {"yes", "y", "true", "pass", "passed", "success", "ok", "valid"}
_NO = {"no", "n", "false", "fail", "failed", "failure", "invalid"}
_GOOD_END = re.compile(r"^(?:accept|allow|approve|admit|grant|permit)\w*\b|\b(?:accepted|allowed|approved|"
                       r"granted|admitted|success)$", re.I)
_BAD_END = re.compile(r"^(?:reject|deny|denied|refuse|abort|discard)\w*\b|\b(?:rejected|denied|refused|error|"
                      r"failure|failed)$", re.I)
_NEGATIVE_Q = re.compile(r"\b(?:not|no|empty|full|exceed\w*|over|above|below|under|missing|fail\w*|error\w*|"
                         r"invalid|expired?|blocked?|denied|duplicate|conflict\w*|limit\w*|timeout|timed out|"
                         r"fault\w*|unsafe|overload\w*|busy|locked|violation|attack|fraud\w*|anomal\w*|"
                         r"malicious|risk\w*|defect\w*|late|lost|corrupt\w*|exhaust\w*|depleted|breach\w*|"
                         r"reject\w*|drop\w*|banned|blacklist\w*|collision|overflow\w*)\b|[<>]", re.I)


def _is_decision(view, i):
    meta = view["meta"].get(i, {})
    tag = " ".join(_text(meta.get(k)) for k in ("type", "shape", "kind", "role")).casefold()
    return bool(re.search(r"decision|diamond|rhombus|condition", tag) or _DECISION.search(view["nodes"][i]))


_SEQUENTIAL = re.compile(
    r"\b(?:strictly sequential|sequential|linear (?:flow|process|sequence|pipeline|progression|chain|workflow)|"
    r"one[- ]way|unidirectional|single[- ]pass|one[- ]pass|feed-?forward|acyclic|dag|directed acyclic|"
    r"chronolog\w*|timeline|waterfall|step[- ]by[- ]step|load path|load transfer|food chain|"
    r"order of (?:operations|execution|steps|stages)|sequence of (?:steps|stages|operations|events|phases))\b", re.I)
_CYCLIC = re.compile(r"\b(?:cycles?|cyclic|cyclical|loops?|circular|circulat\w*|recirculat\w*|recycl\w*|"
                     r"iterat\w*|repeat\w*|retr(?:y|ies)|feedback|ring|round[- ]robin|oscillat\w*|"
                     r"life ?cycle|regenerat\w*|return\w*|rework|refin\w*)\b", re.I)


def _back_edges(view):
    """Forward edges that close a cycle, preferring those that run against the listed order."""
    forward = [e for e in view["edges"] if e["type"] not in ("feedback", "relation") and e["a"] != e["b"]]
    removed = []
    while True:
        live = [e for e in forward if e not in removed]
        cyclic = [e for e in live if _reach(live, e["b"], e["a"])]
        if not cyclic:
            return removed
        removed.append(max(cyclic, key=lambda e: (e["a"] - e["b"], e["i"])))


def _strictly_sequential(view, caption, subject, method):
    frame = f"{view['title']}. {caption}"
    if _CYCLIC.search(frame) or describes_loop(f"{frame}. {method}"):
        return False
    if _SEQUENTIAL.search(frame):
        return True
    outer = f"{subject}. {method}"
    return bool(re.search(r"\b(?:strictly sequential|single[- ]pass|one[- ]pass|non-?iterative|acyclic|"
                          r"unidirectional|feed-?forward)\b", outer, re.I)) and not _CYCLIC.search(
        re.sub(r"non-?iterative|acyclic", "", outer, flags=re.I))


def _duplicate_labels(labels):
    seen, out = {}, []
    for label in labels:
        key = _norm(label)
        if key and key in seen:
            out.append(f'The diagram repeats the label "{label}". Give each element a distinct name.')
        seen.setdefault(key, label)
    return out


def _graph_findings(view, caption, subject, method, prose):
    """[(message, fix)] where fix is None, ('drop', i), ('type', i, new) or ('label', i, new)."""
    kind, nodes, edges = view["kind"], view["nodes"], view["edges"]
    found = [(m, None) for m in _duplicate_labels(nodes.values())]
    kept = []
    for e in edges:
        if e["a"] == e["b"] and kind != "state":
            found.append((f'"{nodes[e["a"]]}" has an edge to itself. Connect two different elements.',
                          ("drop", e["i"])))
            continue
        clash = False
        for k in kept:
            same, rev = (k["a"], k["b"]) == (e["a"], e["b"]), (k["a"], k["b"]) == (e["b"], e["a"])
            if not (same or rev):
                continue
            lk, le = _norm(k["label"]), _norm(e["label"])
            if kind == "architecture":
                if same and k["type"] == e["type"] and (lk == le or not lk or not le):
                    found.append((f"Edge {_name(view, e)} is drawn twice.", ("drop", e["i"])))
                    if le and not lk:
                        found.append(("", ("label", k["i"], e["label"])))
                        k["label"] = e["label"]
                elif same:
                    what = "contradicts" if _opposed(k["label"], e["label"]) else "duplicates"
                    found.append((f"Edge {_name(view, e)} {what} another edge between the same elements. "
                                  "Keep one edge with a single meaning.", None))
                elif "feedback" not in (k["type"], e["type"]) or k["type"] == e["type"]:
                    found.append((f"Edges between \"{nodes[e['a']]}\" and \"{nodes[e['b']]}\" point in opposite "
                                  "directions. Keep the one direction the method supports.", None))
                else:
                    continue
            elif kind == "state":
                if same and lk == le:
                    found.append((f'Transition {_name(view, e)} ("{e["label"]}") is drawn twice.', ("drop", e["i"])))
                else:
                    continue
            else:
                ck, ce = _card(k["card"]), _card(e["card"], flip=rev and not same)
                if ck == ce and (lk == le or not lk or not le):
                    found.append((f"Relationship {_name(view, e)} is drawn twice.", ("drop", e["i"])))
                elif ck != ce and (lk == le or not lk or not le):
                    found.append((f'Relationships between "{nodes[e["a"]]}" and "{nodes[e["b"]]}" give '
                                  f'conflicting cardinalities ({k["card"]} and {e["card"]}).', None))
                else:
                    continue
            clash = True
            break
        if not clash:
            kept.append(dict(e))

    if edges:
        touched = {x for e in kept for x in (e["a"], e["b"])}
        lonely = [nodes[i] for i in nodes if i not in touched]
        if lonely:
            found.append((f"{', '.join(repr(x) for x in lonely)} {'is' if len(lonely) == 1 else 'are'} not "
                          "connected to anything. Connect or remove isolated elements.", None))
        elif not _connected(view, kept):
            found.append(("The diagram splits into disconnected groups. Link them or show one system.", None))

    if kind == "state":
        for i, name in nodes.items():
            outs = [e for e in kept if e["a"] == i]
            for n, e in enumerate(outs):
                if any(_norm(e["label"]) and _norm(e["label"]) == _norm(k["label"]) and k["b"] != e["b"]
                       for k in outs[:n]):
                    found.append((f'State "{name}" has two transitions labelled "{e["label"]}" to different '
                                  "states. Give each transition its own condition.", None))
                    break
    if kind != "architecture":
        return found

    dom = _domain(view, subject)
    for e in kept:
        new = _retype(e, view, dom)
        if new:
            family = _TYPE_ALIASES.get(e["type"])
            msg = (f'Edge {_name(view, e)} is typed "{e["type"]}", which does not fit these elements. '
                   f'Use "{new}".') if _CANONICAL[family] != new else ""
            found.append((msg, ("type", e["i"], new)))

    if subject or method or prose:
        found += [(m, ("drop", i)) for i, m in _misdirected_loops(view, subject, method, prose)]

    for i, name in nodes.items():
        outs = [e for e in kept if e["a"] == i]
        if not _is_decision(view, i):
            continue
        if len(outs) == 1 and not any(e["b"] == i and e["a"] == outs[0]["b"] for e in kept):
            if name.rstrip().endswith("?"):
                found.append((f'Decision "{name}" has only one outgoing branch. Show each outcome.', None))
            continue
        if len(outs) < 2:
            continue
        marks = [_norm(e["label"]) for e in outs]
        if len(set(m for m in marks if m)) < len([m for m in marks if m]):
            found.append((f'Decision "{name}" gives two branches the same condition. Label each branch '
                          "with its own outcome.", None))
            continue
        ends = [nodes[e["b"]] for e in outs]
        good = [e for e, t in zip(outs, ends) if _GOOD_END.search(t)]
        bad = [e for e, t in zip(outs, ends) if _BAD_END.search(t)]
        polar = len(outs) == 2 and len(good) == 1 and len(bad) == 1 and good[0] is not bad[0] \
            and not _NEGATIVE_Q.search(name)
        if not all(marks):
            msg = f'Decision "{name}" has unlabelled branches. Label each branch with its condition.'
            if polar and not any(marks):
                found += [(msg, ("label", good[0]["i"], "Yes")), ("", ("label", bad[0]["i"], "No"))]
            elif not any(marks) and len(good) + len(bad) >= 1 and len(outs) == 2:
                pass  # The outcome nodes themselves say which branch is which.
            else:
                found.append((msg, None))
        elif polar and _norm(good[0]["label"]) in _NO and _norm(bad[0]["label"]) in _YES:
            found.append((f'Decision "{name}" sends "{bad[0]["label"]}" to "{nodes[bad[0]["b"]]}" and '
                          f'"{good[0]["label"]}" to "{nodes[good[0]["b"]]}". Check the branch conditions.', None))

    if _strictly_sequential(view, caption, subject, method):
        live = list(kept)
        for e in _back_edges(dict(view, edges=kept)):
            rest = [k for k in live if k is not e]
            fix = ("drop", e["i"]) if e["a"] > e["b"] and _connected(view, rest) else None
            if fix:
                live = rest
            found.append((f"Edge {_name(view, e)} closes a cycle in a strictly sequential flow. "
                          "Remove the backward edge.", fix))
    if prose:
        found += [(m, None) for m in _contradicted_edges(view, kept, prose)]
    return found


_ONWARD = (r"(?:(?:(?:then|directly|subsequently|next|also|finally)\s+)?(?:feeds?|flows?|drains?|discharges?|empties|"
           r"empty|passes|pass|leads?|goes|go|moves?|runs?|is fed|is passed|is sent|is forwarded|is routed|"
           r"is delivered|is transferred|is pumped|are fed|are passed|are sent|are forwarded|are routed|"
           r"are delivered|are transferred|are pumped)\s+(?:(?:in)?to|towards?)"
           r"|(?:sends?|forwards?|delivers?|transmits?|transfers?|routes?|supplies|supply|pumps?|conveys?|"
           r"carr(?:y|ies)|passes|pass|feeds?)\s+(?:[\w-]+\s+){1,3}?(?:in)?to)")
_BACKWARD_WORDS = re.compile(r"\b(?:not|never|no|cannot|back|return\w*|respon\w*|repl\w*|acknowledg\w*|feedback|"
                             r"request\w*|quer\w*|instead|rather|if|whether|both|bidirectional|two-way|from|"
                             r"and|or|which|that|while|but)\b", re.I)
_AMBIGUOUS_EDGE = re.compile(r"depend|requir|request|quer|pull|draw|receiv|read|fetch|import|inherit|use|consum|"
                             r"belong|owned|part of|call|ask|subscrib|poll", re.I)


def _phrase(label):
    words = re.findall(r"[\w-]+", label)
    return r"[\s-]+".join(map(re.escape, words)) if words and len(label) >= 4 else ""


def _stated(src, dst, text):
    a, b = _phrase(src), _phrase(dst)
    if not a or not b:
        return False
    art = r"(?:(?:the|a|an|its|their)\s+)?"
    for pat in (rf"\b{a}\s+{_ONWARD}\s+{art}{b}\b", rf"\bfrom\s+{art}{a}\s+(?:in)?to\s+{art}{b}\b"):
        for m in re.finditer(pat, text, re.I):
            middle = m[0]
            middle = re.sub(rf"^(?:from\s+{art})?{a}", "", middle, flags=re.I)
            middle = re.sub(rf"{b}$", "", middle, flags=re.I)
            lead = text[max(0, m.start() - 25):m.start()]
            if not _BACKWARD_WORDS.search(middle) and not _NEGATED.search(lead) \
                    and not re.search(r"\b(?:back|return\w*|feedback)\b", lead, re.I):
                return True
    return False


def _contradicted_edges(view, edges, prose):
    """Edges drawn against the one direction the surrounding prose states."""
    out = []
    for e in edges:
        if e["type"] in ("feedback", "relation", "dependency", "control") or e["a"] == e["b"] \
                or _AMBIGUOUS_EDGE.search(e["label"]) or _reach(edges, e["b"], e["a"]):
            continue
        src, dst = view["nodes"][e["a"]], view["nodes"][e["b"]]
        if _stated(dst, src, prose) and not _stated(src, dst, prose):
            out.append(f'Edge {_name(view, e)} runs in the opposite direction from the text, which goes from '
                       f'"{dst}" to "{src}". Reverse the edge or correct the text.')
    return out


def _single_break(edges, start, goal):
    """The one edge whose reversal alone would open the stated path."""
    hits = []
    for e in edges:
        flipped = [dict(k, a=k["b"], b=k["a"]) if k is e else k for k in edges]
        if _reach(flipped, start, goal):
            hits.append(e)
    return hits[0] if len(hits) == 1 else None


# ---------------------------------------------------------------- other kinds

def _flow_labels(data):
    return [_text(x) for x in _list(data.get("nodes") if isinstance(data, dict) else data)]


_RETURN_STEP = re.compile(r"^(?:return|go back|loop back|back|jump back|revert)\s+to\s+(?:the\s+)?(.+)$", re.I)
_YEAR = re.compile(r"(?<![\d.,])(1[0-9]{3}|20[0-9]{2})(?:s)?(?![\d.,]*\d)(?!\s*(?:[a-zA-Z]{1,3}\b|/|%|°))")


def _flow_findings(labels, caption, subject, method):
    found = _duplicate_labels(labels)
    frame = f"{caption}. {subject}. {method}"
    cyclic = bool(_CYCLIC.search(str(caption))) or describes_loop(frame)
    if not cyclic:
        for n, label in enumerate(labels):
            m = _RETURN_STEP.match(label)
            if m and n and any(_content(m.group(1)) & _content(prev) or
                               re.fullmatch(r"start|beginning|first step|step \d+", m.group(1), re.I)
                               for prev in labels[:n]):
                found.append(f'Step "{label}" loops back inside a one-way flow. Show the steps in order.')
                break
    years = [[int(y) for y in _YEAR.findall(label)] for label in labels]
    if len(labels) >= 3 and all(len(y) == 1 for y in years) and not re.search(
            r"reverse|backward|newest|latest first|descending", str(caption), re.I):
        seq = [y[0] for y in years]
        if seq != sorted(seq):
            found.append("The dated steps are out of chronological order. Arrange them from earliest to latest.")
    return found


def _sides(data):
    out = []
    for side in ("left", "right"):
        nested = data.get(side) if isinstance(data.get(side), dict) else {}
        title = _text(data.get(side + "Title")) or _text(nested)
        out.append((title, [_text(p) for p in _list(data.get(side + "Points") or nested.get("points"))]))
    return out


def _compare_findings(data):
    """(messages, {side: [indexes to drop]})."""
    (lt, lp), (rt, rp) = _sides(data)
    found, drop = [], {"left": set(), "right": set()}
    if _norm(lt) and _norm(lt) == _norm(rt):
        found.append(f'Both sides of the comparison are titled "{lt}". Name two different things.')
    for side, title, pts in (("left", lt, lp), ("right", rt, rp)):
        for n, p in enumerate(pts):
            if any(_same_point(p, q) for q in pts[:n]):
                found.append(f'"{title or side}" repeats the point "{p}".')
                drop[side].add(n)
    shared = [(n, m) for n, p in enumerate(lp) for m, q in enumerate(rp) if _same_point(p, q)]
    left_hit, right_hit = {n for n, _ in shared}, {m for _, m in shared}
    smaller = min(len(lp), len(rp))
    if smaller and (len(left_hit) == len(lp) or len(right_hit) == len(rp)):
        found.append("Both sides of the comparison list the same points. Show how the two sides differ.")
    elif smaller and len(left_hit) >= 2 and len(left_hit) * 2 >= smaller:
        found.append(f'The two sides of the comparison share {len(left_hit)} points, such as '
                     f'"{lp[min(left_hit)]}". Keep only points that distinguish them.')
        if len(lp) - len(drop["left"] | left_hit) >= 2 and len(rp) - len(drop["right"] | right_hit) >= 2:
            drop["left"] |= left_hit
            drop["right"] |= right_hit
    return found, drop


_NUMBERS = {w: n for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)}
_COUNT = re.compile(r"\b(?P<n>two|three|four|five|six|seven|eight|nine|ten|[2-9]|10)"
                    r"(?P<sep>[- ])(?P<adj>(?:(?:distinct|main|key|major|sequential|consecutive|successive|"
                    r"primary|core|basic|principal|interconnected|connected)\s+)?)"
                    r"(?P<noun>stages?|steps?|phases?|nodes?|components?|states?|entities|bars)\b", re.I)
_COUNT_NOUNS = {"flow": r"stage|step|phase", "architecture": r"node|component", "state": r"state",
                "er": r"entities", "bar": r"bars"}
_KIND_CLAIMS = [("bar", r"bar (?:chart|graph)"), ("line", r"line (?:chart|graph|plot)"),
                ("pie", r"pie chart|scatter ?plot|venn diagram|gantt chart"),
                ("er", r"entity[- ]relationship diagram|\ber diagram"),
                ("state", r"state[- ](?:transition )?(?:diagram|machine diagram)"),
                ("flow", r"flow ?chart")]
_CLAIM_OK = {"flow": {"flow", "architecture", "state"}}


def _elements(kind, data):
    if kind == "flow":
        return _flow_labels(data)
    if not isinstance(data, dict):
        return []
    if kind == "compare":
        return [x for t, pts in _sides(data) for x in (t, *pts)]
    if kind in ("bar", "line"):
        return [_text(p[0] if isinstance(p, (list, tuple)) and p else p)
                for p in _list(data.get("bars" if kind == "bar" else "points"))]
    view = _view(kind, data)
    return list(view["nodes"].values()) if view else []


def _match_label(phrase, labels):
    want = _content(phrase)
    hits = [n for n, label in enumerate(labels) if _content(label) and _content(label) <= want]
    return hits[0] if len(hits) == 1 else None


def _caption_findings(kind, data, caption):
    """[(message, repaired caption or None)]."""
    cap = _text(caption)
    labels = [x for x in _elements(kind, data) if x]
    if not cap or not labels or kind not in ("flow", "compare", "architecture", "state", "er", "bar", "line"):
        return []
    found = []
    for claimed, pat in _KIND_CLAIMS:
        m = re.search(rf"\b(?:{pat})\b", cap, re.I)
        if m and kind not in _CLAIM_OK.get(claimed, {claimed}) and not _NEGATED.search(cap[:m.start()]):
            if not any(m.group(0).casefold() in x.casefold() for x in labels):
                found.append((f'The caption calls this figure a "{m.group(0)}", but it is a {kind} figure. '
                              "Describe what is drawn.", None))
            break
    if kind in _COUNT_NOUNS:
        for m in _COUNT.finditer(cap):
            word, noun = m["n"].casefold(), m["noun"].casefold()
            n = _NUMBERS.get(word) or int(word)
            if not re.match(_COUNT_NOUNS[kind], noun) or n == len(labels):
                continue
            before, after = cap[:m.start()], cap[m.end():]
            # Only a count of the whole figure is checkable.
            if re.search(r"(?:first|last|next|final|other|remaining|between|of|per|each|every|than|to|and|or|"
                         r"\d)[\s-]*$", before, re.I) or re.match(r"\s+(?:per|each|of each|in each|for each)\b",
                                                                  after, re.I):
                continue
            if kind == "architecture" and not re.search(r"(?:^|\b(?:shows?|showing|with|has|of|comprises|"
                                                        r"contains|depicts|illustrates)\s+(?:the\s+|all\s+)?)$",
                                                        before, re.I):
                continue
            if m["sep"] == " " and not noun.endswith("s") or m["sep"] == "-" and noun.endswith("s"):
                continue
            if noun == "phase":
                continue  # "Three-phase" describes a supply, not the figure.
            fixed = None
            names = {v: k for k, v in _NUMBERS.items()}
            if len(labels) in names:
                new = str(len(labels)) if word.isdigit() else names[len(labels)]
                new = new.capitalize() if m["n"][0].isupper() else new
                fixed = cap[:m.start("n")] + new + cap[m.end("n"):]
            found.append((f'The caption mentions "{m.group(0)}", but the figure shows {len(labels)}.', fixed))
            break
    span = re.search(r"\bfrom\s+(?P<a>[^,.;]{2,60}?)\s+(?:through\s+[^,.;]{2,60}?\s+)?(?:to|into)\s+"
                     r"(?P<b>[^,.;]{2,60})", cap, re.I)
    view = _view(kind, data) if kind == "architecture" else None
    if span and kind in ("flow", "architecture"):
        a, b = _match_label(span["a"], labels), _match_label(span["b"], labels)
        if a is not None and b is not None and a != b:
            if kind == "flow":
                reversed_ = a > b
            else:
                fwd = [e for e in view["edges"] if e["type"] not in ("feedback", "relation")]
                reversed_ = _reach(fwd, b, a) and not _reach(view["edges"], a, b)
                broken = None if reversed_ or _reach(view["edges"], a, b) or len(fwd) < 2 \
                    or len(fwd) != len(view["edges"]) or _NEGATED.search(cap) else _single_break(fwd, a, b)
                if broken and not _AMBIGUOUS_EDGE.search(broken["label"]) and broken["type"] != "control":
                    found.append((f'The caption runs from "{labels[a]}" to "{labels[b]}", but edge '
                                  f'{_name(view, broken)} runs the other way.', None))
            if reversed_:
                found.append((f'The caption runs from "{labels[a]}" to "{labels[b]}", but the figure runs the '
                              "other way.", None))
    if view:
        types = {_CANONICAL.get(_TYPE_ALIASES.get(e["type"]), e["type"]) for e in view["edges"]}
        m = re.search(r"\b(?:feedback (?:loops?|paths?|edges?|arrows?|signals?)|closed[- ]loop feedback)\b", cap, re.I)
        if m and "feedback" not in types and not _NEGATED.search(cap[:m.start()]) \
                and not any("feedback" in x.casefold() or "loop" in x.casefold() for x in labels) \
                and not any(_reach(view["edges"], e["b"], e["a"]) for e in view["edges"]):
            fixed = caption_without_loop(cap, {"nodes": [{"label": x} for x in labels]})
            found.append((f'The caption mentions "{m.group(0)}", but the figure draws no return path.', fixed))
        m = re.search(r"\b(?:power|energy|electrical) (?:flows?|paths?|transfer|delivery|distribution)\b|"
                      r"\b(?:data and power|power and data)\b", cap, re.I)
        if m and not types & {"power", "flow", "load"} and not _NEGATED.search(cap[:m.start()]):
            dom = _domain(view, "")
            if not dom["physical"] and dom["intangible"]:
                found.append((f'The caption mentions "{m.group(0)}", but the figure links only informational '
                              "or conceptual elements.",
                              f"Relationship between {', '.join(labels[:min(3, len(labels) - 1)])} and "
                              f"{labels[min(3, len(labels) - 1)]}."))
    return found


# ---------------------------------------------------------------- public API

def _findings(kind, data, caption, subject, method, prose):
    subject, method, prose = (str(x or "") for x in (subject, method, prose))
    caption = _text(caption)
    if kind == "flow":
        return _flow_findings([x for x in _flow_labels(data) if x], caption, subject, method)
    if not isinstance(data, dict):
        return []
    if kind == "compare":
        return _compare_findings(data)[0]
    view = _view(kind, data)
    return [m for m, _ in _graph_findings(view, caption, subject, method, prose) if m] if view else []


def diagram_issues(kind, data, caption="", subject="", method="", prose=""):
    """Deterministic accuracy problems in one figure, as repair instructions. Empty when sound."""
    found = _findings(kind, data, caption, subject, method, prose)
    found += [m for m, _ in _caption_findings(kind, data, caption)]
    return list(dict.fromkeys(found))


def diagram_issue(kind, data, caption="", subject="", method="", prose=""):
    """The first accuracy problem in one figure, or an empty string."""
    found = diagram_issues(kind, data, caption, subject, method, prose)
    return found[0] if found else ""


def _set_edge(edge, field, value):
    if isinstance(edge, dict):
        edge[field] = value
        return edge
    row = list(edge)
    if field == "type" and len(row) > 2:
        row[2] = value
        return tuple(row) if isinstance(edge, tuple) else row
    return {"from": row[0], "to": row[1], "type": row[2] if len(row) > 2 else "relation", field: value}


def normalize_diagram(kind, data, caption="", subject="", method="", prose=""):
    """(data, caption, repairs) with every safely repairable accuracy problem fixed. Inputs are not mutated."""
    subject, method, prose = (str(x or "") for x in (subject, method, prose))
    out, repairs = copy.deepcopy(data), []
    if kind == "compare" and isinstance(out, dict):
        found, drop = _compare_findings(out)
        for side, gone in drop.items():
            holder, key = (out, side + "Points") if out.get(side + "Points") else (out.get(side), "points")
            if gone and isinstance(holder, dict) and len(_list(holder.get(key))) - len(gone) >= 2:
                holder[key] = [p for n, p in enumerate(holder[key]) if n not in gone]
                repairs += [m for m in found if m not in repairs]
    view = _view(kind, out)
    if view:
        rows = list(out.get(view["ekey"]) or [])
        dropped = set()
        for msg, fix in _graph_findings(view, _text(caption), subject, method, prose):
            if not fix:
                continue
            if fix[0] == "drop":
                dropped.add(fix[1])
            else:
                rows[fix[1]] = _set_edge(rows[fix[1]], fix[0], fix[2])
            repairs.append(msg or "Normalized an edge.")
        if repairs:
            rows = [r for n, r in enumerate(rows) if n not in dropped]
            out[view["ekey"]] = tuple(rows) if isinstance(out[view["ekey"]], tuple) else rows
            if kind == "architecture" and dropped and _valid_graph(data) and not _valid_graph(out):
                # Dropping an edge must not break a graph the schema accepted.
                out, repairs = copy.deepcopy(data), []
                for msg, fix in _graph_findings(view, _text(caption), subject, method, prose):
                    if fix and fix[0] != "drop":
                        out["edges"][fix[1]] = _set_edge(out["edges"][fix[1]], fix[0], fix[2])
                        repairs.append(msg or "Normalized an edge.")
    for _ in range(3):
        fixable = [(m, c) for m, c in _caption_findings(kind, out, caption) if c and c != caption]
        if not fixable:
            break
        repairs.append(fixable[0][0])
        caption = fixable[0][1]
    return out, caption, repairs


def _valid_graph(data):
    from .academic import graph
    try:
        graph(data)
        return True
    except (ValueError, TypeError, KeyError, AttributeError):
        return False


def enforce_diagram(fig, subject="", method="", prose="", strict=True):
    """A ("fig", kind, caption, data, ...) block with safe repairs applied.

    With strict, a problem that remains raises ValueError so the caller's repair loop can run."""
    if not isinstance(fig, (list, tuple)) or len(fig) < 4 or fig[0] != "fig":
        return fig
    data, caption, repairs = normalize_diagram(fig[1], fig[3], fig[2], subject, method, prose)
    if strict:
        issue = diagram_issue(fig[1], data, caption, subject, method, prose)
        if issue:
            raise ValueError(issue)
    if not repairs:
        return fig
    block = [fig[0], fig[1], caption, data, *fig[4:]]
    return tuple(block) if isinstance(fig, tuple) else block
