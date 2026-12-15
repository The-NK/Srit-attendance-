import os
import re
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from playwright.async_api import TimeoutError as PlaywrightTimeout, async_playwright
from pydantic import BaseModel

app = FastAPI(title="SRIT ECAP Live Attendance App")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
LOGIN_URL = os.getenv("SRIT_ECAP_URL", "https://webprosindia.com/srit/")


class AttendanceRequest(BaseModel):
    rollNumber: Optional[str] = None
    roll_number: Optional[str] = None
    username: Optional[str] = None
    password: str


def parse_ecap_table(text_body: str, rows: list[list[str]], fallback_roll: str) -> dict:
    def extract(pattern: str, default: str = "") -> str:
        m = re.search(pattern, text_body, re.IGNORECASE)
        return m.group(1).strip() if m else default

    roll = extract(r"Roll\s*No\.?\s*:\s*([A-Z0-9]+)", fallback_roll).upper()
    name = extract(r"Name\s*:\s*([^\n\r]+?)(?:\s+Course\s*:|$)", "")
    course = extract(r"Course\s*:\s*([^\n\r]+?)(?:\s+Semester\s*:|$)", "B.Tech")
    semester = extract(r"Semester\s*:\s*([^\n\r]+?)(?:\s+Branch\s*:|$)", "")
    branch = extract(r"Branch\s*:\s*([^\n\r]+)", "B.Tech")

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
    """Search all frames for the ECAP Subject / Held / Attend table."""
    for frame in page.frames:
        try:
            tables = frame.locator("table")
            count = await tables.count()
            for i in range(count):
                tbl = tables.nth(i)
                txt = await tbl.inner_text(timeout=2000)
                if "Subject" in txt and "Held" in txt and "Attend" in txt:
                    tr_list = tbl.locator("tr")
                    tr_count = await tr_list.count()
                    rows = []
                    for r in range(tr_count):
                        cells = await tr_list.nth(r).locator("td, th").all_inner_texts()
                        cleaned = [c.strip() for c in cells]
                        if cleaned:
                            rows.append(cleaned)
                    body_text = await frame.locator("body").inner_text(timeout=2000)
                    return rows, body_text
        except Exception:
            continue
    return [], ""


@app.get("/")
def serve_frontend():
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return FileResponse(index_path)
    return {"status": "ok", "message": "SRIT ECAP Live Attendance API is running."}


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "SRIT ECAP Live Attendance App"}


