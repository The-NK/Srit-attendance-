import asyncio
import base64
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urljoin, urlparse

try:
    import resource
except ImportError:  # resource is Unix-only; Windows verification hosts skip RSS via getrusage.
    resource = None

import httpx
from bs4 import BeautifulSoup
from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("srit-attendance")

BASE_DIR = Path(__file__).resolve().parent
LOGIN_URL = "https://webprosindia.com/srit/default.aspx?ReturnUrl=%2fsrit%2f"
PORTAL_BASE_URL = "https://webprosindia.com/srit/"
STUDENT_PROFILE_PATH = "Academics/StudentProfile.aspx"
DEFAULT_AES_KEY = "8701661282118308"

ALLOWED_ECAP_HOST = "webprosindia.com"
ALLOWED_ECAP_STATIC_PATHS = {
    "/srit/default.aspx",
    "/srit/main.aspx",
    "/srit/academics/studentprofile.aspx",
}
ALLOWED_ECAP_ASHX_RE = re.compile(r"^/srit/ajax/studentprofile,[^/?#]+\.ashx$", re.IGNORECASE)
STRIPPED_SECTION_IDS = (
    "divProfile_Past",
    "divProfile_Fees",
    "divProfile_Backlogs",
    "divProfile_Outings",
    "divProfile_Counseling",
    "divProfile_DisciplinaryAction",
)

APP_VERSION = "4.3-stale-session-fix"
STARTED_AT = time.monotonic()

SESSION_POOL_SIZE = max(1, min(10, int(os.getenv("ECAP_SESSION_POOL_SIZE", "4"))))
SESSION_ACQUIRE_TIMEOUT = float(os.getenv("ECAP_ACQUIRE_TIMEOUT", "25"))
UPSTREAM_TIMEOUT = float(os.getenv("ECAP_UPSTREAM_TIMEOUT", "20"))
SESSION_IDLE_TTL_SECONDS = max(60, int(os.getenv("ECAP_SESSION_IDLE_TTL", "900")))
SESSION_MAX_AGE_SECONDS = max(300, int(os.getenv("ECAP_SESSION_MAX_AGE", "3600")))
CACHE_TTL_SECONDS = max(0, int(os.getenv("CACHE_TTL_SECONDS", "300")))
CACHE_MAX_ENTRIES = max(50, int(os.getenv("CACHE_MAX_ENTRIES", "1000")))
RATE_LIMIT_PER_MINUTE = max(5, int(os.getenv("RATE_LIMIT_PER_MINUTE", "15")))

AUTHOR_COOKIE_NAME = "srit_author_session"
AUTHOR_SESSION_TTL = max(300, int(os.getenv("AUTHOR_SESSION_TTL", str(7 * 86400))))

ALLOWED_ORIGINS = [
    o.strip().rstrip("/")
    for o in os.getenv(
        "ALLOWED_ORIGINS",
        "https://srit-ecap-attendance.onrender.com,http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if o.strip()
]

ROLL_REGEX = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,31}$")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'>"
    "<rect width='64' height='64' rx='16' fill='#1857c0'/>"
    "<text x='50%' y='54%' dominant-baseline='middle' text-anchor='middle' "
    "font-family='system-ui,sans-serif' font-weight='800' font-size='28' fill='#fff'>4G</text>"
    "</svg>"
)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def get_portal_credentials() -> tuple[str, str]:
    """Read ECAP credentials strictly from environment variables (never hardcoded)."""
    user = os.getenv("ECAP_PORTAL_USER", "").strip()
    pwd = os.getenv("ECAP_PORTAL_PASS", "").strip()
    return user, pwd


