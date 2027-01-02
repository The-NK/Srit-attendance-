# Durable storage investigation

**Result: no existing authorized durable storage is available to this deployment.** Nothing was created, migrated or reconfigured.

## What was checked

- `render.yaml`: one Docker web service on the free plan. No `disks`, no database service, no `PORTAL_DATA_DIR` or `PORTAL_DB_PATH`.
- `requirements.txt` and application code: SQLite and local files only. No client for Postgres, Redis or object storage.
- Credentials available to this workspace: Gemini keys only. No Render, database or storage credentials.
- Production dashboard settings could not be inspected.

## Options

| Option | Compatible today | Cost and approval | Assessment |
| --- | --- | --- | --- |
| Render persistent disk mounted at `PORTAL_DATA_DIR` | Yes | Requires a paid plan and owner approval | Smallest change. Covers drafts, checkpoints and ledgers together. |
| External Postgres or key-value store | No | New service and owner approval | Moving only checkpoints is not enough, because drafts and accounts live in SQLite. The data layer would need porting. |
| Object storage for periodic backups | Partly | New service, credentials and owner approval | `scripts/portal_backup.py` produces an archive, but nothing uploads it and a periodic copy loses recent work. |
| Browser storage | No | None | Unsuitable. Checkpoints hold server-verified evidence and retry limits that a client must not control. |
| This Git repository | No | None | Public. Must never hold student data. |

## Change made

`scripts/portal_backup.py` now includes `pdf_jobs/` checkpoints and recovery ledgers, skipping temporary files. `tests/test_portal_backup.py` restores them into a new directory and confirms the saved content, the exhausted budget and owner isolation. Older archives still restore. This helps only where an operator can run the script; Render Free has no shell.

## Restart behavior on the current Render Free deployment

| State | Location | Process restart, same filesystem | Spin-down, container replacement or redeploy |
| --- | --- | --- | --- |
| Running jobs and job status | memory | lost | lost |
| Search refusals, quota cooldowns | memory | lost | lost |
| Accounts, drafts, uploads | SQLite and `uploads/` | kept | lost |
| Report checkpoints | `pdf_jobs/` | kept | lost |
| Recovery ledger (24 h) | `pdf_jobs/` | kept | lost |
| Rendered PDF cache | `exports/pdf_cache/` | kept | lost |
| Pre-migration database copies | `backups/` | kept | lost |
| Unsaved form edits | browser `sessionStorage` | kept in that tab | kept in that tab, but the server draft is gone |

Render documents that free web services spin down after inactivity and lose local filesystem changes. The first column applies only if the filesystem survives, which Render Free does not promise.

## Further limits

- Evidence signatures and sessions depend on `PORTAL_SESSION_SECRET`, falling back to `ADMIN_SECRET`. If neither is set, a per-process secret is used and saved evidence is rejected after any restart. Rotating the secret has the same effect.
- A change to any engine source resets recovery ledgers and cached renders.
- Backups exclude the rendered PDF cache, which is rebuilt on demand. Archives are unencrypted and must be stored privately.
- After a filesystem loss the student creates a new draft and generation starts over, spending quota again. The retry limit also starts over.
