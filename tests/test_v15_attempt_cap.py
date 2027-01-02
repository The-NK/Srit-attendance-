"""The durable cap on physical attempts, and the test egress guard."""
import asyncio
import json
import socket
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from portal import ai_provider as ai, attempt_ledger as ledger, providers
from tests import egress_guard, provider_wire as w
from tests.test_v15_openrouter_free import Upstream

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    w.reset(monkeypatch)


@pytest.fixture
def cap(monkeypatch, tmp_path):
    def make(limit, used=0):
        path = ledger.create(tmp_path / "ledger.db", limit)
        monkeypatch.setenv(ledger.LIMIT_ENV, str(limit))
        monkeypatch.setenv(ledger.PATH_ENV, str(path))
        if used:
            ledger._write(path, lambda db: db.executemany(
                "INSERT INTO attempts (n, at) VALUES (?, 0)", [(i,) for i in range(1, used + 1)]))
        return path
    return make


def child(code, **kw):
    return subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)


RACER = """
import sys
from portal import attempt_ledger as l, ai_provider as ai
print("ready", flush=True); sys.stdin.readline()
won = 0
for _ in range(3):
    try:
        l.reserve("gemini"); won += 1
    except ai.AIProviderError:
        pass
print(won, flush=True)
"""


def test_cap_is_off_by_default():
    assert ledger.reserve("gemini") is None and ledger.remaining() is None


def test_threads_at_99_cannot_reach_101(cap):
    path = cap(100, used=98)
    barrier = threading.Barrier(8)

    def race(_):
        barrier.wait()
        try:
            return ledger.reserve("gemini")
        except ai.AIProviderError as exc:
            return exc.code
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(race, range(8)))
    assert sorted(r for r in results if isinstance(r, int)) == [99, 100]
    assert results.count("AI_BUDGET_EXCEEDED") == 6 and ledger.read(path)["physical"] == 100


def test_processes_race_and_the_limit_survives_restart(cap, monkeypatch):
    path = cap(100, used=99)
    racers = [child(RACER) for _ in range(2)]
    assert [r.stdout.readline().strip() for r in racers] == ["ready", "ready"]
    for r in racers:
        r.stdin.write("go\n")
        r.stdin.flush()
    assert sorted(int(r.communicate(timeout=30)[0]) for r in racers) == [0, 1]
    monkeypatch.setenv(ledger.LIMIT_ENV, "500")  # A later process cannot raise the stored cap.
    assert child(RACER).communicate("go\n", timeout=30)[0].split() == ["ready", "0"]
    assert ledger.read(path)["physical"] == 100


def test_crash_during_a_send_keeps_the_reservation(cap):
    path = cap(1)
    crash = ("import asyncio, os\nfrom portal import job_metrics\n"
             "async def send(): os._exit(7)\nasyncio.run(job_metrics.measure(send, provider='gemini'))")
    proc = child(crash)
    proc.communicate(timeout=30)
    assert proc.returncode == 7 and ledger.read(path)["outcomes"] == {"uncertain": 1}
    with pytest.raises(ai.AIProviderError):
        ledger.reserve("gemini")


@pytest.mark.parametrize("damage", ["missing", "corrupt", "relative", "bad-limit", "no-limit", "no-path"])
def test_unusable_configuration_fails_closed(cap, monkeypatch, damage):
    path = cap(5)
    if damage == "missing":
        monkeypatch.setenv(ledger.PATH_ENV, str(path) + ".gone")
    elif damage == "corrupt":
        path.write_bytes(b"not a database" * 100)
    elif damage == "relative":
        monkeypatch.setenv(ledger.PATH_ENV, "ledger.db")
    elif damage == "bad-limit":
        monkeypatch.setenv(ledger.LIMIT_ENV, "many")
    elif damage == "no-limit":
        monkeypatch.delenv(ledger.LIMIT_ENV)
    else:
        monkeypatch.delenv(ledger.PATH_ENV)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    wire = w.Wire(monkeypatch, w.gemini())
    assert w.outcome() == "AI_BUDGET_EXCEEDED" and not wire.calls
    assert ai.preflight_capabilities(("generation",))["capabilities"]["generation"]["state"] == "budget"


def test_existing_ledger_is_never_replaced(cap):
    with pytest.raises(FileExistsError):
        ledger.create(cap(5), 50)


TRANSPORTS = [("gemini", w.gemini), ("openrouter", w.chat), ("groq", w.chat), ("openai", w.chat),
              ("claude", w.claude), ("grok", w.chat), ("deepseek", w.chat), ("mistral", w.chat)]


@pytest.mark.parametrize("name,reply", TRANSPORTS)
def test_every_transport_reserves_before_sending(cap, monkeypatch, name, reply):
    path = cap(1)
    if name not in ("gemini", "openrouter", "groq"):
        monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setenv(providers.PROVIDERS[name].single_envs[0], "synthetic-key")
    seen = []
    wire = w.Wire(monkeypatch, lambda c: (seen.append(ledger.read(path)["physical"]), reply())[1],
                  upstream=Upstream())
    assert w.outcome() == w.GOOD and seen == [1]
    assert w.outcome() == "AI_BUDGET_EXCEEDED" and len(wire.calls) == 1
    state = ledger.read(path)
    assert (state["physical"], state["logical"], state["succeeded"]) == (1, 2, 1)