def assert_allowed_ecap_url(url: str, require_profile_method: bool = False) -> str:
    """Enforce strict upstream allowlist: only ECAP login & Academics/StudentProfile."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path_lower = (parsed.path or "").lower()

    if parsed.scheme != "https" or host != ALLOWED_ECAP_HOST:
        logger.warning("Blocked disallowed upstream host/scheme: %s", host)
        raise HTTPException(status_code=502, detail="Blocked disallowed upstream portal request.")

    if require_profile_method:
        if not ALLOWED_ECAP_ASHX_RE.match(parsed.path or ""):
            raise HTTPException(status_code=502, detail="Blocked disallowed upstream portal endpoint.")
        qs = parse_qs(parsed.query)
        if qs.get("_method") != ["ShowStudentProfileNew"]:
            raise HTTPException(status_code=502, detail="Blocked disallowed upstream portal method.")
        return url

    if path_lower in ALLOWED_ECAP_STATIC_PATHS or ALLOWED_ECAP_ASHX_RE.match(parsed.path or ""):
        return url

    logger.warning("Blocked disallowed upstream path: %s", path_lower)
    raise HTTPException(status_code=502, detail="Blocked disallowed upstream portal path.")


def get_admin_secret() -> str:
    return os.getenv("ADMIN_SECRET", "").strip()


def _author_signing_key(secret: str) -> bytes:
    return hmac.new(secret.encode("utf-8"), b"srit-author-cookie-v1", hashlib.sha256).digest()


def create_author_token(secret: str) -> str:
    exp = int(time.time()) + AUTHOR_SESSION_TTL
    nonce = secrets.token_hex(12)
    payload = f"{exp}.{nonce}"
    sig = hmac.new(_author_signing_key(secret), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_author_token(token: Optional[str], secret: str) -> bool:
    if not token or not secret:
        return False
    parts = token.split(".")
    if len(parts) != 3:
        return False
    exp_str, nonce, provided_sig = parts
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    payload = f"{exp_str}.{nonce}"
    expected_sig = hmac.new(_author_signing_key(secret), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected_sig, provided_sig)


def is_author_request(request: Request) -> bool:
    secret = get_admin_secret()
    if not secret:
        return False
    header_key = (request.headers.get("x-admin-key") or "").strip()
    if header_key and hmac.compare_digest(header_key.encode("utf-8"), secret.encode("utf-8")):
        return True
    cookie_token = request.cookies.get(AUTHOR_COOKIE_NAME)
    return verify_author_token(cookie_token, secret)


def require_author(request: Request) -> None:
    if not is_author_request(request):
        raise HTTPException(status_code=401, detail="Author authentication required.")


def enforce_same_origin(request: Request, allow_author_bypass: bool = True) -> None:
    """Block cross-site requests and direct automated scraping outside the web app."""
    if allow_author_bypass and is_author_request(request):
        return

    sec_fetch_site = (request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch_site and sec_fetch_site not in ("same-origin", "none"):
        raise HTTPException(status_code=403, detail="Cross-site requests are not allowed.")

    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower() or request.url.scheme
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).strip()
    same_origin = f"{proto}://{host}".rstrip("/") if host else ""
    valid_origins = set(ALLOWED_ORIGINS)
    if same_origin:
        valid_origins.add(same_origin)

    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    referer = (request.headers.get("referer") or "").strip()

    if origin:
        if origin not in valid_origins:
            raise HTTPException(status_code=403, detail="Unauthorized request origin.")
        return

    if referer:
        ref_parsed = urlparse(referer)
        ref_origin = f"{ref_parsed.scheme}://{ref_parsed.netloc}".rstrip("/")
        if ref_origin in valid_origins:
            return
        raise HTTPException(status_code=403, detail="Unauthorized request referer.")

    raise HTTPException(
        status_code=403,
        detail="Direct automated API access is blocked. Please open the SRIT Attendance web app.",
    )


class AttendanceRequest(BaseModel):
    rollNumber: Optional[str] = None
    roll_number: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    forceRefresh: bool = False


class AuthorLoginRequest(BaseModel):
    passcode: str


class StudentFeaturesUpdate(BaseModel):
    manualPaste: Optional[bool] = None
    addSubject: Optional[bool] = None
    exportImport: Optional[bool] = None
    demoStudent: Optional[bool] = None


class AdminConfigUpdate(BaseModel):
    maintenanceMode: Optional[bool] = None
    maintenanceMessage: Optional[str] = None
    announcement: Optional[str] = None
    studentFeatures: Optional[StudentFeaturesUpdate] = None
    studentToolsEnabled: Optional[bool] = None


class RuntimeConfig:
    """In-memory runtime controls managed exclusively by the Author."""

    def __init__(self) -> None:
        self.maintenance_mode: bool = _env_bool("DEFAULT_MAINTENANCE_MODE", False)
        self.maintenance_message: str = os.getenv(
            "DEFAULT_MAINTENANCE_MESSAGE",
            "Attendance tracker is temporarily paused for maintenance. Please check back shortly.",
        ).strip()[:240]
        self.announcement: str = os.getenv("DEFAULT_ANNOUNCEMENT", "").strip()[:300]
        self.student_tools_enabled: bool = _env_bool("ENABLE_STUDENT_TOOLS", True)
        self.student_features: dict[str, bool] = {
            "manualPaste": _env_bool("ALLOW_STUDENT_MANUAL_PASTE", False),
            "addSubject": _env_bool("ALLOW_STUDENT_ADD_SUBJECT", False),
            "exportImport": _env_bool("ALLOW_STUDENT_EXPORT_IMPORT", False),
            "demoStudent": _env_bool("ALLOW_STUDENT_DEMO_STUDENT", False),
        }

    def update(self, cfg: AdminConfigUpdate) -> None:
        if cfg.maintenanceMode is not None:
            self.maintenance_mode = bool(cfg.maintenanceMode)
        if cfg.maintenanceMessage is not None:
            msg = cfg.maintenanceMessage.strip()[:240]
            self.maintenance_message = msg or "Attendance tracker is temporarily paused for maintenance."
        if cfg.announcement is not None:
            self.announcement = cfg.announcement.strip()[:300]
        if cfg.studentToolsEnabled is not None:
            self.student_tools_enabled = bool(cfg.studentToolsEnabled)
        if cfg.studentFeatures is not None:
            for field in ("manualPaste", "addSubject", "exportImport", "demoStudent"):
                val = getattr(cfg.studentFeatures, field)
                if val is not None:
                    self.student_features[field] = bool(val)

    def public_dict(self, is_author: bool) -> dict[str, Any]:
        return {
            "isAuthor": is_author,
            "authorConfigured": bool(get_admin_secret()),
            "maintenanceMode": self.maintenance_mode,
            "maintenanceMessage": self.maintenance_message if self.maintenance_mode or is_author else "",
            "announcement": self.announcement,
            "studentToolsEnabled": bool(self.student_tools_enabled and _env_bool("ENABLE_STUDENT_TOOLS", True)),
            "studentFeatures": dict(self.student_features),
        }


class BoundedTTLCache:
    """Memory-bounded LRU cache with per-entry TTL."""

    def __init__(self, max_entries: int = 1000, ttl_seconds: int = 300) -> None:
        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._store: OrderedDict[str, tuple[float, dict[str, Any]]] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[tuple[dict[str, Any], int]]:
        if self.ttl_seconds <= 0:
            return None
        entry = self._store.get(key)
        if entry is None:
            self.misses += 1
            return None
        stored_at, value = entry
        age = time.monotonic() - stored_at
        if age > self.ttl_seconds:
            self._store.pop(key, None)
            self.misses += 1
            return None
        self._store.move_to_end(key)
        self.hits += 1
        return value, int(age)

    def set(self, key: str, value: dict[str, Any]) -> None:
        if self.ttl_seconds <= 0:
            return
        now = time.monotonic()
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = (now, value)
        # Opportunistically evict expired entries from the oldest end first
        while self._store:
            oldest_key, (oldest_ts, _) = next(iter(self._store.items()))
            if now - oldest_ts > self.ttl_seconds or len(self._store) > self.max_entries:
                self._store.pop(oldest_key, None)
            else:
                break

    def clear(self) -> int:
        count = len(self._store)
        self._store.clear()
        return count

    def stats(self) -> dict[str, int]:
        return {
            "entries": len(self._store),
            "maxEntries": self.max_entries,
            "ttlSeconds": self.ttl_seconds,
            "hits": self.hits,
            "misses": self.misses,
        }


class BoundedRateLimiter:
    """Memory-bounded per-IP sliding window rate limiter."""

    def __init__(self, max_requests: int = 30, window_seconds: float = 60.0, max_ips: int = 5000) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_ips = max_ips
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, ip: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets.get(ip)
        if bucket is None:
            bucket = deque()
            self._buckets[ip] = bucket
        else:
            self._buckets.move_to_end(ip)

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(self.window_seconds - (now - bucket[0])) + 1)
            return False, retry_after

        bucket.append(now)

        while len(self._buckets) > self.max_ips:
            self._buckets.popitem(last=False)

        return True, 0


def get_memory_rss_mb() -> float:
    """Read current process resident memory (RSS) in MiB."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return round(kb / 1024.0, 2)
    except OSError:
        pass
    if resource is None:
        if os.name == "nt":
            try:
                import ctypes
                from ctypes import wintypes

                class ProcessMemoryCounters(ctypes.Structure):
                    _fields_ = [
                        ("cb", wintypes.DWORD),
                        ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t),
                        ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t),
                        ("PeakPagefileUsage", ctypes.c_size_t),
                    ]

                counters = ProcessMemoryCounters()
                counters.cb = ctypes.sizeof(counters)
                kernel = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel.GetCurrentProcess.restype = wintypes.HANDLE
                psapi = ctypes.WinDLL("psapi", use_last_error=True)
                psapi.GetProcessMemoryInfo.argtypes = [
                    wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD,
                ]
                if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                    return round(counters.WorkingSetSize / (1024 * 1024), 2)
            except (OSError, AttributeError, ValueError):
                pass
        return 0.0
    usage_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(usage_kb / 1024.0, 2)


