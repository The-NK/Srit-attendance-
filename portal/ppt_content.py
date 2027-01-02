"""Lossless validation and evidence checks for presentation content."""

from __future__ import annotations

import ast
import base64
import copy
import io
import math
import operator
import re
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

from PIL import Image, ImageOps

from portal import host_limits

LAYOUTS = {"title", "agenda", "content", "two_column", "diagram", "table", "chart", "image", "closing"}
_BAD_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_FILLER = re.compile(
    r"\blorem ipsum\b|\binsert (?:content|text|citation|source) here\b|"
    r"^(?:todo|tbd|placeholder|lorem|xxx|\.\.\.)$|"
    r"^(?:key engineering insight on|core aspect of|practical considerations for)\b",
    re.I,
)
_INTEGRITY = re.compile(
    r"(?im)^\s*(?:marks obtained|marks awarded|signature of (?:the )?faculty|"
    r"faculty signature|attendance\s*:)\s*"
)
URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.I)
NUMBER_RE = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?")


class SlideContentError(ValueError):
    """A safe, user-readable content or layout problem."""


def text(value: Any, field: str, limit: int = 2000, required: bool = False) -> str:
    if value is None:
        value = ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise SlideContentError(f"{field} must be text.")
    if isinstance(value, float) and not math.isfinite(value):
        raise SlideContentError(f"{field} must contain a finite value.")
    out = str(value).strip()
    if _BAD_XML.search(out):
        raise SlideContentError(f"{field} contains unsupported control characters.")
    if required and not out:
        raise SlideContentError(f"{field} is required.")
    if len(out) > limit:
        raise SlideContentError(f"{field} is too long ({len(out)} characters; maximum {limit}). Shorten it or move details to speaker notes.")
    return out


def items(value: Any, field: str, maximum: int) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise SlideContentError(f"{field} must be a list.")
    if len(value) > maximum:
        raise SlideContentError(f"{field} contains {len(value)} items; maximum is {maximum}.")
    return value


def text_list(value: Any, field: str, maximum: int = 12, limit: int = 500) -> list[str]:
    out = []
    for i, v in enumerate(items(value, field, maximum)):
        t = text(v, f"{field} item {i + 1}", limit)
        if t:
            out.append(t)
    return out


def safe_url(value: Any) -> str:
    url = text(value, "Citation URL", 1500)
    if not url:
        return ""
    try:
        p = urlsplit(url)
        valid = p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        valid = False
    if not valid or any(c.isspace() for c in url):
        raise SlideContentError("Citation URL must be a valid HTTP or HTTPS address.")
    return url


def citation(value: Any) -> dict[str, str]:
    if isinstance(value, str):
        value = {"title": value}
    if not isinstance(value, dict):
        raise SlideContentError("Each citation must contain a title.")
    title = text(value.get("title") or value.get("citation") or value.get("name"), "Citation title", 300, True)
    out = {"title": title}
    url = safe_url(value.get("url"))
    if url:
        out["url"] = url
    if value.get("id"):
        out["id"] = text(value["id"], "Citation ID", 80)
    return out


def citation_label(c: dict[str, str]) -> str:
    return c.get("title", "")


def number(value: Any, field: str = "Chart value") -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SlideContentError(f"{field} must be a number.")
    if not math.isfinite(value) or abs(value) > 1e12:
        raise SlideContentError(f"{field} must be a finite number within a reasonable range.")
    return value


_BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
_FUNCS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "log": math.log,
    "log10": math.log10, "log2": math.log2, "exp": math.exp, "abs": abs,
    "min": min, "max": max,
}


def calculate(expression: str, x: float) -> float:
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 120:
        raise SlideContentError("Chart calculation needs a short mathematical expression in x.")
    try:
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 50:
            raise ValueError("too complex")

        def ev(n):
            if isinstance(n, ast.Expression):
                return ev(n.body)
            if isinstance(n, ast.Constant) and type(n.value) in (int, float):
                return number(n.value)
            if isinstance(n, ast.Name):
                if n.id == "x":
                    return x
                if n.id == "pi":
                    return math.pi
                if n.id == "e":
                    return math.e
            if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
                v = ev(n.operand)
                return v if isinstance(n.op, ast.UAdd) else -v
            if isinstance(n, ast.BinOp):
                a, b = ev(n.left), ev(n.right)
                if isinstance(n.op, ast.Pow):
                    if abs(b) > 12 or abs(a) > 1e6:
                        raise ValueError("power too large")
                    return number(a ** b)
                fn = _BIN.get(type(n.op))
                if fn:
                    return number(fn(a, b))
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and not n.keywords:
                return number(_FUNCS[n.func.id](*[ev(a) for a in n.args]))
            raise ValueError("unsupported expression")

        result = ev(tree)
        if isinstance(result, complex):
            raise ValueError("complex")
        return round(float(number(result)), 6)
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError, RecursionError) as exc:
        raise SlideContentError("Chart calculation could not be evaluated. Use a valid finite expression in x.") from exc


