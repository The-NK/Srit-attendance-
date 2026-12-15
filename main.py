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

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from playwright.async_api import TimeoutError as PlaywrightTimeout, async_playwright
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
APP_VERSION = "6.1-hybrid-turbo"

CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "900"))  # 15 minutes
SESSION_MAX_AGE_SECONDS = int(os.getenv("SESSION_MAX_AGE_SECONDS", "900"))  # 15 minutes
SESSION_MAX_LOOKUPS = int(os.getenv("SESSION_MAX_LOOKUPS", "60"))


class AttendanceRequest(BaseModel):
    rollNumber: Optional[str] = None
    roll_number: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    force: Optional[bool] = False


# ---------------------------------------------------------------------------
# Stdlib PNG Icon Generator (192x192 & 512x512 for PWA / Play Store)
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
# Strict Leaf-Table & ASP.NET Form Parsers
# ---------------------------------------------------------------------------
class AspNetFormParser(HTMLParser):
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
# Stdlib Cookie-Jar HTTP Helper (For ~0.5s Postbacks when HTTP mode works)
# ---------------------------------------------------------------------------
class StdlibHttpSession:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        ctx = ssl.create_default_context()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=ctx),
        )
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    def set_cookie(self, name: str, value: str, domain: str = "webprosindia.com", path: str = "/"):
        c = http.cookiejar.Cookie(
            version=0, name=name, value=value, port=None, port_specified=False,
            domain=domain.lstrip("."), domain_specified=True,
            domain_initial_dot=domain.startswith("."), path=path, path_specified=True,
            secure=True, expires=None, discard=True, comment=None, comment_url=None,
            rest={}, rfc2109=False,
        )
        self.jar.set_cookie(c)

    def get(self, url: str, timeout: float = 8.0) -> tuple[int, str, str]:
        req = urllib.request.Request(url, headers=self.headers, method="GET")
        with self.opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.getcode(), resp.geturl(), raw.decode(charset, errors="replace")

    def post(self, url: str, data: dict[str, str], referer: str = "", timeout: float = 8.0) -> tuple[int, str, str]:
        encoded = urllib.parse.urlencode(data).encode("utf-8")
        hdrs = {**self.headers, "Content-Type": "application/x-www-form-urlencoded"}
        if referer:
            hdrs["Referer"] = referer
        req = urllib.request.Request(url, data=encoded, headers=hdrs, method="POST")
        with self.opener.open(req, timeout=timeout) as resp:
            raw = resp.read()
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.getcode(), resp.geturl(), raw.decode(charset, errors="replace")


# ---------------------------------------------------------------------------
# Proven Playwright Helpers (Exact Login & Navigation that Worked on SRIT)
# ---------------------------------------------------------------------------
async def inspect_login_form(page) -> dict:
    return await page.evaluate(
        """() => {
            const vis = (el) => {
                if (!el) return false;
                const s = window.getComputedStyle(el);
                if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };
            const inputs = Array.from(document.querySelectorAll('input, button')).filter(vis).map((el, idx) => ({
                idx,
                tag: el.tagName.toLowerCase(),
                type: (el.getAttribute('type') || '').toLowerCase(),
                id: el.id || '',
                name: el.name || '',
                value: (el.value || el.innerText || '').trim().slice(0, 40),
            }));
            const errors = [];
            for (const el of document.querySelectorAll('span, font, div, label, td')) {
                if (!vis(el) || el.children.length > 0) continue;
                const txt = (el.innerText || '').replace(/\\s+/g, ' ').trim();
                if (!txt || txt.length > 140) continue;
                const idLower = (el.id || '').toLowerCase();
                const color = window.getComputedStyle(el).color || '';
                const looksRed = color.includes('255, 0, 0') || color.includes('red') || (el.getAttribute('color') || '').toLowerCase() === 'red';
                const looksErr = /invalid|incorrect|wrong|failed|error|locked|already|captcha|expired|please enter/i.test(txt);
                if (idLower.includes('err') || idLower.includes('msg') || looksRed || looksErr) {
                    if (!errors.includes(txt)) errors.push(txt);
                }
            }
            return { url: window.location.href, inputs, errors };
        }"""
    )