def encrypt_ecap_password(plaintext: str, aes_key: str = DEFAULT_AES_KEY) -> str:
    """Replicate WebPros ECAP client-side CryptoJS AES-128-CBC + PKCS7 encryption."""
    key_bytes = aes_key.encode("utf-8")
    padder = sym_padding.PKCS7(128).padder()
    padded = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    cipher = Cipher(algorithms.AES(key_bytes), modes.CBC(key_bytes))
    encryptor = cipher.encryptor()
    encrypted = encryptor.update(padded) + encryptor.finalize()
    return base64.b64encode(encrypted).decode("ascii")


def ajaxpro_encode(value: str) -> str:
    """Match WebPros common.ashx enc() encoding."""
    return str(value).replace("%", "%26").replace("=", "%3D")


def decode_ajaxpro_response(raw_text: str) -> str:
    """Decode AjaxPro single-quoted JavaScript string response safely without eval."""
    s = raw_text.strip()
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        inner = s[1:-1]

        def _unescape(match: re.Match[str]) -> str:
            seq = match.group(1)
            if seq == "'":
                return "'"
            if seq == '"':
                return '"'
            if seq == "\\":
                return "\\"
            if seq == "r":
                return "\r"
            if seq == "n":
                return "\n"
            if seq == "t":
                return "\t"
            if seq == "/":
                return "/"
            if seq.startswith("u") and len(seq) == 5:
                try:
                    return chr(int(seq[1:], 16))
                except ValueError:
                    return match.group(0)
            return seq

        return re.sub(r"\\(u[0-9a-fA-F]{4}|['\"\\rnt/])", _unescape, inner)
    return s


def extract_aes_key_from_html(html: str) -> str:
    """Extract client-side CryptoJS key from default.aspx with safe fallback."""
    m = re.search(r"CryptoJS\.enc\.Utf8\.parse\(\s*['\"]([^'\"]{16,32})['\"]\s*\)", html)
    return m.group(1) if m else DEFAULT_AES_KEY