def _contains_label(segment: str, label: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(label.casefold()) + r"(?!\w)", segment.casefold()))


def _numbers(segment: str) -> list[float]:
    out = []
    for m in NUMBER_RE.finditer(segment.replace("−", "-")):
        try:
            out.append(float(m.group(0).replace(",", "")))
        except ValueError:
            pass
    return out


def _evidence_supports(chart: dict[str, Any], evidence: str) -> bool:
    """Require each category and its ordered values to occur together in the evidence."""
    segments = [s.strip() for s in re.split(r"[\n;]+|(?<=[.!?])\s+(?=[A-Z])", evidence) if s.strip()]
    for i, category in enumerate(chart["categories"]):
        expected = [float(s["values"][i]) for s in chart["series"]]
        matched = False
        for seg in segments:
            if not _contains_label(seg, category):
                continue
            # Remove the category itself so digits in names (e.g. 2024) are not reused as values.
            remainder = re.sub(re.escape(category), " ", seg, count=1, flags=re.I)
            nums = _numbers(remainder)
            pos = 0
            for v in expected:
                while pos < len(nums) and not math.isclose(nums[pos], v, rel_tol=1e-9, abs_tol=1e-9):
                    pos += 1
                if pos == len(nums):
                    break
                pos += 1
            else:
                matched = True
                break
        if not matched:
            return False
    unit = chart.get("unit", "")
    if unit and unit.casefold() not in evidence.casefold():
        return False
    return True


