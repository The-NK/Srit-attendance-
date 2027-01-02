"""Bracketed citation ranges and semicolon lists, such as [1-3], [1–3, 5] and [1; 4].

Every citation reader expects a comma list, so unambiguous groups are rewritten into that form.
Brackets that read as numeric intervals, indices or program lists are left alone.
"""

import re

_DASH = "[-‐‑‒–—−]"
_ITEM = rf"[1-9]\d?(?:\s*{_DASH}\s*[1-9]\d?)?"
_GROUP = re.compile(rf"\[\s*({_ITEM}(?:\s*[,;]\s*{_ITEM})*)\s*\]")
_SPAN = 20

_CITING = re.compile(r"\b(?:citations?|references?|refs?|works|studies|papers|articles|sources|authors|publications|"
                     r"surveys|literature|cited|reported|shown|discussed|reviewed|proposed|described|"
                     r"presented|investigated|examined|studied|analy[sz]ed|demonstrated)\b", re.I)
_LEAD = re.compile(r"\b(?:in|see|from|by|of|per|cf|e\.g|i\.e|and|also|both|among|across|following|to|with)"
                   r"[.,:]?\s*$", re.I)
_CITE_LEAD = re.compile(r"(?:\b(?:citations?|references?|refs?|works|studies|papers|articles|sources|authors|"
                        r"publications|surveys|literature|see|cf|e\.g|cited|reported|shown|discussed|"
                        r"reviewed|proposed|described|presented|investigated|examined|studied|analy[sz]ed|"
                        r"demonstrated)\.?(?:\s+(?:in|by|from|of|such as|like))?|\b(?:see|cf|e\.g)\.?,?)\s*$", re.I)
_INTERVAL = re.compile(
    r"\b(?:intervals?|ranges?|ranging|ranged|scales?|likert|scores?|scored|scoring|ratings?|rated|rating|"
    r"bounds?|bounded|integers?|indices|uniformly|randomly|clip(?:ped|ping)?|clamp(?:ed|ping)?|"
    r"normali[sz]ed|confidence|iqr|interquartile|quantiles?|percentiles?|quartiles?|matrix|matrices|"
    r"vectors?|arrays?|tuples?|regex|bins?|buckets?|brackets?|ages|aged|pp|pages|chapters|"
    r"credible interval|uncertainty|odds ratio|hazard ratio|risk ratio|effect size|at random|random)\b", re.I)
# An interval named just before "reported", "shown" or "e.g." outranks that lead.
_NAMED_INTERVAL = re.compile(r"\b(?:intervals?|ranges?|scales?|likert|iqr|interquartile|confidence|matrix|matrices|"
                             r"vectors?|arrays?|tuples?|median age|(?:scores?|ratings?|values?) (?:reported|shown|"
                             r"presented|recorded) (?:in|on|as)?)\b(?:e\.g|[^.;]){0,30}\.?\s*$", re.I)
_STRICT_LEAD = re.compile(r"\b(?:citations?|references?|refs?|works|studies|papers|articles|sources|authors|"
                          r"publications|literature|cited|cf)\b", re.I)
# Numbered things and mathematical objects that take a bracketed span or list.
_NUMBERED = re.compile(r"\b(?:grades|classes|channels|layers|neurons|steps|lines|instructions|items|trials|sessions|"
                       r"blocks|exons|introns|residues|chromosomes|codons|nucleotides|verses|stanzas|cantos|"
                       r"phases|stages|levels|tiers|cycles|runs|batches|frames|pixels|nodes|zones?|floors|"
                       r"semesters|terms|periods?|segments?|subsets?|subintervals?|set|feasible region|"
                       r"cluster|number|numbers|onto|adults|children|teenagers|infants|cohorts?)\s*$", re.I)
_LISTED = re.compile(r"\b(?:points?|coordinates?|coords?|state|list|lists|kernel|column|row|weights|coefficients|"
                     r"returns?|returning|denotes?|written|writes?|outputs?|yields?|gives?|like|is|are|was|"
                     r"equals?|as|to|into|onto|the|a|an|set|pair|triple)\s*$", re.I)
_ESTIMATE = re.compile(r"(?<![\w.\[,])(\d+(?:\.\d+)?)\s*%?\s*\(?\s*$")
_NEAR = re.compile(r"\b(?:between|within|inside|outside|domain|spans?|spanning|index|values?|lies?|lying|"
                   r"falls?|varies|vary|varying|limits?|limited|restricted|confined|constrained|valid|allowed|"
                   r"permitted|acceptable|tolerance|rows|columns|bits|bytes|ports|pins|page|"
                   r"chapter|sections|questions|days|weeks|months|years|hours|minutes|"
                   r"seconds|epochs|rounds|iterations|age|band|window|slots|min|max|median|ci|ph)"
                   r"(?:\s+(?:of|is|are|was|were|from|in|over|to|lies?|falls?|the|a))*[\s:=(]*$", re.I)