def parse_ecap_table(
    text_body: str,
    rows: list[list[str]],
    fallback_roll: str,
    bio_meta: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    """Strict header-aware parser for SRIT ECAP attendance tables."""
    bio = bio_meta or {}

    def extract(pattern: str, default: str = "") -> str:
        m = re.search(pattern, text_body, re.IGNORECASE)
        return re.sub(r"\s+", " ", m.group(1)).strip() if m else default

    roll = (
        bio.get("rollNumber")
        or extract(
            r"(?:Roll\s*No\.?|H\.?T\.?\s*No\.?|Regd\.?\s*No\.?)\s*[:\-]\s*([A-Z0-9]+)",
            fallback_roll,
        )
    ).upper()
    name = bio.get("name") or extract(
        r"(?:Student\s*)?Name\s*[:\-]\s*([A-Za-z][A-Za-z.\s]{1,50}?)(?:\s+(?:Course|Roll\s*No|Father|Branch|Semester|Gender|DOB)\s*[:\-]|[\n\r]|$)",
        "",
    )
    course = bio.get("course") or extract(
        r"Course\s*[:\-]\s*([^\n\r]{2,30}?)(?:\s+(?:Semester|Branch|Year)\s*[:\-]|$)",
        "B.Tech",
    )
    semester = bio.get("semester") or extract(
        r"(?:Semester|Year\s*/\s*Sem)\s*[:\-]\s*([^\n\r]{2,25}?)(?:\s+(?:Branch|Section|Course)\s*[:\-]|$)",
        "",
    )
    branch = bio.get("branch") or extract(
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
        "subjects": subjects,
    }


def extract_bio_name_only(soup: BeautifulSoup) -> dict[str, str]:
    """Extract strictly Roll Number and Student Name from #divProfile_BioData and discard all other personal data."""
    bio_div = soup.find(id="divProfile_BioData")
    if not bio_div:
        return {}

    meta: dict[str, str] = {}
    key_map = {
        "rollno": "rollNumber",
        "roll no": "rollNumber",
        "name": "name",
        "student name": "name",
    }

    for tr in bio_div.find_all("tr"):
        cells = [re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip() for td in tr.find_all(["td", "th"])]
        i = 0
        while i < len(cells):
            label = cells[i].rstrip(":").strip().lower()
            field = key_map.get(label)
            if field and i + 1 < len(cells):
                if cells[i + 1] == ":" and i + 2 < len(cells):
                    val = cells[i + 2].strip()
                    i += 3
                else:
                    val = cells[i + 1].lstrip(":").strip()
                    i += 2
                if val and field not in meta:
                    meta[field] = val
            else:
                i += 1
    # Immediately destroy personal BioData DOM node after extracting RollNo + Name
    bio_div.decompose()
    return meta


def extract_present_attendance_rows(soup: BeautifulSoup) -> list[list[str]]:
    """Extract the leaf attendance table strictly from PERFORMANCE (Present)."""
    present_div = soup.find(id="divProfile_Present")
    if present_div is None:
        return []

    best_rows: list[list[str]] = []
    best_score = -1

    for tbl in present_div.find_all("table"):
        # Skip wrapper tables containing nested tables
        if tbl.find("table"):
            continue

        rows: list[list[str]] = []
        for tr in tbl.find_all("tr"):
            cells = [
                re.sub(r"\s+", " ", td.get_text(" ", strip=True)).strip()
                for td in tr.find_all(["td", "th"])
            ]
            if cells:
                rows.append(cells)

        if len(rows) < 2:
            continue

        head_text = " ".join(" ".join(r) for r in rows[:3]).lower()
        if (
            ("subject" in head_text or "course" in head_text)
            and ("held" in head_text or "conduct" in head_text or "total" in head_text)
            and ("attend" in head_text or "present" in head_text)
        ):
            parsed_try = parse_ecap_table("", rows, "TEST")
            score = len(parsed_try["subjects"])
            if score > best_score:
                best_score = score
                best_rows = rows

    return best_rows


def parse_profile_html(profile_html: str, roll: str) -> tuple[dict[str, Any], list[list[str]]]:
    """Strip all non-attendance ECAP sections immediately and return strictly Roll Number, Name, and Present Attendance."""
    soup = BeautifulSoup(profile_html, "lxml")

    # 1. Immediately destroy all sensitive/unrelated sections & student photo tags from memory
    for section_id in STRIPPED_SECTION_IDS:
        sec = soup.find(id=section_id)
        if sec is not None:
            sec.decompose()
    for img in soup.find_all("img"):
        img.decompose()

    # Check short error responses (e.g. "Invalid rollnumber !") before stripping BioData
    if soup.find(id="divProfile_Present") is None and soup.find(id="divProfile_BioData") is None:
        short_text = soup.get_text(" ", strip=True)
        if re.search(r"invalid\s+roll\s*number|no\s+records?\s+found|not\s+found", short_text, re.I) and len(short_text) < 250:
            raise HTTPException(
                status_code=404,
                detail=f"No attendance record found for Roll Number {roll}. Please check the Roll Number.",
            )

    # 2. Extract ONLY Roll Number + Name from BioData (and decompose BioData immediately)
    bio_meta = extract_bio_name_only(soup)

    # 3. Extract ONLY current semester attendance rows from PERFORMANCE (Present)
    rows = extract_present_attendance_rows(soup)

    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"Could not find current semester attendance table for Roll Number {roll}.",
        )

    data = parse_ecap_table("", rows, roll, bio_meta=bio_meta)
    if not data["subjects"]:
        raise HTTPException(
            status_code=404,
            detail=f"No subject attendance rows found for Roll Number {roll}.",
        )
    return data, rows


