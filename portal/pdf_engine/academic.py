"""Trusted teaching examples and conservative checks independent of PDF layout."""

import math
import re
from functools import lru_cache
from urllib.parse import quote

import httpx


def motor(f, poles, rpm, voltage, watts):
    """Steady motoring only. Voltage ratio assumes unchanged locked-rotor impedance."""
    if not (
        all(math.isfinite(x) for x in (f, rpm, voltage, watts))
        and type(poles) is int
        and poles > 0
        and poles % 2 == 0
        and f > 0
        and 0 < rpm < 120 * f / poles
        and 0 < voltage <= 1
        and watts > 0
    ):
        raise ValueError("Invalid illustrative motor operating point")
    ns = 120 * f / poles
    slip = (ns - rpm) / ns
    omega = 2 * math.pi * rpm / 60
    return dict(
        sync=ns,
        slip=100 * slip,
        rotor=slip * f,
        starting=100 * voltage**2,
        omega=omega,
        torque=watts / omega,
    )


def example(topic):
    if re.search(r"\binduction motors?\b", topic, re.I):
        r = motor(50, 4, 1450, 0.7, 7500)
        return (
            "Illustrative only, not measurements. Assume a four-pole machine on 50 Hz mains, "
            "1450 rpm just below synchronous speed under 7500 W shaft load. "
            f"Ns = 120 f / P = {r['sync']:g} rpm. s = (Ns - N) / Ns = {r['slip']:.2f}%. "
            f"fr = s f = {r['rotor']:.2f} Hz (use fractional slip). "
            f"omega = 2 pi N / 60 = {r['omega']:.2f} rad/s. "
            f"Pout = T omega. T = Pout / omega = {r['torque']:.2f} Nm. "
            "Approximate locked-rotor torque ratio at fixed frequency and impedance, "
            f"Tstart / Tfull = (V / Vrated)^2. At 70% voltage expect {r['starting']:.0f}% torque. "
            "70% supply: 49%. 80% supply: 64%. 100% supply: 100%."
        )
    if re.search(r"simply supported beam", topic, re.I):
        return (
            "Illustrative static simply supported beam under a central point load F = 8 kN, "
            "span L = 4 m. Each reaction R = F / 2 = 4 kN. "
            "Peak bending moment M = F L / 4 = 8 kNm. Doubling load doubles moment."
        )
    if re.search(r"bisection method", topic, re.I):
        return (
            "Illustrative dimensionless root. f(x) = x² - 2. Interval [1, 2]. "
            "Midpoint m = (a + b) / 2 = 1.5. f(m) = 0.25. Retain [1, 1.5]."
        )
    return ""


def contract(topic, kind):
    rules = {
        r"motor|beam|physics|numerical|calculus|mechanics|mathematical": "Define variables and units, show substitutions and checked results, vary an input.",
        r"software|algorithm|programming|database": "Give pseudocode, runnable implementation, edge tests, expected outputs and complexity.",
        r"experiment|laboratory|assay": "Specify controls, variables, repeatable protocol and uncertainty. Propose tests only.",
        r"architecture|design": "Compare alternatives against constraints and show directed interfaces and validation.",
        r"history|literature|society|business": "Compare primary evidence, context, competing readings and limitations.",
    }
    return [
        kind,
        "Infer other relevant disciplines. Assign distinct evidence and limitations to "
        "each section before drafting. Never imply execution. Use conditional language for proposals.",
        *(rule for key, rule in rules.items() if re.search(key, topic, re.I)),
    ]


@lru_cache(maxsize=128)
def publication(url):
    if not re.fullmatch(r"https://doi.org/10\.\d{4,9}/[^\s?#]+", url):
        raise ValueError("Supply a DOI with retrievable evidence.")
    try:
        response = httpx.get(
            "https://api.crossref.org/works/" + quote(url[16:], safe="/"), timeout=5
        )
        response.raise_for_status()
        data = response.json()["message"]
        if data["DOI"].lower() != url[16:].lower():
            raise ValueError("DOI mismatch")
        return dict(
            title=data["title"][0],
            year=data["published"]["date-parts"][0][0],
            authors=[a.get("family", a.get("name")) for a in data["author"]],
            status=data["type"],
            abstract=re.sub("<[^>]*>", "", data["abstract"]),
        )
    except (httpx.HTTPError, LookupError, TypeError, ValueError) as exc:
        raise ValueError("No verifiable publication abstract available.") from exc


def audit(topic, plan):
    blocks = [b for _, _, group in plan["body"] for b in group]
    prose = " ".join(b[1] for b in blocks if b[0] == "p")
    text = prose + " " + " ".join(b[1] for b in blocks if b[0] == "eq")
    if re.search(
        r"\b(?:we|our team|the students?) (?:have )?(?:simulated|measured|conducted|tested|performed)\b",
        text,
        re.I,
    ):
        raise ValueError("Execution evidence unavailable. Describe proposed work.")
    if example(topic) or re.search(
        "numerical analysis|mathematical analysis", topic, re.I
    ):
        if "=" not in text or not re.search(r"=\s*\d", text):
            raise ValueError("Missing worked mathematics with numerical result.")
    if re.search(r"\binduction motors?\b", topic, re.I):
        required = [
            "illustrative",
            "50 Hz",
            "1450 rpm",
            "1500 rpm",
            "3.33%",
            "1.67 Hz",
            "70%",
            "49%",
            "49.39 Nm",
            "fixed frequency",
            "soft starter",
            "inverter",
        ]
        missing = [s for s in required if s.lower() not in text.lower()]
        if missing or re.search(
            r"eliminates? (?:all )?surges|ensures? optimal efficiency", text, re.I
        ):
            raise ValueError(f"Review motor assumptions and scope. Missing {missing}")


def graph(data):
    """Adjacency on a two-row grid prevents crossing labels and hidden endpoints."""
    nodes, edges = data.get("nodes"), data.get("edges")
    if (
        not isinstance(nodes, list)
        or not 3 <= len(nodes) <= 8
        or not isinstance(edges, list)
    ):
        raise ValueError("Supply 3–8 nodes and typed edges")
    if any(not isinstance(n, str) or not n.strip() or len(n) > 16 for n in nodes):
        raise ValueError("Use short node labels")
    if len(set(n.strip().lower() for n in nodes)) != len(nodes):
        raise ValueError("Duplicate component")
    columns = (len(nodes) + 1) // 2
    links = set()
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 3:
            raise ValueError("Expected [from,to,type]")
        a, b, t = edge
        if any(type(i) is not int or not 0 <= i < len(nodes) for i in (a, b)):
            raise ValueError("Invalid node index")
        if (
            t not in ("power", "data", "feedback")
            or abs(a // columns - b // columns) + abs(a % columns - b % columns) != 1
        ):
            raise ValueError("Only adjacent horizontal or vertical typed edges")
        key = tuple(sorted((a, b)))
        if key in links:
            raise ValueError("Overlapping paths")
        links.add(key)
    seen = {0}
    for _ in nodes:
        for pair in links:
            if seen.intersection(pair):
                seen.update(pair)
    if len(seen) != len(nodes):
        raise ValueError("Disconnected architecture")
    for a, b, t in edges:
        if t == "feedback":
            reachable = {b}
            for _ in nodes:
                reachable.update(v for u, v, _ in edges if u in reachable)
            if a not in reachable:
                raise ValueError("Feedback must close a directed loop")
    return dict(nodes=nodes, edges=edges)