async def perform_portal_login(page, dialog_messages: list[str]) -> tuple[bool, str]:
    """Proven SRIT Faculty Login using exact dynamic DOM selector matching."""
    await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=25000)
    await page.wait_for_selector("input[type='password']", timeout=10000)
    await page.wait_for_timeout(350)

    info = await inspect_login_form(page)
    inputs = info.get("inputs", [])

    user_sel = None
    pass_sel = None
    btn_sel = None

    if await page.locator("#txtId1").count() > 0 and await page.locator("#txtPwd1").count() > 0:
        user_sel = "#txtId1"
        pass_sel = "#txtPwd1"
        for cand in ["#imgBtn1", "#btnLogin1", "#btnImg1", "#ImageButton1"]:
            if await page.locator(cand).count() > 0:
                btn_sel = cand
                break
    else:
        pw_items = [x for x in inputs if x["type"] == "password"]
        txt_items = [x for x in inputs if x["type"] in ("text", "")]
        if pw_items and txt_items:
            pw = pw_items[0]
            prior_txt = [x for x in txt_items if x["idx"] < pw["idx"]]
            u = prior_txt[-1] if prior_txt else txt_items[0]
            user_sel = f"#{u['id']}" if u["id"] else f"input[name='{u['name']}']" if u["name"] else "input[type='text']:visible >> nth=0"
            pass_sel = f"#{pw['id']}" if pw["id"] else f"input[name='{pw['name']}']" if pw["name"] else "input[type='password']:visible >> nth=0"

    if not user_sel or not pass_sel:
        return False, f"Login inputs not found on portal ({info.get('url')})."

    if not btn_sel:
        pw_idx = next((x["idx"] for x in inputs if (f"#{x['id']}" == pass_sel or x["type"] == "password")), -1)
        after_btns = [
            x for x in inputs
            if x["idx"] > pw_idx and (x["type"] in ("image", "submit", "button") or x["tag"] == "button")
        ]
        if after_btns:
            b = after_btns[0]
            btn_sel = f"#{b['id']}" if b["id"] else (f"input[name='{b['name']}']" if b["name"] else None)

    u_loc = page.locator(user_sel).first
    p_loc = page.locator(pass_sel).first

    await u_loc.click()
    await u_loc.fill("")
    await u_loc.type(PORTAL_USER, delay=15)
    await u_loc.dispatch_event("change")

    await p_loc.click()
    await p_loc.fill("")
    await p_loc.type(PORTAL_PASS, delay=15)
    await p_loc.dispatch_event("change")

    if btn_sel and await page.locator(btn_sel).count() > 0:
        await page.locator(btn_sel).first.click()
    else:
        await p_loc.press("Enter")

    # Poll cleanly until left default.aspx (never throws ugly wait_for_url 'load' timeout!)
    for _ in range(40):  # up to 10s in 250ms steps
        await asyncio.sleep(0.25)
        if dialog_messages:
            return False, f"Portal alert: {dialog_messages[-1]}"
        u_low = page.url.lower()
        if "default.aspx" not in u_low and u_low.rstrip("/") != "https://webprosindia.com/srit":
            await page.wait_for_timeout(400)
            return True, ""

    post = await inspect_login_form(page)
    cur_url = (post.get("url") or "").lower()
    still_has_pwd = any(x["type"] == "password" for x in post.get("inputs", []))
    if "default.aspx" in cur_url and still_has_pwd:
        errs = post.get("errors") or []
        err_msg = " | ".join(errs[:3]) if errs else "Portal stayed on login page."
        return False, f"Portal login did not complete ({err_msg}) [btn={btn_sel or 'Enter'}]"

    return True, ""


async def find_attendance_table_pw(page):
    best_rows = []
    best_body = ""
    best_score = -1

    for frame in page.frames:
        try:
            extracted = await frame.evaluate(
                """() => {
                    const isVis = (el) => {
                        if (!el) return false;
                        const s = window.getComputedStyle(el);
                        if (s.display === 'none' || s.visibility === 'hidden') return false;
                        const r = el.getBoundingClientRect();
                        return r.width > 0 && r.height > 0;
                    };
                    const results = [];
                    for (const tbl of document.querySelectorAll('table')) {
                        if (tbl.querySelector('table')) continue;
                        const rows = [];
                        for (const tr of tbl.rows) {
                            const cells = Array.from(tr.cells).map(c =>
                                (c.innerText || c.textContent || '').replace(/\\s+/g, ' ').trim()
                            );
                            if (cells.length > 0) rows.push(cells);
                        }
                        if (rows.length < 2) continue;
                        const headText = rows.slice(0, 3).map(r => r.join(' ')).join(' ').toLowerCase();
                        if (
                            (headText.includes('subject') || headText.includes('course')) &&
                            (headText.includes('held') || headText.includes('conduct') || headText.includes('total')) &&
                            (headText.includes('attend') || headText.includes('present'))
                        ) {
                            results.push({ visible: isVis(tbl), rows });
                        }
                    }
                    const bodyText = document.body ? (document.body.textContent || '') : '';
                    return { results, bodyText };
                }"""
            )
            body_txt = extracted.get("bodyText", "")
            for item in extracted.get("results", []):
                rows = item.get("rows", [])
                visible = bool(item.get("visible"))
                parsed_try = parse_ecap_table(body_txt, rows, "TEST")
                subj_count = len(parsed_try["subjects"])
                if subj_count > 0:
                    score = (1000 if visible else 0) + subj_count
                    if score > best_score:
                        best_score = score
                        best_rows = rows
                        best_body = body_txt
        except Exception:
            continue

    return best_rows, best_body