class EcapSession:
    """Single reusable authenticated HTTP session locked strictly to SRIT ECAP StudentProfile."""

    def __init__(self, session_id: int) -> None:
        self.session_id = session_id
        self.client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=httpx.Timeout(connect=15.0, read=UPSTREAM_TIMEOUT, write=10.0, pool=10.0),
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=2, keepalive_expiry=90.0),
            headers={"User-Agent": USER_AGENT},
        )
        self.authenticated = False
        self.ashx_url: Optional[str] = None
        self.last_login_at: float = 0.0
        self.last_used_at: float = 0.0

    async def close(self) -> None:
        await self.client.aclose()

    def _invalidate(self) -> None:
        self.authenticated = False
        self.ashx_url = None
        self.last_login_at = 0.0
        self.last_used_at = 0.0
        self.client.cookies.clear()

    def _needs_proactive_refresh(self) -> bool:
        if not self.authenticated or not self.ashx_url:
            return True
        now = time.monotonic()
        # IIS ASP.NET SessionState expires after ~20m idle even while frmAuth stays valid
        if self.last_used_at and (now - self.last_used_at) >= SESSION_IDLE_TTL_SECONDS:
            return True
        if self.last_login_at and (now - self.last_login_at) >= SESSION_MAX_AGE_SECONDS:
            return True
        return False

    async def _safe_request(
        self,
        method: str,
        url: str,
        *,
        follow_redirects: bool = False,
        require_profile_method: bool = False,
        **kwargs: Any,
    ) -> httpx.Response:
        """Validate every upstream URL and every redirect hop against the strict ECAP allowlist."""
        current_url = assert_allowed_ecap_url(url, require_profile_method=require_profile_method)
        resp = await self.client.request(method, current_url, **kwargs)
        if not follow_redirects:
            return resp

        hops = 0
        while resp.status_code in (301, 302, 303, 307, 308) and hops < 3:
            location = resp.headers.get("location")
            if not location:
                break
            next_url = urljoin(str(resp.url), location)
            assert_allowed_ecap_url(next_url)
            resp = await self.client.get(next_url)
            hops += 1
        return resp

    def _looks_like_session_expired(self, resp: httpx.Response) -> bool:
        if resp.status_code in (301, 302, 303, 307, 308, 401, 403):
            return True
        loc = (resp.headers.get("location") or "").lower()
        if "default.aspx" in loc or "login" in loc:
            return True
        raw = resp.text.strip()
        if not raw or raw.lower() in ("null", "undefined", "''", '""'):
            return True
        body_prefix = raw[:500].lower()
        # IIS returns HTTP 200 with AjaxPro r.error/NullReferenceException when ASP.NET_SessionId expires
        if (
            "ajax_error" in body_prefix
            or "r.error" in body_prefix
            or "nullreferenceexception" in body_prefix
            or "object reference not set" in body_prefix
            or "session expired" in body_prefix
            or "server error in" in body_prefix
        ):
            return True
        if "object moved" in body_prefix and "default.aspx" in body_prefix:
            return True
        if "<form" in body_prefix and "txtpwd1" in body_prefix:
            return True
        # Valid AjaxPro string payloads from ShowStudentProfileNew are JS-quoted strings ('...')
        if not (raw.startswith("'") or raw.startswith('"')):
            return True
        return False

    async def login(self) -> tuple[bool, str]:
        """Authenticate via pure HTTP POST and discover strictly the StudentProfile AjaxPro endpoint."""
        portal_user, portal_pass = get_portal_credentials()
        if not portal_user or not portal_pass:
            raise HTTPException(
                status_code=503,
                detail="Attendance service is not configured yet. Please contact the Author.",
            )

        self._invalidate()

        login_get = await self._safe_request("GET", LOGIN_URL, follow_redirects=True)
        if login_get.status_code != 200:
            return False, f"SRIT portal login page returned HTTP {login_get.status_code}."

        login_html = login_get.text
        soup = BeautifulSoup(login_html, "lxml")

        form_data: dict[str, str] = {}
        for hidden in soup.find_all("input", {"type": "hidden"}):
            name = hidden.get("name")
            if name:
                form_data[name] = hidden.get("value", "")

        aes_key = extract_aes_key_from_html(login_html)
        encrypted_pass = encrypt_ecap_password(portal_pass, aes_key=aes_key)

        form_data.update(
            {
                "txtId1": portal_user,
                "txtPwd1": encrypted_pass,
                "hdnpwd1": encrypted_pass,
                "imgBtn1.x": "15",
                "imgBtn1.y": "10",
            }
        )

        post_resp = await self._safe_request(
            "POST",
            str(login_get.url),
            data=form_data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Referer": str(login_get.url),
            },
            follow_redirects=True,
        )

        final_url = str(post_resp.url).lower()
        has_auth_cookie = any(c.name.lower() == "frmauth" for c in self.client.cookies.jar)
        if not has_auth_cookie and "main.aspx" not in final_url:
            return False, "Portal authentication failed. Please verify ECAP credentials in Render."

        profile_url = urljoin(PORTAL_BASE_URL, STUDENT_PROFILE_PATH)
        prof_resp = await self._safe_request("GET", profile_url, follow_redirects=True)
        if prof_resp.status_code != 200 or "default.aspx" in str(prof_resp.url).lower():
            return False, "Logged in to SRIT portal, but could not load StudentProfile."

        m = re.search(r"src=[\"']([^\"']*StudentProfile[^\"']*\.ashx)[\"']", prof_resp.text, re.I)
        if not m:
            return False, "StudentProfile Ajax endpoint not found on portal page."

        discovered_url = assert_allowed_ecap_url(urljoin(str(prof_resp.url), m.group(1)))
        now = time.monotonic()
        self.ashx_url = discovered_url
        self.authenticated = True
        self.last_login_at = now
        self.last_used_at = now
        logger.info("ECAP session #%d authenticated (StudentProfile locked)", self.session_id)
        return True, ""

    async def fetch_profile_html(self, roll: str) -> str:
        """Fetch raw StudentProfile HTML strictly via ShowStudentProfileNew (isImageDisplay=false)."""
        if self._needs_proactive_refresh():
            ok, reason = await self.login()
            if not ok:
                raise HTTPException(status_code=502, detail=reason)

        payload = f"RollNo={ajaxpro_encode(roll)}\r\nisImageDisplay=false"
        headers = {
            "Content-Type": "text/plain; charset=utf-8",
            "Referer": urljoin(PORTAL_BASE_URL, STUDENT_PROFILE_PATH),
        }

        for attempt in range(2):
            endpoint = f"{self.ashx_url}?_method=ShowStudentProfileNew&_session=rw"
            resp = await self._safe_request(
                "POST",
                endpoint,
                require_profile_method=True,
                content=payload.encode("utf-8"),
                headers=headers,
            )

            if self._looks_like_session_expired(resp):
                self._invalidate()
                if attempt == 0:
                    logger.info("ECAP session #%d stale/expired (HTTP %d); re-authenticating...", self.session_id, resp.status_code)
                    ok, reason = await self.login()
                    if not ok:
                        raise HTTPException(status_code=502, detail=reason)
                    continue
                raise HTTPException(status_code=502, detail="SRIT portal session expired. Please try again.")

            if resp.status_code != 200:
                self._invalidate()
                raise HTTPException(
                    status_code=502,
                    detail="SRIT portal is temporarily unavailable. Please try again.",
                )

            decoded = decode_ajaxpro_response(resp.text)
            decoded_low = decoded.lower()
            looks_valid_profile = ("divprofile_present" in decoded_low) or ("divprofile_biodata" in decoded_low)
            looks_not_found = bool(re.search(r"invalid\s+roll\s*number|no\s+records?\s+found|not\s+found", decoded_low))
            if not decoded.strip() or (not looks_valid_profile and not looks_not_found):
                self._invalidate()
                if attempt == 0:
                    logger.info("ECAP session #%d returned unexpected profile payload; re-authenticating...", self.session_id)
                    ok, reason = await self.login()
                    if not ok:
                        raise HTTPException(status_code=502, detail=reason)
                    continue
                raise HTTPException(status_code=502, detail="SRIT portal returned an unexpected response. Please try again.")

            self.last_used_at = time.monotonic()
            return decoded

        self._invalidate()
        raise HTTPException(status_code=502, detail="Failed to retrieve attendance from SRIT portal.")


