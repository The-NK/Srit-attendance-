"""Back up the student portal and restore into a new, separate directory.

Run backups while the portal is stopped or in maintenance mode for a consistent
snapshot of both the database and uploaded files.
"""

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create(destination: Path) -> None:
    from portal import db

    destination = destination.resolve()
    if destination.exists():
        raise SystemExit("Backup destination already exists.")
    db.init_db()
    destination.parent.mkdir(parents=True, exist_ok=True)
    roots = {
        "uploads/private": db.PRIVATE_UPLOADS_DIR,
        "uploads/notes": db.NOTES_UPLOADS_DIR,
        "assets": db.ASSETS_DIR,
    }
    with tempfile.TemporaryDirectory(dir=str(destination.parent)) as tmp:
        snapshot = db.backup_database(Path(tmp) / "portal.db")
        entries = {"portal.db": snapshot.read_bytes()}
        for prefix, root in roots.items():
            if root.exists():
                for path in sorted(root.rglob("*")):
                    if path.is_file() and not path.is_symlink():
                        entries[prefix + "/" + path.relative_to(root).as_posix()] = path.read_bytes()
        # Resumable report checkpoints and recovery ledgers; in-progress temporary files are skipped.
        jobs = Path(db.get_db_path()).parent / "pdf_jobs"
        if jobs.is_dir() and not jobs.is_symlink():
            for path in sorted(jobs.rglob("*")):
                if path.is_file() and not path.is_symlink() and (
                        path.suffix == ".json" or path.name == "recovery.ledger"):
                    try:
                        entries["pdf_jobs/" + path.relative_to(jobs).as_posix()] = path.read_bytes()
                    except FileNotFoundError:
                        pass  # The job finished during the backup.
        manifest = {
            "version": 1,
            "roots": {prefix: str(root.resolve()) for prefix, root in roots.items()},
            "files": {name: sha256(data) for name, data in entries.items()},
        }
        archive = Path(tmp) / "backup.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in entries.items():
                z.writestr(name, data)
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
        # Exclusive creation prevents overwriting an existing backup.
        with destination.open("xb") as out, archive.open("rb") as src:
            shutil.copyfileobj(src, out)
    print(f"Backup created: {destination} ({len(entries)} files)")


def restore(archive: Path, destination: Path) -> None:
    destination = destination.resolve()
    if destination.exists():
        raise SystemExit("Restore destination must be a new directory.")
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)):
            raise SystemExit("Backup contains duplicate entries.")
        manifest = json.loads(z.read("manifest.json"))
        if manifest.get("version") != 1:
            raise SystemExit("Unsupported backup version.")
        files = manifest["files"]
        if set(names) != set(files) | {"manifest.json"} or "portal.db" not in files:
            raise SystemExit("Backup contents do not match the manifest.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=str(destination.parent)) as tmp:
            stage = Path(tmp) / "restored"
            stage.mkdir()
            for name, expected in files.items():
                rel = PurePosixPath(name)
                if rel.is_absolute() or ".." in rel.parts or "\\" in name or ":" in name:
                    raise SystemExit("Backup contains an unsafe path.")
                target = (stage / Path(*rel.parts)).resolve()
                if stage.resolve() not in target.parents:
                    raise SystemExit("Backup contains an unsafe path.")
                data = z.read(name)
                if sha256(data) != expected:
                    raise SystemExit(f"Backup checksum failed: {name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            with closing(sqlite3.connect(str(stage / "portal.db"))) as conn:
                if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise SystemExit("Restored database failed its integrity check.")
                for table, column in (
                    ("shared_notes", "stored_path"),
                    ("assignment_files", "stored_path"),
                    ("template_assets", "file_path"),
                ):
                    for row_id, stored in conn.execute(f"SELECT id, {column} FROM {table}").fetchall():
                        mapped = None
                        normalized = str(stored).replace("\\", "/")
                        for prefix, original in manifest["roots"].items():
                            base = original.replace("\\", "/").rstrip("/") + "/"
                            if normalized.startswith(base):
                                relative = PurePosixPath(normalized[len(base):])
                                if ".." in relative.parts:
                                    raise SystemExit("Database contains an unsafe file path.")
                                mapped = destination / Path(prefix) / Path(*relative.parts)
                                break
                        if mapped is not None:
                            conn.execute(f"UPDATE {table} SET {column}=? WHERE id=?", (str(mapped), row_id))
                conn.commit()
            stage.rename(destination)
    print(f"Restored to {destination}. Set PORTAL_DATA_DIR to this directory and PORTAL_DB_PATH to its portal.db.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("create")
    b.add_argument("archive", type=Path)
    r = sub.add_parser("restore")
    r.add_argument("archive", type=Path)
    r.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.command == "create":
        create(args.archive)
    else:
        restore(args.archive, args.destination)