@app.post("/api/attendance")
async def fetch_attendance(req: AttendanceRequest):
    roll = (req.rollNumber or req.roll_number or req.username or "").strip().upper()
    password = req.password

    if not roll or not password:
        raise HTTPException(status_code=400, detail="Roll Number and Password are required.")

    dialog_messages: list[str] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--single-process",
            ],
        )
        context = await browser.new_context(viewport={"width": 1280, "height": 900})
        page = await context.new_page()

        # Block heavy assets (images/fonts/media) to keep memory low & sync fast on free hosting
        await page.route(
            "**/*",
            lambda route: route.abort()
            if route.request.resource_type in {"image", "media", "font"}
            else route.continue_(),
        )

        async def handle_dialog(dialog):
            dialog_messages.append(dialog.message)
            await dialog.dismiss()

        page.on("dialog", handle_dialog)

        try:
            await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1000)

            # Webpros ECAP login page: Employee login is #txtId1/#txtPwd1, Student login is #txtId2/#txtPwd2
            if await page.locator("#txtId2").count() > 0:
                await page.fill("#txtId2", roll)
                await page.fill("#txtPwd2", password)
                if await page.locator("#imgBtn2").count() > 0:
                    await page.click("#imgBtn2")
                elif await page.locator("#btnLogin2").count() > 0:
                    await page.click("#btnLogin2")
                else:
                    await page.press("#txtPwd2", "Enter")
            else:
                user_inputs = page.locator("input[type='text']")
                pass_inputs = page.locator("input[type='password']")
                idx = 1 if await user_inputs.count() >= 2 else 0
                await user_inputs.nth(idx).fill(roll)
                await pass_inputs.nth(idx).fill(password)
                await pass_inputs.nth(idx).press("Enter")

            try:
                await page.wait_for_load_state("networkidle", timeout=20000)
            except PlaywrightTimeout:
                await page.wait_for_timeout(2500)

            if dialog_messages:
                msg = dialog_messages[-1]
                raise HTTPException(status_code=401, detail=f"ECAP login message: {msg}")

            # Check if still on login page
            current_url = page.url.lower()
            still_on_login = (
                "default.aspx" in current_url
                or current_url.rstrip("/") == LOGIN_URL.rstrip("/").lower()
            ) and ("main.aspx" not in current_url)
            if still_on_login and await page.locator("input[type='password']").count() > 0:
                err_txt = ""
                for sel in ["#lblError2", "#lblMsg", "#lblError", ".error", "span[style*='Red' i]"]:
                    loc = page.locator(sel)
                    if await loc.count() > 0:
                        t = (await loc.first.inner_text()).strip()
                        if t:
                            err_txt = t
                            break
                raise HTTPException(
                    status_code=401,
                    detail=err_txt or "Invalid SRIT Roll Number or Password.",
                )

            # Step 1: Check if attendance table is already visible
            rows, body_text = await find_attendance_table(page)

            # Step 2: Click ACADEMICS top menu (if present), then Student Performance / Attendance link
            if not rows:
                for frame in page.frames:
                    try:
                        acad = frame.locator("a:has-text('ACADEMICS'), td:has-text('ACADEMICS')")
                        if await acad.count() > 0:
                            await acad.first.click(timeout=3000)
                            await page.wait_for_timeout(1200)
                            break
                    except Exception:
                        continue

                menu_labels = [
                    "STUDENT PERFORMANCE (PRESENT)",
                    "Student Performance (Present)",
                    "STUDENT PERFORMANCE",
                    "Student Performance",
                    "Attendance",
                    "ATTENDANCE",
                ]
                clicked_menu = False
                for frame in page.frames:
                    for label in menu_labels:
                        try:
                            link = frame.locator(f"a:has-text('{label}')")
                            if await link.count() > 0:
                                await link.first.click(timeout=4000)
                                clicked_menu = True
                                await page.wait_for_timeout(2000)
                                break
                        except Exception:
                            continue
                    if clicked_menu:
                        break

                # Step 3: If frame has Roll Number input + Show button, fill & click Show
                for frame in page.frames:
                    try:
                        show_btn = frame.locator(
                            "input[value*='Show' i], button:has-text('Show'), a:has-text('Show')"
                        )
                        if await show_btn.count() > 0:
                            roll_box = frame.locator("input[type='text']")
                            if await roll_box.count() > 0:
                                current_val = (await roll_box.first.input_value()).strip()
                                if not current_val or current_val.upper() != roll:
                                    await roll_box.first.fill(roll)
                            await show_btn.first.click(timeout=5000)
                            await page.wait_for_timeout(2500)
                            break
                    except Exception:
                        continue

                rows, body_text = await find_attendance_table(page)

            if not rows:
                # Collect visible menu link names to help troubleshoot if SRIT renames a menu item
                visible_links = []
                for frame in page.frames:
                    try:
                        links = await frame.locator("a").all_inner_texts()
                        for l in links:
                            cleaned = re.sub(r"\s+", " ", l).strip()
                            if cleaned and cleaned not in visible_links and len(visible_links) < 15:
                                visible_links.append(cleaned)
                    except Exception:
                        continue
                hint = f" Visible links: {', '.join(visible_links[:10])}" if visible_links else ""
                raise HTTPException(
                    status_code=502,
                    detail=f"Logged into SRIT ECAP, but could not locate the attendance table.{hint}",
                )

            data = parse_ecap_table(body_text, rows, roll)
            if not data["subjects"]:
                raise HTTPException(
                    status_code=404,
                    detail="Attendance table found on ECAP, but no subject rows could be parsed.",
                )

            return data

        except HTTPException:
            raise
        except PlaywrightTimeout:
            raise HTTPException(
                status_code=504,
                detail="SRIT ECAP server took too long to respond. Please try again in a few seconds.",
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"ECAP Sync error: {str(e)}")
        finally:
            await browser.close()
