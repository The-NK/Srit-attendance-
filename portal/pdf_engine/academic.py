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
        r"motor|beam|\btruss(?:es)?\b|physics|numerical|calculus|mechanics|mathematical": "Define variables and units, show substitutions and checked results, vary an input.",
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


_EDGE_TYPES = ("power", "data", "feedback", "load", "flow", "relation")
_INT_STR_RE = re.compile(r"^[+-]?\d+$")


def _slugify_node_id(label: str, used: set[str], idx: int) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", label.strip().lower()).strip("_")[:24]
    if not base or _INT_STR_RE.fullmatch(base):
        base = f"node_{idx}"
    cand = base
    n = 2
    while cand in used:
        cand = f"{base[:20]}_{n}"
        n += 1
    used.add(cand)
    return cand


def graph(data):
    """Validate and normalize a directed architecture graph independently of render coordinates.

    Preferred schema uses stable named node IDs and explicit edge endpoints:
      {"title": "...", "nodes": [{"id": "supply", "label": "3-Phase Supply"}, ...],
       "edges": [{"from": "supply", "to": "inverter", "type": "power"}, ...]}
    Legacy zero-based string-node graphs (nodes=["Supply", ...], edges=[[0, 1, "power"], ...])
    are normalized deterministically to the same canonical named-ID structure without ever
    clamping out-of-range indices, blindly subtracting 1, deleting edges, or inventing nodes.
    """
    if not isinstance(data, dict):
        raise ValueError("Architecture figure must be an object with nodes and edges.")
    raw_nodes, raw_edges = data.get("nodes"), data.get("edges")
    if (
        not isinstance(raw_nodes, list)
        or not 3 <= len(raw_nodes) <= 8
        or not isinstance(raw_edges, list)
        or not raw_edges
    ):
        raise ValueError("Supply 3–8 nodes and non-empty typed edges.")
    if len(raw_edges) > 14:
        raise ValueError("Use at most 14 directed edges so the architecture diagram stays readable.")

    all_dicts = all(isinstance(n, dict) for n in raw_nodes)
    all_strs = all(isinstance(n, str) for n in raw_nodes)
    if not (all_dicts or all_strs):
        raise ValueError("Architecture nodes must consistently be {id, label} objects or plain labels.")

    canonical_nodes = []
    id_by_key = {}       # casefolded id -> canonical id
    id_by_label = {}     # casefolded label -> canonical id
    seen_labels = set()
    used_slugs = set()

    if all_dicts:
        for i, node in enumerate(raw_nodes):
            raw_id = node.get("id")
            if not isinstance(raw_id, str) or not raw_id.strip():
                raise ValueError(f"Architecture node {i} is missing a non-empty string 'id'.")
            nid = raw_id.strip()
            if len(nid) > 32 or _INT_STR_RE.fullmatch(nid):
                raise ValueError(
                    f"Architecture node {i} id '{nid}' must be a concise non-numeric identifier (e.g. 'supply')."
                )
            raw_lbl = node.get("label") if node.get("label") is not None else node.get("name")
            if not isinstance(raw_lbl, str) or not raw_lbl.strip():
                raise ValueError(f"Architecture node '{nid}' is missing a non-empty string 'label'.")
            lbl = " ".join(raw_lbl.split()).strip()
            if len(lbl) > 24:
                raise ValueError(f"Use concise node labels (<= 24 chars): '{lbl}'.")
            id_k = nid.casefold()
            lbl_k = lbl.casefold()
            if id_k in id_by_key:
                raise ValueError(f"Duplicate component ID '{nid}'.")
            if lbl_k in seen_labels:
                raise ValueError(f"Duplicate component '{lbl}'.")
            id_by_key[id_k] = nid
            id_by_label[lbl_k] = nid
            seen_labels.add(lbl_k)
            canonical_nodes.append({"id": nid, "label": lbl})
    else:
        for i, raw_lbl in enumerate(raw_nodes):
            lbl = " ".join(raw_lbl.split()).strip()
            if not lbl or len(lbl) > 24:
                raise ValueError(f"Use concise node labels (1–24 chars): '{lbl}'.")
            lbl_k = lbl.casefold()
            if lbl_k in seen_labels:
                raise ValueError(f"Duplicate component '{lbl}'.")
            nid = _slugify_node_id(lbl, used_slugs, i)
            id_by_key[nid.casefold()] = nid
            id_by_label[lbl_k] = nid
            seen_labels.add(lbl_k)
            canonical_nodes.append({"id": nid, "label": lbl})

    valid_ids = [n["id"] for n in canonical_nodes]
    valid_ids_csv = ", ".join(valid_ids)
    n_count = len(canonical_nodes)

    endpoint_mode = None  # "id" or "int" — never silently mix styles

    def _resolve_endpoint(raw_ep, role: str, edge_idx: int) -> str:
        nonlocal endpoint_mode
        if raw_ep is None or isinstance(raw_ep, bool):
            raise ValueError(
                f"Edge {edge_idx} ({role}): missing endpoint reference. Valid node IDs: {valid_ids_csv}."
            )
        if isinstance(raw_ep, float):
            raise ValueError(
                f"Invalid node index {raw_ep!r} on edge {edge_idx} ({role}): use explicit node IDs ({valid_ids_csv})."
            )
        if type(raw_ep) is int:
            if all_dicts:
                raise ValueError(
                    f"Invalid node index {raw_ep} on edge {edge_idx} ({role}): named nodes require string IDs ({valid_ids_csv}), not positional integers."
                )
            if endpoint_mode is None:
                endpoint_mode = "int"
            elif endpoint_mode != "int":
                raise ValueError(
                    f"Edge {edge_idx} ({role}): cannot mix integer indices and string node IDs in one architecture."
                )
            if not 0 <= raw_ep < n_count:
                hint = " (possible 1-based numbering detected)" if raw_ep == n_count else ""
                raise ValueError(
                    f"Invalid node index {raw_ep} on edge {edge_idx} ({role}): expected 0..{n_count - 1}{hint}. "
                    f"Prefer named node IDs: {valid_ids_csv}."
                )
            return canonical_nodes[raw_ep]["id"]
        if isinstance(raw_ep, str):
            tok = " ".join(raw_ep.split()).strip()
            if not tok:
                raise ValueError(
                    f"Edge {edge_idx} ({role}): empty endpoint reference. Valid node IDs: {valid_ids_csv}."
                )
            if _INT_STR_RE.fullmatch(tok):
                raise ValueError(
                    f"Invalid node index '{tok}' on edge {edge_idx} ({role}): stringified numeric index is ambiguous. "
                    f"Use explicit node IDs: {valid_ids_csv}."
                )
            if endpoint_mode is None:
                endpoint_mode = "id"
            elif endpoint_mode != "id":
                raise ValueError(
                    f"Edge {edge_idx} ({role}): cannot mix integer indices and string node IDs in one architecture."
                )
            tk = tok.casefold()
            id_hit = id_by_key.get(tk)
            lbl_hit = id_by_label.get(tk)
            if id_hit and lbl_hit and id_hit != lbl_hit:
                raise ValueError(
                    f"Ambiguous endpoint '{tok}' on edge {edge_idx} ({role}): matches both ID '{id_hit}' and label of '{lbl_hit}'."
                )
            if id_hit:
                return id_hit
            if lbl_hit:
                return lbl_hit
            raise ValueError(
                f"Invalid node reference '{tok}' on edge {edge_idx} ({role}): unknown endpoint. "
                f"Valid node IDs: {valid_ids_csv}."
            )
        raise ValueError(
            f"Invalid node reference {raw_ep!r} on edge {edge_idx} ({role}): expected node ID string."
        )

    canonical_edges = []
    directed_seen = {}   # (src, dst) -> edge_type
    undirected_adj = {nid: set() for nid in valid_ids}

    for idx, edge in enumerate(raw_edges):
        edge_label = ""
        if isinstance(edge, dict):
            if "from" in edge and "source" in edge and edge["from"] != edge["source"]:
                raise ValueError(f"Edge {idx}: conflicting 'from' and 'source' endpoints.")
            if "to" in edge and "target" in edge and edge["to"] != edge["target"]:
                raise ValueError(f"Edge {idx}: conflicting 'to' and 'target' endpoints.")
            raw_a = edge.get("from") if "from" in edge else edge.get("source")
            raw_b = edge.get("to") if "to" in edge else edge.get("target")
            raw_t = edge.get("type")
            if isinstance(edge.get("label"), str) and edge["label"].strip():
                edge_label = " ".join(edge["label"].split()).strip()
                if len(edge_label) > 18:
                    raise ValueError(f"Edge {idx}: keep edge label concise (<= 18 chars): '{edge_label}'.")
        elif isinstance(edge, (list, tuple)) and len(edge) == 3:
            raw_a, raw_b, raw_t = edge
        else:
            raise ValueError(
                f"Edge {idx}: expected {{from, to, type}} object or [from, to, type] list."
            )
        if not isinstance(raw_t, str) or raw_t.strip().lower() not in _EDGE_TYPES:
            raise ValueError(
                f"Edge {idx}: invalid edge type {raw_t!r}; use 'power', 'data', or 'feedback'."
            )
        etype = raw_t.strip().lower()
        src = _resolve_endpoint(raw_a, "from", idx)
        dst = _resolve_endpoint(raw_b, "to", idx)
        if src == dst:
            raise ValueError(f"Edge {idx}: self-loop on '{src}' is not allowed.")
        if (src, dst) in directed_seen:
            raise ValueError(f"Edge {idx}: duplicate edge '{src}' -> '{dst}'.")
        rev_type = directed_seen.get((dst, src))
        if rev_type is not None:
            # Antiparallel links are valid only when a feedback path returns against a forward power/data edge.
            if not ({etype, rev_type} & {"feedback"} and {etype, rev_type} & {"power", "data", "load", "flow", "relation"}):
                raise ValueError(
                    f"Edge {idx}: overlapping reverse '{etype}' edge between '{src}' and '{dst}' "
                    f"(conflicts with '{dst}' -> '{src}' '{rev_type}')."
                )
        directed_seen[(src, dst)] = etype
        undirected_adj[src].add(dst)
        undirected_adj[dst].add(src)
        e_obj = {"from": src, "to": dst, "type": etype}
        if edge_label:
            e_obj["label"] = edge_label
        canonical_edges.append(e_obj)

    # Topology check 1: every node must belong to a single connected component
    visited = {valid_ids[0]}
    queue = [valid_ids[0]]
    while queue:
        cur = queue.pop()
        for nxt in undirected_adj[cur]:
            if nxt not in visited:
                visited.add(nxt)
                queue.append(nxt)
    if len(visited) != n_count:
        missing = [nid for nid in valid_ids if nid not in visited]
        raise ValueError(f"Disconnected architecture: unreachable node(s) {', '.join(missing)}.")

    # Topology check 2: every feedback edge (u -> v) must close an actual directed forward loop (v ~> u)
    # containing at least one forward ('power' or 'data') edge.
    out_edges = {nid: [] for nid in valid_ids}
    for e_obj in canonical_edges:
        out_edges[e_obj["from"]].append((e_obj["to"], e_obj["type"]))
    for e_obj in canonical_edges:
        if e_obj["type"] != "feedback":
            continue
        u, v = e_obj["from"], e_obj["to"]
        # BFS over (node, used_forward_edge) starting at (v, False)
        seen_states = {(v, False)}
        q_fb = [(v, False)]
        closed = False
        while q_fb and not closed:
            cur, has_fwd = q_fb.pop()
            for nxt, et in out_edges[cur]:
                next_fwd = has_fwd or (et in ("power", "data", "load", "flow", "relation"))
                if nxt == u and next_fwd:
                    closed = True
                    break
                st = (nxt, next_fwd)
                if st not in seen_states:
                    seen_states.add(st)
                    q_fb.append(st)
        if not closed:
            raise ValueError(
                f"Feedback edge '{u}' -> '{v}' must close a directed forward loop back to '{u}'."
            )

    result = {"nodes": canonical_nodes, "edges": canonical_edges}
    raw_title = data.get("title")
    if isinstance(raw_title, str) and raw_title.strip():
        result["title"] = " ".join(raw_title.split()).strip()
    return result
