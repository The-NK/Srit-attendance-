import asyncio
import os
import re
from pathlib import Path
from typing import Optional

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
                    # Prefer the innermost table (smallest text length) so wrapper tables are skipped
                    if len(txt) < best_table_len:
                        tr_list = tbl.locator("tr")
                        tr_count = await tr_list.count()
                        rows = []
                        for r in range(tr_count):
                            cells = await tr_list.nth(r).locator("td, th").all_inner_texts()
                            cleaned = [re.sub(r"\s+", " ", c).strip() for c in cells]
                            if cleaned:
                                rows.append(cleaned)
                        # Verify at least one numbered subject row exists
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
                    # Find Roll Number text box in the same frame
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


async def click_text_across_frames(page, labels: list[str], exclude_substrings: list[str] | None = None) -> bool:
    """Click a visible element matching any label across all frames (supports a, td, span, div, li)."""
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


@app.get("/")
def serve_frontend():
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"status": "ok", "message": "SRIT Attendance Tracker API is running."}


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "SRIT Attendance Tracker"}


@app.post("/api/attendance")
async def fetch_attendance(req: AttendanceRequest):
    roll = (req.rollNumber or req.roll_number or req.username or "").strip().upper()
    if not roll:
        raise HTTPException(status_code=400, detail="Please enter a valid SRIT Roll Number.")

    dialog_messages: list[str] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        )
        context = await browser.new_context(viewport={"width": 1366, "height": 900})
        page = await context.new_page()

        # Only abort heavy media/fonts; keep images/scripts so ASP.NET image buttons work reliably
        await page.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in {"media", "font"}
            else route.continue_(),
        )

        async def handle_dialog(dialog):
            dialog_messages.append(dialog.message)
            await dialog.dismiss()

        page.on("dialog", handle_dialog)

        try:
            await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1200)

            # Authenticate via portal's primary login form (#txtId1 / #txtPwd1)
            logged_in_clicked = False
            if await page.locator("#txtId1").count() > 0:
                await page.fill("#txtId1", PORTAL_USER)
                await page.fill("#txtPwd1", PORTAL_PASS)
                for btn_sel in ["#imgBtn1", "#btnLogin1", "input[type='image']", "input[type='submit']"]:
                    btn = page.locator(btn_sel)
                    if await btn.count() > 0:
                        await btn.first.click()
                        logged_in_clicked = True
                        break
                if not logged_in_clicked:
                    await page.press("#txtPwd1", "Enter")
            else:
                user_inputs = page.locator("input[type='text']:visible")
                pass_inputs = page.locator("input[type='password']:visible")
                if await user_inputs.count() == 0 or await pass_inputs.count() == 0:
                    raise HTTPException(status_code=503, detail="SRIT portal is currently unavailable. Please try again.")
                await user_inputs.first.fill(PORTAL_USER)
                await pass_inputs.first.fill(PORTAL_PASS)
                for btn_sel in ["input[type='image']:visible", "input[type='submit']:visible", "button[type='submit']:visible"]:
                    btn = page.locator(btn_sel)
                    if await btn.count() > 0:
                        await btn.first.click()
                        logged_in_clicked = True
                        break
                if not logged_in_clicked:
                    await pass_inputs.first.press("Enter")

            try:
                await page.wait_for_load_state("networkidle", timeout=20000)
            except PlaywrightTimeout:
                await page.wait_for_timeout(2500)
            else:
                await page.wait_for_timeout(1200)

            if dialog_messages:
                raise HTTPException(
                    status_code=502,
                    detail="SRIT portal returned an alert during connection. Please try again.",
                )

            # Verify we moved past the login screen
            current_url = page.url.lower()
            still_on_login = (
                "default.aspx" in current_url
                or current_url.rstrip("/") == LOGIN_URL.rstrip("/").lower()
            ) and ("main.aspx" not in current_url) and ("master" not in current_url)
            if still_on_login and await page.locator("input[type='password']:visible").count() > 0:
                raise HTTPException(
                    status_code=502,
                    detail="Could not establish connection with SRIT portal. Please try again later.",
                )

            # Step 1: Check if Roll Number + Show page is already loaded
            frame, roll_box, show_btn = await find_roll_input_and_show(page)

            # Step 2: Navigate ACADEMICS -> STUDENT PERFORMANCE (PRESENT)
            if not show_btn:
                await click_text_across_frames(page, ["ACADEMICS"])
                await page.wait_for_timeout(1200)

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
                    # Expand sub-menus if nested under REPORTS or STUDENTS
                    await click_text_across_frames(page, ["REPORTS", "STUDENTS", "PERFORMANCE"])
                    await page.wait_for_timeout(1200)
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

                await page.wait_for_timeout(1800)
                frame, roll_box, show_btn = await find_roll_input_and_show(page)

            # Step 3: If menu click didn't reveal it, try direct known Webpros ECAP paths
            if not show_btn:
                base_root = LOGIN_URL.rstrip("/")
                candidate_paths = [
                    "/Academics/StudentPerformance.aspx",
                    "/Academics/StudentPerformancePresent.aspx",
                    "/Academics/StudentPresentPerformance.aspx",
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
            await roll_box.fill(roll)
            await show_btn.click()

            # Step 5: Poll up to 10 seconds for the attendance table to appear
            rows, body_text = [], ""
            for _ in range(20):
                await asyncio.sleep(0.5)
                rows, body_text = await find_attendance_table(page)
                if rows:
                    break
                # Check for "no record" message in the active frame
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