async def find_roll_input_and_show_pw(page):
    show_selectors = [
        "input[value='Show' i]",
        "input[value*='Show' i]",
        "button:has-text('Show')",
        "a:has-text('Show')",
        "input[id*='btnShow' i]",
        "input[id*='Show' i]",
        "input[value='Go' i]",
        "input[value*='Search' i]",
        "button:has-text('Search')",
    ]
    for frame in page.frames:
        for sel in show_selectors:
            try:
                btn = frame.locator(sel)
                if await btn.count() > 0 and await btn.first.is_visible():
                    roll_selectors = [
                        "input[id*='Roll' i]:visible",
                        "input[name*='Roll' i]:visible",
                        "input[id*='Htno' i]:visible",
                        "input[id*='Reg' i]:visible",
                        "input[id*='txt' i][type='text']:visible",
                        "input[type='text']:visible",
                    ]
                    for rsel in roll_selectors:
                        rb = frame.locator(rsel)
                        if await rb.count() > 0:
                            return frame, rb.first, btn.first
            except Exception:
                continue
    return None, None, None


async def find_menu_urls_pw(page, keywords: list[str], exclude: list[str] | None = None) -> list[str]:
    exclude = [e.lower() for e in (exclude or [])]
    urls = []
    for frame in page.frames:
        try:
            frame_url = frame.url or LOGIN_URL
            links = await frame.evaluate(
                """() => {
                    const out = [];
                    for (const a of document.querySelectorAll('a, area, td[onclick], div[onclick], li[onclick], span[onclick]')) {
                        const txt = (a.textContent || '').replace(/\\s+/g, ' ').trim();
                        const href = a.getAttribute('href') || '';
                        const onclick = a.getAttribute('onclick') || '';
                        out.push({ txt, href, onclick });
                    }
                    return out;
                }"""
            )
            for item in links:
                txt = (item.get("txt") or "").lower()
                href = item.get("href") or ""
                onclick = item.get("onclick") or ""
                combined = f"{txt} {href.lower()} {onclick.lower()}"
                if any(ex in combined for ex in exclude):
                    continue
                if any(kw.lower() in combined for kw in keywords):
                    if href and not href.lower().startswith("javascript:") and href != "#":
                        full = urljoin(frame_url, href)
                        if full not in urls:
                            urls.append(full)
                    m = re.search(r"['\"]([^'\"]*\.aspx[^'\"]*)['\"]", href + " " + onclick, re.I)
                    if m:
                        full = urljoin(frame_url, m.group(1))
                        if full not in urls:
                            urls.append(full)
        except Exception:
            continue
    return urls


async def click_text_across_frames_pw(page, labels: list[str], exclude_substrings: list[str] | None = None) -> bool:
    exclude_substrings = [e.lower() for e in (exclude_substrings or [])]
    for label in labels:
        pattern = re.compile(re.escape(label), re.IGNORECASE)
        for frame in page.frames:
            try:
                matches = frame.get_by_text(pattern)
                cnt = await matches.count()
                for idx in range(min(cnt, 10)):
                    el = matches.nth(idx)
                    try:
                        if not await el.is_visible():
                            continue
                        txt = re.sub(r"\s+", " ", (await el.inner_text(timeout=700))).strip()
                        if len(txt) > 80:
                            continue
                        if any(ex in txt.lower() for ex in exclude_substrings):
                            continue
                        await el.click(timeout=2500, no_wait_after=True)
                        return True
                    except Exception:
                        continue
            except Exception:
                continue
    return False


