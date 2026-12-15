import asyncio
import os
import re
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin

from fastapi import FastAPI, HTTPException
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
LOGIN_URL = os.getenv("SRIT_ECAP_URL", "https://webprosindia.com/srit/")
PORTAL_USER = os.getenv("ECAP_PORTAL_USER", "895")
PORTAL_PASS = os.getenv("ECAP_PORTAL_PASS", "srit1234")


class AttendanceRequest(BaseModel):
    rollNumber: Optional[str] = None
    roll_number: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None


def parse_ecap_table(text_body: str, rows: list[list[str]], fallback_roll: str) -> dict:
    def extract(pattern: str, default: str = "") -> str:
        m = re.search(pattern, text_body, re.IGNORECASE)
        return re.sub(r"\s+", " ", m.group(1)).strip() if m else default

    roll = extract(r"Roll\s*No\.?\s*:\s*([A-Z0-9]+)", fallback_roll).upper()
    name = extract(r"Name\s*:\s*([^\n\r]+?)(?:\s+Course\s*:|\s+Roll\s*No|$)", "")
    course = extract(r"Course\s*:\s*([^\n\r]+?)(?:\s+Semester\s*:|$)", "B.Tech")
    semester = extract(r"Semester\s*:\s*([^\n\r]+?)(?:\s+Branch\s*:|$)", "")
    branch = extract(r"Branch\s*:\s*([^\n\r]+?)(?:\s+Sl\.?\s*No|$)", "B.Tech")

    subjects = []
    for cells in rows:
        if len(cells) < 4:
            continue
        first = cells[0].strip().upper()
        subj_name = re.sub(r"\s+", " ", cells[1]).strip()

        if not first.isdigit() or not subj_name or "TOTAL" in subj_name.upper():
            continue

        try:
            held = int(float(cells[2].strip()))
            attended = int(float(cells[3].strip()))
        except ValueError:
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
    """Inspect inputs, buttons, and error labels on the ECAP login page."""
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
    """Log into Webpros ECAP primary (first) login form and return (ok, diagnostic_reason)."""
    await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(1200)

    info = await inspect_login_form(page)
    inputs = info.get("inputs", [])

    # Identify the primary (1st) login form: prefer explicit #txtId1/#txtPwd1, else pair around 1st password input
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
            # Pick the text input immediately preceding the first password box
            prior_txt = [x for x in txt_items if x["idx"] < pw["idx"]]
            u = prior_txt[-1] if prior_txt else txt_items[0]
            user_sel = f"#{u['id']}" if u["id"] else f"input[name='{u['name']}']" if u["name"] else "input[type='text']:visible >> nth=0"
            pass_sel = f"#{pw['id']}" if pw["id"] else f"input[name='{pw['name']}']" if pw["name"] else "input[type='password']:visible >> nth=0"

    if not user_sel or not pass_sel:
        found = ", ".join(f"{x['tag']}[type={x['type']} id={x['id']}]" for x in inputs[:10])
        return False, f"Login inputs not found on portal ({info.get('url')}). Found: {found or 'none'}"

    # If no explicit button ID matched, find the first submit/image/button right after pass_sel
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

    # Enter credentials with real focus/typing so ASP.NET watermark / validation JS works cleanly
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

    # Click the exact button for form #1 (never fall back blindly to an unrelated image button)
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
        or cur_url.rstrip("/") == LOGIN_URL.rstrip("/").lower()
    ) and ("main.aspx" not in cur_url) and ("master" not in cur_url)

    if on_login_url and still_has_pwd:
        errs = post.get("errors") or []
        err_msg = " | ".join(errs[:3]) if errs else "Portal stayed on login page without an error message."
        btn_desc = btn_sel or "Enter"
        return False, f"Portal login did not complete ({err_msg}) [used {user_sel}/{pass_sel}/{btn_desc}]"

    return True, ""


async def find_attendance_table(page):
    """Find the innermost ECAP Subject / Held / Attend table across all frames."""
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
                if "Subject" in txt and "Held" in txt and "Attend" in txt:
                    if len(txt) < best_table_len:
                        tr_list = tbl.locator("tr")
                        tr_count = await tr_list.count()
                        rows = []
                        for r in range(tr_count):
                            cells = await tr_list.nth(r).locator("td, th").all_inner_texts()
                            cleaned = [re.sub(r"\s+", " ", c).strip() for c in cells]
                            if cleaned:
                                rows.append(cleaned)
                        has_subj = any(
                            len(c) >= 4 and c[0].isdigit() and "TOTAL" not in c[1].upper()
                            for c in rows
                        )
                        if has_subj:
                            best_table_len = len(txt)
                            best_rows = rows
                            best_body = await frame.locator("body").inner_text(timeout=1500)
        except Exception:
            continue

    return best_rows, best_body


