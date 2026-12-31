"""Deterministic checks for overstated or undocumented claims in student tools."""

import re

_ABSOLUTE = re.compile(
    r"\b(?:100(?:\.0+)?\s*(?:%|percent)|one hundred percent|completely|perfectly|totally|entirely)\s+"
    r"(?:predictab\w*|accura\w*|safe\w*|reliab\w*|efficien\w*|secure\w*|certain\w*|"
    r"error[- ]free|risk[- ]free|pollution[- ]free|clean|sustainable|effective|"
    r"safety|reliability|security|efficiency|certainty|effectiveness)\b"
    r"|\b(?:unmatched predictability|unparalleled reliability|stabilizing cornerstone|transformative breakthrough|"
    r"guaranteed baseload|non-stochastic)\b"
    r"|\b(?:guarantees?|ensures?)\s+(?:complete|total|absolute|perfect|zero)\b"
    r"|\b(?:eliminates?|removes?)\s+(?:all|every)\s+"
    r"(?:risks?|errors?|contamination|pollution|false positives?|emissions?|failures?)\b"
    r"|\b(?:zero|no)\s+(?:environmental\s+)?(?:impact|risk|risks|drawbacks|limitations)\s+(?:at all|whatsoever)\b"
    r"|\b(?:always|never)\s+(?:fails?|accurate|safe|correct|wrong)\b",
    re.I,
)
_SAFETY = re.compile(
    r"\b(?:is|are|was|were|remains?|proves?|proven|confirmed|considered)\s+"
    r"(?:(?:structurally|fully|entirely|completely|therefore|thus)\s+)*"
    r"(?:safe|compliant|structurally adequate)\b"
    r"|\b(?:meets?|satisfies|satisfies all|complies with)\s+(?:all\s+)?"
    r"(?:the\s+)?(?:applicable\s+)?(?:safety|design|regulatory|building)\s+"
    r"(?:requirements?|standards?|codes?|criteria|limits?)\b",
    re.I,
)
_ASSURANCE = re.compile(
    r"\bwithout\s+(?:compromising|sacrificing|reducing|affecting)\s+"
    r"(?:(?:structural|operational|patient|public|user)\s+)?(?:safety|reliability)\b"
    r"|\b(?:ensures?|guarantees?)\s+(?:(?:the|its|their|structural|operational|public)\s+)*safety\b"
    r"|\b(?:ensures?|guarantees?)\s+that\s+[^.!?;]{0,80}\b(?:do|does|will)\s+not\s+fail\b",
    re.I,
)
_NEGATION = re.compile(
    r"\b(?:not|no evidence|cannot|can't|neither|nor|whether|unless|if|without|"
    r"unlikely|incorrect|misleading|false claim)\b|n't\b",
    re.I,
)
_RANGE = re.compile(
    r"(?<![\w.])(?:between\s+)?(\d+(?:\.\d+)?)\s*(?:%|percent)?\s*"
    r"(?:–|—|-|to|and)\s*(\d+(?:\.\d+)?)\s*"
    r"(%|percent|kW|MW|GW|W|kWh|MWh|m/s|km/h|kg|tonnes?|tons?|metres?|meters?|m|"
    r"mm|cm|km|years?|days?|hours?|minutes?|seconds?|MPa|GPa|kN|N|°C|Hz|kHz|MHz|"
    r"dollars?|USD|INR|rupees?|times)(?!\w)",
    re.I,
)
_PERCENT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:%|percent\b)", re.I)
_FILLER = re.compile(
    r"\b(?:plays? (?:a|an) (?:very )?(?:crucial|vital|important|significant) role|"
    r"it is important to note|in today's (?:world|fast-paced)|"
    r"a testament to|stands as a beacon|in conclusion, this topic is important)\b",
    re.I,
)
_STOP = set(
    "a an the and or of to in on for with by from as at is are was were be been being this that these those "
    "it its their they them which who what when where while can could may might will would should has have had "
    "into through than then also such more most other each both between during about over under not only "
    "using use used uses report study project mini case seminar analysis illustrative proposed".split()
)
_SYNONYMS = {
    "increase": "rise", "increases": "rise", "increased": "rise", "increasing": "rise",
    "raises": "rise", "raise": "rise", "grows": "rise", "growth": "rise",
    "reduce": "decrease", "reduces": "decrease", "reduced": "decrease", "reducing": "decrease",
    "lower": "decrease", "lowers": "decrease", "lowered": "decrease", "decreases": "decrease",
    "decreased": "decrease", "diminish": "decrease", "diminishes": "decrease",
    "utilize": "use", "utilizes": "use", "utilizing": "use", "employ": "use", "employs": "use",
    "method": "method", "methods": "method", "approach": "method", "approaches": "method",
    "technique": "method", "techniques": "method",
    "important": "important", "essential": "important", "crucial": "important", "vital": "important",
    "significant": "important",
    "allow": "enable", "allows": "enable", "enables": "enable", "permit": "enable", "permits": "enable",
    "show": "show", "shows": "show", "demonstrate": "show", "demonstrates": "show",
    "indicate": "show", "indicates": "show",
    "information": "information", "knowledge": "information",
    "spread": "spread", "spreading": "spread", "dissemination": "spread", "distribution": "spread",
}


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")) if s.strip()]


