import asyncio
import http.cookiejar
import os
import re
import ssl
import struct
import time
import urllib.parse
import urllib.request
import zlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel

app = FastAPI(title="SRIT Attendance Tracker API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
LOGIN_URL = os.getenv(
    "SRIT_ECAP_URL",
    "https://webprosindia.com/srit/default.aspx?ReturnUrl=%2fsrit%2f",
)
PORTAL_BASE = "https://webprosindia.com/srit"
PORTAL_USER = os.getenv("ECAP_PORTAL_USER", "895")
PORTAL_PASS = os.getenv("ECAP_PORTAL_PASS", "srit1234")
APP_VERSION = "6.0-http-turbo"

CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "900"))  # 15 minutes
SESSION_MAX_AGE_SECONDS = int(os.getenv("SESSION_MAX_AGE_SECONDS", "1200"))  # 20 minutes


class AttendanceRequest(BaseModel):
    rollNumber: Optional[str] = None
    roll_number: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    force: Optional[bool] = False


# ---------------------------------------------------------------------------
# Stdlib PNG Icon Generator (192x192 & 512x512 for PWA / Google Play Store)
# ---------------------------------------------------------------------------
def _build_png_icon(size: int) -> bytes:
    width = height = size
    cx = cy = size / 2.0
    radius = size * 0.22
    half = size * 0.44

    glyph_4 = ["10010", "10010", "10010", "11111", "00010", "00010", "00010"]
    glyph_g = ["01110", "10001", "10000", "10111", "10001", "10001", "01110"]

    scale = max(2, int(size * 0.052))
    glyph_w = 5 * scale
    glyph_h = 7 * scale
    gap = scale * 2
    total_w = glyph_w * 2 + gap
    start_x = int((size - total_w) / 2)
    start_y = int((size - glyph_h) / 2)

    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)
        dy = max(0.0, abs(y - cy) - (half - radius))
        for x in range(width):
            dx = max(0.0, abs(x - cx) - (half - radius))
            if (dx * dx + dy * dy) ** 0.5 > radius:
                raw_rows.extend((0, 0, 0, 0))
                continue

            t = y / max(1, height - 1)
            r = int(79 * (1 - t) + 49 * t)
            g = int(70 * (1 - t) + 46 * t)
            b = int(229 * (1 - t) + 129 * t)

            in_text = False
            if start_y <= y < start_y + glyph_h:
                gy = (y - start_y) // scale
                if start_x <= x < start_x + glyph_w:
                    gx = (x - start_x) // scale
                    if glyph_4[gy][gx] == "1":
                        in_text = True
                elif start_x + glyph_w + gap <= x < start_x + total_w:
                    gx = (x - (start_x + glyph_w + gap)) // scale
                    if glyph_g[gy][gx] == "1":
                        in_text = True

            if in_text:
                raw_rows.extend((255, 255, 255, 255))
            else:
                raw_rows.extend((r, g, b, 255))

    def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
        chunk = chunk_type + data
        return struct.pack("!I", len(data)) + chunk + struct.pack("!I", zlib.crc32(chunk) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IDAT", idat) + png_chunk(b"IEND", b"")


ICON_192_BYTES = _build_png_icon(192)
ICON_512_BYTES = _build_png_icon(512)


# ---------------------------------------------------------------------------
# Fast Stdlib HTML Form, Link & Leaf-Table Parsers (Zero External Dependencies)
# ---------------------------------------------------------------------------
class AspNetFormParser(HTMLParser):
    """Extracts form action, inputs, selects, links, and frames from ASP.NET WebForms HTML."""

    def __init__(self):
        super().__init__()
        self.form_action = ""
        self.inputs: list[dict] = []
        self.selects: dict[str, str] = {}
        self._cur_select: Optional[str] = None
        self._cur_select_first: Optional[str] = None
        self._cur_select_selected: Optional[str] = None
        self.links: list[dict] = []
        self._cur_link: Optional[dict] = None
        self.frames: list[str] = []
        self._text_parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]):
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}

        if t in ("script", "style"):
            self._skip_depth += 1
            return

        if t == "form" and not self.form_action:
            self.form_action = attr_map.get("action", "")
        elif t == "input":
            self.inputs.append(
                {
                    "type": attr_map.get("type", "text").lower(),
                    "name": attr_map.get("name", ""),
                    "id": attr_map.get("id", ""),
                    "value": attr_map.get("value", ""),
                    "onclick": attr_map.get("onclick", ""),
                }
            )
        elif t == "button":
            self.inputs.append(
                {
                    "type": attr_map.get("type", "submit").lower(),
                    "name": attr_map.get("name", ""),
                    "id": attr_map.get("id", ""),
                    "value": attr_map.get("value", ""),
                    "onclick": attr_map.get("onclick", ""),
                }
            )
        elif t == "select":
            name = attr_map.get("name", "")
            if name:
                self._cur_select = name
                self._cur_select_first = None
                self._cur_select_selected = None
        elif t == "option" and self._cur_select:
            val = attr_map.get("value", "")
            if self._cur_select_first is None:
                self._cur_select_first = val
            if "selected" in attr_map:
                self._cur_select_selected = val
        elif t == "a":
            self._cur_link = {
                "href": attr_map.get("href", ""),
                "onclick": attr_map.get("onclick", ""),
                "text": "",
            }
        elif t in ("frame", "iframe"):
            src = attr_map.get("src", "")
            if src:
                self.frames.append(src)

    def handle_endtag(self, tag: str):
        t = tag.lower()
        if t in ("script", "style") and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t == "select" and self._cur_select:
            chosen = self._cur_select_selected if self._cur_select_selected is not None else (self._cur_select_first or "")
            self.selects[self._cur_select] = chosen
            self._cur_select = None
        elif t == "a" and self._cur_link is not None:
            self._cur_link["text"] = re.sub(r"\s+", " ", self._cur_link["text"]).strip()
            self.links.append(self._cur_link)
            self._cur_link = None

    def handle_data(self, data: str):
        if self._skip_depth > 0:
            return
        if self._cur_link is not None:
            self._cur_link["text"] += data
        self._text_parts.append(data)

    @property
    def plain_text(self) -> str:
        return " ".join(self._text_parts)


