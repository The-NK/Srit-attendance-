import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger("srit-portal.db")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("PORTAL_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = Path(os.getenv("PORTAL_DB_PATH", str(DATA_DIR / "portal.db")))
PRIVATE_UPLOADS_DIR = DATA_DIR / "uploads" / "private"
NOTES_UPLOADS_DIR = DATA_DIR / "uploads" / "notes"
ASSETS_DIR = DATA_DIR / "assets"
EXPORTS_DIR = DATA_DIR / "exports"
SEED_PATH = BASE_DIR / "data" / "SRIT_Template_Seed.json"

_init_lock = threading.Lock()
_initialized_db_path: str | None = None


def ensure_dirs() -> None:
    for d in (DATA_DIR, PRIVATE_UPLOADS_DIR, NOTES_UPLOADS_DIR, ASSETS_DIR, EXPORTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def get_db_path() -> Path:
    env_path = os.getenv("PORTAL_DB_PATH")
    if env_path:
        return Path(env_path)
    return DB_PATH


def get_connection() -> sqlite3.Connection:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    init_db()
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        "initial_portal_schema",
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS template_revisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            template_id TEXT NOT NULL,
            revision INTEGER NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('draft', 'published', 'archived')),
            data_json TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_by TEXT NOT NULL DEFAULT 'seed',
            created_at INTEGER NOT NULL,
            UNIQUE(template_id, revision, status)
        );

        CREATE TABLE IF NOT EXISTS course_offerings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            branch_code TEXT NOT NULL,
            academic_year TEXT NOT NULL,
            course_code TEXT NOT NULL,
            course_title TEXT NOT NULL,
            course_type TEXT NOT NULL DEFAULT 'Theory',
            regulation TEXT NOT NULL DEFAULT 'SRIT R23',
            class_line TEXT NOT NULL DEFAULT '',
            semester TEXT NOT NULL DEFAULT '',
            section TEXT NOT NULL DEFAULT '',
            assessment_label TEXT NOT NULL DEFAULT 'CAA',
            guide_name TEXT NOT NULL DEFAULT '',
            guide_qualifications TEXT NOT NULL DEFAULT '',
            guide_designation TEXT NOT NULL DEFAULT '',
            coordinator_name TEXT NOT NULL DEFAULT '',
            coordinator_qualifications TEXT NOT NULL DEFAULT '',
            coordinator_designation TEXT NOT NULL DEFAULT '',
            hod_name TEXT NOT NULL DEFAULT '',
            hod_qualifications TEXT NOT NULL DEFAULT '',
            hod_designation TEXT NOT NULL DEFAULT '',
            principal_name TEXT NOT NULL DEFAULT '',
            chairperson_name TEXT NOT NULL DEFAULT '',
            secretary_name TEXT NOT NULL DEFAULT '',
            updated_at INTEGER NOT NULL,
            UNIQUE(branch_code, academic_year, course_code)
        );

        CREATE TABLE IF NOT EXISTS template_assets (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK(kind IN ('logo', 'letterhead')),
            filename TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_path TEXT NOT NULL,
            uploaded_by TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS student_profiles (
            owner_id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            roll_number TEXT NOT NULL DEFAULT '',
            branch_code TEXT NOT NULL DEFAULT '',
            year_of_study TEXT NOT NULL DEFAULT '',
            semester TEXT NOT NULL DEFAULT '',
            section TEXT NOT NULL DEFAULT '',
            consent_to_reuse INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS assignment_drafts (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            report_type TEXT NOT NULL CHECK(report_type IN ('mini', 'caseStudy', 'seminar')),
            branch_code TEXT,
            academic_year TEXT,
            template_id TEXT NOT NULL,
            template_revision INTEGER NOT NULL,
            pinned_template_json TEXT NOT NULL,
            draft_json TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_drafts_owner ON assignment_drafts(owner_id, updated_at DESC);

        CREATE TABLE IF NOT EXISTS assignment_files (
            id TEXT PRIMARY KEY,
            draft_id TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('seminar_photo', 'figure', 'evidence')),
            original_name TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            width INTEGER NOT NULL DEFAULT 0,
            height INTEGER NOT NULL DEFAULT 0,
            rotation INTEGER NOT NULL DEFAULT 0,
            caption TEXT NOT NULL DEFAULT '',
            is_geotagged INTEGER NOT NULL DEFAULT 0,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            FOREIGN KEY(draft_id) REFERENCES assignment_drafts(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_files_draft ON assignment_files(draft_id, sort_order ASC);

        CREATE TABLE IF NOT EXISTS shared_notes (
            id TEXT PRIMARY KEY,
            uploader_owner_id TEXT NOT NULL,
            uploader_name TEXT NOT NULL,
            title TEXT NOT NULL,
            subject TEXT NOT NULL,
            branch_code TEXT NOT NULL,
            semester TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            original_name TEXT NOT NULL,
            stored_path TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            file_size INTEGER NOT NULL,
            downloads INTEGER NOT NULL DEFAULT 0,
            is_removed INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_notes_filter ON shared_notes(is_removed, branch_code, semester, created_at DESC);

        CREATE TABLE IF NOT EXISTS note_ratings (
            note_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (note_id, user_id),
            FOREIGN KEY(note_id) REFERENCES shared_notes(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS note_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            note_id TEXT NOT NULL,
            reporter_owner_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            FOREIGN KEY(note_id) REFERENCES shared_notes(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS assistant_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_id TEXT NOT NULL,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            sources_json TEXT NOT NULL DEFAULT '[]',
            created_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_assistant_owner ON assistant_messages(owner_id, conversation_id, id ASC);

        CREATE TABLE IF NOT EXISTS srit_notices (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            category TEXT NOT NULL DEFAULT 'General',
            body TEXT NOT NULL,
            official_source TEXT NOT NULL,
            notice_date TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ppt_decks (
            id TEXT PRIMARY KEY,
            owner_id TEXT NOT NULL,
            source_draft_id TEXT,
            title TEXT NOT NULL DEFAULT '',
            slide_count INTEGER NOT NULL,
            simplicity TEXT NOT NULL,
            tone TEXT NOT NULL,
            deck_json TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_ppt_owner ON ppt_decks(owner_id, updated_at DESC);
        """,
    ),
    (
        2,
        "student_tools_reliability",
        """
        CREATE TABLE IF NOT EXISTS tool_checkpoints (
            job_id TEXT NOT NULL,
            stage TEXT NOT NULL,
            owner_id TEXT NOT NULL,
            tool TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            value_json TEXT NOT NULL,
            checksum TEXT NOT NULL,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (job_id, stage)
        );
        CREATE INDEX IF NOT EXISTS idx_tool_checkpoints_owner ON tool_checkpoints(owner_id, tool);
        CREATE TABLE IF NOT EXISTS revoked_student_sessions (
            token_hash TEXT PRIMARY KEY,
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS note_integrity (
            note_id TEXT PRIMARY KEY,
            sha256 TEXT NOT NULL,
            FOREIGN KEY(note_id) REFERENCES shared_notes(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_note_integrity_hash ON note_integrity(sha256);
        CREATE TABLE IF NOT EXISTS assistant_clear_versions (
            owner_id TEXT NOT NULL,
            conversation_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            PRIMARY KEY(owner_id, conversation_id)
        );
        """,
    ),
]


MIGRATIONS.append((
    3,
    "student_account_recovery",
    """
    CREATE TABLE IF NOT EXISTS student_account_recovery (
        user_id TEXT PRIMARY KEY,
        code_hash TEXT NOT NULL,
        session_version INTEGER NOT NULL DEFAULT 0,
        updated_at INTEGER NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """,
))


def _seed_initial_template_and_notices(conn: sqlite3.Connection) -> None:
    if not SEED_PATH.exists():
        raise RuntimeError(f"Missing template seed file: {SEED_PATH}")
    seed_raw = SEED_PATH.read_text(encoding="utf-8")
    seed_data = json.loads(seed_raw)
    seed_rev = int(seed_data.get("revision", 5))
    tpl_id = seed_data["templateId"]

    existing_max = conn.execute(
        "SELECT MAX(revision) AS m FROM template_revisions WHERE template_id = ?",
        (tpl_id,),
    ).fetchone()
    max_rev = int(existing_max["m"]) if existing_max and existing_max["m"] is not None else 0

    if max_rev == 0:
        now = int(time.time())
        conn.execute(
            """
            INSERT INTO template_revisions (template_id, revision, status, data_json, note, created_by, created_at)
            VALUES (?, ?, 'published', ?, 'Initial SRIT Template Seed import', 'system-seed', ?)
            """,
            (tpl_id, seed_rev, json.dumps(seed_data, ensure_ascii=False), now),
        )
        logger.info("Imported SRIT_Template_Seed.json as published revision %d", seed_rev)
    elif max_rev < seed_rev:
        # Preserve older pinned revisions by archiving them and publishing the upgraded system seed
        now = int(time.time())
        conn.execute(
            "UPDATE template_revisions SET status = 'archived' WHERE template_id = ? AND status = 'published'",
            (tpl_id,),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO template_revisions (template_id, revision, status, data_json, note, created_by, created_at)
            VALUES (?, ?, 'published', ?, 'Upgraded SRIT PDF Template Seed (Modern, SRIT Classic, SRIT Original)', 'system-seed', ?)
            """,
            (tpl_id, seed_rev, json.dumps(seed_data, ensure_ascii=False), now),
        )
        logger.info("Upgraded SRIT Template Seed from revision %d to %d", max_rev, seed_rev)

    # Seed one verified institutional profile notice derived strictly from the supplied seed JSON
    notice_count = conn.execute("SELECT COUNT(*) AS c FROM srit_notices").fetchone()
    if notice_count and notice_count["c"] == 0:
        now = int(time.time())
        conn.execute(
            """
            INSERT INTO srit_notices (id, title, category, body, official_source, notice_date, is_active, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                "srit-institution-profile",
                "SRIT Official Institution Profile & Accreditation",
                "Institution",
                (
                    "Srinivasa Ramanujan Institute of Technology (Autonomous), Rotarypuram Village, "
                    "BK Samudram Mandal, Ananthapuramu - 515701. Affiliated to JNTUA & Approved by AICTE. "
                    "Accredited by NAAC with 'A' Grade & Accredited by NBA (EEE, ECE & CSE). "
                    "Undergraduate B.Tech branches configured in this portal: CSE, CSM (AI&ML), CAD (AI&DS), "
                    "ECE, EEE, MEC, and CIVIL."
                ),
                "SRIT Portal Template Registry",
                "2026-12-24",
                now,
            ),
        )


def backup_database(destination: Path, source: sqlite3.Connection | None = None) -> Path:
    """Create a consistent SQLite backup, including committed WAL contents."""
    destination = Path(destination)
    if destination.resolve() == get_db_path().resolve():
        raise ValueError("Backup destination must differ from the active database.")
    if destination.exists():
        raise FileExistsError("Backup destination already exists.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    own = source is None
    src = get_connection() if own else source
    temp = destination.with_name(destination.name + f".{time.time_ns()}.tmp")
    try:
        target = sqlite3.connect(str(temp))
        try:
            src.backup(target)
            result = target.execute("PRAGMA quick_check").fetchone()
            if not result or result[0] != "ok":
                raise sqlite3.DatabaseError("Backup integrity check failed.")
        finally:
            target.close()
        os.replace(temp, destination)
        return destination
    finally:
        if temp.exists():
            temp.unlink()
        if own:
            src.close()


def init_db(force: bool = False) -> None:
    global _initialized_db_path
    cur_path = str(get_db_path())
    if not force and _initialized_db_path == cur_path and Path(cur_path).exists():
        return
    with _init_lock:
        if not force and _initialized_db_path == cur_path and Path(cur_path).exists():
            return
        ensure_dirs()
        conn = get_connection()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at INTEGER NOT NULL
                )
                """
            )
            applied = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            now = int(time.time())
            pending = [version for version, _, _ in MIGRATIONS if version not in applied]
            if applied and pending:
                backup_dir = Path(cur_path).parent / "backups"
                backup_dir.mkdir(parents=True, exist_ok=True)
                backup_path = backup_dir / f"{Path(cur_path).stem}-before-v{min(pending)}-{time.time_ns()}.db"
                backup_database(backup_path, source=conn)
            for version, name, sql in MIGRATIONS:
                if version not in applied:
                    conn.executescript(sql)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                        (version, name, now),
                    )
            _seed_initial_template_and_notices(conn)
            conn.commit()
            _initialized_db_path = cur_path
        finally:
            conn.close()


def reset_db_cache_for_tests() -> None:
    global _initialized_db_path
    _initialized_db_path = None