def normalize_chart(raw: Any, evidence: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise SlideContentError("Chart slide needs chart data.")
    kind = str(raw.get("type") or "column").lower()
    if kind not in ("column", "bar", "line", "pie"):
        raise SlideContentError("Chart type must be column, bar, line, or pie.")
    categories = [text(c, "Chart category", 60, True) for c in items(raw.get("categories"), "Chart categories", 10)]
    if len(categories) < 2:
        raise SlideContentError("Chart needs at least two categories.")
    if len({c.casefold() for c in categories}) != len(categories):
        raise SlideContentError("Chart categories must be distinct.")
    basis = str(raw.get("basis") or "").lower()
    chart: dict[str, Any] = {
        "type": kind,
        "title": text(raw.get("title"), "Chart title", 100, True),
        "categories": categories,
        "unit": text(raw.get("unit"), "Chart unit", 30),
        "basis": basis,
    }
    if basis == "illustrative":
        calc = raw.get("calculation")
        if not isinstance(calc, dict):
            raise SlideContentError("Illustrative charts need a calculation that the portal can verify.")
        xs = [number(v, "Calculation input") for v in items(calc.get("x"), "Calculation inputs", 10)]
        if len(xs) != len(categories):
            raise SlideContentError("Chart calculation inputs must match the categories.")
        explanation = text(calc.get("explanation"), "Illustrative calculation explanation", 240, True)
        formulas = calc.get("formulas")
        if formulas is None:
            formulas = [{"name": calc.get("seriesName") or chart["title"], "expression": calc.get("expression")}]
        formulas = items(formulas, "Chart formulas", 3)
        if not formulas:
            raise SlideContentError("Chart calculation needs at least one formula.")
        series = []
        clean_formulas = []
        for f in formulas:
            if not isinstance(f, dict):
                raise SlideContentError("Each chart formula must be an object.")
            expr = text(f.get("expression"), "Chart expression", 120, True)
            name = text(f.get("name"), "Chart series name", 60, True)
            series.append({"name": name, "values": [calculate(expr, x) for x in xs]})
            clean_formulas.append({"name": name, "expression": expr})
        chart["calculation"] = {"x": xs, "formulas": clean_formulas, "explanation": explanation}
        chart["series"] = series
        chart["source"] = "Illustrative calculation: " + explanation
    elif basis in ("supplied", "verified"):
        series = []
        for s in items(raw.get("series"), "Chart series", 3):
            if not isinstance(s, dict):
                raise SlideContentError("Each chart series must be an object.")
            vals = [number(v) for v in items(s.get("values"), "Chart values", 10)]
            if len(vals) != len(categories):
                raise SlideContentError("Each chart series must have one value per category.")
            series.append({"name": text(s.get("name"), "Chart series name", 60, True), "values": vals})
        if not series:
            raise SlideContentError("Chart needs at least one data series.")
        chart["series"] = series
        if evidence is None:
            chart["source"] = text(raw.get("source"), "Chart source", 300, True)
        else:
            found = None
            requested = raw.get("sourceId")
            for e in evidence:
                if requested and e.get("id") != requested:
                    continue
                if _evidence_supports(chart, e.get("text", "")):
                    found = e
                    break
            if found is None:
                raise SlideContentError(
                    "Chart values are not supported by the supplied notes or retrieved sources. "
                    "Use matching category-value data, a labeled illustrative calculation, or another visual layout."
                )
            chart["basis"] = found["basis"]
            chart["source"] = text(found["source"], "Chart source", 300, True)
            chart["sourceId"] = found["id"]
    else:
        raise SlideContentError("Chart basis must be supplied, verified, or illustrative.")
    if kind == "pie":
        if len(chart["series"]) != 1:
            raise SlideContentError("Pie charts support one data series.")
        vals = chart["series"][0]["values"]
        if any(v < 0 for v in vals) or sum(vals) <= 0:
            raise SlideContentError("Pie charts need nonnegative values with a positive total.")
    return chart


def chart_caption(chart: dict[str, Any]) -> str:
    basis = chart.get("basis")
    prefix = {
        "illustrative": "Illustrative calculation",
        "supplied": "Supplied data",
        "verified": "Retrieved source",
    }.get(basis, "Data")
    source = str(chart.get("source") or "")
    if basis == "illustrative":
        calc = chart.get("calculation") or {}
        source = str(calc.get("explanation") or source.removeprefix("Illustrative calculation: "))
        formulas = ", ".join(f"{f['name']} = {f['expression']}" for f in calc.get("formulas", []))
        if formulas:
            source += f" ({formulas})"
    unit = f" · Unit: {chart['unit']}" if chart.get("unit") else ""
    return f"{prefix}{unit} — {source}"


_sanitized_images: dict[str, None] = {}


@lru_cache(maxsize=64)
def _sanitize_image(data: str) -> str:
    # Avoid recompressing an image that this process has already sanitized.
    if data in _sanitized_images:
        return data
    result = _encode_image(data)
    _sanitized_images[result] = None
    while len(_sanitized_images) > 64:
        _sanitized_images.pop(next(iter(_sanitized_images)))
    return result


@host_limits.one_decode
def _encode_image(data: str) -> str:
    m = re.fullmatch(r"data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=\r\n]+)", data)
    if not m:
        raise SlideContentError("Upload a PNG, JPEG, or WebP image.")
    if len(data) > 3_000_000:
        raise SlideContentError("Image is too large. Upload an image smaller than 2 MB.")
    try:
        raw = base64.b64decode(m.group(2), validate=True)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ("PNG", "JPEG", "WEBP"):
                raise ValueError("format")
            if im.width * im.height > 20_000_000:
                raise ValueError("dimensions")
            im.load()
            im = ImageOps.exif_transpose(im)
            rgba = im.convert("RGBA")
            clean = Image.new("RGB", rgba.size, "white")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            clean.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            clean.save(out, format="JPEG", quality=88, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")
    except SlideContentError:
        raise
    except Exception as exc:
        raise SlideContentError("The image is missing, damaged, or too large. Upload another image.") from exc


def image_bytes(image: Any) -> bytes:
    if not isinstance(image, dict) or not isinstance(image.get("data"), str) or not image["data"]:
        raise SlideContentError("Image slide needs an uploaded image.")
    clean = _sanitize_image(image["data"])
    return base64.b64decode(clean.split(",", 1)[1])


def normalize_image(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise SlideContentError("Image slide needs an uploaded image.")
    data = raw.get("data")
    if not isinstance(data, str) or not data:
        raise SlideContentError("Image slide needs an uploaded image.")
    out = {
        "data": _sanitize_image(data),
        "alt": text(raw.get("alt") or raw.get("caption"), "Image description", 200, True),
        "caption": text(raw.get("caption"), "Image caption", 180),
    }
    credit = text(raw.get("credit"), "Image credit", 180)
    if credit:
        out["credit"] = credit
    return out


def normalize_slide(
    raw: Any,
    simplicity: str = "Balanced",
    default_layout: str = "content",
    *,
    generated: bool = True,
    sources: list[dict[str, Any]] | None = None,
    evidence: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise SlideContentError("Slide must be an object.")
    lay = str(raw.get("layout") or default_layout).strip().lower()
    if lay not in LAYOUTS:
        raise SlideContentError(f"Unsupported slide layout: {lay[:40]}.")
    cap = {"Simple": 3, "Balanced": 5, "Detailed": 6}.get(simplicity, 5) if generated else 12
    bullet_limit = 220 if generated else 600
    slide: dict[str, Any] = {
        "title": text(raw.get("title"), "Slide title", 120 if generated else 240, True),
        "subtitle": text(raw.get("subtitle"), "Slide subtitle", 160 if generated else 300),
        "layout": lay,
        "bullets": text_list(raw.get("bullets"), "Bullets", cap, bullet_limit),
        "speakerNotes": text(raw.get("speakerNotes"), "Speaker notes", 2000 if generated else 6000, generated),
    }
    example = text(raw.get("example"), "Example", 220 if generated else 500)
    if example:
        slide["example"] = example

    # Preserve inactive visual content so changing layouts in the editor does not lose work.
    if lay == "two_column" or (not generated and any(k in raw for k in ("leftBullets", "rightBullets"))):
        lb = text_list(raw.get("leftBullets"), "Left column", cap, bullet_limit)
        rb = text_list(raw.get("rightBullets"), "Right column", cap, bullet_limit)
        if lay == "two_column" and not lb and not rb and len(slide["bullets"]) >= 2:
            half = (len(slide["bullets"]) + 1) // 2
            lb, rb = slide["bullets"][:half], slide["bullets"][half:]
        if lay == "two_column" and (not lb or not rb):
            raise SlideContentError("Two-column slides need content in both columns.")
        slide["leftBullets"] = lb
        slide["rightBullets"] = rb
        slide["leftHeading"] = text(raw.get("leftHeading"), "Left heading", 60 if generated else 100,
                                    required=generated and lay == "two_column")
        slide["rightHeading"] = text(raw.get("rightHeading"), "Right heading", 60 if generated else 100,
                                     required=generated and lay == "two_column")

    if lay == "table" or (not generated and raw.get("table")):
        tbl = raw.get("table")
        if not isinstance(tbl, dict):
            raise SlideContentError("Table slide needs a table.")
        headers = [text(h, "Table header", 60 if generated else 120, True)
                   for h in items(tbl.get("headers"), "Table headers", 5)]
        rows = []
        for r in items(tbl.get("rows"), "Table rows", 6 if generated else 8):
            if not isinstance(r, list) or len(r) != len(headers):
                raise SlideContentError("Every table row must have the same number of cells as the header.")
            rows.append([text(c, "Table cell", 160 if generated else 300) for c in r])
        if not headers or not rows:
            raise SlideContentError("Table needs headers and at least one row.")
        slide["table"] = {"headers": headers, "rows": rows}

    if lay == "diagram" or (not generated and raw.get("diagram")):
        d = raw.get("diagram")
        if not isinstance(d, dict):
            raise SlideContentError("Diagram slide needs a diagram.")
        dtype = str(d.get("type") or "flow").lower()
        if dtype not in ("flow", "hierarchy", "blocks", "cycle", "timeline"):
            raise SlideContentError("Diagram type must be flow, hierarchy, blocks, cycle, or timeline.")
        nodes = []
        ids = set()
        for i, n in enumerate(items(d.get("nodes"), "Diagram nodes", 6 if generated else 10)):
            if isinstance(n, str):
                n = {"label": n}
            if not isinstance(n, dict):
                raise SlideContentError("Each diagram node must have a label.")
            nid = text(n.get("id") or f"n{i + 1}", "Diagram node ID", 80, True)
            if nid in ids:
                raise SlideContentError("Diagram node IDs must be distinct.")
            ids.add(nid)
            nodes.append({
                "id": nid,
                "label": text(n.get("label"), "Diagram label", 60 if generated else 120, True),
                "sublabel": text(n.get("sublabel"), "Diagram description", 100 if generated else 180),
            })
        if len(nodes) < 2:
            raise SlideContentError("Diagram needs at least two labeled nodes.")
        diagram = {"type": dtype, "title": text(d.get("title"), "Diagram title", 100), "nodes": nodes}
        if d.get("edges"):
            edges = []
            seen = set()
            for e in items(d.get("edges"), "Diagram edges", 12):
                if not isinstance(e, dict):
                    raise SlideContentError("Each diagram connection must be an object.")
                a, b = str(e.get("from", "")), str(e.get("to", ""))
                if a not in ids or b not in ids or a == b or (a, b) in seen:
                    raise SlideContentError("Diagram connections must join distinct existing nodes without duplicates.")
                seen.add((a, b))
                edge = {"from": a, "to": b}
                if e.get("label"):
                    edge["label"] = text(e["label"], "Diagram connection label", 40)
                edges.append(edge)
            diagram["edges"] = edges
        slide["diagram"] = diagram

    if lay == "chart" or (not generated and raw.get("chart")):
        slide["chart"] = normalize_chart(raw.get("chart"), (evidence or []) if generated else None)

    if lay == "image" or (not generated and raw.get("image")):
        slide["image"] = normalize_image(raw.get("image"))

    cites = raw.get("citations")
    if cites is None:
        cites = raw.get("citedSourceIds")
    resolved = []
    for c in items(cites, "Citations", 4 if generated else 8):
        if sources is not None:
            key = c.get("id") if isinstance(c, dict) else c
            match = next((s for s in sources if s["id"] == key), None)
            if match is None and isinstance(c, dict):
                match = next((s for s in sources if s.get("title") == c.get("title")
                              and s.get("url", "") == c.get("url", "")), None)
            if match is None:
                raise SlideContentError("Citation does not match a supplied or retrieved source. Use only the provided source IDs.")
            resolved_c = citation(match)
        else:
            if not isinstance(c, (str, dict)):
                raise SlideContentError("Invalid citation.")
            resolved_c = citation(c)
        if resolved_c not in resolved:
            resolved.append(resolved_c)
    if resolved:
        slide["citations"] = resolved

    if lay in ("agenda", "content", "closing") and not slide["bullets"] and not example:
        raise SlideContentError("This slide needs bullet points or an example.")

    if generated:
        def walk(v):
            if isinstance(v, str):
                if _FILLER.search(v):
                    raise SlideContentError("Slide contains placeholder or generic filler text.")
                if _INTEGRITY.search(v):
                    raise SlideContentError("Remove attendance, awarded marks, and faculty signatures from the slide.")
            elif isinstance(v, list):
                for x in v:
                    walk(x)
            elif isinstance(v, dict):
                for k, x in v.items():
                    if k != "data":
                        walk(x)
        walk(slide)
        if sources is not None:
            allowed = {s.get("url") for s in sources if s.get("url")}
            visible = copy.deepcopy(slide)
            visible.pop("image", None)
            visible.pop("citations", None)

            def check_urls(v):
                if isinstance(v, str):
                    for u in URL_RE.findall(v):
                        u = u.rstrip(".,;")
                        if u not in allowed:
                            raise SlideContentError("Slide contains a URL that was not supplied or retrieved.")
                elif isinstance(v, list):
                    for x in v:
                        check_urls(x)
                elif isinstance(v, dict):
                    for x in v.values():
                        check_urls(x)
            check_urls(visible)
    return slide


def collect_sources(notes: str = "", seminar: dict[str, Any] | None = None,
                    references: Any = None) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []

    def add(c: Any):
        try:
            if isinstance(c, str):
                c = c.strip()
                urls = URL_RE.findall(c)
                if urls and c == urls[0]:
                    c = {"title": urlsplit(c).hostname or c, "url": c}
                elif urls:
                    c = {"title": c, "url": urls[0].rstrip(".,;")}
            obj = citation(c)
        except SlideContentError:
            return
        obj.pop("id", None)
        if any((obj.get("url") and obj.get("url") == s.get("url")) or
               (not obj.get("url") and obj["title"] == s["title"]) for s in sources):
            return
        if len(sources) < 16:
            sources.append({"id": f"src_{len(sources) + 1}", **obj})

    if isinstance(references, list):
        for r in references:
            add(r)
    for line in (notes or "").splitlines():
        m = re.match(r"\s*(?:source|reference|citation)\s*:\s*(.+)", line, re.I)
        if m:
            add(m.group(1))
        else:
            for u in URL_RE.findall(line):
                add(u.rstrip(".,;"))
    return sources
