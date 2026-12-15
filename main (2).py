import asyncio
import os
import re
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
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
PORTAL_USER = os.getenv("ECAP_PORTAL_USER", "895")
PORTAL_PASS = os.getenv("ECAP_PORTAL_PASS", "srit1234")


class AttendanceRequest(BaseModel):
    rollNumber: Optional[str] = None
    roll_number: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None


def parse_ecap_table(text_body: str, rows: list[list[str]], fallback_roll: str) -> dict:
    """Header-aware parser supporting both Student Profile attendance sheets and Student Performance tables."""
    def extract(pattern: str, default: str = "") -> str:
        m = re.search(pattern, text_body, re.IGNORECASE)
        return re.sub(r"\s+", " ", m.group(1)).strip() if m else default

    roll = extract(r"(?:Roll\s*No\.?|H\.?T\.?\s*No\.?|Regd\.?\s*No\.?)\s*[:\-]\s*([A-Z0-9]+)", fallback_roll).upper()
    name = extract(r"(?:Student\s*)?Name\s*[:\-]\s*([^\n\r]+?)(?:\s+(?:Course|Roll\s*No|Father|Branch|Semester)\s*[:\-]|$)", "")
    course = extract(r"Course\s*[:\-]\s*([^\n\r]+?)(?:\s+(?:Semester|Branch|Year)\s*[:\-]|$)", "B.Tech")
    semester = extract(r"(?:Semester|Year\s*/\s*Sem)\s*[:\-]\s*([^\n\r]+?)(?:\s+(?:Branch|Section|Course)\s*[:\-]|$)", "")
    branch = extract(r"Branch\s*[:\-]\s*([^\n\r]+?)(?:\s+(?:Sl\.?\s*No|Section|Semester|$))", "B.Tech")

    # Detect column indices dynamically from the header row
    subj_idx, held_idx, att_idx = None, None, None
    header_row_idx = -1

    for r_idx, cells in enumerate(rows[:5]):
        low = [c.strip().lower() for c in cells]
        has_subj = any(("subject" in c or "course" in c or "paper" in c) for c in low)
        has_held = any(("held" in c or "conduct" in c or "total" in c) for c in low)
        has_att = any(("attend" in c or "present" in c) for c in low)
        if has_subj and (has_held or has_att):
            header_row_idx = r_idx
            for i, c in enumerate(low):
                if subj_idx is None and ("subject" in c or "course" in c or "paper" in c):
                    # Prefer Subject Name over Subject Code if both exist
                    subj_idx = i
                elif "subject" in c and "name" in c:
                    subj_idx = i
                if held_idx is None and ("held" in c or "conduct" in c or c in ("total", "tot", "classes held")):
                    held_idx = i
                if att_idx is None and ("attend" in c or "present" in c or c in ("att", "classes attended")):
                    att_idx = i
            break

    subjects = []
    start_row = header_row_idx + 1 if header_row_idx >= 0 else 0

    for cells in rows[start_row:]:
        if len(cells) < 3:
            continue
        joined_upper = " ".join(cells).upper()
        if "TOTAL" in joined_upper and (cells[0].strip().upper().startswith("TOTAL") or (len(cells) > 1 and "TOTAL" in cells[1].upper())):
            continue
        if any(h in cells[0].strip().lower() for h in ("sl.no", "s.no", "sno", "subject")):
            continue

        subj_name = ""
        held_str = ""
        att_str = ""

        if subj_idx is not None and held_idx is not None and att_idx is not None:
            if max(subj_idx, held_idx, att_idx) < len(cells):
                subj_name = re.sub(r"\s+", " ", cells[subj_idx]).strip()
                held_str = cells[held_idx].strip()
                att_str = cells[att_idx].strip()
        else:
            # Fallback for standard 5-column [Sl.No, Subject, Held, Attend, %] or 4-column [Subject, Held, Attend, %]
            if len(cells) >= 4 and cells[0].strip().isdigit():
                subj_name = re.sub(r"\s+", " ", cells[1]).strip()
                held_str = cells[2].strip()
                att_str = cells[3].strip()
            elif len(cells) >= 3:
                subj_name = re.sub(r"\s+", " ", cells[0]).strip()
                held_str = cells[1].strip()
                att_str = cells[2].strip()

        if not subj_name or "TOTAL" in subj_name.upper():
            continue

        try:
            held = int(float(re.sub(r"[^\d.]", "", held_str) or "0"))
            attended = int(float(re.sub(r"[^\d.]", "", att_str) or "0"))
        except ValueError:
            continue

        # Sanity check: skip rows where held & attended failed to parse cleanly from non-numeric text
        if not re.search(r"\d", held_str) or not re.search(r"\d", att_str):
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
                onclick: (el.getAttribute('onclick') || '').slice(0, 80),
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

            return { url: window.location.href, title: document.title, inputs, errors };
        }"""
    )


async def perform_portal_login(page, dialog_messages: list[str]) -> tuple[bool, str]:
    """Authenticate via Webpros ECAP Faculty Login (first login form on default.aspx)."""
    await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(1200)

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
        found = ", ".join(f"{x['tag']}[type={x['type']} id={x['id']}]" for x in inputs[:10])
        return False, f"Login inputs not found on portal ({info.get('url')}). Found: {found or 'none'}"

    if not btn_sel:
        pw_idx = next((x["idx"] for x in inputs if (f"#{x['id']}" == pass_sel or x["type"] == "password")), -1)
        after_btns = [
            x for x in inputs
            if x["idx"] > pw_idx and (x["type"] in ("image", "submit", "button") or x["tag"] == "button")
        ]
        if after_btns:
            b = after_btns[0]
            if b["id"]:
                btn_sel = f"#{b['id']}"
            elif b["name"]:
                btn_sel = f"input[name='{b['name']}']"

    u_loc = page.locator(user_sel).first
    p_loc = page.locator(pass_sel).first

    await u_loc.click()
    await u_loc.fill("")
    await u_loc.type(PORTAL_USER, delay=25)
    await u_loc.dispatch_event("change")

    await p_loc.click()
    await p_loc.fill("")
    await p_loc.type(PORTAL_PASS, delay=25)
    await p_loc.dispatch_event("change")

    if btn_sel and await page.locator(btn_sel).count() > 0:
        await page.locator(btn_sel).first.click()
    else:
        await p_loc.press("Enter")

    try:
        await page.wait_for_load_state("networkidle", timeout=18000)
    except PlaywrightTimeout:
        await page.wait_for_timeout(2500)
    else:
        await page.wait_for_timeout(1500)

    if dialog_messages:
        return False, f"Portal alert: {dialog_messages[-1]}"

    post = await inspect_login_form(page)
    cur_url = (post.get("url") or "").lower()
    still_has_pwd = any(x["type"] == "password" for x in post.get("inputs", []))
    on_login_url = (
        "default.aspx" in cur_url
        or cur_url.rstrip("/") == "https://webprosindia.com/srit"
    ) and ("main.aspx" not in cur_url) and ("master" not in cur_url)

    if on_login_url and still_has_pwd:
        errs = post.get("errors") or []
        err_msg = " | ".join(errs[:3]) if errs else "Portal stayed on login page."
        btn_desc = btn_sel or "Enter"
        return False, f"Portal login did not complete ({err_msg}) [used {user_sel}/{pass_sel}/{btn_desc}]"

    return True, ""


async def find_attendance_table(page):
    """Find the innermost attendance table across all frames."""
    best_rows = []
    best_body = ""
    best_table_len = 10**9

    for frame in page.frames:
        try:
            tables = frame.locator("table")
            count = await tables.count()
            for i in range(count):
                tbl = tables.nth(i)
                try:
                    txt = await tbl.inner_text(timeout=1500)
                except Exception:
                    continue
                low_txt = txt.lower()
                has_cols = (
                    ("subject" in low_txt or "course" in low_txt)
                    and ("held" in low_txt or "conduct" in low_txt or "total" in low_txt)
                    and ("attend" in low_txt or "present" in low_txt)
                )
                if has_cols and len(txt) < best_table_len:
                    tr_list = tbl.locator("tr")
                    tr_count = await tr_list.count()
                    rows = []
                    for r in range(tr_count):
                        cells = await tr_list.nth(r).locator("td, th").all_inner_texts()
                        cleaned = [re.sub(r"\s+", " ", c).strip() for c in cells]
                        if cleaned:
                            rows.append(cleaned)

                    # Check if parser finds at least one valid subject row
                    body_txt = await frame.locator("body").inner_text(timeout=1500)
                    parsed_try = parse_ecap_table(body_txt, rows, "TEST")
                    if parsed_try["subjects"]:
                        best_table_len = len(txt)
                        best_rows = rows
                        best_body = body_txt
        except Exception:
            continue

    return best_rows, best_body


async def find_roll_input_and_show(page):
    """Locate the frame that has the Roll Number input box and Show/Go/Search button."""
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
        "input[id*='btnSearch' i]",
        "input[id*='btnGo' i]",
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


async def find_menu_urls(page, keywords: list[str], exclude: list[str] | None = None) -> list[str]:
    """Scan all frames (including collapsed/hover menus) for links matching keywords."""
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


async def click_text_across_frames(
    page,
    labels: list[str],
    exclude_substrings: list[str] | None = None,
    prefer_exact: bool = False,
) -> bool:
    exclude_substrings = [e.lower() for e in (exclude_substrings or [])]
    for label in labels:
        pattern = re.compile(rf"^\s*{re.escape(label)}\s*$" if prefer_exact else re.escape(label), re.IGNORECASE)
        for frame in page.frames:
            try:
                matches = frame.get_by_text(pattern)
                cnt = await matches.count()
                for idx in range(min(cnt, 10)):
                    el = matches.nth(idx)
                    try:
                        if not await el.is_visible():
                            continue
                        txt = re.sub(r"\s+", " ", (await el.inner_text(timeout=1000))).strip()
                        if len(txt) > 80:
                            continue
                        if any(ex in txt.lower() for ex in exclude_substrings):
                            continue
                        try:
                            await el.hover(timeout=1500)
                        except Exception:
                            pass
                        await el.click(timeout=3000)
                        return True
                    except Exception:
                        continue
            except Exception:
                continue
    return False


async def navigate_to_student_profile_or_performance(page):
    """Navigate Academics -> Student Profile (primary), with Student Performance (Present) as fallback."""
    # Check if already on lookup page
    frame, roll_box, show_btn = await find_roll_input_and_show(page)
    if show_btn:
        return frame, roll_box, show_btn

    # Step 1: Click ACADEMICS top menu
    await click_text_across_frames(page, ["ACADEMICS"])
    await page.wait_for_timeout(1200)

    # Step 2: Click Student Profile first (as instructed), else Student Performance (Present)
    clicked = await click_text_across_frames(
        page,
        [
            "Student Profile",
            "STUDENT PROFILE",
            "StudentPerformance(Present)",
            "STUDENT PERFORMANCE (PRESENT)",
            "Student Performance (Present)",
            "STUDENT PERFORMANCE",
        ],
        exclude_substrings=["PAST"],
    )
    if clicked:
        await page.wait_for_timeout(1800)
        frame, roll_box, show_btn = await find_roll_input_and_show(page)
        if show_btn:
            return frame, roll_box, show_btn

    # Step 3: Scan all frames (including collapsed menus) for Student Profile / Performance URLs
    profile_urls = await find_menu_urls(
        page,
        keywords=["student profile", "studentprofile", "studprofile", "student_profile", "studentperformance", "performance"],
        exclude=["past", "faculty", "employee"],
    )
    for purl in profile_urls:
        try:
            await page.goto(purl, wait_until="domcontentloaded", timeout=12000)
            await page.wait_for_timeout(1200)
            frame, roll_box, show_btn = await find_roll_input_and_show(page)
            if show_btn:
                return frame, roll_box, show_btn
        except Exception:
            continue

    # Step 4: Try common Webpros ECAP direct paths
    base_root = "https://webprosindia.com/srit"
    candidate_paths = [
        "/Academics/StudentProfile.aspx",
        "/Academics/StudProfile.aspx",
        "/Academics/Student_Profile.aspx",
        "/Academics/StudentPerformance.aspx",
        "/Academics/StudentPerformancePresent.aspx",
        "/Academics/StudentPresentPerformance.aspx",
        "/Academics/StudPerformance.aspx",
    ]
    for rel in candidate_paths:
        try:
            resp = await page.goto(base_root + rel, wait_until="domcontentloaded", timeout=10000)
            if resp and resp.status == 200:
                await page.wait_for_timeout(1000)
                frame, roll_box, show_btn = await find_roll_input_and_show(page)
                if show_btn:
                    return frame, roll_box, show_btn
        except Exception:
            continue

    return None, None, None


async def collect_frame_diagnostics(page) -> str:
    items = []
    for frame in page.frames:
        try:
            texts = await frame.evaluate(
                """() => {
                    const els = document.querySelectorAll('a, td, span, div, li, button, input[type=button], input[type=submit]');
                    const out = [];
                    for (const el of els) {
                        if (el.children.length > 0 && el.tagName !== 'A' && el.tagName !== 'BUTTON') continue;
                        const t = (el.innerText || el.value || '').replace(/\\s+/g, ' ').trim();
                        if (t && t.length >= 3 && t.length <= 45 && !out.includes(t)) {
                            out.push(t);
                            if (out.length >= 25) break;
                        }
                    }
                    return out;
                }"""
            )
            for t in texts:
                if t not in items:
                    items.append(t)
        except Exception:
            continue
    return ", ".join(items[:20])


async def open_browser_page(p):
    browser = await p.chromium.launch(
        headless=True,
        args=[
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
        ],
    )
    context = await browser.new_context(
        viewport={"width": 1366, "height": 900},
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    )
    page = await context.new_page()
    await page.route(
        "**/*",
        lambda route: route.abort()
        if route.request.resource_type in {"media", "font"}
        else route.continue_(),
    )
    return browser, page


@app.get("/")
def serve_frontend():
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"status": "ok", "message": "SRIT Attendance Tracker API is running."}


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "SRIT Attendance Tracker", "version": "3.0-student-profile"}


@app.get("/api/diagnose")
async def diagnose_portal(roll: Optional[str] = Query(default=None)):
    """Safe diagnostic endpoint (never exposes credentials) to verify selectors end-to-end."""
    dialog_messages: list[str] = []
    async with async_playwright() as p:
        browser, page = await open_browser_page(p)
        page.on("dialog", lambda d: (dialog_messages.append(d.message), asyncio.create_task(d.dismiss())))
        try:
            await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1200)
            pre_info = await inspect_login_form(page)
            ok, reason = await perform_portal_login(page, dialog_messages)
            result = {
                "version": "3.0-student-profile",
                "login_page_url": pre_info.get("url"),
                "login_page_inputs": pre_info.get("inputs"),
                "login_ok": ok,
                "login_reason": reason,
                "post_login_url": page.url,
                "frame_urls": [f.url for f in page.frames],
            }
            if ok:
                frame, roll_box, show_btn = await navigate_to_student_profile_or_performance(page)
                result["lookup_found"] = bool(show_btn)
                result["lookup_frame_url"] = frame.url if frame else ""
                result["detected_items"] = await collect_frame_diagnostics(page)
                if roll and show_btn and roll_box:
                    await roll_box.fill(roll.strip().upper())
                    await show_btn.click()
                    await page.wait_for_timeout(2500)
                    rows, _ = await find_attendance_table(page)
                    if not rows:
                        await click_text_across_frames(page, ["ATTENDANCE", "Attendance", "Attendance Sheet", "PERFORMANCE"])
                        await page.wait_for_timeout(2000)
                        rows, _ = await find_attendance_table(page)
                    result["post_show_items"] = await collect_frame_diagnostics(page)
                    result["rows_found"] = len(rows)
            return result
        finally:
            await browser.close()


@app.post("/api/attendance")
async def fetch_attendance(req: AttendanceRequest):
    roll = (req.rollNumber or req.roll_number or req.username or "").strip().upper()
    if not roll:
        raise HTTPException(status_code=400, detail="Please enter a valid SRIT Roll Number.")

    dialog_messages: list[str] = []

    async with async_playwright() as p:
        browser, page = await open_browser_page(p)

        async def handle_dialog(dialog):
            dialog_messages.append(dialog.message)
            await dialog.dismiss()

        page.on("dialog", handle_dialog)

        try:
            ok, reason = await perform_portal_login(page, dialog_messages)
            if not ok:
                raise HTTPException(status_code=502, detail=reason)

            # Navigate to Academics -> Student Profile (with Student Performance fallback)
            frame, roll_box, show_btn = await navigate_to_student_profile_or_performance(page)

            if not show_btn or not roll_box:
                diag = await collect_frame_diagnostics(page)
                hint = f" (Detected items: {diag})" if diag else ""
                raise HTTPException(
                    status_code=502,
                    detail=f"Connected to SRIT portal, but could not open Student Profile.{hint}",
                )

            # Enter Roll Number and click Show / Go
            await roll_box.click()
            await roll_box.fill("")
            await roll_box.type(roll, delay=20)
            await show_btn.click()

            # Wait briefly for Student Profile / Performance to load
            rows, body_text = [], ""
            clicked_att_tab = False

            for attempt in range(20):
                await asyncio.sleep(0.5)
                rows, body_text = await find_attendance_table(page)
                if rows:
                    break

                # Inside Student Profile, Attendance is often a sub-tab/section; click it once after 2 seconds
                if attempt == 4 and not clicked_att_tab:
                    clicked_att_tab = await click_text_across_frames(
                        page,
                        [
                            "Attendance Sheet",
                            "ATTENDANCE",
                            "Attendance",
                            "Subject Wise Attendance",
                            "Present Performance",
                        ],
                        exclude_substrings=["Report", "Entry", "Posting", "Register", "Biometric"],
                    )
                    if clicked_att_tab:
                        await page.wait_for_timeout(1500)

                try:
                    ftxt = await frame.locator("body").inner_text(timeout=1000)
                    if re.search(r"no\s+records?\s+found|invalid\s+roll|not\s+found", ftxt, re.I):
                        raise HTTPException(
                            status_code=404,
                            detail=f"No attendance record found for Roll Number {roll}. Please check the Roll Number.",
                        )
                except HTTPException:
                    raise
                except Exception:
                    pass

            if not rows:
                diag = await collect_frame_diagnostics(page)
                hint = f" (Visible sections: {diag})" if diag else ""
                raise HTTPException(
                    status_code=404,
                    detail=f"Could not find the attendance table for Roll Number {roll}.{hint}",
                )

            data = parse_ecap_table(body_text, rows, roll)
            if not data["subjects"]:
                raise HTTPException(
                    status_code=404,
                    detail=f"No subject attendance rows found for Roll Number {roll}.",
                )

            return data

        except HTTPException:
            raise
        except PlaywrightTimeout:
            raise HTTPException(
                status_code=504,
                detail="SRIT portal took too long to respond. Please try again in a few seconds.",
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Sync error: {str(e)}")
        finally:
            await browser.close()
