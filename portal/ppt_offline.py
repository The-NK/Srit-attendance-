"""Explicit offline presentation drafts based on supplied material or curated subject content."""

from __future__ import annotations

import copy
import re
from typing import Any

from portal.ppt_content import SlideContentError, text

# Curated introductory material. Sources are established educational references.
_TOPICS = [
    {
        "pattern": r"photosynthe|chloroplast",
        "source": {"title": "Khan Academy — Photosynthesis", "url": "https://www.khanacademy.org/science/biology/photosynthesis-in-plants"},
        "sections": [
            ("How plants capture light energy", [
                "Photosynthesis converts light energy into chemical energy.",
                "Plants use carbon dioxide and water to produce sugars.",
                "Oxygen is released as a by-product of oxygenic photosynthesis.",
                "Chlorophyll absorbs mainly blue and red light."],
             "A green leaf exposed to sunlight can produce glucose while releasing oxygen."),
            ("From sunlight to stored energy", [
                "Light-dependent reactions occur in thylakoid membranes.",
                "These reactions produce ATP and NADPH.",
                "The Calvin cycle uses ATP and NADPH to fix carbon dioxide.",
                "The Calvin cycle takes place in the chloroplast stroma."],
             "Water molecules are split during the light-dependent reactions, supplying electrons and releasing oxygen."),
            ("Factors that limit photosynthesis", [
                "Low light intensity limits the energy available to the plant.",
                "Carbon dioxide availability affects carbon fixation.",
                "Temperature influences the enzymes involved in photosynthesis.",
                "Water shortage can cause stomata to close."],
             "Compare seedlings grown under different light levels while keeping water and temperature similar."),
            ("Why photosynthesis matters", [
                "Photosynthesis supplies organic matter to most food webs.",
                "It transfers carbon from the atmosphere into living organisms.",
                "Marine phytoplankton contribute substantially to global photosynthesis.",
                "Crop productivity depends on photosynthesis and resource availability."],
             "Rice, wheat, and maize store energy derived from photosynthesis in their grains."),
        ],
        "diagram": ("flow", ["Light absorption", "ATP and NADPH formation", "Carbon fixation", "Sugar production"]),
        "comparison": ("Light-dependent reactions", ["Occur in thylakoid membranes", "Split water and release oxygen", "Produce ATP and NADPH"],
                       "Calvin cycle", ["Occurs in the stroma", "Fixes carbon dioxide", "Uses ATP and NADPH"]),
    },
    {
        "pattern": r"water cycle|hydrolog",
        "source": {"title": "U.S. Geological Survey — Water Cycle", "url": "https://www.usgs.gov/water-science-school/science/water-cycle"},
        "sections": [
            ("Water moves between Earth and atmosphere", [
                "Solar energy drives evaporation from oceans, lakes, and soil.",
                "Plants release water vapor through transpiration.",
                "Cooling water vapor condenses to form clouds.",
                "Precipitation returns water to land and oceans."],
             "A puddle disappears on a sunny day as its water evaporates."),
            ("What happens after rainfall", [
                "Some rainwater flows over land as surface runoff.",
                "Some water infiltrates soil and replenishes groundwater.",
                "Rivers carry water toward lakes and oceans.",
                "Snow and ice store water until melting occurs."],
             "Rain on a paved street often becomes runoff, while rain on soil can infiltrate."),
            ("Human effects on the water cycle", [
                "Urban surfaces reduce infiltration and increase runoff.",
                "Dams alter the timing and flow of rivers.",
                "Groundwater pumping can exceed natural replenishment.",
                "Deforestation changes evaporation and transpiration."],
             "Permeable pavement allows some stormwater to soak into the ground."),
            ("Managing freshwater sustainably", [
                "Protect wetlands that store and filter water.",
                "Monitor groundwater levels and river flows.",
                "Collect rainwater for suitable non-drinking uses.",
                "Reduce leaks in municipal distribution systems."],
             "A school can collect rooftop rainwater and use it to irrigate a garden."),
        ],
        "diagram": ("cycle", ["Evaporation", "Condensation", "Precipitation", "Collection"]),
        "comparison": ("Surface water", ["Includes rivers, lakes, and wetlands", "Receives runoff after rainfall", "Responds relatively quickly to weather"],
                       "Groundwater", ["Stored in pores and fractures underground", "Recharged by infiltration", "Often moves slowly through aquifers"]),
    },
    {
        "pattern": r"machine learning|artificial intelligence|neural network|deep learning",
        "source": {"title": "Google — Machine Learning Crash Course", "url": "https://developers.google.com/machine-learning/crash-course"},
        "sections": [
            ("Learning patterns from data", [
                "Machine learning models learn patterns from examples.",
                "Supervised learning uses labeled training data.",
                "Unsupervised learning finds structure in unlabeled data.",
                "The choice of method depends on the task and available data."],
             "A spam filter can learn from emails previously labeled as spam or legitimate."),
            ("Building and evaluating a model", [
                "Collect data that represents the intended use.",
                "Separate training, validation, and test datasets.",
                "Train the model using the training dataset.",
                "Use held-out data to estimate performance on new examples."],
             "Split a collection of labeled images into training, validation, and test sets before training."),
            ("Generalization and common failures", [
                "Overfitting occurs when a model learns training-specific noise.",
                "Data leakage can make evaluation results misleadingly high.",
                "Biased training data can produce unequal errors.",
                "Changes in deployment data can reduce model performance."],
             "If duplicate images appear in training and test sets, test accuracy may overstate generalization."),
            ("Responsible use of machine learning", [
                "Choose evaluation metrics that reflect the cost of errors.",
                "Protect personal information used for training.",
                "Review errors across relevant groups of users.",
                "Monitor the model after deployment."],
             "For medical screening, missed cases and false alarms require separate evaluation."),
        ],
        "diagram": ("flow", ["Collect data", "Prepare datasets", "Train model", "Evaluate model", "Deploy and monitor"]),
        "comparison": ("Supervised learning", ["Uses labeled examples", "Supports classification and regression", "Evaluates predictions against known labels"],
                       "Unsupervised learning", ["Uses unlabeled examples", "Supports clustering and dimensionality reduction", "Requires interpretation of discovered structure"]),
    },
    {
        "pattern": r"climate change|global warming|greenhouse",
        "source": {"title": "NASA — Climate Change Evidence", "url": "https://science.nasa.gov/climate-change/"},
        "sections": [
            ("Understanding climate change", [
                "Climate describes long-term patterns of weather.",
                "Greenhouse gases absorb and emit infrared radiation.",
                "Burning fossil fuels increases atmospheric carbon dioxide.",
                "Deforestation reduces carbon storage in vegetation."],
             "A single cold day does not contradict a long-term warming trend."),
            ("Observing changes in the climate system", [
                "Temperature records document global warming.",
                "Glaciers and ice sheets lose mass as temperatures rise.",
                "Sea level rises through thermal expansion and added meltwater.",
                "Oceans absorb much of the additional heat in the climate system."],
             "Repeated satellite and field measurements reveal changes in glacier extent."),
            ("Reducing greenhouse gas emissions", [
                "Replace fossil-fuel electricity with low-carbon generation.",
                "Improve energy efficiency in buildings and industry.",
                "Expand public transport and lower-emission vehicles.",
                "Protect and restore forests and other carbon-rich ecosystems."],
             "Replacing inefficient lighting with LEDs reduces electricity demand."),
            ("Adapting to climate impacts", [
                "Develop heat-warning systems for vulnerable communities.",
                "Plan water supplies for changing rainfall patterns.",
                "Restore coastal ecosystems that reduce flood risks.",
                "Adjust agricultural practices to local climate conditions."],
             "Urban trees and shade can reduce heat exposure in public spaces."),
        ],
        "diagram": ("flow", ["Greenhouse gas emissions", "Increased heat retention", "Warming", "Environmental impacts"]),
        "comparison": ("Mitigation", ["Reduces greenhouse gas emissions", "Expands low-carbon energy", "Protects carbon sinks"],
                       "Adaptation", ["Reduces harm from climate impacts", "Improves preparedness", "Responds to local risks"]),
    },
]

