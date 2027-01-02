"""Opt-in, restart-durable cap on physical inference attempts.

Enable it with SRIT_MAX_PHYSICAL_ATTEMPTS and SRIT_ATTEMPT_LEDGER (a SQLite file created beforehand
with `python -m portal.attempt_ledger init PATH LIMIT`). Every transport reserves one attempt in a
single write transaction before sending. Reservations are never refunded, so failures, cancellations
and sends of unknown outcome stay spent. A missing, unreadable or mismatched ledger refuses all sends.

External non-inference requests are counted in a separate table and never consume inference attempts.
SRIT_MAX_RESEARCH_REQUESTS optionally caps them.
"""
import contextvars
import json
import os
import re
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path

import httpx

LIMIT_ENV, PATH_ENV, RESEARCH_ENV = "SRIT_MAX_PHYSICAL_ATTEMPTS", "SRIT_ATTEMPT_LEDGER", "SRIT_MAX_RESEARCH_REQUESTS"
_INFERENCE_HOSTS = ("generativelanguage.googleapis.com", "groq.com", "openrouter.ai")
_INFERENCE_PATH = re.compile(r":(?:stream)?generatecontent|/chat/completions|/v1/(?:messages|responses|completions)"
                             r"|/embeddings|:predict", re.I)
_AsyncTransport, _SyncTransport = httpx.AsyncHTTPTransport, httpx.HTTPTransport
_reserved = contextvars.ContextVar("attempt_reserved", default=None)
_lock = threading.Lock()
_installed = False


class LedgerError(Exception):
    pass


def _refuse(message):
    from portal.ai_provider import AIProviderError
    return AIProviderError(message + " Your saved work is preserved.", "AI_BUDGET_EXCEEDED", 429)


def _number(name, env):
    raw = str(env.get(name) or "").strip()
    if not re.fullmatch(r"\d{1,7}", raw):
        raise LedgerError(f"{name} must be a whole number.")
    return int(raw)


def enabled(env=None):
    env = os.environ if env is None else env
    return any(str(env.get(n) or "").strip() for n in (LIMIT_ENV, PATH_ENV, RESEARCH_ENV))


def _config(env=None):
    env = os.environ if env is None else env
    limit = _number(LIMIT_ENV, env)
    path = str(env.get(PATH_ENV) or "").strip()
    if not path or not os.path.isabs(path):
        raise LedgerError(f"{PATH_ENV} must be an absolute path.")
    research = _number(RESEARCH_ENV, env) if str(env.get(RESEARCH_ENV) or "").strip() else None
    return Path(path), limit, research