class LeafTableParser(HTMLParser):
    """Extracts ONLY leaf HTML tables (ignoring outer layout wrapper tables)."""

    def __init__(self):
        super().__init__()
        self.leaf_tables: list[list[list[str]]] = []
        self._stack: list[dict] = []
        self._in_cell = False
        self._cell_buf: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]):
        t = tag.lower()
        if t in ("script", "style"):
            self._skip_depth += 1
            return
        if t == "table":
            if self._stack:
                self._stack[-1]["has_nested"] = True
            self._stack.append({"has_nested": False, "rows": [], "cur_row": None})
        elif t == "tr" and self._stack:
            self._stack[-1]["cur_row"] = []
        elif t in ("td", "th") and self._stack and self._stack[-1]["cur_row"] is not None:
            self._in_cell = True
            self._cell_buf = []

    def handle_endtag(self, tag: str):
        t = tag.lower()
        if t in ("script", "style") and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t in ("td", "th") and self._in_cell:
            self._in_cell = False
            if self._stack and self._stack[-1]["cur_row"] is not None:
                cell_txt = re.sub(r"\s+", " ", "".join(self._cell_buf)).strip()
                self._stack[-1]["cur_row"].append(cell_txt)
        elif t == "tr" and self._stack:
            top = self._stack[-1]
            if top["cur_row"]:
                top["rows"].append(top["cur_row"])
            top["cur_row"] = None
        elif t == "table" and self._stack:
            finished = self._stack.pop()
            if not finished["has_nested"] and len(finished["rows"]) >= 2:
                self.leaf_tables.append(finished["rows"])

    def handle_data(self, data: str):
        if self._skip_depth > 0:
            return
        if self._in_cell:
            self._cell_buf.append(data)