class EcapSessionPool:
    """Lazy, bounded pool of reusable authenticated ECAP HTTP sessions."""

    def __init__(self, max_sessions: int = 4) -> None:
        self.max_sessions = max_sessions
        self._idle: asyncio.Queue[EcapSession] = asyncio.Queue(maxsize=max_sessions)
        self._all_sessions: list[EcapSession] = []
        self._create_lock = asyncio.Lock()
        self._in_use = 0

    async def acquire(self, timeout: float = SESSION_ACQUIRE_TIMEOUT) -> EcapSession:
        try:
            session = self._idle.get_nowait()
            self._in_use += 1
            return session
        except asyncio.QueueEmpty:
            pass

        async with self._create_lock:
            if len(self._all_sessions) < self.max_sessions:
                session = EcapSession(session_id=len(self._all_sessions) + 1)
                self._all_sessions.append(session)
                self._in_use += 1
                return session

        try:
            session = await asyncio.wait_for(self._idle.get(), timeout=timeout)
            self._in_use += 1
            return session
        except asyncio.TimeoutError:
            raise HTTPException(
                status_code=503,
                detail="Server is handling high student traffic right now. Please try again in a few seconds.",
            )

    def release(self, session: EcapSession) -> None:
        self._in_use = max(0, self._in_use - 1)
        self._idle.put_nowait(session)

    async def fetch_attendance(self, roll: str) -> tuple[dict[str, Any], list[list[str]]]:
        session = await self.acquire()
        try:
            profile_html = await session.fetch_profile_html(roll)
            return parse_profile_html(profile_html, roll)
        finally:
            self.release(session)

    async def diagnose(self, roll: Optional[str] = None) -> dict[str, Any]:
        session = await self.acquire()
        try:
            ok, reason = await session.login()
            result: dict[str, Any] = {
                "version": APP_VERSION,
                "engine": "async-httpx",
                "login_ok": ok,
                "login_reason": reason,
                "ashx_discovered": bool(session.ashx_url),
                "memory_rss_mb": get_memory_rss_mb(),
            }
            if ok and roll:
                clean_roll = validate_roll_number(roll)
                profile_html = await session.fetch_profile_html(clean_roll)
                parsed, _raw_rows = parse_profile_html(profile_html, clean_roll)
                result["parsed"] = {
                    "rollNumber": parsed["rollNumber"],
                    "name": parsed["name"],
                    "subjectCount": len(parsed["subjects"]),
                }
            return result
        finally:
            self.release(session)

    def stats(self) -> dict[str, int]:
        return {
            "maxSessions": self.max_sessions,
            "createdSessions": len(self._all_sessions),
            "inUse": self._in_use,
            "idle": self._idle.qsize(),
        }

    async def reset_idle(self) -> int:
        closed = 0
        async with self._create_lock:
            while True:
                try:
                    session = self._idle.get_nowait()
                except asyncio.QueueEmpty:
                    break
                if session in self._all_sessions:
                    self._all_sessions.remove(session)
                try:
                    await session.close()
                except Exception:
                    pass
                closed += 1
        return closed

    async def close_all(self) -> None:
        for session in self._all_sessions:
            try:
                await session.close()
            except Exception:
                pass
        self._all_sessions.clear()