def _connect(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True, timeout=20, isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    return db


def create(path, limit):
    """Create an empty ledger. Refuses to replace an existing one."""
    path = Path(path).resolve()
    if type(limit) is not int or limit < 0:
        raise LedgerError("The limit must be a whole number.")
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    with closing(_connect(path)) as db:
        db.executescript(f"""
            BEGIN IMMEDIATE;
            CREATE TABLE meta (id INTEGER PRIMARY KEY CHECK (id = 1), cap INTEGER NOT NULL);
            INSERT INTO meta VALUES (1, {limit});
            CREATE TABLE attempts (n INTEGER PRIMARY KEY, at REAL NOT NULL, provider TEXT, kind TEXT, outcome TEXT);
            CREATE TABLE counters (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
            COMMIT;""")
    return path


def _label(value):
    return value if isinstance(value, str) and re.fullmatch(r"[a-z_]{1,20}", value) else "other"


def _write(path, work):
    with closing(_connect(path)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            result = work(db)
            db.execute("COMMIT")
            return result
        except BaseException:
            db.execute("ROLLBACK")
            raise


def _state(db):
    row = db.execute("SELECT cap FROM meta WHERE id = 1").fetchone()
    if row is None or type(row[0]) is not int:
        raise LedgerError("The attempt ledger is damaged.")
    return row[0], db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]


def _bump(db, name):
    db.execute("INSERT INTO counters VALUES (?, 1) ON CONFLICT(name) DO UPDATE SET value = value + 1", (name,))


def read(path):
    with closing(_connect(path)) as db:
        db.execute("BEGIN")
        cap, used = _state(db)
        counters = dict(db.execute("SELECT name, value FROM counters"))
        outcomes = dict(db.execute("SELECT COALESCE(outcome, 'uncertain'), COUNT(*) FROM attempts GROUP BY 1"))
    return {"cap": cap, "physical": used, "remaining": max(0, cap - used), "outcomes": outcomes,
            "logical": counters.get("logical", 0), "succeeded": counters.get("succeeded", 0),
            "research": counters.get("research", 0), "metadata": counters.get("metadata", 0),
            "refused": counters.get("refused", 0)}


def reserve(provider=None, kind="generation"):
    """Spend one attempt durably and return its number, or None when the cap is off."""
    if not enabled():
        return None
    install()
    try:
        path, limit, _ = _config()

        def work(db):
            cap, used = _state(db)
            cap = min(cap, limit)  # The environment can tighten the stored cap and never raise it.
            if used >= cap:
                _bump(db, "refused")
                return None, used, cap
            db.execute("INSERT INTO attempts (n, at, provider, kind) VALUES (?, ?, ?, ?)",
                       (used + 1, time.time(), _label(provider), _label(kind)))
            return used + 1, used, cap
        number, used, cap = _write(path, work)
    except (LedgerError, sqlite3.Error, OSError, ValueError):
        raise _refuse("The physical attempt ledger is unavailable.") from None
    if number is None:
        raise _refuse(f"Physical provider attempt limit reached ({used}/{cap}).")
    return number


def require(needed=1):
    """Refuse early when fewer than `needed` attempts remain. Reserves nothing."""
    if not enabled():
        return
    left = remaining()
    if left < max(1, needed):
        raise _refuse(f"Only {left} physical provider attempts remain.")


def remaining():
    """Attempts left, None when the cap is off, 0 when the ledger cannot be used."""
    if not enabled():
        return None
    try:
        path, limit, _ = _config()
        with closing(_connect(path)) as db:
            cap, used = _state(db)
        return max(0, min(cap, limit) - used)
    except (LedgerError, sqlite3.Error, OSError, ValueError):
        return 0


def settle(number, outcome):
    if number is None:
        return
    try:
        _write(_config()[0], lambda db: db.execute(
            "UPDATE attempts SET outcome = ? WHERE n = ?", (_label(outcome), number)))
    except (LedgerError, sqlite3.Error, OSError, ValueError):
        pass  # The reservation stays spent and reads as uncertain.


def count(name):
    if not enabled():
        return
    try:
        _write(_config()[0], lambda db: _bump(db, name))
    except (LedgerError, sqlite3.Error, OSError, ValueError):
        pass


def _classify(request):
    from portal import providers
    host, path = request.url.host.lower(), request.url.path
    known = any(host == h or host.endswith("." + h) for h in _INFERENCE_HOSTS) or providers._paid_host(host)
    custom = {httpx.URL(v).host.lower() for s in providers.PROVIDERS.values() if (v := os.getenv(s.url_env, "").strip())}
    if known or host in custom:
        return "metadata" if request.method in ("GET", "HEAD") else "inference"
    return "inference" if request.method == "POST" and _INFERENCE_PATH.search(path) else "research"


def _admit(transport, request):
    """Account for one request at the real network transport."""
    if not enabled():
        return
    pool = getattr(transport, "_pool", None)
    if getattr(pool, "_retries", 0):
        raise _refuse("Hidden transport retries are not allowed under the attempt limit.")
    ticket = _reserved.get()
    if ticket is not None:
        if ticket["used"]:
            reserve(ticket["provider"], "extra")  # A redirect or resend inside one reservation.
        ticket["used"] = True
        return
    kind = _classify(request)
    if kind == "inference":
        reserve("other", "unmetered")
        return
    try:
        path, _, limit = _config()

        def work(db):
            if kind == "research" and limit is not None:
                row = db.execute("SELECT value FROM counters WHERE name = 'research'").fetchone()
                if (row[0] if row else 0) >= limit:
                    return False
            _bump(db, kind)
            return True
        allowed = _write(path, work)
    except (LedgerError, sqlite3.Error, OSError, ValueError):
        allowed = False
    if not allowed:
        raise httpx.TransportError("External request limit reached.", request=request)


def install():
    """Hook the real httpx transports. Mocked transports are not network traffic and pass untouched."""
    global _installed
    with _lock:
        if _installed:
            return
        _installed = True
        send_async, send_sync = _AsyncTransport.handle_async_request, _SyncTransport.handle_request

        async def handle_async_request(self, request):
            _admit(self, request)
            return await send_async(self, request)

        def handle_request(self, request):
            _admit(self, request)
            return send_sync(self, request)
        _AsyncTransport.handle_async_request = handle_async_request
        _SyncTransport.handle_request = handle_request


async def dispatch(send, provider=None, search=False):
    """Reserve, then run one physical request."""
    number = reserve(provider, "search" if search else "generation")
    if number is None:
        return await send()
    from portal.job_metrics import status_class
    token = _reserved.set({"used": False, "provider": provider})
    try:
        response = await send()
    except BaseException as exc:
        settle(number, status_class(exc))
        raise
    finally:
        _reserved.reset(token)
    settle(number, status_class(getattr(response, "status_code", None)))
    return response


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "init":
        print(create(sys.argv[2], int(sys.argv[3])))
    elif len(sys.argv) == 3 and sys.argv[1] == "show":
        print(json.dumps(read(sys.argv[2]), indent=1))
    else:
        sys.exit("usage: python -m portal.attempt_ledger init PATH LIMIT | show PATH")