def parse_ecap_table(text_body: str, rows: list[list[str]], fallback_roll: str) -> dict:
    """Strict header-aware parser for SRIT ECAP attendance tables."""
    def extract(pattern: str, default: str = "") -> str:
        m = re.search(pattern, text_body, re.IGNORECASE)
        return re.sub(r"\s+", " ", m.group(1)).strip() if m else default

    roll = extract(
        r"(?:Roll\s*No\.?|H\.?T\.?\s*No\.?|Regd\.?\s*No\.?)\s*[:\-]\s*([A-Z0-9]+)",
        fallback_roll,
    ).upper()
    name = extract(
        r"(?:Student\s*)?Name\s*[:\-]\s*([A-Za-z][A-Za-z.\s]{1,50}?)(?:\s+(?:Course|Roll\s*No|Father|Branch|Semester|Gender|DOB)\s*[:\-]|[\n\r]|$)",
        "",
    )
    course = extract(
        r"Course\s*[:\-]\s*([^\n\r]{2,30}?)(?:\s+(?:Semester|Branch|Year)\s*[:\-]|$)",
        "B.Tech",
    )
    semester = extract(
        r"(?:Semester|Year\s*/\s*Sem)\s*[:\-]\s*([^\n\r]{2,25}?)(?:\s+(?:Branch|Section|Course)\s*[:\-]|$)",
        "",
    )
    branch = extract(
        r"Branch\s*[:\-]\s*([^\n\r]{2,60}?)(?:\s+(?:Sl\.?\s*No|Section|Semester|$))",
        "B.Tech",
    )

    subj_idx, held_idx, att_idx = None, None, None
    header_row_idx = -1

    for r_idx, cells in enumerate(rows[:5]):
        if len(cells) < 3:
            continue
        low = [re.sub(r"\s+", " ", c).strip().lower() for c in cells]
        if any(len(c) > 40 for c in low):
            continue

        s_i = h_i = a_i = None
        for i, c in enumerate(low):
            if ("subject" in c or "course" in c or "paper" in c) and not ("held" in c or "attend" in c):
                if s_i is None or "name" in c:
                    s_i = i
            elif ("held" in c or "conduct" in c or c in ("total", "tot", "classes held")) and "attend" not in c:
                if h_i is None:
                    h_i = i
            elif "attend" in c or "present" in c or c in ("att", "classes attended"):
                if a_i is None:
                    a_i = i

        if s_i is not None and h_i is not None and a_i is not None and len({s_i, h_i, a_i}) == 3:
            subj_idx, held_idx, att_idx = s_i, h_i, a_i
            header_row_idx = r_idx
            break

    subjects = []
    start_row = header_row_idx + 1 if header_row_idx >= 0 else 0

    for cells in rows[start_row:]:
        if len(cells) < 3:
            continue
        cleaned_cells = [re.sub(r"\s+", " ", c).strip() for c in cells]
        joined_upper = " ".join(cleaned_cells).upper()

        if (
            cleaned_cells[0].upper().startswith("TOTAL")
            or (len(cleaned_cells) > 1 and cleaned_cells[1].upper().startswith("TOTAL"))
            or "GRAND TOTAL" in joined_upper
        ):
            continue
        if any(h in cleaned_cells[0].lower() for h in ("sl.no", "s.no", "sno", "subject")):
            continue

        subj_name = ""
        held_str = ""
        att_str = ""

        if subj_idx is not None and held_idx is not None and att_idx is not None:
            if max(subj_idx, held_idx, att_idx) < len(cleaned_cells):
                subj_name = cleaned_cells[subj_idx]
                held_str = cleaned_cells[held_idx]
                att_str = cleaned_cells[att_idx]
        else:
            if len(cleaned_cells) >= 4 and cleaned_cells[0].isdigit():
                subj_name = cleaned_cells[1]
                held_str = cleaned_cells[2]
                att_str = cleaned_cells[3]
            elif len(cleaned_cells) >= 3:
                subj_name = cleaned_cells[0]
                held_str = cleaned_cells[1]
                att_str = cleaned_cells[2]

        if not subj_name or subj_name.isdigit() or "TOTAL" in subj_name.upper():
            continue
        if not re.search(r"\d", held_str) or not re.search(r"\d", att_str):
            continue

        try:
            held = int(float(re.sub(r"[^\d.]", "", held_str)))
            attended = int(float(re.sub(r"[^\d.]", "", att_str)))
        except ValueError:
            continue

        if attended > held and held > 0:
            continue

        is_lab = bool(re.search(r"\b(LAB|PRACTICAL|WORKSHOP)\b", subj_name, re.I))
        pct = round((attended / held) * 100, 2) if held > 0 else 0.0
        subjects.append(
            {
                "name": subj_name,
                "held": held,
                "total": held,
                "attended": attended,
                "present": attended,
                "percentage": pct,
                "weight": 3 if is_lab else 1,
                "isLab": is_lab,
            }
        )

    return {
        "rollNumber": roll or fallback_roll,
        "name": name or roll or fallback_roll,
        "course": course or "B.Tech",
        "semester": semester,
        "branch": branch or "B.Tech",
        "subjects": subjects,
    }