async def find_roll_input_and_show(page):
    """Locate the frame that has the Roll Number input box and Show button."""
    show_selectors = [
        "input[value='Show' i]",
        "input[value*='Show' i]",
        "button:has-text('Show')",
        "a:has-text('Show')",
        "input[id*='btnShow' i]",
        "input[id*='Show' i]",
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


async def find_hidden_menu_urls(page) -> list[str]:
    """Scan all frames (including collapsed/hover menus) for Student Performance links."""
    urls = []
    for frame in page.frames:
        try:
            frame_url = frame.url or LOGIN_URL
            links = await frame.evaluate(
                """() => {
                    const out = [];
                    for (const a of document.querySelectorAll('a, area, td[onclick], div[onclick], li[onclick]')) {
                        const txt = (a.textContent || '').replace(/\\s+/g, ' ').trim();
                        const href = a.getAttribute('href') || '';
                        const onclick = a.getAttribute('onclick') || '';
                        const combined = (txt + ' ' + href + ' ' + onclick).toLowerCase();
                        if (
                            (combined.includes('performance') || combined.includes('studentpresent'))
                            && !combined.includes('past')
                        ) {
                            out.push({ txt, href, onclick });
                        }
                    }
                    return out;
                }"""
            )
            for item in links:
                href = item.get("href") or ""
                onclick = item.get("onclick") or ""
                if href and not href.lower().startswith("javascript:") and href != "#":
                    full = urljoin(frame_url, href)
                    if full not in urls:
                        urls.append(full)
                # Extract .aspx path from javascript/onclick if present
                m = re.search(r"['\"]([^'\"]*\.aspx[^'\"]*)['\"]", href + " " + onclick, re.I)
                if m:
                    full = urljoin(frame_url, m.group(1))
                    if full not in urls:
                        urls.append(full)
        except Exception:
            continue
    return urls


async def click_text_across_frames(page, labels: list[str], exclude_substrings: list[str] | None = None) -> bool:
    exclude_substrings = [e.lower() for e in (exclude_substrings or [])]
    for label in labels:
        pattern = re.compile(re.escape(label), re.IGNORECASE)
        for frame in page.frames:
            try:
                matches = frame.get_by_text(pattern)
                cnt = await matches.count()
                for idx in range(min(cnt, 8)):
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
                            if (out.length >= 20) break;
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
    return ", ".join(items[:15])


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
    return {"status": "ok", "service": "SRIT Attendance Tracker"}


@app.get("/api/diagnose")
async def diagnose_portal():
    """Safe diagnostic endpoint (never returns credentials) to verify portal selectors."""
    dialog_messages: list[str] = []
    async with async_playwright() as p:
        browser, page = await open_browser_page(p)
        page.on("dialog", lambda d: (dialog_messages.append(d.message), asyncio.create_task(d.dismiss())))
        try:
            await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1200)
            pre_info = await inspect_login_form(page)
            ok, reason = await perform_portal_login(page, dialog_messages)
            menu_urls = await find_hidden_menu_urls(page) if ok else []
            diag_items = await collect_frame_diagnostics(page) if ok else ""
            return {
                "login_page_url": pre_info.get("url"),
                "login_page_inputs": pre_info.get("inputs"),
                "login_ok": ok,
                "login_reason": reason,
                "post_login_url": page.url,
                "frame_urls": [f.url for f in page.frames],
                "detected_perf_urls": menu_urls,
                "detected_items": diag_items,
            }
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

            # Step 1: Check if Roll Number + Show page is already loaded
            frame, roll_box, show_btn = await find_roll_input_and_show(page)

            # Step 2: Try clicking ACADEMICS -> STUDENT PERFORMANCE (PRESENT)
            if not show_btn:
                await click_text_across_frames(page, ["ACADEMICS"])
                await page.wait_for_timeout(1200)

                # Also check if hidden menu URLs appeared after clicking ACADEMICS
                perf_urls = await find_hidden_menu_urls(page)
                for purl in perf_urls:
                    try:
                        await page.goto(purl, wait_until="domcontentloaded", timeout=12000)
                        await page.wait_for_timeout(1000)
                        frame, roll_box, show_btn = await find_roll_input_and_show(page)
                        if show_btn:
                            break
                    except Exception:
                        continue

            if not show_btn:
                clicked_perf = await click_text_across_frames(
                    page,
                    [
                        "STUDENT PERFORMANCE (PRESENT)",
                        "Student Performance (Present)",
                        "STUDENT PRESENT PERFORMANCE",
                        "STUDENT PERFORMANCE",
                    ],
                    exclude_substrings=["PAST"],
                )
                if not clicked_perf:
                    await click_text_across_frames(page, ["REPORTS", "STUDENTS", "PERFORMANCE"])
                    await page.wait_for_timeout(1200)
                    await click_text_across_frames(
                        page,
                        [
                            "STUDENT PERFORMANCE (PRESENT)",
                            "Student Performance (Present)",
                            "STUDENT PRESENT PERFORMANCE",
                            "STUDENT PERFORMANCE",
                        ],
                        exclude_substrings=["PAST"],
                    )
                await page.wait_for_timeout(1800)
                frame, roll_box, show_btn = await find_roll_input_and_show(page)

            # Step 3: Direct Webpros ECAP URL fallbacks
            if not show_btn:
                base_root = LOGIN_URL.rstrip("/")
                candidate_paths = [
                    "/Academics/StudentPerformance.aspx",
                    "/Academics/StudentPerformancePresent.aspx",
                    "/Academics/StudentPresentPerformance.aspx",
                    "/Academics/StudPerformance.aspx",
                    "/Academics/StudentPerformance1.aspx",
                ]
                for rel in candidate_paths:
                    try:
                        resp = await page.goto(base_root + rel, wait_until="domcontentloaded", timeout=10000)
                        if resp and resp.status == 200:
                            await page.wait_for_timeout(1000)
                            frame, roll_box, show_btn = await find_roll_input_and_show(page)
                            if show_btn:
                                break
                    except Exception:
                        continue

            if not show_btn or not roll_box:
                diag = await collect_frame_diagnostics(page)
                hint = f" (Detected items: {diag})" if diag else ""
                raise HTTPException(
                    status_code=502,
                    detail=f"Connected to SRIT portal, but could not open the attendance lookup page.{hint}",
                )

            # Step 4: Enter Roll Number and click Show
            await roll_box.click()
            await roll_box.fill("")
            await roll_box.type(roll, delay=20)
            await show_btn.click()

            # Step 5: Poll up to 10 seconds for the attendance table to appear
            rows, body_text = [], ""
            for _ in range(20):
                await asyncio.sleep(0.5)
                rows, body_text = await find_attendance_table(page)
                if rows:
                    break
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
