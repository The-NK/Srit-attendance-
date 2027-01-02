# Recovery engine and checkpoints

## Failure classes

`portal/pdf_engine/recovery_engine.py` classifies every generator failure before the route decides what to do.

| Class | Examples | Academic budget | In-job retry |
| --- | --- | --- | --- |
| quota | rate limit, daily quota, call budget | not charged | none; returns `PROVIDER_LIMIT` |
| transport | timeout, high demand, unavailable | not charged | at most one |
| invalid_response | malformed or incomplete review | charged | up to two |
| academic | unsupported claim, unresolved defect | charged | up to two; stops when the same saved content fails the same way with no progress |
| rendering | incomplete PDF | not charged | up to two |

Previously, review and batched checks caught provider errors and raised an academic "incomplete" error. That charged the academic budget and triggered more retries. Those sites now carry the provider code on the error. As a backstop, each pass records provider outages per stage, and an incomplete check or review timeout shortly after an unresolved outage is treated as that outage.

All calls in one submission share 480 s of provider backoff. Each budget record carries a token, so reporting the same attempt twice counts once. Cancellation is neither retried nor counted. Outages leave saved research and verified sections in place.

## Checkpoints

- Each checkpoint records a digest of owner, draft and job, the input revision digest, and a checksum per entry. State from another owner, job or input is ignored. Corrupt entries are dropped and intact ones kept.
- Writes go to a temporary file, are flushed, and replace the old file atomically.
- Each worker has a writer ID. A worker that sees another worker's file on disk stops writing and cannot publish.
- Duplicate starts for the same draft attach to the running job, and publication checks the draft revision inside a transaction.

## Durability limitation

The application has no external storage backend. Checkpoints and the recovery ledger are files in `pdf_jobs/` beside the SQLite database, and the database itself is on the same disk. `render.yaml` uses the free plan with no persistent disk.

On Render Free this means:

- A process restart inside the same container keeps the files.
- A redeploy, or any restart that replaces the container filesystem, loses drafts, checkpoints, the recovery ledger and rendered files together. The student then starts a new draft.
- The in-memory job registry is lost on every process restart. The client reattaches through the saved checkpoint when it still exists.

See `durable-storage.md` for the options examined. No new infrastructure was added. If an operator later mounts a persistent disk at `PORTAL_DATA_DIR`, the same files survive redeploys. `SRIT_PERSISTENT_DISK=1` only declares that fact in job metrics.

## Remaining limits

- Cross-process fencing detects a newer writer only after that writer saves. The deployment runs one process.
- An outage swallowed by an inner stage that then surfaces as an ordinary academic defect is still charged, unless that stage carries the provider code.
- Checkpoints written before this change have no binding field and are still accepted.
- Academic planning also stops at once on an outage and reports exhausted planning timeouts as a transport failure.