def extract_best_attendance_from_html(html_text: str, roll: str) -> Optional[dict]:
    tp = LeafTableParser()
    tp.feed(html_text)
    fp = AspNetFormParser()
    fp.feed(html_text)
    plain = fp.plain_text

    best_data = None
    best_count = 0
    for rows in tp.leaf_tables:
        head_text = " ".join(" ".join(r) for r in rows[:3]).lower()
        if (
            ("subject" in head_text or "course" in head_text)
            and ("held" in head_text or "conduct" in head_text or "total" in head_text)
            and ("attend" in head_text or "present" in head_text)
        ):
            parsed = parse_ecap_table(plain, rows, roll)
            if len(parsed["subjects"]) > best_count:
                best_count = len(parsed["subjects"])
                best_data = parsed
    return best_data


# ---------------------------------------------------------------------------
# Stdlib Cookie-Jar HTTP Client (Zero Extra Dependencies, ~0.4-0.9s Lookups)
# ---------------------------------------------------------------------------
class StdlibHttpSession:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        ctx = ssl.create_default_context()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=ctx),
        )
        self.default_headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

    def get(self, url: str, timeout: float = 10.0) -> tuple[int, str, str]:
        req = urllib.request.Request(url, headers=self.default_headers, method="GET")
        with self.opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.getcode(), resp.geturl(), raw.decode(charset, errors="replace")

    def post(self, url: str, data: dict[str, str], referer: str = "", timeout: float = 10.0) -> tuple[int, str, str]:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        headers = {
            **self.default_headers,
            "Content-Type": "application/x-www-form-urlencoded",
        }
        if referer:
            headers["Referer"] = referer
        req = urllib.request.Request(url, data=encoded, headers=headers, method="POST")
        with self.opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.getcode(), resp.geturl(), raw.decode(charset, errors="replace")

    def set_cookie(self, name: str, value: str, domain: str = "webprosindia.com", path: str = "/"):
        c = http.cookiejar.Cookie(
            version=0,
            name=name,
            value=value,
            port=None,
            port_specified=False,
            domain=domain.lstrip("."),
            domain_specified=True,
            domain_initial_dot=domain.startswith("."),
            path=path,
            path_specified=True,
            secure=True,
            expires=None,
            discard=True,
            comment=None,
            comment_url=None,
            rest={},
            rfc2109=False,
        )
        self.jar.set_cookie(c)