def _number_present(value, evidence):
    numbers = re.findall(r"(?<![\w.])\d+(?:\.\d+)?", str(evidence or "").replace(",", ""))
    try:
        target = float(value)
    except ValueError:
        return False
    return any(abs(float(n) - target) < 1e-9 for n in numbers)


def _negated(sentence, start):
    prefix = sentence[max(0, start - 65):start]
    # Only the current clause can negate the claim.
    prefix = re.split(r"[;,:]|\bbut\b|\bhowever\b", prefix)[-1]
    return bool(_NEGATION.search(prefix))


def claim_issues(text, evidence="", *, numeric_ranges=True):
    issues = []
    evidence = str(evidence or "")
    for sentence in sentences(text):
        for match in _ABSOLUTE.finditer(sentence):
            if _negated(sentence, match.start()):
                continue
            if match[0].casefold() in evidence.casefold():
                continue
            issues.append(dict(
                category="unsupported absolute claim", severity="major",
                evidence=sentence,
                message="Remove or qualify this absolute claim unless supplied evidence establishes it.",
            ))
        for match in list(_SAFETY.finditer(sentence)) + list(_ASSURANCE.finditer(sentence)):
            if _negated(sentence, match.start()):
                continue
            if sentence.casefold().rstrip(".") in evidence.casefold():
                continue
            issues.append(dict(
                category="unsupported safety claim", severity="critical",
                evidence=sentence,
                message="Safety or compliance requires applicable criteria and supporting analysis.",
            ))
        if numeric_ranges:
            illustrative = re.search(r"\b(?:illustrative|hypothetical|assume|assumed|suppose)\b", sentence, re.I)
            for match in _RANGE.finditer(sentence):
                a, b = match[1], match[2]
                if illustrative:
                    continue
                if not (_number_present(a, evidence) and _number_present(b, evidence)):
                    issues.append(dict(
                        category="unsupported numeric range", severity="major",
                        evidence=sentence,
                        message=f"The numeric range {match[0]} is not established by the supplied evidence.",
                    ))
    return issues


def concept_tokens(text):
    text = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]", " ", str(text or "").casefold())
    out = []
    for word in re.findall(r"[a-z]+|\d+(?:\.\d+)?", text):
        if word in _STOP or (len(word) < 3 and not word.isdigit()):
            continue
        word = _SYNONYMS.get(word, word)
        if len(word) > 5 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 5 and word.endswith("ing"):
            word = word[:-3]
        elif len(word) > 4 and word.endswith("ed"):
            word = word[:-2]
        elif len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        out.append(word)
    return out


def similarity(a, b):
    x, y = set(concept_tokens(a)), set(concept_tokens(b))
    if not x or not y:
        return 0.0
    return len(x & y) / len(x | y)


def duplicate_label(label):
    words = re.findall(r"[A-Za-z]+", str(label).casefold())
    for a, b in zip(words, words[1:]):
        if a == b:
            return True
        short, long = sorted((a, b), key=len)
        if len(short) >= 4 and long.startswith(short) and long[len(short):] in (
            "s", "es", "ing", "ed", "er", "ers", "ion", "ions", "al"
        ):
            return True
    return False
