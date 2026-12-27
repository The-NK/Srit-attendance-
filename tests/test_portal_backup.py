import os
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_backup_restore_and_corruption(tmp_path):
    data = tmp_path / "original"
    env = dict(os.environ, PORTAL_DATA_DIR=str(data), PORTAL_DB_PATH=str(data / "portal.db"))
    setup = """
from portal import db
db.init_db()
p = db.NOTES_UPLOADS_DIR / 'note.txt'
p.write_bytes(b'fictional notes')
with db.db_session() as c:
 c.execute("INSERT INTO shared_notes(id,uploader_owner_id,uploader_name,title,subject,branch_code,semester,original_name,stored_path,mime_type,file_size,created_at) VALUES('n','o','o','Title','Subject','CSE','1-1','note.txt',?,'text/plain',15,1)", (str(p),))
"""
    subprocess.run([sys.executable, "-c", setup], cwd=ROOT, env=env, check=True, capture_output=True)
    archive = tmp_path / "backup.zip"
    script = str(ROOT / "scripts" / "portal_backup.py")

    def run(*args):
        return subprocess.run([sys.executable, script, *map(str, args)], cwd=ROOT, env=env,
                              capture_output=True, text=True)

    assert run("create", archive).returncode == 0
    restored = tmp_path / "restored"
    result = run("restore", archive, restored)
    assert result.returncode == 0, result.stderr
    assert (restored / "uploads/notes/note.txt").read_bytes() == b"fictional notes"
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(restored / "portal.db")) as conn:
        stored = conn.execute("SELECT stored_path FROM shared_notes").fetchone()[0]
    assert Path(stored) == restored / "uploads/notes/note.txt"
    assert run("restore", archive, restored).returncode != 0

    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(archive) as src, zipfile.ZipFile(corrupt, "w") as dst:
        for name in src.namelist():
            content = src.read(name)
            if name == "uploads/notes/note.txt":
                content = b"changed"
            dst.writestr(name, content)
    failed = tmp_path / "failed"
    assert run("restore", corrupt, failed).returncode != 0
    assert not failed.exists()