class FastPortalEngine:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.http: Optional[StdlibHttpSession] = None
        self.logged_in_at: float = 0.0
        self.profile_url: str = ""
        self.cached_form_html: str = ""
        self.cached_form_url: str = ""
        self.auth_mode: str = "uninitialized"
        self.cache: dict[str, tuple[float, dict]] = {}
        self._warm_task: Optional[asyncio.Task] = None

    def get_cached(self, roll: str) -> Optional[dict]:
        item = self.cache.get(roll)
        if not item:
            return None
        ts, data = item
        if time.time() - ts < CACHE_TTL_SECONDS:
            return data
        self.cache.pop(roll, None)
        return None

    def set_cached(self, roll: str, data: dict):
        if len(self.cache) > 400:
            oldest = min(self.cache, key=lambda k: self.cache[k][0])
            self.cache.pop(oldest, None)
        self.cache[roll] = (time.time(), data)

    def reset_session(self):
        self.http = None
        self.logged_in_at = 0.0
        self.cached_form_html = ""
        self.cached_form_url = ""

    def _sync_direct_http_login(self, sess: StdlibHttpSession) -> bool:
        _, resp_url, html = sess.get(LOGIN_URL, timeout=10.0)
        fp = AspNetFormParser()
        fp.feed(html)

        pw_inputs = [x for x in fp.inputs if x["type"] == "password" and x["name"]]
        txt_inputs = [x for x in fp.inputs if x["type"] in ("text", "") and x["name"]]
        if not pw_inputs or not txt_inputs:
            return False

        user_field = next(
            (x["name"] for x in txt_inputs if "id1" in x["id"].lower() or "id1" in x["name"].lower()),
            txt_inputs[0]["name"],
        )
        pass_field = next(
            (x["name"] for x in pw_inputs if "pwd1" in x["id"].lower() or "pwd1" in x["name"].lower()),
            pw_inputs[0]["name"],
        )

        form_data: dict[str, str] = {}
        for inp in fp.inputs:
            if inp["type"] == "hidden" and inp["name"]:
                form_data[inp["name"]] = inp["value"]
        form_data.update(fp.selects)
        form_data[user_field] = PORTAL_USER
        form_data[pass_field] = PORTAL_PASS

        btn = next(
            (
                x for x in fp.inputs
                if x["type"] in ("image", "submit")
                and x["name"]
                and ("1" in x["name"] or "1" in x["id"] or "login" in x["name"].lower())
            ),
            next((x for x in fp.inputs if x["type"] in ("image", "submit") and x["name"]), None),
        )
        if btn:
            if btn["type"] == "image":
                form_data[f"{btn['name']}.x"] = "12"
                form_data[f"{btn['name']}.y"] = "12"
            else:
                form_data[btn["name"]] = btn["value"] or "Login"

        action_url = urljoin(resp_url, fp.form_action) if fp.form_action else resp_url
        _, post_url, post_html = sess.post(action_url, form_data, referer=resp_url, timeout=10.0)

        if "default.aspx" not in post_url.lower() and "txtpwd1" not in post_html.lower():
            self.auth_mode = "pure-http"
            return True
        return False

    async def _bootstrap_cookies_via_playwright(self, sess: StdlibHttpSession) -> bool:
        """Fallback: if default.aspx uses client-side JS on login, log in via Chromium once, copy cookies, and exit."""
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
            )
            try:
                context = await browser.new_context()
                page = await context.new_page()
                await page.route(
                    "**/*",
                    lambda r: r.abort() if r.request.resource_type in {"media", "font", "stylesheet"} else r.continue_(),
                )
                await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=20000)
                await page.wait_for_selector("input[type='password']", timeout=8000)

                if await page.locator("#txtId1").count() > 0:
                    await page.fill("#txtId1", PORTAL_USER)
                    await page.fill("#txtPwd1", PORTAL_PASS)
                    if await page.locator("#imgBtn1").count() > 0:
                        await page.click("#imgBtn1")
                    else:
                        await page.press("#txtPwd1", "Enter")
                else:
                    await page.locator("input[type='text']:visible").first.fill(PORTAL_USER)
                    await page.locator("input[type='password']:visible").first.fill(PORTAL_PASS)
                    await page.locator("input[type='password']:visible").first.press("Enter")

                await page.wait_for_url(lambda u: "default.aspx" not in u.lower(), timeout=12000)
                cookies = await context.cookies()
                for c in cookies:
                    sess.set_cookie(c["name"], c["value"], domain=c.get("domain", "webprosindia.com"), path=c.get("path", "/"))
                self.auth_mode = "cookie-bridge"
                return True
            finally:
                await browser.close()

    def _sync_discover_student_profile_page(self, sess: StdlibHttpSession) -> tuple[str, str]:
        candidates = []
        if self.profile_url:
            candidates.append(self.profile_url)

        candidates.extend(
            [
                f"{PORTAL_BASE}/Academics/StudentProfile.aspx",
                f"{PORTAL_BASE}/Academics/StudProfile.aspx",
                f"{PORTAL_BASE}/Academics/Student_Profile.aspx",
                f"{PORTAL_BASE}/Academics/StudentPerformance.aspx",
                f"{PORTAL_BASE}/Academics/StudentPerformancePresent.aspx",
            ]
        )

        try:
            _, main_url, main_html = sess.get(f"{PORTAL_BASE}/main.aspx", timeout=8.0)
            mfp = AspNetFormParser()
            mfp.feed(main_html)
            for fsrc in mfp.frames:
                f_url = urljoin(main_url, fsrc)
                try:
                    _, fr_url, fr_html = sess.get(f_url, timeout=6.0)
                    ffp = AspNetFormParser()
                    ffp.feed(fr_html)
                    for lnk in ffp.links:
                        combo = f"{lnk['text']} {lnk['href']} {lnk['onclick']}".lower()
                        if ("student profile" in combo or "studentprofile" in combo or "studentperformance" in combo) and "past" not in combo:
                            if lnk["href"] and not lnk["href"].lower().startswith("javascript:"):
                                u = urljoin(fr_url, lnk["href"])
                                if u not in candidates:
                                    candidates.insert(0, u)
                            m = re.search(r"['\"]([^'\"]*\.aspx[^'\"]*)['\"]", lnk["href"] + " " + lnk["onclick"], re.I)
                            if m:
                                u = urljoin(fr_url, m.group(1))
                                if u not in candidates:
                                    candidates.insert(0, u)
                except Exception:
                    continue
        except Exception:
            pass

        seen = set()
        for url in candidates:
            if url in seen:
                continue
            seen.add(url)
            try:
                code, final_url, html = sess.get(url, timeout=8.0)
                if code != 200 or "default.aspx" in final_url.lower():
                    continue
                fp = AspNetFormParser()
                fp.feed(html)
                has_roll = any(
                    x["type"] in ("text", "") and any(k in (x["id"] + x["name"]).lower() for k in ("roll", "htno", "reg", "txt"))
                    for x in fp.inputs
                )
                has_show = any(
                    any(k in (x["value"] + x["id"] + x["name"]).lower() for k in ("show", "search", "go"))
                    for x in fp.inputs
                )
                if has_roll and has_show:
                    self.profile_url = final_url
                    return final_url, html
            except Exception:
                continue

        return "", ""

    async def _ensure_ready(self):
        if (
            self.http
            and self.cached_form_html
            and (time.time() - self.logged_in_at) < SESSION_MAX_AGE_SECONDS
        ):
            return

        self.reset_session()
        sess = StdlibHttpSession()

        ok = False
        try:
            ok = await asyncio.to_thread(self._sync_direct_http_login, sess)
        except Exception:
            ok = False

        if not ok:
            try:
                ok = await self._bootstrap_cookies_via_playwright(sess)
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"Portal authentication failed: {str(exc)}")

        if not ok:
            raise HTTPException(status_code=502, detail="Could not authenticate with SRIT portal.")

        purl, form_html = await asyncio.to_thread(self._sync_discover_student_profile_page, sess)
        if not purl or not form_html:
            raise HTTPException(status_code=502, detail="Authenticated with SRIT portal, but Student Profile page was not found.")

        self.http = sess
        self.logged_in_at = time.time()
        self.cached_form_url = purl
        self.cached_form_html = form_html

    def trigger_background_warm(self):
        if self._warm_task and not self._warm_task.done():
            return

        async def _warm():
            if self.lock.locked():
                return
            async with self.lock:
                try:
                    await self._ensure_ready()
                except Exception:
                    pass

        self._warm_task = asyncio.create_task(_warm())

    def _build_show_post_payload(self, form_html: str, roll: str) -> tuple[str, dict[str, str]]:
        fp = AspNetFormParser()
        fp.feed(form_html)

        payload: dict[str, str] = {}
        for inp in fp.inputs:
            if inp["type"] == "hidden" and inp["name"]:
                payload[inp["name"]] = inp["value"]
        payload.update(fp.selects)

        txt_inputs = [x for x in fp.inputs if x["type"] in ("text", "") and x["name"]]
        roll_input = next(
            (x for x in txt_inputs if any(k in (x["id"] + x["name"]).lower() for k in ("roll", "htno", "reg"))),
            txt_inputs[0] if txt_inputs else None,
        )
        if not roll_input:
            raise HTTPException(status_code=502, detail="Roll Number input field not found on Student Profile form.")
        payload[roll_input["name"]] = roll

        btn_inputs = [
            x for x in fp.inputs
            if x["type"] in ("submit", "image", "button")
            and x["name"]
            and any(k in (x["value"] + x["id"] + x["name"]).lower() for k in ("show", "search", "go"))
        ]
        if btn_inputs:
            b = btn_inputs[0]
            if b["type"] == "image":
                payload[f"{b['name']}.x"] = "10"
                payload[f"{b['name']}.y"] = "10"
            else:
                payload[b["name"]] = b["value"] or "Show"
        else:
            for lnk in fp.links:
                if "show" in lnk["text"].lower():
                    m = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", lnk["href"] + " " + lnk["onclick"])
                    if m:
                        payload["__EVENTTARGET"] = m.group(1)
                        payload["__EVENTARGUMENT"] = m.group(2)
                        break

        action_url = urljoin(self.cached_form_url, fp.form_action) if fp.form_action else self.cached_form_url
        return action_url, payload

    async def lookup_roll(self, roll: str, force: bool = False) -> dict:
        t0 = time.perf_counter()
        if not force:
            cached = self.get_cached(roll)
            if cached:
                return {**cached, "cached": True, "elapsedMs": int((time.perf_counter() - t0) * 1000)}

        async with self.lock:
            if not force:
                cached = self.get_cached(roll)
                if cached:
                    return {**cached, "cached": True, "elapsedMs": int((time.perf_counter() - t0) * 1000)}

            for attempt in range(2):
                try:
                    await self._ensure_ready()
                    action_url, payload = self._build_show_post_payload(self.cached_form_html, roll)
                    _, resp_url, html_out = await asyncio.to_thread(
                        self.http.post, action_url, payload, self.cached_form_url, 10.0
                    )

                    if "default.aspx" in resp_url.lower() or "txtpwd1" in html_out.lower():
                        self.reset_session()
                        if attempt == 0:
                            continue
                        raise HTTPException(status_code=502, detail="SRIT portal session expired. Please try again.")

                    data = extract_best_attendance_from_html(html_out, roll)

                    if not data or not data["subjects"]:
                        fp2 = AspNetFormParser()
                        fp2.feed(html_out)
                        for lnk in fp2.links:
                            ltxt = lnk["text"].lower()
                            if ("performance" in ltxt and "past" not in ltxt) or "attendance" in ltxt:
                                m = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", lnk["href"] + " " + lnk["onclick"])
                                if m:
                                    p2: dict[str, str] = {}
                                    for inp in fp2.inputs:
                                        if inp["type"] == "hidden" and inp["name"]:
                                            p2[inp["name"]] = inp["value"]
                                    p2.update(fp2.selects)
                                    p2["__EVENTTARGET"] = m.group(1)
                                    p2["__EVENTARGUMENT"] = m.group(2)
                                    _, resp_url, html_out = await asyncio.to_thread(
                                        self.http.post, action_url, p2, resp_url, 10.0
                                    )
                                    data = extract_best_attendance_from_html(html_out, roll)
                                    break

                    if not data or not data["subjects"]:
                        if re.search(r"no\s+records?\s+found|invalid\s+roll|not\s+found", html_out, re.I):
                            raise HTTPException(
                                status_code=404,
                                detail=f"No attendance record found for Roll Number {roll}. Please check the Roll Number.",
                            )
                        if attempt == 0:
                            self.reset_session()
                            continue
                        raise HTTPException(
                            status_code=404,
                            detail=f"Attendance table was not found for Roll Number {roll}. Verify the Roll Number and try again.",
                        )

                    if "txtpwd1" not in html_out.lower():
                        self.cached_form_html = html_out
                        self.cached_form_url = resp_url

                    self.set_cached(roll, data)
                    elapsed_ms = int((time.perf_counter() - t0) * 1000)
                    return {**data, "cached": False, "elapsedMs": elapsed_ms, "mode": self.auth_mode}

                except HTTPException:
                    raise
                except Exception as exc:
                    self.reset_session()
                    if attempt == 1:
                        raise HTTPException(status_code=500, detail=f"Sync error: {str(exc)}")

            raise HTTPException(status_code=502, detail="Could not reach SRIT portal. Please try again.")