_TOPICS.extend([
    {
        "pattern": r"binary search",
        "source": {"title": "Python documentation — bisect", "url": "https://docs.python.org/3/library/bisect.html"},
        "sections": [
            ("Searching a sorted sequence", [
                "Binary search requires data ordered by the search key.",
                "It compares the target with the middle element.",
                "Each comparison eliminates about half of the remaining range.",
                "The search ends when the target is found or the range is empty."],
             "To find 23 in [3, 8, 12, 17, 23, 31, 42], begin with the middle value 17."),
            ("Why halving the range is efficient", [
                "Binary search takes O(log n) time in the worst case.",
                "Linear search takes O(n) time in the worst case.",
                "Doubling the input adds approximately one comparison.",
                "Sorting an unsorted input has an additional cost."],
             "An illustrative search through 1,024 ordered items needs at most about 11 comparisons."),
            ("Implementing the search correctly", [
                "Maintain inclusive lower and upper bounds.",
                "Calculate the midpoint without overflowing integer limits.",
                "Move the lower bound past the midpoint when the target is larger.",
                "Test empty arrays, boundary values, and missing targets."],
             "For a missing target, the loop terminates when the lower bound exceeds the upper bound."),
            ("Applications and limitations", [
                "Find insertion positions in sorted collections.",
                "Search monotonic numerical ranges for a threshold.",
                "Use linear search when data is small or unsorted.",
                "Choose another structure when frequent insertions make sorting costly."],
             "Python's bisect module locates insertion points in a sorted list."),
        ],
        "diagram": ("flow", ["Set search bounds", "Inspect middle element", "Discard half the range", "Repeat or return"]),
        "comparison": ("Binary search", ["Requires sorted input", "Worst-case time: O(log n)", "Eliminates half the remaining range"],
                       "Linear search", ["Works on unsorted input", "Worst-case time: O(n)", "Checks elements one by one"]),
    },
    {
        "pattern": r"supply and demand|supply & demand|market equilibrium",
        "source": {"title": "OpenStax — Principles of Economics", "url": "https://openstax.org/details/books/principles-economics-3e"},
        "sections": [
            ("Buyers and sellers in a market", [
                "Demand describes quantities buyers are willing and able to purchase.",
                "Supply describes quantities sellers are willing and able to sell.",
                "A higher price usually reduces quantity demanded, other factors unchanged.",
                "A higher price usually increases quantity supplied, other factors unchanged."],
             "Consumers may buy fewer apples when the price of apples rises."),
            ("How markets reach equilibrium", [
                "Equilibrium occurs where quantity demanded equals quantity supplied.",
                "A surplus puts downward pressure on price.",
                "A shortage puts upward pressure on price.",
                "Price changes along a curve differ from shifts of the entire curve."],
             "Unsold seasonal goods may lead a retailer to reduce prices."),
            ("Factors that shift supply or demand", [
                "Changes in consumer income can shift demand.",
                "Prices of substitutes and complements affect demand.",
                "Production costs and technology affect supply.",
                "Weather can disrupt the supply of agricultural goods."],
             "A poor harvest can reduce fruit supply and raise the equilibrium price."),
            ("Using the model carefully", [
                "Specify the market and time period being analyzed.",
                "Identify which factor changes before predicting an outcome.",
                "Distinguish movements along curves from shifts.",
                "Recognize that real markets may have limited competition."],
             "Analyze a subsidy for solar panels as a change affecting production costs or consumer demand."),
        ],
        "diagram": ("flow", ["Market disturbance", "Supply or demand shifts", "Shortage or surplus", "Price adjustment"]),
        "comparison": ("Demand", ["Represents buyers", "Often slopes downward with price", "Shifts with income and preferences"],
                       "Supply", ["Represents sellers", "Often slopes upward with price", "Shifts with costs and technology"]),
    },
    {
        "pattern": r"newton.{0,3}(law|motion)|laws of motion",
        "source": {"title": "OpenStax — University Physics Volume 1", "url": "https://openstax.org/details/books/university-physics-volume-1"},
        "sections": [
            ("Force and changes in motion", [
                "An object maintains constant velocity when net force is zero.",
                "Net force equals mass multiplied by acceleration for constant mass.",
                "Interaction forces between two objects are equal and opposite.",
                "Force is a vector measured in newtons."],
             "A passenger moves forward relative to a bus when the bus brakes suddenly."),
            ("Applying the second law", [
                "Identify the object and draw all forces acting on it.",
                "Choose positive directions for the coordinate axes.",
                "Add force components to find the net force.",
                "Calculate acceleration using a = F / m."],
             "Illustrative calculation: a net force of 12 N on a 3 kg cart produces 4 m/s²."),
            ("Distinguishing action and reaction", [
                "Action–reaction pairs act on different objects.",
                "The two forces in a pair have the same magnitude.",
                "The forces point in opposite directions.",
                "Forces on different objects do not cancel each other on one object."],
             "A swimmer pushes water backward, and the water pushes the swimmer forward."),
            ("Limits and practical analysis", [
                "Newton's laws apply in inertial reference frames.",
                "Friction and air resistance can affect real motion.",
                "Relativity is needed at speeds close to the speed of light.",
                "Free-body diagrams help prevent missing or duplicated forces."],
             "Include friction when calculating the acceleration of a box pushed across a floor."),
        ],
        "diagram": ("flow", ["Identify the object", "Draw force diagram", "Calculate net force", "Determine acceleration"]),
        "comparison": ("Balanced forces", ["Net force is zero", "Acceleration is zero", "Velocity remains constant"],
                       "Unbalanced forces", ["Net force is nonzero", "Acceleration is nonzero", "Velocity changes"]),
    },
    {
        "pattern": r"french revolution",
        "source": {"title": "Encyclopaedia Britannica — French Revolution", "url": "https://www.britannica.com/event/French-Revolution"},
        "sections": [
            ("Causes of the French Revolution", [
                "The French monarchy faced a severe financial crisis.",
                "Social privileges divided the estates.",
                "Enlightenment ideas challenged absolute authority.",
                "Food shortages and rising prices increased public hardship."],
             "The calling of the Estates-General in 1789 opened a political struggle over representation."),
            ("The revolution begins in 1789", [
                "The Third Estate declared itself the National Assembly.",
                "Deputies took the Tennis Court Oath in June 1789.",
                "Revolutionaries stormed the Bastille on 14 July 1789.",
                "The Declaration of the Rights of Man and of the Citizen followed in August."],
             "The fall of the Bastille became a lasting symbol of the revolution."),
            ("From monarchy to republic", [
                "France established a constitutional monarchy in 1791.",
                "The monarchy was abolished in 1792.",
                "Louis XVI was executed in January 1793.",
                "The Reign of Terror brought widespread political repression."],
             "The Committee of Public Safety became central to revolutionary government during the Terror."),
            ("Consequences and historical legacy", [
                "Napoleon Bonaparte seized power in the coup of 1799.",
                "The revolution weakened feudal privileges in France.",
                "Ideas of citizenship and popular sovereignty spread.",
                "Its legacy remains debated because reform and violence occurred together."],
             "The motto liberty, equality, fraternity became closely associated with the French Republic."),
        ],
        "diagram": ("timeline", ["1789: Revolution begins", "1792: Republic established", "1793–1794: Reign of Terror", "1799: Napoleon's coup"]),
        "comparison": ("Political changes", ["Challenged absolute monarchy", "Promoted legal equality", "Expanded ideas of citizenship"],
                       "Continuing conflicts", ["Political factions opposed one another", "War and repression caused violence", "Instability preceded Napoleon's rule"]),
    },
])