@pytest.mark.parametrize("name", ["gemini", "openai"])
def test_grounded_search_is_capped(cap, monkeypatch, name):
    path = cap(1)
    monkeypatch.setenv("SRIT_ALLOW_PAID_PROVIDERS", "1")
    monkeypatch.setenv(providers.PROVIDERS[name].single_envs[0], "synthetic-key")
    wire = w.Wire(monkeypatch, w.err(503))
    assert asyncio.run(ai.call_llm_grounded_sources("topic")) == ([], "")
    assert len(wire.calls) == 1 and ledger.read(path)["physical"] == 1


def test_failures_and_fallbacks_are_spent(cap, monkeypatch):
    path = cap(3)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    wire = w.Wire(monkeypatch, w.err(503), httpx.ConnectError("down"), w.gemini("not json"), w.gemini())
    assert w.outcome() == "AI_BUDGET_EXCEEDED" and len(wire.calls) == 3
    state = ledger.read(path)
    assert state["succeeded"] == 0 and state["outcomes"] == {"server_error": 1, "network": 1, "ok": 1}


def test_concurrent_requests_and_cancellation(cap, monkeypatch):
    path = cap(100, used=98)
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")

    async def hang(c):
        await asyncio.sleep(30)
    wire = w.Wire(monkeypatch, hang)

    async def go():
        tasks = [asyncio.create_task(w.scoped()) for _ in range(4)]
        while len(wire.calls) < 2:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
        for t in tasks:
            t.cancel()
        return await asyncio.gather(*tasks, return_exceptions=True)
    results = asyncio.run(go())
    assert len(wire.calls) == 2 and ledger.read(path)["outcomes"]["cancelled"] == 2
    assert sum(getattr(r, "code", "") == "AI_BUDGET_EXCEEDED" for r in results) == 2


def test_early_stop_when_mandatory_work_cannot_fit(cap):
    cap(5, used=3)
    ledger.require(2)
    with pytest.raises(ai.AIProviderError):
        ledger.require(3)


@pytest.fixture
def server():
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def _reply(self):
            hits.append(self.path)
            self.rfile.read(int(self.headers.get("content-length") or 0))
            body = json.dumps(w.gemini().json()).encode()
            self.send_response(200)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        do_GET = do_POST = _reply

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, args=(0.05,), daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", hits
    srv.shutdown()
    srv.server_close()


def test_real_transport_counts_once_and_separates_research(cap, monkeypatch, server):
    base, hits = server
    path = cap(2)
    ledger.install()
    monkeypatch.setenv(ledger.RESEARCH_ENV, "2")
    monkeypatch.setenv("GEMINI_API_KEY", "synthetic-key")
    monkeypatch.setenv("GEMINI_BASE_URL", base + "/v1beta")
    assert w.outcome() == w.GOOD
    monkeypatch.delenv("GEMINI_BASE_URL")
    assert httpx.get(base + "/works").status_code == 200

    async def go():
        async with httpx.AsyncClient() as client:
            monkeypatch.setenv("GEMINI_BASE_URL", base)
            await client.get(base + "/v1beta/models")
            monkeypatch.delenv("GEMINI_BASE_URL")
            await client.get(base + "/works")
            with pytest.raises(httpx.TransportError):
                await client.get(base + "/works")
            monkeypatch.setenv("GEMINI_BASE_URL", base)
            await client.post(base + "/unmetered")
            with pytest.raises(ai.AIProviderError):
                await client.post(base + "/unmetered")
    asyncio.run(go())
    state = ledger.read(path)
    assert (state["physical"], state["research"], state["metadata"]) == (2, 2, 1) and len(hits) == 5


def test_hidden_transport_retries_are_refused(cap, server):
    base, hits = server
    cap(2)
    ledger.install()
    with httpx.Client(transport=httpx.HTTPTransport(retries=2)) as client, pytest.raises(ai.AIProviderError):
        client.get(base)
    assert not hits


# ---------------------------------------------------------------- egress guard

def test_egress_guard_blocks_and_records():
    with pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    with socket.socket() as s, pytest.raises(OSError):
        s.connect(("192.0.2.1", 443))
    with pytest.raises(httpx.HTTPError):
        httpx.get("https://example.com/", timeout=1)

    async def go():
        with pytest.raises(OSError):
            await asyncio.open_connection("192.0.2.1", 443)
    asyncio.run(go())
    assert len(egress_guard.drain()) >= 4


def test_egress_guard_allows_loopback(server):
    assert httpx.get(server[0]).status_code == 200 and not egress_guard.drain()
    assert egress_guard.is_local("::1") and not egress_guard.is_local("10.0.0.1")
