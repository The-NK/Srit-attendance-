"""Keep diagram edges and labels consistent with the method the report describes."""

import copy
import re

# Wording that describes an actual return of output to an earlier stage.
_LOOP = re.compile(
    r"\b(?:feedback|feed(?:s|ing)? back|fed back|closed[- ]loop|control loops?|recirculat\w*|re-?queue\w*|"
    r"iterat(?:e|es|ed|ing|ion|ions|ive|ively)|until (?:it )?converg\w*|adaptive|actuated|real[- ]time adjust\w*|"
    r"corrective action|homeosta\w*|self[- ]regulat\w*|recycl\w* back|returns? (?:back )?to the|"
    r"converg(?:e|es|ed|ence|ing)|reorder\w*|replenish\w*|reinforc\w* loop|retrain\w*|recurren\w*|"
    r"back-?propagat\w*|closed (?:cycle|circuit)|circulat\w*|recirculat\w*|loop(?:s)? until|repeat(?:s|ed)? until|"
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


def describes_loop(text):
    """Whether text affirms a return path, ignoring negated or merely contrasted mentions."""
    for sentence in _sentences(text):
        for m in _LOOP.finditer(sentence):
            if not _NEGATED.search(sentence[:m.start()]):
                return True
    return False


def loop_supported(subject, method, prose):
    """A feedback edge needs a loop in the subject, the planned method or the page's own prose."""
    frame = f"{subject}. {method}"
    if _OPEN_LOOP.search(frame) and not (_CLOSED_LOOP.search(str(subject)) and describes_loop(subject)):
        return False
    if describes_loop(frame):
        return True
    # The page itself may declare that the report's own method has no return path.
    if any(_OWN_METHOD.search(s) and _OPEN_LOOP.search(s) and not describes_loop(s) for s in _sentences(prose)):
        return False
    return describes_loop(prose)


def correct_edges(data, subject, method, prose):
    """(graph, loop_removed) with unsupported feedback removed and structural links typed as loads."""
    from .academic import graph

    out = copy.deepcopy(data)
    labels = {n.get("id"): str(n.get("label", "")) for n in out.get("nodes", []) if isinstance(n, dict)}
    removed = False
    if any(e.get("type") == "feedback" for e in out.get("edges", [])) and not loop_supported(subject, method, prose):
        trial = copy.deepcopy(out)
        trial["edges"] = [e for e in trial["edges"] if e.get("type") != "feedback"]
        try:
            out = graph(trial)
        except ValueError:
            for e in out["edges"]:
                if e.get("type") == "feedback":
                    e["type"] = "relation"
            out = graph(out)
        removed = True
    for e in out.get("edges", []):
        ends = f"{labels.get(e.get('from'), '')} {labels.get(e.get('to'), '')}"
        if e.get("type") == "flow" and not _FLUID.search(ends) and all(
                _STRUCTURAL.search(labels.get(e.get(side), "")) for side in ("from", "to")):
            e["type"] = "load"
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