_ADMIN = re.compile(
    r"(?i)^\s*(?:marks obtained|marks awarded|signature\b|faculty signature|"
    r"attendance\s*:|student signature|guide signature)"
)


def extract_sections(seminar: Any) -> list[tuple[str, list[str]]]:
    """Extract academic text from the seminar formats stored by the portal."""
    result: list[tuple[str, list[str]]] = []

    def collect(v: Any) -> list[str]:
        if isinstance(v, str):
            out = []
            for line in v.splitlines():
                line = line.strip()
                if not line or _ADMIN.search(line):
                    continue
                out.extend(p.strip() for p in re.split(r"(?<=[.!?])\s+", line) if p.strip())
            return out
        if isinstance(v, list):
            out = []
            for x in v:
                out.extend(collect(x))
            return out
        if isinstance(v, dict):
            out = []
            for key in ("paragraphs", "bullets", "content", "text"):
                if key in v:
                    out.extend(collect(v[key]))
            return out
        return []

    if isinstance(seminar, dict):
        for key, value in seminar.items():
            if str(key).lower() in {"attendance", "marks", "signatures", "signature", "feedback", "references"}:
                continue
            points = collect(value)
            if points:
                heading = str(key).replace("_", " ").strip()
                if heading.isdigit():
                    heading = f"Seminar section {heading}"
                else:
                    heading = heading[:1].upper() + heading[1:]
                result.append((heading, points))
    elif isinstance(seminar, list):
        for i, value in enumerate(seminar):
            points = collect(value)
            if points:
                result.append((f"Seminar section {i + 1}", points))
    return result