session_pool = EcapSessionPool(max_sessions=SESSION_POOL_SIZE)
attendance_cache = BoundedTTLCache(max_entries=CACHE_MAX_ENTRIES, ttl_seconds=CACHE_TTL_SECONDS)
rate_limiter = BoundedRateLimiter(max_requests=RATE_LIMIT_PER_MINUTE, window_seconds=60.0)
admin_login_limiter = BoundedRateLimiter(max_requests=5, window_seconds=300.0, max_ips=1000)
runtime_config = RuntimeConfig()
in_flight_requests: dict[str, asyncio.Task[dict[str, Any]]] = {}


def validate_roll_number(raw_roll: str) -> str:
    roll = raw_roll.strip().upper()
    if not roll:
        raise HTTPException(status_code=400, detail="Please enter a valid SRIT Roll Number.")
    if not ROLL_REGEX.match(roll):
        raise HTTPException(
            status_code=400,
            detail="Invalid Roll Number format. Use only letters and numbers (e.g. 254G1A4784).",
        )
    return roll


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _is_https_request(request: Request) -> bool:
    proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    return proto == "https" or request.url.scheme == "https"


def _author_status_payload() -> dict[str, Any]:
    portal_user, portal_pass = get_portal_credentials()
    return {
        "status": "ok",
        "service": "SRIT Attendance Tracker",
        "version": APP_VERSION,
        "engine": "async-httpx",
        "portalConfigured": bool(portal_user and portal_pass),
        "uptimeSeconds": int(time.monotonic() - STARTED_AT),
        "memoryRssMb": get_memory_rss_mb(),
        "pool": session_pool.stats(),
        "cache": attendance_cache.stats(),
        "inFlight": len(in_flight_requests),
        "config": runtime_config.public_dict(is_author=True),
    }


@asynccontextmanager
async def lifespan(_app: FastAPI):
    portal_user, portal_pass = get_portal_credentials()
    logger.info(
        "Starting SRIT Attendance Tracker %s (pool=%d, cache_ttl=%ds, rate=%d/m, portal_configured=%s, admin_configured=%s, rss=%.1fMB)",
        APP_VERSION,
        SESSION_POOL_SIZE,
        CACHE_TTL_SECONDS,
        RATE_LIMIT_PER_MINUTE,
        bool(portal_user and portal_pass),
        bool(get_admin_secret()),
        get_memory_rss_mb(),
    )
    yield
    await session_pool.close_all()
    logger.info("Shutdown complete: all ECAP HTTP sessions closed.")


app = FastAPI(
    title="SRIT Attendance Tracker API",
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
    return response


if _env_bool("ENABLE_STUDENT_TOOLS", True):
    from portal.reliability_http import StudentToolsReliabilityMiddleware

    app.add_middleware(StudentToolsReliabilityMiddleware)
    from fastapi.responses import JSONResponse
    from portal.reliability import ReliabilityError

    @app.exception_handler(ReliabilityError)
    async def student_tools_reliability_error(request: Request, exc: ReliabilityError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error": exc.failure.as_dict()},
            headers=exc.headers,
        )
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Key"],
)


@app.get("/")
def serve_frontend():
    index_path = BASE_DIR / "index.html"
    if index_path.exists():
        return FileResponse(
            index_path,
            headers={"Cache-Control": "no-cache"},
        )
    return {"status": "ok", "message": "SRIT Attendance Tracker API is running."}


