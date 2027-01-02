import importlib
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests import egress_guard  # noqa: E402

egress_guard.install()  # Before any portal import or test collection.

from portal.ai_provider import is_provider_key_variable  # noqa: E402

PROVIDER_KEY_VARIABLES = (
    "GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEYS", "OPENAI_API_KEY", "OPENAI_API_KEYS",
    *(f"GEMINI_API_KEY_{i}" for i in range(1, 21)),
    *sorted(name for name in os.environ if is_provider_key_variable(name)),
)
# Tests must never reach a live provider, whichever key variables the machine defines.
for _name in PROVIDER_KEY_VARIABLES:
    os.environ.pop(_name, None)
# Each test states its own paid-provider policy.
os.environ.pop("SRIT_ALLOW_PAID_PROVIDERS", None)
for _name in ("SRIT_MAX_PHYSICAL_ATTEMPTS", "SRIT_ATTEMPT_LEDGER", "SRIT_MAX_RESEARCH_REQUESTS"):
    os.environ.pop(_name, None)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_teardown(item):
    try:
        return (yield)
    finally:
        attempts = egress_guard.drain()
        if attempts:
            pytest.fail("Blocked outbound network access: " + ", ".join(sorted(set(attempts))), pytrace=False)


def pytest_sessionfinish(session, exitstatus):
    attempts = egress_guard.drain()
    if attempts:
        print("Blocked outbound network access outside a test: " + ", ".join(sorted(set(attempts))))
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


@pytest.fixture(scope="session")
def isolated_portal_env(tmp_path_factory):
    """Point portal SQLite DB and storage directories to an isolated temporary tree for tests."""
    root = tmp_path_factory.mktemp("srit_portal_test_data")
    db_path = root / "portal.db"
    os.environ["PORTAL_DB_PATH"] = str(db_path)
    os.environ["ADMIN_SECRET"] = "test-author-secret-2026"
    os.environ["PORTAL_SESSION_SECRET"] = "test-portal-signing-secret-2026"
    os.environ["ENABLE_STUDENT_TOOLS"] = "true"
    for name in PROVIDER_KEY_VARIABLES:
        os.environ.pop(name, None)

    import portal.db as pdb

    pdb.DB_PATH = db_path
    pdb.UPLOADS_DIR = root / "uploads"
    pdb.PRIVATE_UPLOADS_DIR = pdb.UPLOADS_DIR / "private"
    pdb.NOTES_UPLOADS_DIR = pdb.UPLOADS_DIR / "notes"
    pdb.ASSETS_DIR = root / "assets"
    pdb.EXPORTS_DIR = root / "exports"

    import portal.routes_assignments as ra
    import portal.routes_notes as rn
    import portal.templates_repo as tr

    ra.PRIVATE_UPLOADS_DIR = pdb.PRIVATE_UPLOADS_DIR
    ra.ASSETS_DIR = pdb.ASSETS_DIR
    rn.NOTES_UPLOADS_DIR = pdb.NOTES_UPLOADS_DIR
    tr.ASSETS_DIR = pdb.ASSETS_DIR

    pdb.init_db()
    return root


@pytest.fixture(scope="session")
def app_module(isolated_portal_env):
    import main as main_mod

    importlib.reload(main_mod)
    main_mod.runtime_config.student_tools_enabled = True
    main_mod.runtime_config.maintenance_mode = False
    return main_mod


@pytest.fixture()
def client(app_module):
    with TestClient(app_module.app, base_url="http://localhost:8000") as c:
        yield c


@pytest.fixture()
def second_client(app_module):
    with TestClient(app_module.app, base_url="http://localhost:8000") as c:
        yield c


@pytest.fixture(autouse=True)
def academic_pipeline_for_test(request):
    from tests.legacy_pipeline import pipeline_for

    module = getattr(request.module, "__name__", "")
    with pipeline_for(module):
        yield


@pytest.fixture()
def author_headers():
    return {
        "X-Admin-Key": "test-author-secret-2026",
        "Origin": "http://localhost:8000",
    }


@pytest.fixture()
def offline_research(monkeypatch):
    """Answer scholarly lookups locally. Append Crossref-shaped works to the returned list to serve them."""
    import httpx

    works = []

    def answer(transport, request):
        host, path = request.url.host, request.url.path
        if host == "api.crossref.org":
            if path == "/works":
                return httpx.Response(200, json={"message": {"items": list(works)}}, request=request)
            return httpx.Response(404, json={}, request=request)
        if host == "api.openalex.org":
            return httpx.Response(200, json={"results": []}, request=request)
        if host == "www.ebi.ac.uk":
            return httpx.Response(200, json={"resultList": {"result": []}}, request=request)
        egress_guard._record("request", host)
        raise httpx.ConnectError("Unexpected research host", request=request)

    async def answer_async(transport, request):
        return answer(transport, request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", answer)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", answer_async)
    return works