engine = FastPortalEngine()


@app.on_event("startup")
async def startup_event():
    engine.trigger_background_warm()


@app.get("/")
def serve_frontend():
    engine.trigger_background_warm()
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path, headers={"Cache-Control": "no-cache"})
    return {"status": "ok", "message": "SRIT Attendance Tracker API is running."}


@app.get("/manifest.json")
def serve_manifest():
    manifest = {
        "id": "/",
        "name": "B.Tech Attendance Tracker — SRIT Edition",
        "short_name": "SRIT Attendance",
        "description": "Fast B.Tech attendance calculator, safe-skip planner, and live subject-wise tracker for SRIT students.",
        "start_url": "/",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#0f172a",
        "theme_color": "#4338ca",
        "categories": ["education", "productivity"],
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }
    return JSONResponse(content=manifest, media_type="application/manifest+json")


@app.get("/sw.js")
def serve_service_worker():
    sw_code = """const CACHE_NAME = 'srit-att-pwa-v6';
const SHELL_ASSETS = ['/', '/manifest.json', '/icon-192.png', '/icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.pathname.startsWith('/api/')) {
    return;
  }
  event.respondWith(
    caches.match(event.request).then((cached) => {
      const networkFetch = fetch(event.request)
        .then((res) => {
          if (res && res.status === 200) {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
          }
          return res;
        })
        .catch(() => cached);
      return cached || networkFetch;
    })
  );
});
"""
    return Response(content=sw_code, media_type="application/javascript")