def parse_supplied_charts(notes: str) -> list[dict[str, Any]]:
    """Read an explicitly labeled block: 'Chart: Title (unit)' followed by 'Category: value'."""
    charts = []
    lines = (notes or "").splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"\s*chart\s*:\s*(.+)", lines[i], re.I)
        i += 1
        if not m:
            continue
        title = m.group(1).strip()
        unit = ""
        um = re.search(r"\(([^()]+)\)\s*$", title)
        if um:
            unit = um.group(1).strip()
        categories, values = [], []
        while i < len(lines):
            row = re.fullmatch(r"\s*([^:]+?)\s*:\s*([-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*", lines[i])
            if not row:
                break
            categories.append(row.group(1).strip())
            values.append(float(row.group(2).replace(",", "")))
            i += 1
        if len(categories) >= 2:
            charts.append({
                "type": "column", "title": title, "categories": categories,
                "series": [{"name": unit or "Value", "values": values}],
                "unit": unit, "basis": "supplied", "source": "Student-provided notes",
            })
    return charts


def _short_title(value: str, limit: int = 120) -> str:
    if len(value) <= limit:
        return value
    raise SlideContentError(f"Presentation topic or section heading exceeds {limit} characters. Shorten it before generating.")


def offline_slides(*, topic: str, course_title: str, slide_count: int, simplicity: str,
                   tone: str, seminar_sections: Any = None, notes: str = "",
                   sources: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    topic = _short_title(topic.strip() or "Presentation")
    cap = {"Simple": 3, "Balanced": 4, "Detailed": 6}.get(simplicity, 4)
    sources = sources or []
    sections = extract_sections(seminar_sections)
    note_points = []
    in_chart = False
    for line in (notes or "").splitlines():
        if re.match(r"\s*chart\s*:", line, re.I):
            in_chart = True
            continue
        if in_chart and re.fullmatch(r"\s*[^:]+?\s*:\s*[-+]?\d[\d,]*(?:\.\d+)?\s*", line):
            continue
        in_chart = False
        if re.match(r"\s*(?:source|reference|citation)\s*:", line, re.I):
            continue
        note_points.extend(p.strip(" -\t") for p in re.split(r"(?<=[.!?])\s+", line) if p.strip(" -\t"))

    curated = next((t for t in _TOPICS if re.search(t["pattern"], topic, re.I)), None)
    title = {
        "title": topic,
        "subtitle": course_title if len(course_title) <= 160 else "",
        "layout": "title", "bullets": [],
        "speakerNotes": f"Introduce {topic} and explain the questions this presentation will address.",
    }
    body: list[dict[str, Any]] = []

    def make(heading, points, example="", citation=None, planning=False):
        s = {
            "title": heading,
            "subtitle": "",
            "layout": "content",
            "bullets": list(points),
            "speakerNotes": (
                f"Discuss {heading.lower()} in relation to {topic}. "
                + ("Complete this planning slide with evidence from your course material before presenting."
                   if planning else "Explain each point and connect it to the preceding and following slides.")
            ),
        }
        if example:
            s["example"] = example
        if citation:
            s["citations"] = [copy.deepcopy(citation)]
        return s

    # Preserve all supplied material, splitting long passages only between words.
    supplied: list[tuple[str, list[str], dict | None]] = []
    seminar_source = next((s for s in sources if s.get("id") == "seminar"), None)
    for heading, points in sections:
        supplied.append((heading, points, seminar_source))
    if note_points:
        supplied.append(("Evidence and focus from your notes", note_points, None))

    for heading, points, cite in supplied:
        chunk: list[str] = []
        expanded: list[str] = []
        for point in points:
            if len(point) <= 220:
                expanded.append(point)
                continue
            # Preserve every word by dividing long passages at whitespace boundaries.
            current = ""
            for word in point.split():
                if len(word) > 220:
                    raise SlideContentError(f"A word in '{heading}' is too long to display. Shorten it before generating.")
                if current and len(current) + 1 + len(word) > 220:
                    expanded.append(current)
                    current = word
                else:
                    current = f"{current} {word}" if current else word
            if current:
                expanded.append(current)
        points[:] = expanded
        for point in points:
            chunk.append(point)
            if len(chunk) == cap:
                body.append(make(_short_title(heading), chunk, citation=cite))
                chunk = []
        if chunk:
            body.append(make(_short_title(heading), chunk, citation=cite))

    needed = slide_count - 2
    if len(body) > needed:
        # Combine adjacent supplied slides only when all bullets still fit.
        merged: list[dict[str, Any]] = []
        flat = [(h, p, c) for h, pts, c in supplied for p in pts]
        if len(flat) <= needed * 6:
            per = (len(flat) + needed - 1) // needed
            for start in range(0, len(flat), per):
                group = flat[start:start + per]
                cites = []
                for _, _, c in group:
                    if c and c not in cites:
                        cites.append(c)
                s = make(_short_title(group[0][0]), [p for _, p, _ in group])
                if cites:
                    s["citations"] = copy.deepcopy(cites[:4])
                merged.append(s)
            body = merged
        else:
            raise SlideContentError(
                "The supplied material contains more points than this presentation can show. "
                "Increase the slide count, shorten the notes, or generate with AI."
            )

    if curated:
        cite = curated["source"]
        for heading, points, example in curated["sections"]:
            if len(body) >= needed:
                break
            pts = list(points[:cap])
            if simplicity == "Detailed" and tone == "Technical":
                pts.append("Assumptions: identify the conditions under which this explanation applies.")
            elif simplicity == "Detailed":
                pts.append(f"Discussion: how does this relate to other aspects of {topic}?")
            body.append(make(heading, pts[:6], example, cite))

    # Planning prompts are explicitly identified as questions, never presented as factual findings.
    prompts = [
        ("Defining the subject", [
            f"What does {topic} mean in this course?",
            "Which terms and boundaries should the audience understand?",
            "What background information is needed to follow the discussion?",
            "Which sources will support the definition?",
            "What prior knowledge does the audience bring?",
            "Which related subjects are outside the scope?"]),
        ("Context and central question", [
            f"Why is {topic} relevant to the intended audience?",
            "Which central question will guide the presentation?",
            "What evidence is available to answer that question?",
            "Which perspectives should be considered?",
            "What assumptions need to be stated?",
            "How will the answer be evaluated?"]),
        ("Components and relationships", [
            f"What are the main components of {topic}?",
            "How are these components related?",
            "Which relationships can be shown in a diagram?",
            "What evidence supports each relationship?",
            "Where do exceptions or uncertainties arise?",
            "Which details belong in the speaker notes?"]),
        ("A concrete case", [
            f"Which documented case illustrates {topic}?",
            "What was the initial situation in that case?",
            "What actions or changes occurred?",
            "What outcome was observed?",
            "Which source documents the case?",
            "What can the audience learn from it?"]),
        ("Comparing perspectives", [
            f"Which approaches are used to understand {topic}?",
            "What criteria allow a fair comparison?",
            "What are the strengths of each approach?",
            "What limitations should be acknowledged?",
            "How do different sources interpret the evidence?",
            "Which approach best fits the chosen context?"]),
        ("Evidence and interpretation", [
            f"What evidence describes {topic} most directly?",
            "Which observations are qualitative or quantitative?",
            "How reliable and current are the sources?",
            "Do any sources disagree?",
            "What additional evidence would help?",
            "How should uncertainty be communicated?"]),
        ("Implications", [
            f"What are the implications of {topic} for the audience?",
            "Who is affected, and in what ways?",
            "Which benefits are supported by evidence?",
            "Which risks or costs need consideration?",
            "What ethical questions arise?",
            "What remains unresolved?"]),
        ("Further investigation", [
            f"Which aspects of {topic} deserve further study?",
            "What questions would a critical reader ask?",
            "Which primary sources could answer them?",
            "How could competing explanations be tested?",
            "What constraints affect further investigation?",
            "Which findings should be revisited over time?"]),
    ]
    pi = 0
    while len(body) < needed:
        heading, points = prompts[pi % len(prompts)]
        if pi >= len(prompts):
            heading = f"{heading}: continued review"
        pts = [p if len(p) <= 220 else p[:0] for p in points[:cap]]
        if any(not p for p in pts):
            raise SlideContentError("The presentation topic is too long for an offline outline. Shorten the topic.")
        if simplicity == "Detailed":
            pts = [p + " Support your discussion with course material." for p in pts]
        elif tone == "Technical":
            pts = [p for p in pts]
        body.append(make(heading, pts, planning=True))
        pi += 1

    if curated:
        # Add a topic-specific visual without discarding any supplied material.
        diagram_index = next((i for i, s in enumerate(body)
                              if s.get("citations") and s["citations"][0].get("url") == curated["source"]["url"]), None)
        if diagram_index is not None:
            dtype, labels = curated["diagram"]
            dslide = body[diagram_index]
            # Preserve the original explanation in notes and display the diagram with concise labels.
            dslide["speakerNotes"] += " " + " ".join(dslide["bullets"])
            dslide["bullets"] = []
            dslide["layout"] = "diagram"
            dslide["diagram"] = {
                "type": dtype, "title": "",
                "nodes": [{"id": f"n{i+1}", "label": label, "sublabel": ""} for i, label in enumerate(labels)],
            }
        comp_indices = [i for i, s in enumerate(body) if s["layout"] == "content" and s.get("citations")
                        and s["citations"][0].get("url") == curated["source"]["url"]]
        if comp_indices and needed >= 4:
            s = body[comp_indices[-1]]
            lh, lb, rh, rb = curated["comparison"]
            s["speakerNotes"] += " " + " ".join(s["bullets"])
            s.update(layout="two_column", bullets=[], leftHeading=lh, leftBullets=list(lb),
                     rightHeading=rh, rightBullets=list(rb))

    charts = parse_supplied_charts(notes)
    if charts:
        # Use a planning slide if available; otherwise retain all content by rejecting an impossible addition.
        target = next((i for i in range(len(body) - 1, -1, -1)
                       if "Complete this planning slide" in body[i]["speakerNotes"]), None)
        if target is None:
            if len(body) < needed:
                body.append({})
                target = len(body) - 1
            else:
                # Append chart data to an existing slide only if it is curated content.
                target = next((i for i in range(len(body) - 1, -1, -1)
                               if curated and body[i].get("citations") == [curated["source"]]), None)
        if target is None:
            raise SlideContentError("There is not enough room for the supplied chart. Increase the slide count or reduce the notes.")
        chart = charts[0]
        previous = body[target]
        body[target] = {
            "title": chart["title"][:120], "subtitle": "", "layout": "chart",
            "bullets": [], "chart": chart,
            "speakerNotes": "Explain the supplied data, including its units and limitations. "
                            + (previous.get("speakerNotes", "") if previous and previous.get("citations") else ""),
        }
        if previous and previous.get("citations"):
            body[target]["citations"] = previous["citations"]

    # Give repeated supplied headings distinct, meaningful sequence labels.
    seen: dict[str, int] = {}
    for s in body:
        h = s["title"]
        seen[h] = seen.get(h, 0) + 1
        if seen[h] > 1:
            suffix = f" ({seen[h]})"
            s["title"] = h[:120 - len(suffix)] + suffix

    factual = [s for s in body if s.get("citations") or
               "Complete this planning slide" not in s.get("speakerNotes", "")]
    closing_points = []
    if curated and not supplied:
        closing_points = [curated["sections"][0][1][0], curated["sections"][-1][1][0]]
    elif factual:
        for s in factual:
            vals = s.get("bullets") or s.get("leftBullets") or []
            if vals and vals[0] not in closing_points:
                closing_points.append(vals[0])
            if len(closing_points) >= min(cap, 3):
                break
    if not closing_points:
        closing_points = [
            f"Which conclusions about {topic} are supported by your sources?",
            "What evidence still needs to be checked before presenting?",
        ]
    closing = {
        "title": "Conclusions and discussion" if factual else "Questions for further review",
        "subtitle": "", "layout": "closing", "bullets": closing_points[:cap],
        "speakerNotes": f"Review the main points about {topic} and invite questions from the audience.",
    }
    return [title, *body, closing]