async def navigate_to_student_profile_pw(page, cached_profile_url: str = ""):
    frame, roll_box, show_btn = await find_roll_input_and_show_pw(page)
    if show_btn:
        return frame, roll_box, show_btn, frame.url

    if cached_profile_url:
        try:
            await page.goto(cached_profile_url, wait_until="domcontentloaded", timeout=10000)
            await page.wait_for_timeout(250)
            frame, roll_box, show_btn = await find_roll_input_and_show_pw(page)
            if show_btn:
                return frame, roll_box, show_btn, frame.url
        except Exception:
            pass

    await click_text_across_frames_pw(page, ["ACADEMICS"])
    await page.wait_for_timeout(450)

    clicked = await click_text_across_frames_pw(
        page,
        [
            "Student Profile",
            "STUDENT PROFILE",
            "STUDENT PERFORMANCE (PRESENT)",
            "Student Performance (Present)",
            "STUDENT PERFORMANCE",
        ],
        exclude_substrings=["PAST"],
    )
    if clicked:
        for _ in range(16):
            await asyncio.sleep(0.18)
            frame, roll_box, show_btn = await find_roll_input_and_show_pw(page)
            if show_btn:
                return frame, roll_box, show_btn, frame.url

    profile_urls = await find_menu_urls_pw(
        page,
        keywords=["student profile", "studentprofile", "studprofile", "student_profile", "studentperformance", "performance"],
        exclude=["past", "faculty", "employee"],
    )
    for purl in profile_urls:
        try:
            await page.goto(purl, wait_until="domcontentloaded", timeout=10000)
            await page.wait_for_timeout(250)
            frame, roll_box, show_btn = await find_roll_input_and_show_pw(page)
            if show_btn:
                return frame, roll_box, show_btn, frame.url
        except Exception:
            continue

    for rel in [
        "/Academics/StudentProfile.aspx",
        "/Academics/StudProfile.aspx",
        "/Academics/StudentPerformance.aspx",
        "/Academics/StudentPerformancePresent.aspx",
    ]:
        try:
            resp = await page.goto(PORTAL_BASE + rel, wait_until="domcontentloaded", timeout=8000)
            if resp and resp.status == 200:
                await page.wait_for_timeout(250)
                frame, roll_box, show_btn = await find_roll_input_and_show_pw(page)
                if show_btn:
                    return frame, roll_box, show_btn, frame.url
        except Exception:
            continue

    return None, None, None, ""


