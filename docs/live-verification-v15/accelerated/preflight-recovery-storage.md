# Recovery storage guarantees on Render Free

Sources: `render.yaml`, `Dockerfile`, `portal/db.py`, `portal/pdf_engine/checkpoints.py`,
`portal/pdf_engine/recovery_budget.py`, `portal/pdf_engine/cache.py`, `portal/routes_assignments.py`,
and Render's documentation at https://render.com/docs/free (read 2027-01-02). The live service
configuration was not inspected.

## Decision

The owner accepts the ephemeral storage of Render Free. No paid disk or external database is
added. Nothing stored by the service is durable across instances. The guarantee offered is
narrower: losing that storage does not serve a stale approval and does not start generation by itself.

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
| Stage checkpoints, spare research copy, saved claim map | `/app/data/pdf_jobs/` | yes | no |
| Recovery ledger, cycle memory, mirror | `/app/data/pdf_jobs/` | yes | no |
| Drafts, saved plans with their approvals, incidents | `/app/data/portal.db` | yes | no |
| Rendered PDFs and export snapshots | `/app/data/exports/pdf_cache/` (2 h TTL) | yes | no |
| Shared backoff and job deadline | memory of one submission | no | no |

## Consequences

- "Persisted" recovery budgets hold only while one container instance lives. The restart tests in
  `tests/test_v15_preflight_lifecycle.py` reuse the same disk and do not show recovery from disk loss.
- Work in progress and generated reports that were not downloaded are lost with the instance.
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
- Durable storage would need a paid persistent disk or an external database. That is out of scope
  by the owner's decision.

## What happens after disk loss

`tests/test_v15_disk_loss.py` simulates a new instance with an empty database, an empty export
cache and empty job registries, keeping the signing secret.

- The old draft, its job status and its PDF and Word downloads return 404.
- Retrying the old start, render or rerender request returns 404 and dispatches no generation.
  The browser client (`static/tools/assignments.js`, inspected) stops polling on a 404 and does
  not resubmit on its own.
- An approval copied from the lost draft into a new draft is not honoured, because the seal is
  bound to the owner and draft. The rerendered report is marked unreviewed.
- A deliberate resubmission starts one new generation and a new review. A second click joins it.
- Lost checkpoints leave no verdicts or claim map. A writer whose checkpoint file vanished can no
  longer publish.
- The recovery budget starts full again. A failing input can therefore spend another full budget
  after each loss, but only when someone submits it again.

These tests simulate loss in one process. No real Render restart was observed.

  external database. Either is an owner decision.
