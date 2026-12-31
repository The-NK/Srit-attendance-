"""Native vector artwork in points, with uniform 1:1 scaling and collision-free layout."""

from decimal import Decimal
from math import atan2, cos, floor, hypot, isfinite, log10, pi, radians, sin, tan
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics

N = "#152F49"
T = "#006C70"
O = "#BC5123"
L = "#C9D9DE"
S = "#466074"
F = "#F3F7F8"
MODERN = (N, T, O, L, S, F)


_ARCHITECTURE_LEGEND = {
    "power": "Power",
    "data": "Data",
    "load": "Load",
    "flow": "Flow",
    "relation": "Relation",
    "feedback": "Feedback",
}


def architecture_legend_label(edge_type):
    """Print a readable relationship name instead of the raw diagram-type token."""
    key = str(edge_type or "").strip().casefold()
    return _ARCHITECTURE_LEGEND.get(key, str(edge_type or "").strip())


def _format_num(val: float, decimals: int) -> str:
    if abs(val) < 1e-12:
        val = 0.0
    if decimals <= 0:
        return str(int(round(val)))
    return f"{val:.{decimals}f}"


def format_bar_values(vals) -> list[str]:
    """Format a bar series with consistent decimal precision (e.g. 1.00, 0.18, 0.40, 1.20)."""
    dec_counts = []
    for raw in vals:
        d = Decimal(str(float(raw))).normalize()
        exp = d.as_tuple().exponent
        dec_counts.append(max(0, -exp) if isinstance(exp, int) else 0)
    max_dec = min(3, max(dec_counts) if dec_counts else 0)
    return [_format_num(float(v), max_dec) for v in vals]


def nice_axis_ticks(lo: float, hi: float, intervals: int = 4) -> tuple[float, float, list[float]]:
    """Compute clean human-readable axis bounds and tick marks (no 0.375 / 1.125 artifacts)."""
    lo_f, hi_f = float(lo), float(hi)
    if lo_f >= hi_f:
        hi_f = lo_f + 1.0
    raw_span = hi_f - lo_f
    raw_step = raw_span / max(1, intervals)
    mag = 10.0 ** floor(log10(raw_step))
    norm = raw_step / mag
    step = mag
    for mult in (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0):
        if norm <= mult + 1e-9:
            step = mult * mag
            break
    # Round step cleanly to eliminate binary float residue
    nice_lo = floor(lo_f / step + 1e-9) * step if lo_f < 0 else 0.0
    if lo_f > 0 and nice_lo == 0.0 and lo_f > raw_span * 1.5:
        nice_lo = floor(lo_f / step + 1e-9) * step
    ticks = [nice_lo]
    cur = nice_lo
    while cur < hi_f - step * 1e-6 and len(ticks) < 8:
        cur = round(cur + step, 10)
        ticks.append(cur)
    # Leave breathing room above the tallest positive bar for its numeric value label
    if hi_f > 0 and (ticks[-1] - hi_f) < step * 0.28 and len(ticks) < 7:
        ticks.append(round(ticks[-1] + step, 10))
    if lo_f < 0 and (lo_f - ticks[0]) < step * 0.28 and len(ticks) < 7:
        ticks.insert(0, round(ticks[0] - step, 10))
    return ticks[0], ticks[-1], ticks


def _normalize_attributes(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, str):
        parts = [p.strip() for p in raw.replace(";", ",").split(",") if p.strip()]
        return parts
    if isinstance(raw, (list, tuple)):
        return [str(p).strip() for p in raw if str(p).strip()]
    return []


def _er_has_attributes(items) -> bool:
    if not isinstance(items, dict):
        return False
    return any(_normalize_attributes(e.get("attributes")) for e in (items.get("entities") or []) if isinstance(e, dict))


def figure_height(key: str, items=None, width: float = 469.27) -> float:
    """Return the ideal A4 height (pt) for uniform 1:1 rendering without dead space or clipping."""
    scale = width / 460.0
    if key == "truss":
        return round(235 * scale, 1)
    if key == "compare" and isinstance(items, dict):
        max_pts = max(len(items.get("leftPoints") or []), len(items.get("rightPoints") or []), 2)
        long_wrap = any(
            len(str(pt)) > 30
            for pt in list(items.get("leftPoints") or []) + list(items.get("rightPoints") or [])
        )
        vh = 128 + max_pts * (14 if long_wrap else 9)
        vh = max(142, min(184, vh))
        return round(vh * scale, 1)
    if key == "er" and isinstance(items, dict):
        ents = items.get("entities") or []
        n = len(ents)
        has_attrs = _er_has_attributes(items)
        if n <= 2:
            vh = 168 if has_attrs else 138
        elif n == 3:
            rels = items.get("relationships") or []
            tri = any({e.get("from"), e.get("to")} == {0, 2} for e in rels if isinstance(e, dict))
            vh = (214 if has_attrs else 188) if tri else (178 if has_attrs else 148)
        elif n == 4:
            vh = 216 if has_attrs else 186
        else:
            vh = 228 if has_attrs else 198
        return round(vh * scale, 1)
    if key == "flow" and isinstance(items, (list, tuple)) and 3 <= len(items) <= 5:
        # Fit the labels without leaving unused space around the diagram.
        width_slot = 436.0 / len(items)
        lines = 1
        for item in items:
            try:
                count = len(simpleSplit(str(item), "SansB", 10.5, width_slot - 9))
            except KeyError:
                count = 4
            lines = max(lines, count)
        return round((100 + 14 * (min(lines, 4) - 1)) * scale, 1)
    if key in ("state", "line"):
        return round(192 * scale, 1)
    if key == "architecture" and isinstance(items, dict) and "nodes" in items:
        n_nodes = len(items.get("nodes") or [])
        vh = 176 if n_nodes <= 3 else 212
        return round(vh * scale, 1)
    if key in ("bar", "architecture", "sensitivity"):
        return round(188 * scale, 1)
    return round(180 * scale, 1)


def vertical_flow_height(items, width: float = 469.27) -> float:
    """Height of a top-to-bottom flow diagram with one labeled card per step."""
    n = len(items)
    height = 24 + n * 40 + (n - 1) * 16
    return max(round(height * width / 460.0, 1), figure_height("flow", items, width=width) + 20)


def er_geometry(items: dict, vh: float = 186.0) -> tuple[list[tuple[float, float]], float, float]:
    """Compute entity card positions (bottom-left x, y), card width, and card height for 2..6 entities."""
    entities = items.get("entities") or []
    rels = items.get("relationships") or []
    n = len(entities)
    has_attrs = _er_has_attributes(items)
    top_avail = vh - 34.0  # room for title at vh - 18 with clean padding
    bottom_pad = 12.0
    usable_h = max(90.0, top_avail - bottom_pad)
    if n == 2:
        bw = 178.0
        bh = min(usable_h - 8.0, 96.0 if has_attrs else 66.0)
        py = bottom_pad + (usable_h - bh) / 2.0
        return [(20.0, py), (262.0, py)], bw, bh
    if n == 3:
        tri = any({e.get("from"), e.get("to")} == {0, 2} for e in rels if isinstance(e, dict))
        if tri:
            bw = 172.0
            lane_y = 26.0
            bh = min((usable_h - lane_y) / 2.0, 82.0 if has_attrs else 62.0)
            y_bot = bottom_pad
            y_top = bottom_pad + bh + lane_y
            return [(20.0, y_top), (268.0, y_top), (144.0, y_bot)], bw, bh
        bw = 112.0
        bh = min(usable_h - 8.0, 96.0 if has_attrs else 68.0)
        py = bottom_pad + (usable_h - bh) / 2.0
        return [(12.0, py), (174.0, py), (336.0, py)], bw, bh
    if n == 4:
        bw = 174.0
        lane_y = 28.0
        bh = min((usable_h - lane_y) / 2.0, 82.0 if has_attrs else 60.0)
        y_bot = bottom_pad
        y_top = bottom_pad + bh + lane_y
        return [(18.0, y_top), (268.0, y_top), (18.0, y_bot), (268.0, y_bot)], bw, bh
    # 5 or 6 entities in a clean 2x3 grid
    bw = 112.0
    lane_y = 28.0
    bh = min((usable_h - lane_y) / 2.0, 84.0 if has_attrs else 64.0)
    y_bot = bottom_pad
    y_top = bottom_pad + bh + lane_y
    xs = [12.0, 174.0, 336.0]
    coords = [(xs[0], y_top), (xs[1], y_top), (xs[2], y_top), (xs[0], y_bot), (xs[1], y_bot)]
    if n == 6:
        coords.append((xs[2], y_bot))
    return coords, bw, bh


def er_displayed_cardinality(edge: dict, coords: list[tuple[float, float]]) -> str:
    """Return the exact cardinality label rendered in reading order (left->right or top->bottom)."""
    a, b = edge["from"], edge["to"]
    ax, ay = coords[a]
    bx, by = coords[b]
    card = str(edge["cardinality"])
    # Reading order: if horizontal (same y), left->right; if vertical/diagonal, top->bottom or left->right
    if abs(ay - by) < 1.0:
        if ax > bx:
            card = ":".join(reversed(card.split(":")))
    elif ay < by or (abs(ay - by) >= 1.0 and ax > bx and abs(ax - bx) > 1.0 and ay < by):
        card = ":".join(reversed(card.split(":")))
    return card


from .checkpoints import diagram


def _arch_clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _arch_segment_hits_box(p, q, box, pad: float = 1.6) -> bool:
    """True when an orthogonal segment enters a box interior."""
    (x1, y1), (x2, y2) = p, q
    bx, by, bw, bh = box
    left, right = bx + pad, bx + bw - pad
    bottom, top = by + pad, by + bh - pad
    if abs(y1 - y2) < 0.45:
        y = (y1 + y2) / 2.0
        if not (bottom < y < top):
            return False
        xa, xb = sorted((x1, x2))
        return xa < right and xb > left
    if abs(x1 - x2) < 0.45:
        x = (x1 + x2) / 2.0
        if not (left < x < right):
            return False
        ya, yb = sorted((y1, y2))
        return ya < top and yb > bottom
    return False