_UNIT = re.compile(r"\s*(?:%|°|(?:mm|cm|km|m|ms|s|sec|secs|min|mins|h|hr|hrs|kg|g|mg|l|ml|hz|khz|mhz|ghz|v|kv|"
                   r"mv|w|kw|mw|ma|db|pa|kpa|mpa|bar|rpm|kb|mb|gb|mbps|kbps|fps|px|pts?|points?|units?|times|"
                   r"days?|weeks?|months?|years?|yrs?|hours?|minutes?|seconds?|milliseconds?|metres?|meters?|"
                   r"litres?|liters?|percent|scale|range|interval|band|window|bin|bracket|"
                   r"epochs|iterations|likert|nights?|inch|inches|feet|foot|ft|miles?|pounds?|lbs?|ounces?|gallons?|"
                   r"(?:milli|kilo|micro|centi)?(?:grams?|metres?|meters?|litres?|liters?|watts?|volts?|joules?|"
                   r"pascals?|hertz|newtons?|bytes?)|watts?|volts?|hertz|degrees?|atmospheres?|tonnes?|tons?|"
                   r"hectares?|acres?|decades?|cycles|rounds|sessions|participants|patients|people|"
                   r"is|contains?|denotes?|represents?|means?)\b|%)", re.I)
_CITE_VERB = re.compile(r"\s*(?:show|shows|report|reports|propose|proposes|describe|describes|discuss|"
                        r"discusses|review|reviews|present|presents|investigate|examine|study|suggest|suggests|"
                        r"argue|found|find|demonstrate|demonstrates|provide|provides|have|has|also|and|or)\b", re.I)


def _numbers(body):
    out = []
    for item in re.split(r"\s*[,;]\s*", body):
        ends = [int(n) for n in re.findall(r"\d+", item)]
        lo, hi = ends[0], ends[-1]
        if len(ends) == 2 and not lo < hi <= lo + _SPAN:
            return None
        out.extend(range(lo, hi + 1))
    return sorted(set(out))


def _is_citation(text, m, ranged):
    before, after = text[max(0, m.start() - 160):m.start()], text[m.end():m.end() + 40]
    if before and not (before[-1].isspace() or before[-1] in "(,;]):"):
        return False  # An index such as x[1-3], or an assignment.
    if re.match(r"\s*(?:[=<>+*/^×∈≤≥]|\[\s*\d+\s*:)|[\w(]", after):
        return False
    if re.search(r"[=<>+*/^×∈≤≥∈:]\s*$", before) or re.search(r"\w\([^()]*$", before):
        return False
    sentence = re.split(r"(?<=[.!?])\s+(?=[A-Z])", before)[-1]
    tail = re.split(r"(?<=[.!?])\s+", after)[0]
    if not re.search(r"[A-Za-z]{2,}", sentence + " " + tail):
        return False
    lead = _CITE_LEAD.search(before)
    if _UNIT.match(after) and not lead:
        return False
    if lead:
        return bool(_STRICT_LEAD.search(lead[0])) or not _NAMED_INTERVAL.search(sentence[-80:])
    if ranged and _NUMBERED.search(sentence):
        return False
    est = _ESTIMATE.search(sentence)
    if ranged and est:
        nums = _numbers(m.group(1))
        if nums and nums[0] <= float(est[1]) <= nums[-1]:
            return False  # "hazard ratio was 3 [2-5]": an estimate and its interval.
    if not ranged:
        return not (_INTERVAL.search(" ".join(sentence.split()[-3:])) or _NEAR.search(sentence)
                    or _LISTED.search(sentence) or re.search(r"\b(?:matlab|octave)\b", sentence, re.I))
    recent = " ".join(sentence.split()[-5:])
    if _INTERVAL.search(recent) or _NEAR.search(sentence):
        return False
    if not re.search(r"[A-Za-z]{2,}", sentence):
        return bool(_CITE_VERB.match(after))
    if _LEAD.search(before):
        return bool(_CITING.search(recent))
    if re.search(r"\b(?:is|are|was|were|be|as|at|over|on|for|under|into|inside|outside|"
                 r"takes|take|covers?|occupies|occupying|has|have|equals?|near|about|around|the|a|an)\s*$",
                 before, re.I):
        return False
    return True


def expand_citations(text):
    """Rewrite unambiguous citation ranges and semicolon lists as comma lists."""
    if not isinstance(text, str) or "[" not in text:
        return text

    def swap(m):
        body = m.group(1)
        ranged = bool(re.search(_DASH, body))
        if not ranged and ";" not in body:
            return m.group(0)
        nums = _numbers(body)
        if not nums or not _is_citation(text, m, ranged):
            return m.group(0)
        return "[" + ", ".join(map(str, nums)) + "]"

    return _GROUP.sub(swap, text)