# ---------------------------------------------------------------------------
# Hybrid Engine: Proven Login + Fast HTTP Postback + Warm Browser Fallback
# ---------------------------------------------------------------------------
class HybridTurboEngine:
    """
    1. Logs in cleanly using the proven Playwright login routine (background-warmed on boot).
    2. Bridges cookies to an ultra-fast HTTP session (~0.5s lookups, ~30MB RAM).
    3. If StudentProfile.aspx requires browser JS/AJAX, seamlessly runs on the already-warm
       Playwright Student Profile page (~1.2-2.0s) with zero re-login delay.
    """

    def __init__(self):
        self.lock = asyncio.Lock()
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
        self.http: Optional[StdlibHttpSession] = None
        self.http_form_url: str = ""
        self.http_form_html: str = ""
        self.http_works: Optional[bool] = None  # None=untested, True=fast HTTP mode, False=warm browser mode
        self.created_at = 0.0
        self.lookup_count = 0
        self.last_roll = ""
        self.cached_profile_url = ""
        self.dialog_messages: list[str] = []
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

    async def close_browser_only(self):
        for obj in (self.context, self.browser):
            if obj:
                try:
                    await obj.close()
                except Exception:
                    pass
        if self.playwright:
            try:
                await self.playwright.stop()
            except Exception:
                pass
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    async def close_all(self):
        await self.close_browser_only()
        self.http = None
        self.http_form_url = ""
        self.http_form_html = ""
        self.created_at = 0.0
        self.lookup_count = 0
        self.last_roll = ""

    def _is_http_alive(self) -> bool:
        return bool(
            self.http_works is True
            and self.http
            and self.http_form_html
            and (time.time() - self.created_at) < SESSION_MAX_AGE_SECONDS
        )

    async def _is_browser_alive(self) -> bool:
        if not self.page or not self.browser or self.page.is_closed():
            return False
        if (time.time() - self.created_at) > SESSION_MAX_AGE_SECONDS:
            return False
        if self.lookup_count >= SESSION_MAX_LOOKUPS:
            return False
        try:
            if "default.aspx" in self.page.url.lower():
                return False
            _, _, show_btn = await find_roll_input_and_show_pw(self.page)
            return show_btn is not None
        except Exception:
            return False

    async def _ensure_authenticated(self):
        if self._is_http_alive() or await self._is_browser_alive():
            return

        await self.close_all()
        self.dialog_messages = []

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-extensions",
                "--disable-background-networking",
                "--mute-audio",
                "--no-first-run",
            ],
        )
        self.context = await self.browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        )
        self.page = await self.context.new_page()

        # Keep stylesheets & button images intact during login so ASP.NET never breaks
        async def route_filter(route):
            rtype = route.request.resource_type
            url_low = route.request.url.lower()
            if rtype in {"media", "font"}:
                await route.abort()
            elif self.created_at > 0 and rtype == "image" and not any(k in url_low for k in ("btn", "show", "go")):
                await route.abort()
            else:
                await route.continue_()

        await self.page.route("**/*", route_filter)

        async def handle_dialog(dialog):
            self.dialog_messages.append(dialog.message)
            try:
                await dialog.dismiss()
            except Exception:
                pass

        self.page.on("dialog", handle_dialog)

        ok, reason = await perform_portal_login(self.page, self.dialog_messages)
        if not ok:
            await self.close_all()
            raise HTTPException(status_code=502, detail=reason)

        frame, roll_box, show_btn, found_url = await navigate_to_student_profile_pw(
            self.page, self.cached_profile_url
        )
        if not show_btn or not roll_box:
            await self.close_all()
            raise HTTPException(
                status_code=502,
                detail="Connected to SRIT portal, but could not open Student Profile.",
            )

        if found_url and "aspx" in found_url.lower():
            self.cached_profile_url = found_url

        # Bridge Playwright cookies to StdlibHttpSession for fast HTTP postback attempts
        sess = StdlibHttpSession()
        cookies = await self.context.cookies()
        for c in cookies:
            sess.set_cookie(c["name"], c["value"], domain=c.get("domain", "webprosindia.com"), path=c.get("path", "/"))
        self.http = sess

        if self.cached_profile_url:
            try:
                code, final_u, html = await asyncio.to_thread(sess.get, self.cached_profile_url, 7.0)
                if code == 200 and "default.aspx" not in final_u.lower():
                    self.http_form_url = final_u
                    self.http_form_html = html
            except Exception:
                self.http_form_html = ""

        self.created_at = time.time()
        self.lookup_count = 0
        self.last_roll = ""

        # If we already know HTTP mode works on this server, close Chromium right away to save RAM
        if self.http_works is True and self.http_form_html:
            await self.close_browser_only()

    def trigger_background_warm(self):
        if self._warm_task and not self._warm_task.done():
            return

        async def _warm():
            if self.lock.locked():
                return
            async with self.lock:
                try:
                    await self._ensure_authenticated()
                except Exception:
                    pass

        self._warm_task = asyncio.create_task(_warm())

    def _try_http_post_sync(self, roll: str) -> tuple[Optional[dict], str]:
        """Try submitting Student Profile Show over direct HTTP (~0.5s)."""
        if not self.http or not self.http_form_html or not self.http_form_url:
            return None, "no_http_form"

        fp = AspNetFormParser()
        fp.feed(self.http_form_html)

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
            return None, "no_roll_input"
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

        action_url = urljoin(self.http_form_url, fp.form_action) if fp.form_action else self.http_form_url
        _, resp_url, html_out = self.http.post(action_url, payload, referer=self.http_form_url, timeout=8.0)

        if "default.aspx" in resp_url.lower() or "txtpwd1" in html_out.lower():
            return None, "session_expired"

        data = extract_best_attendance_from_html(html_out, roll)
        if data and data["subjects"]:
            self.http_form_html = html_out
            self.http_form_url = resp_url
            return data, "ok"

        if re.search(r"no\s+records?\s+found|invalid\s+roll|not\s+found", html_out, re.I):
            return None, "not_found"

        return None, "needs_browser_js"

    async def _lookup_via_warm_browser(self, roll: str) -> dict:
        frame, roll_box, show_btn = await find_roll_input_and_show_pw(self.page)
        if not show_btn or not roll_box:
            raise RuntimeError("Student Profile controls missing")

        prev_rows, _ = await find_attendance_table_pw(self.page)
        is_switching = bool(self.last_roll and self.last_roll != roll)

        await roll_box.fill(roll)
        await show_btn.click(no_wait_after=True)

        rows, body_text = [], ""
        clicked_perf_tab = False

        for poll in range(45):  # up to ~5.4s in 120ms steps
            await asyncio.sleep(0.12)
            rows, body_text = await find_attendance_table_pw(self.page)

            if rows:
                roll_in_page = roll in body_text.upper()
                if not is_switching or roll_in_page or rows != prev_rows or poll >= 14:
                    break

            if poll == 8 and not clicked_perf_tab and (not rows or (is_switching and rows == prev_rows)):
                clicked_perf_tab = await click_text_across_frames_pw(
                    self.page,
                    ["PERFORMANCE (Present)", "PERFORMANCE(Present)", "Present Performance"],
                    exclude_substrings=["PAST", "Report", "Entry", "Posting"],
                )
                if clicked_perf_tab:
                    await asyncio.sleep(0.35)
                    continue

            if poll % 5 == 0:
                try:
                    ftxt = await frame.locator("body").inner_text(timeout=400)
                    if re.search(r"no\s+records?\s+found|invalid\s+roll|not\s+found", ftxt, re.I):
                        raise HTTPException(
                            status_code=404,
                            detail=f"No attendance record found for Roll Number {roll}. Please check the Roll Number.",
                        )
                except HTTPException:
                    raise
                except Exception:
                    pass

        if "default.aspx" in self.page.url.lower():
            raise RuntimeError("Session expired mid-lookup")

        if not rows:
            raise HTTPException(
                status_code=404,
                detail=f"Attendance details were not found for Roll Number {roll}. Verify the Roll Number and try again.",
            )

        data = parse_ecap_table(body_text, rows, roll)
        if not data["subjects"]:
            raise HTTPException(
                status_code=404,
                detail=f"No subject attendance rows found for Roll Number {roll}.",
            )
        return data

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
                    await self._ensure_authenticated()

                    # FAST PATH: Try direct HTTP postback (~0.5s) unless we already know page needs JS
                    if self.http_works is not False and self.http and self.http_form_html:
                        data, status = await asyncio.to_thread(self._try_http_post_sync, roll)
                        if status == "ok" and data:
                            self.http_works = True
                            await self.close_browser_only()  # Free ~250MB RAM immediately!
                            self.lookup_count += 1
                            self.last_roll = roll
                            self.set_cached(roll, data)
                            return {
                                **data,
                                "cached": False,
                                "mode": "http-fast",
                                "elapsedMs": int((time.perf_counter() - t0) * 1000),
                            }
                        if status == "not_found":
                            raise HTTPException(
                                status_code=404,
                                detail=f"No attendance record found for Roll Number {roll}. Please check the Roll Number.",
                            )
                        if status == "session_expired":
                            await self.close_all()
                            if attempt == 0:
                                continue
                        if status == "needs_browser_js":
                            self.http_works = False
                            if not await self._is_browser_alive():
                                await self.close_all()
                                await self._ensure_authenticated()

                    # FALLBACK PATH: Already-warm Playwright page on Student Profile (~1.5s)
                    if not await self._is_browser_alive():
                        await self.close_all()
                        await self._ensure_authenticated()

                    data = await self._lookup_via_warm_browser(roll)
                    self.lookup_count += 1
                    self.last_roll = roll
                    self.set_cached(roll, data)
                    return {
                        **data,
                        "cached": False,
                        "mode": "warm-browser",
                        "elapsedMs": int((time.perf_counter() - t0) * 1000),
                    }

                except HTTPException:
                    raise
                except Exception as exc:
                    await self.close_all()
                    if attempt == 1:
                        raise HTTPException(status_code=500, detail=f"Sync error: {str(exc)}")

            raise HTTPException(status_code=502, detail="Could not reach SRIT portal. Please try again.")


engine = HybridTurboEngine()


@app.on_event("startup")
async def startup_event():
    engine.trigger_background_warm()


@app.on_event("shutdown")
async def shutdown_event():
    await engine.close_all()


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
    sw_code = """const CACHE_NAME = 'srit-att-pwa-v61';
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
        "mode": "http-fast" if engine.http_works is True else ("warm-browser" if engine.http_works is False else "initializing"),
        "session_warm": bool(engine._is_http_alive() or (engine.page and not engine.page.is_closed())),
        "cached_students": len(engine.cache),
    }


@app.post("/api/attendance")
async def fetch_attendance(req: AttendanceRequest):
    roll = (req.rollNumber or req.roll_number or req.username or "").strip().upper()
    if not roll:
        raise HTTPException(status_code=400, detail="Please enter a valid SRIT Roll Number.")
    return await engine.lookup_roll(roll, force=bool(req.force))