def _arch_point_on_segment(pt, p, q, tol: float = 1.8, interior: bool = True) -> bool:
    """True when an orthogonal point lies on a segment, optionally excluding endpoints."""
    x, y = pt
    (x1, y1), (x2, y2) = p, q
    if abs(y1 - y2) < 0.45 and abs(y - ((y1 + y2) / 2.0)) <= tol:
        xa, xb = sorted((x1, x2))
        if interior:
            return xa + 2.4 < x < xb - 2.4
        return xa - tol <= x <= xb + tol
    if abs(x1 - x2) < 0.45 and abs(x - ((x1 + x2) / 2.0)) <= tol:
        ya, yb = sorted((y1, y2))
        if interior:
            return ya + 2.4 < y < yb - 2.4
        return ya - tol <= y <= yb + tol
    return False


def _arch_vertical_gap(a, b) -> float | None:
    """Return the y-gap between two nearly collinear vertical segments, or None."""
    (ax1, ay1), (ax2, ay2) = a
    (bx1, by1), (bx2, by2) = b
    if abs(ax1 - ax2) >= 0.45 or abs(bx1 - bx2) >= 0.45:
        return None
    if abs(((ax1 + ax2) / 2.0) - ((bx1 + bx2) / 2.0)) >= 3.2:
        return None
    a0, a1 = sorted((ay1, ay2))
    b0, b1 = sorted((by1, by2))
    if a1 < b0:
        return b0 - a1
    if b1 < a0:
        return a0 - b1
    return 0.0


def _arch_ortho_cross(p, q, op, oq, eps: float = 1.2) -> bool:
    """True when one horizontal and one vertical segment cross in both interiors."""
    (x1, y1), (x2, y2) = p, q
    (ox1, oy1), (ox2, oy2) = op, oq
    h_seg = abs(y1 - y2) < 0.45 and abs(x1 - x2) >= 0.45
    v_seg = abs(x1 - x2) < 0.45 and abs(y1 - y2) >= 0.45
    oh_seg = abs(oy1 - oy2) < 0.45 and abs(ox1 - ox2) >= 0.45
    ov_seg = abs(ox1 - ox2) < 0.45 and abs(oy1 - oy2) >= 0.45
    if h_seg and ov_seg:
        hx1, hx2, hy = x1, x2, (y1 + y2) / 2.0
        vx, vy1, vy2 = (ox1 + ox2) / 2.0, oy1, oy2
    elif v_seg and oh_seg:
        hx1, hx2, hy = ox1, ox2, (oy1 + oy2) / 2.0
        vx, vy1, vy2 = (x1 + x2) / 2.0, y1, y2
    else:
        return False
    xa, xb = sorted((hx1, hx2))
    ya, yb = sorted((vy1, vy2))
    return xa + eps < vx < xb - eps and ya + eps < hy < yb - eps


def _arch_collinear_overlap(p, q, op, oq, min_len: float = 3.0) -> bool:
    """True when two orthogonal segments share a collinear interior span."""
    (x1, y1), (x2, y2) = p, q
    (ox1, oy1), (ox2, oy2) = op, oq
    if abs(y1 - y2) < 0.45 and abs(oy1 - oy2) < 0.45 and abs(((y1 + y2) / 2.0) - ((oy1 + oy2) / 2.0)) < 0.8:
        a0, a1 = sorted((x1, x2))
        b0, b1 = sorted((ox1, ox2))
        return min(a1, b1) - max(a0, b0) > min_len
    if abs(x1 - x2) < 0.45 and abs(ox1 - ox2) < 0.45 and abs(((x1 + x2) / 2.0) - ((ox1 + ox2) / 2.0)) < 0.8:
        a0, a1 = sorted((y1, y2))
        b0, b1 = sorted((oy1, oy2))
        return min(a1, b1) - max(a0, b0) > min_len
    return False


def _arch_routes_interfere(a_pts, b_pts) -> bool:
    for p, q in zip(a_pts, a_pts[1:]):
        for op, oq in zip(b_pts, b_pts[1:]):
            if _arch_ortho_cross(p, q, op, oq) or _arch_collinear_overlap(p, q, op, oq):
                return True
    return False