@app.get("/icon-192.png")
def serve_icon_192():
    return Response(content=ICON_192_BYTES, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/icon-512.png")
def serve_icon_512():
    return Response(content=ICON_512_BYTES, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/privacy", response_class=HTMLResponse)
def serve_privacy_policy():
    html = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Privacy Policy — B.Tech Attendance Tracker (SRIT Edition)</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; max-width: 720px; margin: 0 auto; padding: 24px 18px; line-height: 1.6; color: #1e293b; background: #f8fafc; }
    .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 24px; }
    h1 { font-size: 1.4rem; margin-top: 0; color: #312e81; }
    h2 { font-size: 1.05rem; margin-top: 1.4rem; color: #0f172a; }
    p, li { font-size: 0.95rem; color: #334155; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Privacy Policy — B.Tech Attendance Tracker (SRIT Edition)</h1>
    <p><strong>Effective Date:</strong> December 2026</p>
    <p>This application is an unofficial student productivity utility designed to help B.Tech students calculate subject-wise attendance percentages, safe-skip limits, and recovery targets.</p>
    <h2>1. Information We Process</h2>
    <ul>
      <li><strong>Roll Number &amp; Subject Attendance:</strong> When you enter a Roll Number, our server retrieves your subject-wise attendance counts solely to display them in your dashboard.</li>
      <li><strong>Local Device Storage:</strong> Your preferences and latest attendance snapshot are stored locally on your device so the app opens instantaneously.</li>
    </ul>
    <h2>2. Data Retention &amp; Security</h2>
    <ul>
      <li>All traffic between the app and our server is encrypted over HTTPS.</li>
      <li>We do not sell, rent, or share student data with third parties or advertisers.</li>
      <li>Temporary server memory caches are automatically cleared within 15 minutes.</li>
    </ul>
    <h2>3. Disclaimer</h2>
    <p>This app is an independent student tool and is not officially affiliated with or endorsed by Srinivasa Ramanujan Institute of Technology (SRIT).</p>
  </div>
</body>
</html>"""
    return HTMLResponse(content=html)


@app.get("/.well-known/assetlinks.json")
def serve_assetlinks():
    package_name = os.getenv("TWA_PACKAGE_NAME", "com.srit.attendance.twa")
    sha_env = os.getenv("ASSETLINKS_SHA256", "").strip()
    fingerprints = [fp.strip() for fp in sha_env.split(",") if fp.strip()] if sha_env else [
        "REPLACE_WITH_PLAY_CONSOLE_SHA256_FINGERPRINT"
    ]
    return JSONResponse(
        content=[
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": {
                    "namespace": "android_app",
                    "package_name": package_name,
                    "sha256_cert_fingerprints": fingerprints,
                },
            }
        ]
    )


@app.get("/api/health")
def health_check():
    engine.trigger_background_warm()
    return {
        "status": "ok",
        "service": "SRIT Attendance Tracker",
        "version": APP_VERSION,
        "auth_mode": engine.auth_mode,
        "session_warm": bool(engine.http and engine.cached_form_html),
        "cached_students": len(engine.cache),
    }


@app.post("/api/attendance")
async def fetch_attendance(req: AttendanceRequest):
    roll = (req.rollNumber or req.roll_number or req.username or "").strip().upper()
    if not roll:
        raise HTTPException(status_code=400, detail="Please enter a valid SRIT Roll Number.")
    return await engine.lookup_roll(roll, force=bool(req.force))
