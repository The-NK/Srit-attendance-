# Recovery storage guarantees on Render Free

Sources: `render.yaml`, `Dockerfile`, `portal/db.py`, `portal/pdf_engine/checkpoints.py`,
`portal/pdf_engine/recovery_budget.py`, `portal/pdf_engine/cache.py`, `portal/routes_assignments.py`,
and Render's documentation at https://render.com/docs/free (read 2027-01-02). The live service
configuration was not inspected.

## What the host guarantees

- `render.yaml` declares one web service on `plan: free`, with no disk and no external database.
- The filesystem is ephemeral. Render documents that local changes are lost on every redeploy,
  restart and spin-down. A Free service spins down after 15 minutes without inbound traffic, and
  Render may restart it at any time.
- Free web services cannot attach a persistent disk and cannot scale beyond one instance.
- `Dockerfile` runs one uvicorn worker. `autoDeploy: true` means a push to the deployed branch redeploys.
- `SRIT_PERSISTENT_DISK` only changes the label reported in diagnostics. It creates no durability.

## Where state lives

| State | Location | Survives a client reload or Resume | Survives restart, spin-down or redeploy |
| --- | --- | --- | --- |
| Job registry, direct-render deduplication | process memory | yes | no |
| Stage checkpoints and spare research copy | `/app/data/pdf_jobs/` | yes | no |
| Recovery ledger, cycle memory, mirror | `/app/data/pdf_jobs/` | yes | no |
| Drafts, saved plans, incidents | `/app/data/portal.db` | yes | no |
| Rendered PDFs and export snapshots | `/app/data/exports/pdf_cache/` (2 h TTL) | yes | no |
| Shared backoff and job deadline | memory of one submission | no | no |

## Consequences

- "Persisted" recovery budgets hold only while one container instance lives. The offline restart
  tests reuse the same disk and do not show recovery from disk loss.
- After disk loss the draft is gone with its ledger, so the old draft cannot be resumed. A student
  who submits the same inputs again starts a new draft with a full budget.
- The ledger is also scoped to one draft. A second draft with identical inputs has its own budget.
  Entries expire after 24 hours and are reset when the engine source changes.
- Duplicate-submission protection is process-local. That matches the single worker and single
  instance configured here. It would not prevent duplicate dispatch across several processes.
  Checkpoint fencing and the ledger file lock limit damage between processes on one disk only.
- A background job whose client stops polling can be cut off by idle spin-down after 15 minutes.
- If the ledger cannot be written, the process keeps it in memory.
- `scripts/portal_backup.py` copies checkpoints and the primary ledger. It omits the spare research
  copy and the ledger mirror, which are rebuilt on later writes.
- Durable guarantees need storage outside the container, such as a paid persistent disk or an
  external database. Either is an owner decision.