def architecture_layout(norm: dict) -> dict:
    """Place 3-8 named architecture nodes on a coordinate-free two-row grid."""
    nodes = norm["nodes"]
    edges = norm["edges"]
    n = len(nodes)
    ids_orig = [nd["id"] for nd in nodes]

    def _layout_cost(order_ids):
        cols_c = 3 if n <= 3 else (n + 1) // 2
        pos_map = {nid: (0, i) if n <= 3 else (i // cols_c, i % cols_c) for i, nid in enumerate(order_ids)}
        cost = 0
        for e in edges:
            r1, c1 = pos_map[e["from"]]
            r2, c2 = pos_map[e["to"]]
            dist = abs(r1 - r2) + abs(c1 - c2)
            cost += dist * (2 if dist > 1 else 1)
            if e["type"] in ("power", "data", "load", "flow", "relation") and r1 == r2 and c2 < c1:
                cost += 1
        return cost

    fwd_in = {nid: 0 for nid in ids_orig}
    fwd_out = {nid: [] for nid in ids_orig}
    all_adj = {nid: [] for nid in ids_orig}
    for e in edges:
        all_adj[e["from"]].append(e["to"])
        all_adj[e["to"]].append(e["from"])
        if e["type"] in ("power", "data", "load", "flow", "relation"):
            fwd_in[e["to"]] += 1
            fwd_out[e["from"]].append(e["to"])

    start_id = min(ids_orig, key=lambda nid: (fwd_in[nid], -len(fwd_out[nid]), ids_orig.index(nid)))
    bfs_order = []
    bfs_seen = {start_id}
    q_ord = [start_id]
    while q_ord:
        cur = q_ord.pop(0)
        bfs_order.append(cur)
        for nxt in fwd_out[cur] + all_adj[cur]:
            if nxt not in bfs_seen:
                bfs_seen.add(nxt)
                q_ord.append(nxt)
    for nid in ids_orig:
        if nid not in bfs_seen:
            bfs_order.append(nid)

    candidates = [ids_orig, bfs_order]
    if n >= 4:
        cols_tmp = (n + 1) // 2
        candidates.append(bfs_order[:cols_tmp] + list(reversed(bfs_order[cols_tmp:])))
        candidates.append(ids_orig[:cols_tmp] + list(reversed(ids_orig[cols_tmp:])))

    best_order = min(candidates, key=_layout_cost)
    if n <= 3:
        bw, bh = 114.0, 36.0
        xs = [24.0, 173.0, 322.0]
        y_row = 72.0
        coords = {nid: (0, i, xs[i], y_row, bw, bh) for i, nid in enumerate(best_order)}
        top_lane_base = y_row + bh + 16.0
        bot_lane_base = y_row - 16.0
        corridor = []
    else:
        cols_g = (n + 1) // 2
        bh = 34.0
        if cols_g == 2:
            bw, xs = 148.0, [46.0, 266.0]
        elif cols_g == 3:
            bw, xs = 114.0, [21.0, 173.0, 325.0]
        else:
            bw, xs = 88.0, [18.0, 128.0, 238.0, 348.0]
        y_top = 132.0
        y_bot = 50.0
        coords = {}
        top_ids = best_order[:cols_g]
        bot_ids = best_order[cols_g:]
        for i, nid in enumerate(top_ids):
            coords[nid] = (0, i, xs[i], y_top, bw, bh)
        for i, nid in enumerate(bot_ids):
            coords[nid] = (1, i, xs[i], y_bot, bw, bh)
        top_lane_base = y_top + bh + 11.0
        bot_lane_base = y_bot - 11.0
        corridor_lo = y_bot + bh + 8.0
        corridor_hi = y_top - 8.0
        mid = (corridor_lo + corridor_hi) / 2.0
        corridor = [mid]
        step = 12.0
        k = 1
        while len(corridor) < 12:
            up = mid + k * step
            dn = mid - k * step
            if up <= corridor_hi:
                corridor.append(up)
            if dn >= corridor_lo:
                corridor.append(dn)
            if up > corridor_hi and dn < corridor_lo:
                break
            k += 1
    return {
        "best_order": best_order,
        "coords": coords,
        "n": n,
        "top_lane_base": top_lane_base,
        "bot_lane_base": bot_lane_base,
        "corridor": corridor,
    }


def architecture_routes(norm: dict, vh: float = 212.0) -> list[dict]:
    """Return orthogonal polylines that stop on box perimeters and avoid unrelated cards."""
    layout = architecture_layout(norm)
    coords = layout["coords"]
    edges = norm["edges"]
    n = layout["n"]
    title_s = norm.get("title", "")
    boxes = {nid: (c[2], c[3], c[4], c[5]) for nid, c in coords.items()}
    edge_pairs = {(e["from"], e["to"]) for e in edges}
    top_bypass_idx = 0
    bot_bypass_idx = 0
    lane_idx = 0
    used_ports: dict[tuple[str, str], list[float]] = {}
    same_col_x: dict[int, list[float]] = {}
    band_vertical_x: dict[str, list[float]] = {"mid": [], "top": [], "bot": []}

    def _x_clear(band: str, x: float, gap: float = 10.0) -> bool:
        return all(abs(x - u) >= gap for u in band_vertical_x[band])

    def _reserve_vertical(band: str, x: float) -> None:
        if all(abs(x - u) >= 1.0 for u in band_vertical_x[band]):
            band_vertical_x[band].append(x)

    def _pick_port(nid: str, face: str, prefer: float, avoid_band: str | None = None) -> float:
        _r, _c, bx, by, bw, bh = coords[nid]
        lo, hi = bx + 10.0, bx + bw - 10.0
        used = used_ports.setdefault((nid, face), [])
        candidates = [
            prefer,
            prefer - 12.0,
            prefer + 12.0,
            prefer - 22.0,
            prefer + 22.0,
            (lo + hi) / 2.0,
            lo,
            hi,
            lo + 8.0,
            hi - 8.0,
        ]
        for raw in candidates:
            x = _arch_clamp(raw, lo, hi)
            if all(abs(x - u) >= 8.0 for u in used) and (avoid_band is None or _x_clear(avoid_band, x)):
                used.append(x)
                return x
        x = _arch_clamp(prefer, lo, hi)
        used.append(x)
        return x

    # Reserve same-column verticals first so later corridor routes can dodge them.
    for e in edges:
        r1, c1, x1, y1, w1, h1 = coords[e["from"]]
        r2, c2, x2, y2, w2, h2 = coords[e["to"]]
        if r1 != r2 and c1 == c2:
            cx = (x1 + w1 / 2.0 + x2 + w2 / 2.0) / 2.0
            same_col_x.setdefault(c1, []).append(cx)
            _reserve_vertical("mid", cx)

    routes = []
    for e in edges:
        u, v, et = e["from"], e["to"], e["type"]
        r1, c1, x1, y1, w1, h1 = coords[u]
        r2, c2, x2, y2, w2, h2 = coords[v]
        cx1, cy1 = x1 + w1 / 2.0, y1 + h1 / 2.0
        cx2, cy2 = x2 + w2 / 2.0, y2 + h2 / 2.0
        has_rev = (v, u) in edge_pairs
        par = (6.0 if u < v else -6.0) if has_rev else 0.0

        if r1 == r2 and abs(c1 - c2) == 1:
            if c1 < c2:
                pts = [(x1 + w1, cy1 + par), (x2, cy2 + par)]
            else:
                pts = [(x1, cy1 + par), (x2 + w2, cy2 + par)]
        elif r1 != r2 and c1 == c2:
            shift = 0.0
            occupied = same_col_x.get(c1, [])
            if len(occupied) > 1:
                shift = -10.0 if occupied.index(cx1) % 2 == 0 else 10.0
            sx = _pick_port(u, "bot" if r1 < r2 else "top", cx1 + par + shift)
            ex = _pick_port(v, "top" if r1 < r2 else "bot", cx2 + par + shift)
            # Keep the vertical aligned when both ports can share an x inside both cards.
            shared_lo = max(x1 + 10.0, x2 + 10.0)
            shared_hi = min(x1 + w1 - 10.0, x2 + w2 - 10.0)
            if shared_lo <= shared_hi:
                mid_x = _arch_clamp((sx + ex) / 2.0, shared_lo, shared_hi)
                sx = ex = mid_x
            _reserve_vertical("mid", sx)
            if r1 < r2:
                pts = [(sx, y1), (ex, y2 + h2)]
            else:
                pts = [(sx, y1 + h1), (ex, y2)]
        elif r1 == r2:
            use_bottom = (n <= 3 and et == "feedback") or (n >= 4 and r1 == 1)
            if use_bottom:
                ly = max(24.0, layout["bot_lane_base"] - bot_bypass_idx * 7.0)
                bot_bypass_idx += 1
                sx = _pick_port(u, "bot", cx1 + (6.0 if c2 > c1 else -6.0), avoid_band="bot")
                ex = _pick_port(v, "bot", cx2 + (-6.0 if c2 > c1 else 6.0), avoid_band="bot")
                pts = [(sx, y1), (sx, ly), (ex, ly), (ex, y2)]
                _reserve_vertical("bot", sx)
                _reserve_vertical("bot", ex)
            else:
                ly = min(vh - (32.0 if title_s else 16.0), layout["top_lane_base"] + top_bypass_idx * 7.0)
                top_bypass_idx += 1
                sx = _pick_port(u, "top", cx1 + (6.0 if c2 > c1 else -6.0), avoid_band="top")
                ex = _pick_port(v, "top", cx2 + (-6.0 if c2 > c1 else 6.0), avoid_band="top")
                pts = [(sx, y1 + h1), (sx, ly), (ex, ly), (ex, y2 + h2)]
                _reserve_vertical("top", sx)
                _reserve_vertical("top", ex)
        else:
            lanes = layout["corridor"] or [108.0]
            ly = lanes[lane_idx % len(lanes)]
            lane_idx += 1
            toward = 12.0 if c2 > c1 else -12.0
            if r1 < r2:
                sx = _pick_port(u, "bot", cx1 + toward, avoid_band="mid")
                ex = _pick_port(v, "top", cx2 - toward, avoid_band="mid")
                pts = [(sx, y1), (sx, ly), (ex, ly), (ex, y2 + h2)]
            else:
                sx = _pick_port(u, "top", cx1 + toward, avoid_band="mid")
                ex = _pick_port(v, "bot", cx2 - toward, avoid_band="mid")
                pts = [(sx, y1 + h1), (sx, ly), (ex, ly), (ex, y2)]
            # If a vertical stub would clip an unrelated card, slide that stub outward.
            for end_name, idx in (("from", 0), ("to", -1)):
                nid = u if end_name == "from" else v
                px, py = pts[idx]
                for other, box in boxes.items():
                    if other in (u, v):
                        continue
                    probe = (px, py - 8.0 if py > box[1] + box[3] else py + 8.0)
                    if _arch_segment_hits_box((px, py), probe, box):
                        delta = 14.0 if px <= box[0] + box[2] / 2.0 else -14.0
                        pts[idx] = (_arch_clamp(px + delta, coords[nid][2] + 10.0, coords[nid][2] + coords[nid][4] - 10.0), py)
                        if idx == 0:
                            pts[1] = (pts[0][0], pts[1][1])
                        else:
                            pts[-2] = (pts[-1][0], pts[-2][1])
            _reserve_vertical("mid", pts[0][0])
            _reserve_vertical("mid", pts[-1][0])

        routes.append({"from": u, "to": v, "type": et, "points": pts})

    def _pick_side_y(nid: str, face: str, prefer: float) -> float:
        _r, _c, _bx, by, _bw, bh = coords[nid]
        lo, hi = by + 8.0, by + bh - 8.0
        used = used_ports.setdefault((nid, face), [])
        for raw in (prefer, prefer - 8.0, prefer + 8.0, (lo + hi) / 2.0, lo, hi):
            y = _arch_clamp(raw, lo, hi)
            if all(abs(y - u) >= 7.0 for u in used):
                used.append(y)
                return y
        y = _arch_clamp(prefer, lo, hi)
        used.append(y)
        return y

    def _path_hits_foreign(pts, ends: set[str]) -> bool:
        for p, q in zip(pts, pts[1:]):
            for nid, box in boxes.items():
                if nid in ends:
                    continue
                if _arch_segment_hits_box(p, q, box):
                    return True
        return False

    def _outer_detour(route: dict, side: str, channel_y: float) -> list | None:
        """Route a crossing edge around the canvas margin and a clear outer channel."""
        u, v = route["from"], route["to"]
        ru, _cu, ux, uy, uw, uh = coords[u]
        rv, _cv, vx, vy, vw, vh_box = coords[v]
        margin = 8.0 if side == "left" else 452.0
        face = "left" if side == "left" else "right"
        src_x = ux if side == "left" else ux + uw
        sy = _pick_side_y(u, face, uy + uh / 2.0)
        # Prefer entering the target from the channel that sits outside its row.
        if rv == 1 and channel_y < vy:
            tx = _pick_port(v, "bot", vx + vw / 2.0)
            pts = [(src_x, sy), (margin, sy), (margin, channel_y), (tx, channel_y), (tx, vy)]
        elif rv == 0 and channel_y > vy + vh_box:
            tx = _pick_port(v, "top", vx + vw / 2.0)
            pts = [
                (src_x, sy),
                (margin, sy),
                (margin, channel_y),
                (tx, channel_y),
                (tx, vy + vh_box),
            ]
        else:
            # Side entry is safe only when the target is the outermost card on that side.
            outer_x = vx if side == "left" else vx + vw
            neighbor_blocks = any(
                other != v
                and coords[other][0] == rv
                and ((side == "left" and coords[other][2] < vx) or (side == "right" and coords[other][2] > vx))
                for other in coords
            )
            if neighbor_blocks:
                return None
            ty = _pick_side_y(v, face, vy + vh_box / 2.0)
            pts = [(src_x, sy), (margin, sy), (margin, ty), (outer_x, ty)]
        if _path_hits_foreign(pts, {u, v}):
            return None
        if any(x < 4.0 or x > 456.0 or y < 22.0 or y > vh - 8.0 for x, y in pts):
            return None
        return pts

    # Corridor polylines can still cross even when each one misses every card.
    # Reroute the longer crossing edge around an outer channel when that happens.
    outer_idx = 0
    for _ in range(8):
        crossing = None
        for i, route in enumerate(routes):
            for j in range(i + 1, len(routes)):
                if _arch_routes_interfere(route["points"], routes[j]["points"]):
                    crossing = (i, j)
                    break
            if crossing:
                break
        if crossing is None:
            break
        i, j = crossing

        def _span(route: dict) -> float:
            pts = route["points"]
            return sum(abs(q[0] - p[0]) + abs(q[1] - p[1]) for p, q in zip(pts, pts[1:]))

        order = sorted((i, j), key=lambda idx: _span(routes[idx]), reverse=True)
        repaired = False
        for idx in order:
            route = routes[idx]
            src_cx = coords[route["from"]][2] + coords[route["from"]][4] / 2.0
            sides = ("left", "right") if src_cx <= 230.0 else ("right", "left")
            channels = [32.0 - outer_idx * 6.0, 178.0 + outer_idx * 6.0]
            for side in sides:
                for channel_y in channels:
                    if channel_y < 24.0:
                        continue
                    port_snapshot = {key: list(vals) for key, vals in used_ports.items()}
                    candidate = _outer_detour(route, side, channel_y)
                    rejected = candidate is None or any(
                        k != idx and _arch_routes_interfere(candidate, other["points"])
                        for k, other in enumerate(routes)
                    )
                    if rejected:
                        used_ports.clear()
                        used_ports.update(port_snapshot)
                        continue
                    route["points"] = candidate
                    outer_idx += 1
                    repaired = True
                    break
                if repaired:
                    break
            if repaired:
                break
        if not repaired:
            break
    return routes


def architecture_route_conflicts(norm: dict, vh: float = 212.0) -> list[str]:
    """Return routing defects: box hits, missing endpoints, false joins, crossings, or shared spans."""
    layout = architecture_layout(norm)
    coords = layout["coords"]
    boxes = {nid: (c[2], c[3], c[4], c[5]) for nid, c in coords.items()}
    routes = architecture_routes(norm, vh)
    problems = []
    for route in routes:
        pts = route["points"]
        ends = {route["from"], route["to"]}
        for p, q in zip(pts, pts[1:]):
            for nid, box in boxes.items():
                if nid in ends:
                    continue
                if _arch_segment_hits_box(p, q, box):
                    problems.append(f"{route['from']}->{route['to']} crosses {nid}")
        for nid, pt in ((route["from"], pts[0]), (route["to"], pts[-1])):
            bx, by, bw, bh = boxes[nid]
            x, y = pt
            on_border = (
                (abs(x - bx) <= 1.2 or abs(x - (bx + bw)) <= 1.2 or abs(y - by) <= 1.2 or abs(y - (by + bh)) <= 1.2)
                and (bx - 1.2) <= x <= (bx + bw + 1.2)
                and (by - 1.2) <= y <= (by + bh + 1.2)
            )
            if not on_border:
                problems.append(f"{route['from']}->{route['to']} misses {nid} border")
    for i, route in enumerate(routes):
        pts = route["points"]
        for other in routes[i + 1 :]:
            opts = other["points"]
            for end in (pts[0], pts[-1]):
                for p, q in zip(opts, opts[1:]):
                    if _arch_point_on_segment(end, p, q, interior=True):
                        problems.append(
                            f"{route['from']}->{route['to']} joins {other['from']}->{other['to']}"
                        )
            for end in (opts[0], opts[-1]):
                for p, q in zip(pts, pts[1:]):
                    if _arch_point_on_segment(end, p, q, interior=True):
                        problems.append(
                            f"{other['from']}->{other['to']} joins {route['from']}->{route['to']}"
                        )
            for p, q in zip(pts, pts[1:]):
                for op, oq in zip(opts, opts[1:]):
                    gap = _arch_vertical_gap((p, q), (op, oq))
                    if gap is not None and gap < 8.0:
                        problems.append(
                            f"{route['from']}->{route['to']} shares a vertical with {other['from']}->{other['to']}"
                        )
                    if _arch_ortho_cross(p, q, op, oq):
                        problems.append(
                            f"{route['from']}->{route['to']} crosses {other['from']}->{other['to']}"
                        )
                    elif _arch_collinear_overlap(p, q, op, oq):
                        problems.append(
                            f"{route['from']}->{route['to']} overlaps {other['from']}->{other['to']}"
                        )
    # Preserve first occurrence order while dropping duplicate messages.
    seen = set()
    unique = []
    for item in problems:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


@diagram
def graphic(c, key, x, y, w, h, items=None, classic=False):
    if classic:
        N_c, T_c, O_c, L_c, S_c, F_c = "#28201F", "#285346", "#922B26", "#D8D0C2", "#524A41", "#FAF8F3"
        CARD = "#FFFFFF"
    else:
        N_c, T_c, O_c, L_c, S_c, F_c = MODERN
        CARD = "#FFFFFF"

    c.saveState()
    c.translate(x, y)
    # Uniform 1:1 scaling prevents stretched ovals and distorted fonts while keeping >=10pt labels.
    scale = w / 460.0
    vh = h / scale if key == "flow" else max(120.0, h / scale)
    c.scale(scale, scale)

    def line(a, b, u, v, col=N_c, sz=1.0):
        c.setStrokeColor(HexColor(col))
        c.setLineWidth(sz)
        c.line(a, b, u, v)

    def box(bx, by, bw, bh, col, stroke=None, sw=0.8, r=0):
        c.setFillColor(HexColor(col))
        if stroke:
            c.setStrokeColor(HexColor(stroke))
            c.setLineWidth(sw)
        if r:
            c.roundRect(bx, by, bw, bh, r, stroke=1 if stroke else 0, fill=1)
        else:
            c.rect(bx, by, bw, bh, stroke=1 if stroke else 0, fill=1)

    def txt(tx, ty, s, size=10, col=N_c, font="Sans", align="center"):
        c.setFont(font, max(10, size))
        c.setFillColor(HexColor(col))
        getattr(c, {"center": "drawCentredString", "left": "drawString", "right": "drawRightString"}[align])(tx, ty, s)

    def dot(dx, dy, col=T_c, r=3):
        c.setFillColor(HexColor(col))
        c.circle(dx, dy, r, stroke=0, fill=1)

    def arc(ax, ay, r, a, b, col=O_c):
        c.setLineWidth(1.3)
        c.setStrokeColor(HexColor(col))
        c.arc(ax - r, ay - r, ax + r, ay + r, a, b)

    def path(coords, col=T_c, weight=2.0):
        p = c.beginPath()
        p.moveTo(*coords[0])
        for pos in coords[1:]:
            p.lineTo(*pos)
        c.setLineWidth(weight)
        c.setStrokeColor(HexColor(col))
        c.drawPath(p)

    def arrow_head(x2, y2, angle_rad, col=T_c, sz=5.0):
        p1 = (x2 - sz * cos(angle_rad - 0.45), y2 - sz * sin(angle_rad - 0.45))
        p2 = (x2 - sz * cos(angle_rad + 0.45), y2 - sz * sin(angle_rad + 0.45))
        path([p1, (x2, y2), p2], col, 1.35)

    def crows_foot(ex, ey, dx_dir, dy_dir, col=S_c):
        """Draw a subtle 3-prong crow's-foot indicator at the N/M end for grayscale/print clarity."""
        ang = atan2(dy_dir, dx_dir)
        bx, by = ex - 8.0 * cos(ang), ey - 8.0 * sin(ang)
        px, py = -sin(ang) * 4.2, cos(ang) * 4.2
        line(bx, by, ex + px, ey + py, col, 1.1)
        line(bx, by, ex - px, ey - py, col, 1.1)

    def wrap(value, font, size, width_lim, max_lines):
        value = str(value).strip()
        glyphs = pdfmetrics.getFont(font).face.charToGlyph
        if any(not ch.isspace() and not glyphs.get(ord(ch)) for ch in value):
            raise ValueError("Unsupported character in diagram label.")
        lines = simpleSplit(value, font, size, width_lim)
        if not lines or len(lines) > max_lines or any(c.stringWidth(z, font, size) > width_lim + 0.1 for z in lines):
            raise ValueError("Diagram label cannot fit at readable size: " + value[:80] + ". Rewrite the complete label.")
        return lines

    box(0, 0, 460, vh, F_c)

    if key == "truss":
        from .analysis_chain import fmt, solve_truss

        if not isinstance(items, dict) or not isinstance(items.get("spec"), dict):
            raise ValueError("Missing truss diagram data.")
        model = solve_truss(items["spec"])
        joints = model["joints"]
        xs = [j["x"] for j in joints.values()]
        ys = [j["y"] for j in joints.values()]
        left, right, bottom, top = 95.0, 365.0, 75.0, vh - 43.0
        dx, dy = max(xs) - min(xs), max(ys) - min(ys)
        factor = min(
            (right - left) / dx if dx else float("inf"),
            (top - bottom) / dy if dy else float("inf"),
        )
        if factor == float("inf"):
            raise ValueError("Truss diagram has no geometric extent.")
        cx = (min(xs) + max(xs)) / 2
        cy = (min(ys) + max(ys)) / 2
        pos = {
            name: (
                (left + right) / 2 + (j["x"] - cx) * factor,
                (bottom + top) / 2 + (j["y"] - cy) * factor,
            )
            for name, j in joints.items()
        }
        center = (
            sum(p[0] for p in pos.values()) / len(pos),
            sum(p[1] for p in pos.values()) / len(pos),
        )

        def force_arrow(start, end, col):
            line(start[0], start[1], end[0], end[1], col, 1.5)
            arrow_head(end[0], end[1], atan2(end[1] - start[1], end[0] - start[0]), col, 6)

        def label(tx, ty, value, col=N_c, font="SansB"):
            width = c.stringWidth(value, font, 10)
            tx = min(max(tx, width / 2 + 4), 456 - width / 2)
            ty = min(max(ty, 4), vh - 13)
            box(tx - width / 2 - 2, ty - 2, width + 4, 12, F_c)
            txt(tx, ty, value, 10, col, font)

        for member in model["members"]:
            a, b = member["member"][0], member["member"][1]
            col = T_c if member["state"] == "Tension" else O_c if member["state"] == "Compression" else S_c
            line(*pos[a], *pos[b], col, 2.6)

        for member in model["members"]:
            a, b = member["member"][0], member["member"][1]
            ax, ay = pos[a]
            bx, by = pos[b]
            mx, my = (ax + bx) / 2, (ay + by) / 2
            length = hypot(bx - ax, by - ay) or 1
            nx, ny = -(by - ay) / length, (bx - ax) / length
            if nx * (mx - center[0]) + ny * (my - center[1]) < 0:
                nx, ny = -nx, -ny
            code = "T" if member["state"] == "Tension" else "C" if member["state"] == "Compression" else "0"
            value = f'{a}{b}: {fmt(abs(member["force"]))} kN {code}' if code != "0" else f"{a}{b}: 0 kN"
            width = c.stringWidth(value, "SansB", 10)
            distance = 10 + abs(nx) * width / 2 + abs(ny) * 4
            col = T_c if code == "T" else O_c if code == "C" else S_c
            label(mx + nx * distance, my + ny * distance - 3, value, col)

        for name, joint in joints.items():
            px, py = pos[name]
            if joint["support"] != "none":
                path([(px, py - 5), (px - 9, py - 17), (px + 9, py - 17), (px, py - 5)], N_c, 1.2)
                line(px - 13, py - 19, px + 13, py - 19, N_c, 1.2)
                if joint["support"] == "roller":
                    dot(px - 6, py - 22, S_c, 2)
                    dot(px + 6, py - 22, S_c, 2)
                reaction = model["reactions"].get(f"R{name}y", 0)
                if abs(reaction) > 1e-9:
                    if reaction > 0:
                        force_arrow((px, py - 43), (px, py - 24), N_c)
                    else:
                        force_arrow((px, py - 24), (px, py - 43), N_c)
                rx = model["reactions"].get(f"R{name}x", 0)
                if abs(rx) > 1e-9:
                    direction = 1 if rx > 0 else -1
                    force_arrow((px - direction * 38, py), (px - direction * 8, py), N_c)
                reaction_text = f"R{name}y = {fmt(reaction)} kN"
                side = -1 if px < 230 else 1
                label(px + side * (c.stringWidth(reaction_text, "SansB", 10) / 2 + 15), py - 38, reaction_text)
                if abs(rx) > 1e-9:
                    label(px + side * 45, py + 12, f"R{name}x = {fmt(rx)} kN")

            fx, fy = joint["fx"], joint["fy"]
            magnitude = hypot(fx, fy)
            if magnitude:
                ux, uy = fx / magnitude, fy / magnitude
                end = (px - ux * 8, py - uy * 8)
                start = (px - ux * 34, py - uy * 34)
                force_arrow(start, end, O_c)
                force_text = f"{fmt(magnitude)} kN"
                label(start[0] + 8 + c.stringWidth(force_text, "SansB", 10) / 2,
                      (start[1] + end[1]) / 2, force_text, O_c)

            c.setFillColor(HexColor(CARD))
            c.setStrokeColor(HexColor(N_c))
            c.setLineWidth(1.3)
            c.circle(px, py, 7.5, stroke=1, fill=1)
            txt(px, py - 3.5, name, 10, N_c, "SansB")

        line(18, 12, 38, 12, T_c, 2.6)
        txt(43, 9, "T: tension", 10, N_c, "Sans", "left")
        line(119, 12, 139, 12, O_c, 2.6)
        txt(144, 9, "C: compression", 10, N_c, "Sans", "left")
        txt(247, 9, "Applied loads: orange; reactions: dark", 10, S_c, "Sans", "left")

    elif key in ("tower", "triangle"):
        a, b = 58, 36
        dx = 200
        dy = dx * tan(pi / 6)
        u, v = a + dx, b + dy
        if key == "tower":
            box(u, b - 9, 24, dy + 9, "#DFE6DD" if classic else "#D2E2E6")
            for i in range(8):
                line(u + 6, b + i * 14, u + 18, b + i * 14, T_c, 2.8)
            line(u - 4, v, u + 28, v, N_c, 2.6)
            line(25, b - 9, 310, b - 9, L_c, 2)
            line(a, b, a - 6, b - 9, N_c)
            line(a, b, a + 6, b - 9, N_c)
            txt(u + 39, 90, "Vertical rise", 10, T_c, "SansB", "left")
            txt(u + 39, 73, "28.87 m", 14, T_c, "SerB", "left")
            txt(a + 68, 105, "Line of sight", 10, O_c, "SansB")
            txt(a + dx / 2, 13, "Horizontal distance: 50.00 m", 10, N_c, "SansB")
            txt(20, b + 11, "Observer", 10, N_c, "Sans", "left")
            line(u + 34, 38, u + 34, v - 2, T_c, 0.7)
        else:
            txt(a + dx / 2, 13, "Adjacent side", 11, N_c, "SansB")
            txt(u + 14, 88, "Opposite side", 11, T_c, "SansB", "left")
            txt(a + 64, 102, "Hypotenuse", 11, O_c, "SansB")
        line(a, b, u, b, N_c, 1.8)
        line(u, b, u, v, T_c, 2.3)
        line(a, b, u, v, O_c, 2.0)
        path([(u - 11, b), (u - 11, b + 11), (u, b + 11)], N_c, 1.0)
        arc(a, b, 37, 0, 30)
        txt(a + 53, b + 9, "30°", 11, O_c, "SansB")
        dot(a, b, N_c)
        dot(u, v, O_c)

    elif key == "circle":
        cx, cy, r = 130, vh / 2.0 - 2.0, 64
        line(cx - r - 16, cy, cx + r + 18, cy, L_c)
        line(cx, cy - r - 9, cx, cy + r + 10, L_c)
        arc(cx, cy, r, 0, 360, N_c)
        u = cx + r * cos(pi / 3)
        v = cy + r * sin(pi / 3)
        line(cx, cy, u, v, O_c, 2)
        line(cx, cy, u, cy, T_c, 2)
        line(u, cy, u, v, T_c, 1.6)
        arc(cx, cy, 17, 0, 60)
        dot(u, v, O_c)
        txt(u + 10, v + 6, "P", 10, O_c, "SansB", "left")
        txt(cx - 8, cy - 14, "O", 10)
        txt(cx + 85, cy - 10, "x", 10)
        txt(cx - 9, cy + 70, "y", 10)
        txt(140, cy + 36, "1", 11, O_c, "SansB")
        txt(182, cy + 23, "sin", 10, T_c, "SansB")
        txt(148, cy - 13, "cos", 10, T_c, "SansB")
        line(242, 22, 242, vh - 22, L_c)
        for yy, s, f, col in [
            (cy + 48, "POINT P AT 60°", 10, T_c),
            (cy + 18, "x = cos 60° = 0.500", 14, N_c),
            (cy - 9, "y = sin 60° = 0.866", 14, N_c),
            (cy - 44, "Radius = 1 unit", 10, S_c),
        ]:
            txt(270, yy, s, f, col, "SerB" if f > 10 else "SansB", "left")

    elif key in ("wave", "phase"):
        a, b = 45, 84
        for n in range(5):
            gx = a + 95 * n
            line(gx, 32, gx, 136, L_c, 0.65)
            txt(gx, 15, str(90 * n) + "°", 10, S_c)
        for j in (-1, 0, 1):
            gy = b + 50 * j
            line(a, gy, 425, gy, S_c if not j else L_c, 0.8)
            txt(31, gy - 3, str(j), 10, S_c)
        for ph, col in ([(0, T_c), (90, O_c)] if key == "wave" else [(0, T_c), (45, O_c)]):
            path([(a + i * 380 / 360, b + 50 * sin(radians(i + ph))) for i in range(361)], col, 2)
        for lx, cap, col in [(58, "Sine", T_c), (236, "Cosine" if key == "wave" else "Sine shifted by 45°", O_c)]:
            line(lx, vh - 20, lx + 22, vh - 20, col, 2.5)
            txt(lx + 30, vh - 24, cap, 10, col, "SansB", "left")

    elif key == "sensitivity":
        # Zoomed continuous response plot with clean margins and zero axis overlap.
        x0, x1 = 68, 430
        y0, y1 = 42, vh - 48
        low, high = 27, 31

        def gx(deg):
            return x0 + (deg - 29) / 2 * (x1 - x0)

        def gy(rise):
            return y0 + (rise - low) / (high - low) * (y1 - y0)

        txt(68, vh - 19, "Vertical rise (m) vs elevation angle", 11, N_c, "SansB", "left")
        txt(68, vh - 33, "50 m baseline | expanded y-axis (27–31 m)", 10, S_c, "Sans", "left")
        for v in range(low, high + 1):
            line(x0, gy(v), x1, gy(v), L_c, 0.7)
            txt(x0 - 8, gy(v) - 3.5, str(v), 10, S_c, "Sans", "right")
        line(x0, y0, x0, y1, S_c, 1.0)
        line(x0, y0, x1, y0, S_c, 1.0)
        pts = [(gx(29 + j * 0.5), gy(50 * tan(radians(29 + j * 0.5)))) for j in range(5)]
        path(pts, T_c, 2.0)
        for i, (px, py) in enumerate(pts):
            ang = 29 + i * 0.5
            rise = 50 * tan(radians(ang))
            dot(px, py, O_c if i == 2 else T_c, 3.4)
            if i == 0:
                txt(px + 8, py + 8, f"{rise:.2f}", 10, N_c, "SansB", "left")
            elif i == len(pts) - 1:
                txt(px - 2, py + 8, f"{rise:.2f}", 10, N_c, "SansB", "right")
            else:
                txt(px, py + 9, f"{rise:.2f}", 10, N_c, "SansB", "center")
            txt(px, 24, f"{ang:g}°", 10, S_c)
        txt((x0 + x1) / 2, 9, "Elevation angle", 10, S_c)

    elif key == "survey_method":
        cards = [
            ("1. Measure baseline", "Use horizontal distance,", "not distance along slope."),
            ("2. Record the datum", "Measure instrument height;", "level the sighting device."),
            ("3. Calculate rise", "Evaluate d × tan θ;", "retain unrounded values."),
            ("4. Verify and report", "Add e, repeat from a new", "station, report uncertainty."),
        ]
        for i, (title, l1, l2) in enumerate(cards):
            cx = 16 + (i % 2) * 226
            cy = (vh - 82) - (i // 2) * 80
            box(cx, cy, 202, 68, CARD, L_c, 0.8, r=5)
            box(cx, cy + 49, 202, 19, T_c)
            txt(cx + 101, cy + 55, title, 10, "#FFFFFF", "SansB")
            txt(cx + 101, cy + 31, l1, 10, N_c)
            txt(cx + 101, cy + 17, l2, 10, N_c)

    elif key == "survey_tower":
        a = 62
        b = 42
        dx = 200
        dy = dx * tan(pi / 6)
        u = a + dx
        v = b + dy
        ground = 23
        line(18, ground, 436, ground, S_c, 1.0)
        box(u - 3, ground, 20, v - ground, "#DFE6DD" if classic else "#D2E2E6", L_c, 0.6)
        line(u - 8, v, u + 22, v, N_c, 2)
        line(a, ground, a, b, N_c, 1.5)
        line(a - 9, ground, a, b, N_c, 0.9)
        line(a + 9, ground, a, b, N_c, 0.9)
        dot(a, b, O_c, 2.8)
        line(a, b, u, b, T_c, 1.2)
        line(a, b, u, v, O_c, 2.0)
        line(u, b, u, v, T_c, 1.8)
        path([(u - 9, b), (u - 9, b + 9), (u, b + 9)], N_c, 0.8)
        arc(a, b, 28, 0, 30)
        txt(a + 40, b + 5, "30°", 10, O_c, "SansB")
        txt(a + 90, b + 75, "Sight line", 10, O_c, "SansB")
        txt(a + dx / 2, b - 13, "50.00 m horizontal", 10, N_c, "SansB")
        txt(a - 12, ground + 10, "1.50 m", 10, N_c, "SansB", "right")
        line(a - 8, ground + 2, a - 8, b - 1, S_c, 0.7)
        line(u + 31, b, u + 31, v, T_c, 1.1)
        line(u + 27, b, u + 36, b, T_c)
        line(u + 27, v, u + 36, v, T_c)
        txt(u + 40, b + 78, "Rise", 10, T_c, "SansB", "left")
        txt(u + 40, b + 64, "28.87 m", 11, T_c, "SansB", "left")
        line(u + 116, ground, u + 116, v, N_c, 0.9)
        line(u + 111, ground, u + 121, ground, N_c)
        line(u + 111, v, u + 121, v, N_c)
        txt(u + 104, b + 33, "Total", 10, N_c, "SansB", "right")
        txt(u + 104, b + 19, "30.37 m", 10, N_c, "SansB", "right")
        txt(32, 8, "Common ground datum | instrument offset schematic", 10, S_c, "Sans", "left")

    elif key == "period":
        for n in range(5):
            gx = 42 + 95 * n
            line(gx, 32, gx, 134, L_c, 0.65)
            txt(gx, 15, str(n * 5) + " ms", 10, S_c)
        line(42, 83, 422, 83, S_c, 0.7)
        for i in (-1, 1):
            txt(34, 79 + 50 * i, str(i * 10), 10, S_c, "Sans", "right")
        path([(42 + i * 380 / 360, 83 + 50 * sin(radians(i))) for i in range(361)], T_c, 2)
        for i in range(5):
            gx = 42 + 95 * i
            gy = 83 + 50 * sin(i * pi / 2)
            dot(gx, gy, O_c, 3.5)
        txt(42, vh - 21, "Voltage (V)", 10, N_c, "SansB", "left")
        txt(422, vh - 21, "50 Hz / 20 ms per cycle", 10, T_c, "SansB", "right")

    elif key == "flow" and h > figure_height("flow", items, width=w) + 10:
        assert 3 <= len(items) <= 5
        n = len(items)
        gap = 16.0 if vh >= 24 + n * 40 + (n - 1) * 16 - 1 else 12.0
        card_h = (vh - 24 - gap * (n - 1)) / n
        for i, s in enumerate(items):
            top = vh - 12 - i * (card_h + gap)
            bottom = top - card_h
            center = (top + bottom) / 2
            box(70, bottom, 320, card_h, CARD, L_c, 0.9, r=4)
            dot(91, center, T_c if i else N_c, 11)
            txt(91, center - 3.5, str(i + 1), 10.5, "#ffffff", "SansB")
            words = wrap(s, "SansB", 10.5, 265, 2)
            first = center - 3.5 + (len(words) - 1) * 6.5
            for j, z in enumerate(words):
                txt(112, first - j * 13, z, 10.5, N_c, "SansB", "left")
            if i < n - 1:
                end = bottom - gap + 1
                line(230, bottom, 230, end, T_c, 1.4)
                path([(225, end + 5), (230, end), (235, end + 5)], T_c, 1.4)

    elif key == "flow":
        assert 3 <= len(items) <= 5
        width_slot = 436.0 / len(items)
        max_lines = max(len(wrap(s, "SansB", 10.5, width_slot - 9, 4)) for s in items)
        # Center the circles and their labels together within the figure.
        content_height = 16 + 36 + 14 * (max_lines - 1)
        cy = (vh + content_height) / 2 - 16
        for i, s in enumerate(items):
            mid = 12 + width_slot * (i + 0.5)
            if i < len(items) - 1:
                x2 = mid + width_slot - 20
                line(mid + 19, cy, x2, cy, L_c, 1.6)
                path([(x2 - 6, cy + 4), (x2, cy), (x2 - 6, cy - 4)], T_c, 1.5)
            dot(mid, cy, T_c if i else N_c, 16)
            txt(mid, cy - 4, str(i + 1), 11, "#ffffff", "SansB")
            words = wrap(s, "SansB", 10.5, width_slot - 9, 4)
            if len(words) > 4 or any(c.stringWidth(z, "SansB", 10.5) > width_slot - 4 for z in words):
                raise ValueError("Shorten the diagram labels and retry.")
            for j, z in enumerate(words):
                txt(mid, cy - 36 - 14 * j, z, 10.5, N_c, "SansB")

    elif key == "er":
        entities = items["entities"]
        links = items["relationships"]
        if not 2 <= len(entities) <= 6:
            raise ValueError("ER diagram supports two to six entities.")
        title_lines = wrap(items.get("title", "Entity-Relationship Schema"), "SansB", 10.5, 424, 2)
        for j, z in enumerate(title_lines):
            txt(18, vh - 19 - j * 12, z, 10.5, N_c, "SansB", "left")
        coords, bw, bh = er_geometry(items, vh)
        has_attrs = _er_has_attributes(items)
        for i, entity in enumerate(entities):
            px, py = coords[i]
            box(px, py, bw, bh, CARD, L_c, 0.9, r=4)
            hdr_h = 18
            box(px, py + bh - hdr_h, bw, hdr_h, T_c)
            names = wrap(entity["name"], "SansB", 10, bw - 10, 1)
            txt(px + bw / 2, py + bh - 13, names[0], 10, "#FFFFFF", "SansB")
            key_lines = wrap(entity["keys"], "SansB" if has_attrs else "Sans", 10, bw - 10, 3)
            cur_y = py + bh - hdr_h - 13
            for z in key_lines:
                txt(px + bw / 2, cur_y, z, 10, N_c, "SansB" if has_attrs else "Sans")
                cur_y -= 11.5
            attrs = _normalize_attributes(entity.get("attributes"))
            if attrs:
                div_y = cur_y + 7
                line(px + 8, div_y, px + bw - 8, div_y, L_c, 0.65)
                attr_lines = wrap(", ".join(attrs), "Sans", 10, bw - 12, 3)
                ay = div_y - 11
                if ay - (len(attr_lines) - 1) * 11 < py + 4:
                    raise ValueError("ER entity has too many attributes to fit at readable size: " + entity["name"])
                for z in attr_lines:
                    txt(px + bw / 2, ay, z, 10, S_c, "Sans")
                    ay -= 11
        # Reserve the center lane for long cross-column connections.
        crossing = any(abs(coords[e["from"]][0] - coords[e["to"]][0]) > 300
                       and coords[e["from"]][1] != coords[e["to"]][1] for e in links)
        for edge in links:
            a, b = edge["from"], edge["to"]
            ax, ay = coords[a]
            bx, by = coords[b]
            raw_card = str(edge["cardinality"])
            card = er_displayed_cardinality(edge, coords)
            rel_label = str(edge.get("label") or "").strip()
            parts_raw = raw_card.split(":")
            many_at_a = len(parts_raw) == 2 and parts_raw[0] in ("N", "M")
            many_at_b = len(parts_raw) == 2 and parts_raw[1] in ("N", "M")
            if abs(ay - by) < 1.0:
                # Horizontal connector
                if ax < bx:
                    u, v = ax + bw, bx
                    many_left, many_right = many_at_a, many_at_b
                else:
                    u, v = bx + bw, ax
                    many_left, many_right = many_at_b, many_at_a
                ly = ay + bh / 2.0
                line(u, ly, v, ly, S_c, 1.3)
                if many_left:
                    crows_foot(u, ly, -1, 0, S_c)
                if many_right:
                    crows_foot(v, ly, 1, 0, S_c)
                txt((u + v) / 2.0, ly - 14, card, 10, T_c, "SansB")
                if rel_label:
                    txt((u + v) / 2.0, ly + 7, wrap(rel_label, "Sans", 10, v - u - 4, 1)[0], 10, S_c, "Sans")
            elif abs(ax - bx) < 1.0:
                # Vertical connector
                if ay < by:
                    u, v = ay + bh, by
                    many_bot, many_top = many_at_a, many_at_b
                else:
                    u, v = by + bh, ay
                    many_bot, many_top = many_at_b, many_at_a
                lx = ax + bw / 2.0
                if crossing:
                    mid = (u + v) / 2
                    line(lx, u, lx, mid - 3, S_c, 1.3)
                    line(lx, mid + 3, lx, v, S_c, 1.3)
                else:
                    line(lx, u, lx, v, S_c, 1.3)
                if many_bot:
                    crows_foot(lx, u, 0, -1, S_c)
                if many_top:
                    crows_foot(lx, v, 0, 1, S_c)
                txt(lx + 22, (u + v) / 2.0 + (4 if crossing else -3.5), card, 10, T_c, "SansB")
                if rel_label:
                    txt(lx - 10, (u + v) / 2.0 + (4 if crossing else -3.5), wrap(rel_label, "Sans", 10, 74, 1)[0], 10, S_c, "Sans", "right")
            else:
                # Clean orthogonal elbow connector for 3-entity triangle or diagonal link
                if ay > by:
                    top_x, top_y, bot_x, bot_y = ax, ay, bx, by
                    many_top, many_bot = many_at_a, many_at_b
                else:
                    top_x, top_y, bot_x, bot_y = bx, by, ax, ay
                    many_top, many_bot = many_at_b, many_at_a
                # Route across the inter-row lane, never through an unrelated card.
                direction = 1 if bot_x > top_x else -1
                sx = top_x + bw / 2 + direction * 18
                ex = bot_x + bw / 2 - direction * 18
                ey = bot_y + bh
                mid = (top_y + ey) / 2
                path([(sx, top_y), (sx, mid), (ex, mid), (ex, ey)], S_c, 1.3)
                if many_top:
                    crows_foot(sx, top_y, 0, 1, S_c)
                if many_bot:
                    crows_foot(ex, ey, 0, -1, S_c)
                center = sx + direction * 60 if abs(ex - sx) > 250 else (sx + ex) / 2
                txt(center, mid - 11, card, 10, T_c, "SansB")
                if rel_label:
                    txt(center, mid + 4, wrap(rel_label, "Sans", 10, abs(ex - sx) - 8, 1)[0], 10, S_c, "Sans")

    elif key == "architecture" and isinstance(items, dict) and "nodes" in items:
        from .academic import graph

        norm = graph(items)
        nodes = norm["nodes"]
        edges = norm["edges"]
        title_s = norm.get("title", "")
        n = len(nodes)
        colors = {"power": O_c, "data": N_c, "feedback": T_c, "load": O_c, "flow": N_c, "relation": S_c}
        widths_sw = {"power": 2.0, "data": 1.45, "feedback": 1.6, "load": 2.0, "flow": 1.45, "relation": 1.45}

        def dashed_poly(pts_list, col, sw):
            dash_len, gap_len = 4.2, 2.6
            for (x1, y1), (x2, y2) in zip(pts_list, pts_list[1:]):
                seg = hypot(x2 - x1, y2 - y1)
                if seg < 0.5:
                    continue
                ux, uy = (x2 - x1) / seg, (y2 - y1) / seg
                pos = 0.0
                while pos < seg - 0.5:
                    end_pos = min(seg, pos + dash_len)
                    line(x1 + ux * pos, y1 + uy * pos, x1 + ux * end_pos, y1 + uy * end_pos, col, sw)
                    pos += dash_len + gap_len

        def draw_edge_poly(pts_list, etype):
            col = colors[etype]
            sw = widths_sw[etype]
            if etype == "feedback":
                dashed_poly(pts_list, col, sw)
            else:
                path(pts_list, col, sw)
            (px, py), (qx, qy) = pts_list[-2], pts_list[-1]
            arrow_head(qx, qy, atan2(qy - py, qx - px), col, sz=5.8)

        label_by_id = {nd["id"]: nd["label"] for nd in nodes}
        layout = architecture_layout(norm)
        best_order = layout["best_order"]
        coords = layout["coords"]
        routes = architecture_routes(norm, vh)

        # Draw optional clean title with >= 9pt top border air
        if title_s:
            for j, z in enumerate(wrap(title_s, "SansB", 10.5, 420, 1)):
                txt(20, vh - 19 - j * 12, z, 10.5, N_c, "SansB", "left")

        # Draw boxes first, then edges that stop on the card perimeters.
        for nid in best_order:
            _r, _c, bx, by, w_b, h_b = coords[nid]
            lbl = label_by_id[nid]
            lbl_norm = " ".join(lbl.split())
            chosen_font, chosen_rows = 10.0, wrap(lbl, "SansB", 10, w_b - 12, 2)
            for fsz, max_lines in ((10.0, 2), (9.0, 2), (9.0, 3), (8.5, 3)):
                if max_lines == 3 and h_b < 42:
                    continue
                cand = wrap(lbl, "SansB", fsz, w_b - 10, max_lines)
                joined = " ".join(" ".join(cand).split()).rstrip("…. ")
                if joined.lower() == lbl_norm.lower():
                    chosen_font, chosen_rows = fsz, cand
                    break
                chosen_font, chosen_rows = fsz, cand
            box(bx, by, w_b, h_b, CARD, S_c, 0.95, r=4)
            box(bx, by + h_b - 3.0, w_b, 3.0, T_c)
            cy = by + (h_b - 3.0) / 2.0
            lead = chosen_font * 1.12
            for j, row_s in enumerate(chosen_rows):
                txt(bx + w_b / 2.0, cy - chosen_font * 0.32 + (lead / 2.0) * (len(chosen_rows) - 1) - lead * j, row_s, chosen_font, N_c, "SansB")

        for route in routes:
            draw_edge_poly(route["points"], route["type"])

        # Crisp bottom legend strip with colored + dashed line swatches (>= 6pt above bottom border)
        custom_legend = items.get("legend") if isinstance(items, dict) and isinstance(items.get("legend"), dict) else {}
        used_types = {e["type"] for e in edges}
        legend_items = [
            (t, str(custom_legend.get(t) or architecture_legend_label(t)).strip()[:24])
            for t in ("power", "data", "load", "flow", "relation", "feedback")
            if t in used_types
        ]
        spacing = min(134.0, 400.0 / max(1, len(legend_items)))
        for i_l, (et_k, et_lbl) in enumerate(legend_items):
            lx = 62.0 + i_l * spacing
            if len(legend_items) > 3:
                lx = 20.0 + i_l * spacing
            ly = 12.0
            if et_k == "feedback":
                dashed_poly([(lx, ly), (lx + 24.0, ly)], colors[et_k], widths_sw[et_k])
            else:
                line(lx, ly, lx + 24.0, ly, colors[et_k], widths_sw[et_k])
            txt(lx + 30.0, ly - 3.5, et_lbl, 10, colors[et_k], "SansB", "left")
    elif key == "architecture":
        if isinstance(items, dict):
            blocks = items.get("blocks", [])
            header = items.get("title", "System Architecture")
            fb = items.get("feedback", "Feedback and validation")
        else:
            blocks = [(item, "") for item in (items or [])]
            header = "System Architecture"
            fb = "Feedback and validation"
        if not 3 <= len(blocks) <= 4:
            raise ValueError("Architecture requires three or four complete nodes.")
        for j, z in enumerate(wrap(header, "SansB", 10.5, 420, 2)):
            txt(20, vh - 20 - j * 12, z, 10.5, N_c, "SansB", "left")
        rule_y = vh - 38
        line(20, rule_y, 440, rule_y, L_c, 0.8)
        n = len(blocks)
        gap = 14
        bw = (420 - gap * (n - 1)) / n
        by = 48
        bh = min(92, rule_y - by - 8)
        for i, entry in enumerate(blocks):
            title_s, sub_s = entry if isinstance(entry, (list, tuple)) and len(entry) >= 2 else (str(entry), "")
            bx = 20 + i * (bw + gap)
            accent = O_c if i == n - 1 else (N_c if i == 0 else T_c)
            box(bx, by, bw, bh, CARD, L_c, 0.9, r=5)
            box(bx, by + bh - 18, bw, 18, accent)
            txt(bx + bw / 2, by + bh - 13, f"STAGE {i + 1}", 10, "#FFFFFF", "SansB")
            ls = wrap(title_s, "SansB", 10, bw - 10, 3)
            for j, z in enumerate(ls):
                txt(bx + bw / 2, by + bh - 33 - j * 11.5, z, 10, N_c, "SansB")
            if sub_s:
                sl = wrap(sub_s, "Sans", 10, bw - 10, 3)
                if len(ls) + len(sl) > 5:
                    raise ValueError("Architecture node needs shorter complete title/detail.")
                for j, z in enumerate(sl):
                    txt(bx + bw / 2, by + bh - 33 - len(ls) * 11.5 - 4 - j * 11, z, 10, S_c, "Sans")
            if i < n - 1:
                ax1 = bx + bw + 2
                ax2 = bx + bw + gap - 2
                ay = by + bh / 2 - 4
                line(ax1, ay, ax2, ay, T_c, 1.6)
                path([(ax2 - 4.5, ay + 3.2), (ax2, ay), (ax2 - 4.5, ay - 3.2)], T_c, 1.4)
        rx1 = 20 + bw / 2
        rx2 = 20 + (n - 1) * (bw + gap) + bw / 2
        path([(rx2, by), (rx2, 34), (rx1, 34), (rx1, by - 3)], S_c, 1.2)
        path([(rx1 - 3.5, by - 7), (rx1, by - 2), (rx1 + 3.5, by - 7)], S_c, 1.2)
        for j, z in enumerate(wrap(fb, "SansB", 10, 420, 2)):
            txt(230, 18 - j * 11, z, 10, T_c, "SansB")

    elif key == "bar":
        title_s = items.get("title", "Performance Comparison") if isinstance(items, dict) else "Performance Comparison"
        bars = items.get("bars", []) if isinstance(items, dict) else []
        # A single series uses one color; an unexplained highlight implies a different category.
        hi = -1
        if not 3 <= len(bars) <= 6:
            raise ValueError("Use three to six complete chart labels.")
        vals = [float(v) for _, v in bars]
        if any(not isfinite(v) for v in vals):
            raise ValueError("Invalid non-finite chart value.")
        lo_raw = min(0.0, min(vals))
        hi_raw = max(0.0, max(vals))
        if not isfinite(hi_raw - lo_raw) or (hi_raw - lo_raw) <= 0:
            raise ValueError("Chart needs a finite, nonzero range.")
        lo, hi_bound, ticks = nice_axis_ticks(lo_raw, hi_raw, intervals=4)
        span = hi_bound - lo
        if not isfinite(span) or span <= 0:
            raise ValueError("Rescale the chart using a common unit.")
        title_lines = wrap(title_s, "SansB", 10.5, 420, 2)
        for j, z in enumerate(title_lines):
            txt(20, vh - 19 - j * 12, z, 10.5, N_c, "SansB", "left")
        n = len(bars)
        slot = 374.0 / n
        bw = min(44.0, slot * 0.52)
        bottom = 44.0
        top = vh - (42.0 if len(title_lines) == 1 else 52.0)

        def yval(v):
            return bottom + (v - lo) / span * (top - bottom)

        zero = yval(0.0)
        for gv in ticks:
            gy = yval(gv)
            tick = f"{gv:.4g}"
            if c.stringWidth(tick, "Sans", 10) > 48:
                raise ValueError("Choose a shorter common scale for the chart axis.")
            line(56, gy, 438, gy, L_c, 0.7)
            txt(50, gy - 3.5, tick, 10, S_c, "Sans", "right")
        line(56, zero, 438, zero, S_c, 1.15)
        formatted_vals = format_bar_values(vals)
        for i, ((blabel, bval), val_lbl) in enumerate(zip(bars, formatted_vals)):
            fv = float(bval)
            cx = 62 + slot * (i + 0.5)
            yy = yval(fv)
            bar_y = min(yy, zero)
            bar_h = max(0.5, abs(yy - zero))
            col_fill = O_c if i == hi else T_c
            box(cx - bw / 2, bar_y, bw, bar_h, col_fill, stroke=N_c if i == hi else None, sw=0.9 if i == hi else 0)
            # Subtle print/grayscale diagonal hatch inside highlighted bar for monochrome readability
            if i == hi and bar_h >= 12:
                c.saveState()
                pclip = c.beginPath()
                pclip.rect(cx - bw / 2 + 0.8, bar_y + 0.8, bw - 1.6, bar_h - 1.6)
                c.clipPath(pclip, stroke=0, fill=0)
                c.setStrokeColor(HexColor("#FFFFFF"))
                c.setLineWidth(0.55)
                hx = cx - bw / 2 - bar_h
                while hx < cx + bw / 2 + bar_h:
                    c.line(hx, bar_y, hx + bar_h, bar_y + bar_h)
                    hx += 8.0
                c.restoreState()
            if c.stringWidth(val_lbl, "SansB", 10) > slot - 4:
                raise ValueError("Use a common scale that fits the complete chart values.")
            ly = yy + 5 if fv >= 0 else yy - 12
            txt(cx, max(bottom + 2, min(top + 3, ly)), val_lbl, 10, N_c, "SansB")
            for j, z in enumerate(wrap(blabel, "Sans", 10, slot - 4, 3)):
                txt(cx, 29 - j * 11, z, 10, S_c, "Sans")

    elif key == "line":
        title_s = items.get("title", "Trend Analysis")
        subtitle = str(items.get("subtitle") or "").strip()
        x_label = str(items.get("xLabel") or "").strip()
        pts_raw = items.get("points") or []
        hi = items.get("highlight", -1)
        if not 3 <= len(pts_raw) <= 8:
            raise ValueError("Line chart requires three to eight data points.")
        vals = [float(p[1]) for p in pts_raw]
        if any(not isfinite(v) for v in vals):
            raise ValueError("Invalid non-finite line chart value.")
        lo, hi_b, ticks = nice_axis_ticks(min(vals), max(vals), intervals=4)
        span = hi_b - lo
        txt(20, vh - 19, wrap(title_s, "SansB", 10.5, 420, 1)[0], 10.5, N_c, "SansB", "left")
        if subtitle:
            txt(20, vh - 33, wrap(subtitle, "Sans", 10, 420, 1)[0], 10, S_c, "Sans", "left")
        x0, x1 = 62.0, 430.0
        y0, y1 = 42.0, vh - (48.0 if subtitle else 36.0)
        for gv in ticks:
            gy = y0 + (gv - lo) / span * (y1 - y0)
            tick = f"{gv:.4g}"
            line(x0, gy, x1, gy, L_c, 0.7)
            txt(x0 - 8, gy - 3.5, tick, 10, S_c, "Sans", "right")
        line(x0, y0, x0, y1, S_c, 1.0)
        line(x0, y0, x1, y0, S_c, 1.0)
        formatted_vals = format_bar_values(vals)
        coords_pts = [
            (x0 + i / (len(pts_raw) - 1) * (x1 - x0), y0 + (vals[i] - lo) / span * (y1 - y0))
            for i in range(len(pts_raw))
        ]
        path(coords_pts, T_c, 2.0)
        for i, ((px, py), (xl, _), vlbl) in enumerate(zip(coords_pts, pts_raw, formatted_vals)):
            dot(px, py, O_c if i == hi else T_c, 3.4)
            al = "left" if i == 0 else ("right" if i == len(coords_pts) - 1 else "center")
            dx_off = 7 if i == 0 else (-4 if i == len(coords_pts) - 1 else 0)
            txt(px + dx_off, min(y1 + 2, py + 8), vlbl, 10, N_c, "SansB", al)
            txt(px, 24, wrap(str(xl), "Sans", 10, 68, 1)[0], 10, S_c)
        if x_label:
            txt((x0 + x1) / 2.0, 9, wrap(x_label, "Sans", 10, 320, 1)[0], 10, S_c)

    elif key == "state":
        title_s = items.get("title", "State Transition Diagram")
        states = items.get("states") or []
        transitions = items.get("transitions") or []
        if not 2 <= len(states) <= 4 or not transitions:
            raise ValueError("State diagram requires two to four states and explicit transitions.")
        txt(18, vh - 19, wrap(title_s, "SansB", 10.5, 424, 1)[0], 10.5, N_c, "SansB", "left")
        n = len(states)
        if n == 2:
            bw, bh = 128.0, 56.0
            centers = [(104.0, vh * 0.44), (356.0, vh * 0.44)]
        elif n == 3:
            bw, bh = 114.0, 50.0
            centers = [(94.0, vh * 0.56), (366.0, vh * 0.56), (230.0, vh * 0.22)]
        else:
            bw, bh = 118.0, 44.0
            centers = [(106.0, vh * 0.52), (354.0, vh * 0.52), (106.0, vh * 0.17), (354.0, vh * 0.17)]
        # Draw state cards
        for i, st in enumerate(states):
            cx, cy = centers[i]
            box(cx - bw / 2, cy - bh / 2, bw, bh, CARD, T_c if i == 0 else O_c, 1.35, r=8)
            box(cx - bw / 2, cy + bh / 2 - 19, bw, 19, T_c if i == 0 else O_c, r=0)
            st_name = st.get("name", f"State {i}") if isinstance(st, dict) else str(st)
            st_det = st.get("detail", "") if isinstance(st, dict) else ""
            txt(cx, cy + bh / 2 - 13.5, wrap(st_name, "SansB", 10, bw - 10, 1)[0], 10, "#FFFFFF", "SansB")
            if st_det:
                d_lines = wrap(st_det, "Sans", 10, bw - 10, 2)
                for j, z in enumerate(d_lines):
                    txt(cx, cy - 3 - j * 11, z, 10, N_c, "Sans")
        # Draw directed transitions with bidirectional offset and clean self-loops
        pair_set = {(tr["from"], tr["to"]) for tr in transitions}
        for tr in transitions:
            a, b = int(tr["from"]), int(tr["to"])
            lbl = str(tr.get("label") or "").strip()
            ax, ay = centers[a]
            bx, by = centers[b]
            if a == b:
                # Self-loop cleanly above node
                top_y = ay + bh / 2.0
                lx1, lx2 = ax - 24, ax + 24
                loop_y = top_y + (22 if n <= 2 else 16)
                path([(lx1, top_y), (lx1, loop_y), (lx2, loop_y), (lx2, top_y + 2)], S_c, 1.3)
                arrow_head(lx2, top_y + 1, -pi / 2, S_c, 4.5)
                if lbl:
                    txt(ax, loop_y + 6, wrap(lbl, "Sans", 10, 150, 1)[0], 10, N_c, "Sans")
            elif abs(ay - by) < 1.0:
                bidir = (b, a) in pair_set
                offset = 15.0 if (bidir and a < b) else (-15.0 if (bidir and a > b) else 0.0)
                if ax < bx:
                    sx, ex = ax + bw / 2.0, bx - bw / 2.0
                    ang = 0.0
                else:
                    sx, ex = ax - bw / 2.0, bx + bw / 2.0
                    ang = pi
                ly = ay + offset
                line(sx, ly, ex, ly, T_c if a < b else O_c, 1.4)
                arrow_head(ex, ly, ang, T_c if a < b else O_c, 5.0)
                if lbl:
                    ly_txt = ly + 7 if offset >= 0 else ly - 15
                    txt((sx + ex) / 2.0, ly_txt, wrap(lbl, "SansB", 10, abs(ex - sx) - 4, 1)[0], 10, N_c, "SansB")
            else:
                ang = atan2(by - ay, bx - ax)
                sx = ax + (bw / 2.0 if abs(cos(ang)) > 0.5 else 0) * (1 if bx > ax else -1)
                sy = ay + (bh / 2.0 if abs(sin(ang)) >= 0.5 else 0) * (1 if by > ay else -1)
                ex = bx - (bw / 2.0 if abs(cos(ang)) > 0.5 else 0) * (1 if bx > ax else -1)
                ey = by - (bh / 2.0 if abs(sin(ang)) >= 0.5 else 0) * (1 if by > ay else -1)
                line(sx, sy, ex, ey, T_c if a < b else O_c, 1.35)
                arrow_head(ex, ey, atan2(ey - sy, ex - sx), T_c if a < b else O_c, 5.0)
                if lbl:
                    txt((sx + ex) / 2.0, (sy + ey) / 2.0 + 7, wrap(lbl, "Sans", 10, 130, 1)[0], 10, N_c, "Sans")

    elif key == "compare":
        lt = items.get("leftTitle", "Approach A")
        rt = items.get("rightTitle", "Approach B")
        lp = items.get("leftPoints", [])
        rp = items.get("rightPoints", [])
        if len(lp) > 4 or len(rp) > 4:
            raise ValueError("Comparison needs at most four complete points on each side.")
        card_h = vh - 18.0
        card_y = 9.0
        hdr_h = 30.0
        body_avail = card_h - hdr_h - 14.0
        max_pts = max(len(lp), len(rp), 1)
        row_step = min(29.0, body_avail / max_pts)
        for px, pt, pts, col in [(18, lt, lp, T_c), (242, rt, rp, O_c)]:
            box(px, card_y, 200, card_h, CARD, L_c, 0.9, r=6)
            box(px, card_y + card_h - hdr_h, 200, hdr_h, col)
            hdr_lines = wrap(pt, "SansB", 10.5, 186, 2)
            base_hy = card_y + card_h - (18.5 if len(hdr_lines) == 1 else 13)
            for j, z in enumerate(hdr_lines):
                txt(px + 100, base_hy - j * 11.5, z, 10.5, "#FFFFFF", "SansB")
            yy = card_y + card_h - hdr_h - 17
            for pt_s in pts:
                dot(px + 12, yy + 3, col, 2.6)
                ls = wrap(pt_s, "Sans", 10, 172, 2)
                for j, z in enumerate(ls):
                    txt(px + 21, yy - j * 11, z, 10, N_c, "Sans", "left")
                yy -= row_step
        box(219, card_y + card_h / 2 - 9, 22, 18, F_c)
        txt(230, card_y + card_h / 2 - 3, "vs", 10, S_c, "SerB")

    else:
        raise ValueError("Unknown figure")

    c.restoreState()
