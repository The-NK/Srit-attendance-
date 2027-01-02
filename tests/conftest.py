import importlib
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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