@app.get("/favicon.ico")
def serve_favicon():
    return Response(
        content=FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/config")
def get_public_config(request: Request):
    """Return UI visibility flags, announcement, maintenance status, and author session state."""
    return JSONResponse(
        content=runtime_config.public_dict(is_author=is_author_request(request)),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/health")
def health_check(request: Request):
    """Minimal ok response for Render/public; detailed telemetry only for authenticated Author."""
    if is_author_request(request):
        return JSONResponse(
            content=_author_status_payload(),
            headers={"Cache-Control": "no-store"},
        )
    return {"status": "ok"}


@app.post("/api/admin/login")
def admin_login(req: AuthorLoginRequest, request: Request):
    enforce_same_origin(request, allow_author_bypass=False)
    allowed, retry_after = admin_login_limiter.allow(get_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many login attempts. Please wait {retry_after}s and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    secret = get_admin_secret()
    if not secret:
        raise HTTPException(
            status_code=503,
            detail="Author mode is not configured yet. Set the ADMIN_SECRET environment variable in Render.",
        )

    provided = (req.passcode or "").strip()
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), secret.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid Author passcode.")

    token = create_author_token(secret)
    resp = JSONResponse(
        content={"ok": True, **_author_status_payload()},
        headers={"Cache-Control": "no-store"},
    )
    resp.set_cookie(
        key=AUTHOR_COOKIE_NAME,
        value=token,
        max_age=AUTHOR_SESSION_TTL,
        httponly=True,
        samesite="lax",
        secure=_is_https_request(request),
        path="/",
    )
    logger.info("Author session authenticated from %s", get_client_ip(request))
    return resp


@app.post("/api/admin/logout")
def admin_logout(request: Request):
    enforce_same_origin(request)
    resp = JSONResponse(
        content={"ok": True, "isAuthor": False},
        headers={"Cache-Control": "no-store"},
    )
    resp.delete_cookie(key=AUTHOR_COOKIE_NAME, path="/", samesite="lax", secure=_is_https_request(request))
    return resp


@app.get("/api/admin/status")
def admin_status(request: Request):
    require_author(request)
    return JSONResponse(
        content=_author_status_payload(),
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/admin/config")
def admin_update_config(req: AdminConfigUpdate, request: Request):
    enforce_same_origin(request)
    require_author(request)
    runtime_config.update(req)
    logger.info(
        "Author updated config: maintenance=%s announcement_len=%d features=%s",
        runtime_config.maintenance_mode,
        len(runtime_config.announcement),
        runtime_config.student_features,
    )
    return JSONResponse(
        content={"ok": True, "config": runtime_config.public_dict(is_author=True)},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/admin/cache/clear")
def admin_clear_cache(request: Request):
    enforce_same_origin(request)
    require_author(request)
    cleared = attendance_cache.clear()
    logger.info("Author cleared %d cached attendance entries", cleared)
    return JSONResponse(
        content={"ok": True, "cleared": cleared, "cache": attendance_cache.stats()},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/admin/sessions/reset")
async def admin_reset_sessions(request: Request):
    enforce_same_origin(request)
    require_author(request)
    closed = await session_pool.reset_idle()
    logger.info("Author reset %d idle ECAP sessions", closed)
    return JSONResponse(
        content={"ok": True, "closed": closed, "pool": session_pool.stats()},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/diagnose")
async def diagnose_portal(request: Request, roll: Optional[str] = Query(default=None)):
    """Author-only diagnostic endpoint (never exposes credentials or raw HTML)."""
    require_author(request)
    try:
        return JSONResponse(
            content=await session_pool.diagnose(roll=roll),
            headers={"Cache-Control": "no-store"},
        )
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="SRIT portal timed out during diagnostics.")
    except Exception:
        logger.exception("Diagnostics error")
        raise HTTPException(status_code=500, detail="Diagnostic check failed.")


async def _fetch_and_cache(roll: str) -> dict[str, Any]:
    data, _rows = await session_pool.fetch_attendance(roll)
    attendance_cache.set(roll, data)
    return data


@app.post("/api/attendance")
async def fetch_attendance(req: AttendanceRequest, request: Request):
    author = is_author_request(request)
    enforce_same_origin(request, allow_author_bypass=True)

    if runtime_config.maintenance_mode and not author:
        raise HTTPException(
            status_code=503,
            detail=runtime_config.maintenance_message,
        )

    raw_roll = req.rollNumber or req.roll_number or req.username or ""
    roll = validate_roll_number(raw_roll)

    if not author:
        allowed, retry_after = rate_limiter.allow(get_client_ip(request))
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=f"Too many requests from your device. Please wait {retry_after}s and try again.",
                headers={"Retry-After": str(retry_after)},
            )

    # 1. Serve from bounded TTL cache (only Author can bypass cache with forceRefresh)
    allow_force_refresh = bool(req.forceRefresh and author)
    if not allow_force_refresh:
        cached = attendance_cache.get(roll)
        if cached is not None:
            payload, age_seconds = cached
            return JSONResponse(
                content={
                    **payload,
                    "cached": True,
                    "cacheAgeSeconds": age_seconds,
                },
                headers={"Cache-Control": "no-store"},
            )

    # 2. Singleflight deduplication: coalesce simultaneous requests for the same roll number
    task = in_flight_requests.get(roll)
    if task is None or task.done():
        task = asyncio.create_task(_fetch_and_cache(roll))
        in_flight_requests[roll] = task

        def _cleanup_task(done_task: asyncio.Task[dict[str, Any]], key: str = roll) -> None:
            if in_flight_requests.get(key) is done_task:
                in_flight_requests.pop(key, None)
            if not done_task.cancelled():
                # Retrieve exception so Python doesn't log "Task exception was never retrieved"
                # if the initiating caller disconnected before completion.
                done_task.exception()

        task.add_done_callback(_cleanup_task)

    try:
        data = await asyncio.shield(task)
        return JSONResponse(
            content={
                **data,
                "cached": False,
                "cacheAgeSeconds": 0,
            },
            headers={"Cache-Control": "no-store"},
        )
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="SRIT portal took too long to respond. Please try again in a few seconds.",
        )
    except httpx.HTTPError:
        logger.warning("Upstream HTTP error while fetching attendance")
        raise HTTPException(
            status_code=502,
            detail="Could not connect to the SRIT ECAP portal. Please try again shortly.",
        )
    except Exception:
        logger.exception("Unexpected sync error")
        raise HTTPException(status_code=500, detail="Unexpected sync error. Please try again.")


def _mount_student_portal_if_enabled() -> None:
    """Lazily mount the isolated SRIT Student Portal when ENABLE_STUDENT_TOOLS is enabled."""
    if not _env_bool("ENABLE_STUDENT_TOOLS", True):
        logger.info("Student Tools disabled via ENABLE_STUDENT_TOOLS=false; running Attendance-only mode.")
        return
    try:
        from portal.router import build_portal_router, configure_tools_enabled_checker

        configure_tools_enabled_checker(lambda: runtime_config.student_tools_enabled)
        app.include_router(build_portal_router())
        logger.info("Mounted SRIT Student Portal routes (/tools/*, /api/tools/*).")
    except Exception:
        # Attendance must stay online even if optional Student Tools fail to initialize.
        logger.exception("Failed to mount Student Tools; Attendance Tracker remains fully active.")


_mount_student_portal_if_enabled()

