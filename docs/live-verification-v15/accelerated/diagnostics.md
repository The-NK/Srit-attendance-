# Private incident diagnostics

Report generation failures now leave a private, content-free timeline that the owning student or the
operator (Author) can look up by the reference shown in the error. The implementation is in
`portal/incidents.py`; tests are in `tests/test_v15_incidents.py`.

## Endpoints

All endpoints are `GET` and send `Cache-Control: no-store`.

| Endpoint | Caller | Returns |
| --- | --- | --- |
| `/api/tools/assignments/incidents` | Signed-in student or guest session | The caller's 20 newest incidents and the retention policy |
| `/api/tools/assignments/incidents/{reference}` | Owner | Full incident as JSON |
| `/api/tools/assignments/incidents/{reference}/handoff` | Owner | Plain-text support handoff |
| `/api/tools/admin/incidents` | Author | The 20 newest incidents across accounts |
| `/api/tools/admin/incidents/{reference}` | Author | Full incident as JSON |
| `/api/tools/admin/incidents/{reference}/handoff` | Author | Plain-text support handoff |

Access uses the existing session cookies (`resolve_actor`) and the existing Author check (`is_author`:
`X-Admin-Key` or the `srit_author_session` cookie, both derived from `ADMIN_SECRET`). A reference grants
no access by itself. Expired, missing, malformed and foreign references, and callers without a session,
all receive the same `404 Incident not found or expired.`

## References

- Each run gets a random 12-hex-character incident reference and a separate random `runId`. The public
  `jobId` is unchanged because it selects checkpoints for resumption.
- The same reference appears in the error text (`Reference: ...`), in `error.reference`, in the
  `X-SRIT-Reference` header of direct requests and in the server log. Direct 4xx responses other than
  `RECOVERY_EXHAUSTED` keep their original text and carry the reference in the other places only.
- `RECOVERY_EXHAUSTED` uses the reference kept in the recovery ledger. Later blocked submissions reuse it,
  keep the original timeline and increment `blockedResubmissions`. If that record is gone, a short
  replacement is stored under the same reference.

## What is recorded

An incident is stored when a run fails, is canceled, is superseded, or succeeds only after a recovery
pass. Word export build failures are also stored. Clean successes are not stored.

- Terminal code, category, failure class, HTTP status, last phase and disposition (`saved`,
  `recoverable`, `canceled`, `superseded`, `withheld`), plus whether an approved plan was saved.
- Attempt, retry, repair and budgeted-failure counts, with failures per class.
- Physical model calls by kind, outcome and provider family; per-stage and per-phase wall time.
- Checkpoint transitions (cache hits and misses, saves, repairs, resets, fencing) and dependency
  invalidations by reason.
- Preflight capability state, provider family and cooldown category.
- Timeline events with elapsed offset, retry sequence, repair strategy, whether the failure signature was
  new or seen, whether the validator changed, whether findings decreased, remaining budget, and
  structural location (section, block, page, style).
- Revision: `RENDER_GIT_COMMIT` (then `SRIT_GIT_COMMIT`, `GIT_COMMIT`, `SOURCE_VERSION`; hex only,
  otherwise `unknown`), `APP_VERSION`, and the digest of the engine source. `workerEpoch` is random per
  process.

Every field is an allowlisted value or a bounded number, checked on write and again on read. Unknown
codes and stages become `OTHER` / `other`. There is no field for text, prompts, keys, draft or job IDs,
content digests or paths. Failure signatures are compared in memory only. The owner ID is kept in a
private database column for access control and is never returned.

## Retention and bounds

| Limit | Value |
| --- | --- |
| Lifetime | 72 hours from creation |
| Per account | 20 newest |
| Total | 500 newest |
| Timeline | 60 events, at most 30 of them routine phase, checkpoint and provider events |
| Record size | 32 KiB; the oldest events are dropped and counted in `droppedEvents` |

Expired rows are removed on each read or write. Clearing guest data removes that guest's incidents.

## Failure isolation

Recording calls swallow their own errors and log only the step and exception type. Database access waits
at most one second. If storage fails, generation and its error response continue; the reference shown
then has no stored record.

## What a restart loses

Finished incidents live in the `diagnostic_incidents` table of the portal SQLite database, so they
survive a process restart on the same disk. They are lost whenever that disk is replaced, such as a
redeploy or restart on an ephemeral host without a persistent disk (`storage: local-disk`).

A restart on the same disk loses:

- The timeline, stage totals and call counts of every run still in progress. These are held in memory
  until the run ends, so no incident is written for them.
- The in-memory background job registry, including the job status that showed the reference. The stored
  incident remains available from `/api/tools/assignments/incidents`.
- The process-wide counters behind `/api/tools/admin/reliability`.
- The current `workerEpoch`.
- If neither `PORTAL_SESSION_SECRET` nor `ADMIN_SECRET` is set, all sessions. Guest-owned incidents then
  become unreachable, although the rows remain until they expire.

## Sanitized support handoff

Ask the student for the reference, or for the file from
`/api/tools/assignments/incidents/{reference}/handoff`. An operator can fetch the same text from
`/api/tools/admin/incidents/{reference}/handoff`. The draft is not needed. This example was generated
from synthetic data:

```text
Incident 4ceb573fadf5 (run f0d7c55abba3ad3a, worker 240a1c7ef767)
Recorded: 2027-01-02 04:34:41Z
Revision: commit=1ab3b6f app=4.3-stale-session-fix engine=0123456789abcdef
Outcome: PERFORMANCE_EVIDENCE_REQUIRED status=422 class=academic disposition=withheld phase=writing approvedWorkSaved=False
Attempts: passes=2 retries=1 repairs=0 budgetedFailures=2 blockedResubmissions=0
Failure classes: academic=2
Model calls: total=4 (ok=2, rate_limited=2); providers: gemini=4
Capabilities: generation=available/gemini/cooldown:none; search=rate_limited/none/cooldown:medium; configured providers=1
Checkpoints (local-disk): fresh=1, hit=1, invalidated=1, miss=1, saved=3
Retained: model-call=1, research=1
Invalidations: regeneration=1
Wall time: 0.047s
Phases: prepare=0.016s, research=0.0s, writing=0.031s
Stages: pipeline-pass=0.0s/2 calls, writing=0.0s/2 calls
Timeline (0 events dropped):
  +0.0s start phase=prepare verdict=started
  +0.016s checkpoint phase=prepare transition=fresh count=0
  +0.016s attempt phase=prepare verdict=started attempt=1
  +0.016s phase phase=research
  +0.016s provider phase=research stage=pipeline-pass provider=gemini outcome=rate_limited seconds=0.4
  +0.016s checkpoint phase=research family=research transition=miss count=1
  +0.016s checkpoint phase=research family=research transition=saved count=1
  +0.016s phase phase=writing
  +0.031s failure phase=writing verdict=failed attempt=1 class=academic code=PERFORMANCE_EVIDENCE_REQUIRED signature=new occurrences=1 progressed=True findings=1 budgetRemaining=3 retriesRemaining=2 backoffRemaining=480.0 section=2 block=1
  +0.031s checkpoint phase=writing family=plan transition=invalidated reason=regeneration count=1
  +0.031s retry phase=writing verdict=retry retry=1 class=academic strategy=regenerate-content
  +0.031s phase phase=prepare
  +0.031s attempt phase=prepare verdict=started attempt=2
  +0.031s phase phase=research
  +0.031s provider phase=research stage=pipeline-pass provider=gemini outcome=rate_limited seconds=0.4
  +0.031s checkpoint phase=research family=research transition=hit count=1
  +0.031s phase phase=writing
  +0.047s failure phase=writing verdict=failed attempt=2 class=academic code=PERFORMANCE_EVIDENCE_REQUIRED signature=seen occurrences=2 validatorChanged=False findingsReduced=False progressed=True findings=1 budgetRemaining=2 retriesRemaining=1 backoffRemaining=480.0 section=2 block=1
  +0.047s end phase=writing verdict=stopped code=PERFORMANCE_EVIDENCE_REQUIRED
```

Reading it:

1. Check out `commit` and compare `engine` with `checkpoints.renderer_fingerprint()`.
2. `class=transport` or `quota`: inspect provider outcomes and capability cooldowns before the code.
3. `class=academic` with `signature=seen` after `regenerate-content`: regeneration repeated the same
   defect. Reproduce with a synthetic topic against the validator named by `code`, at that section.
4. Search the server log for the reference to find the matching `Assignment job metrics` line.
5. Compare `/api/tools/admin/incidents` for the same code on the same revision.

## Known gaps

- The web UI shows the reference in the error text but has no timeline view or download link.
- After a reload, the "could not be verified" notice omits the reference.
- References from requests rejected before generation, and from other tools, have no stored incident.
- `eligibleProviders` counts configured providers. Router-level eligibility and cooldown state per model
  are not captured.
- Validator changes and finding counts are known only when the exception carries locations or layout
  failures. Figure ordinals and repairs inside the review engine are not recorded.
- Checkpoints removed directly by engine modules are not counted.
- Log text was sanitized in `routes_assignments.py` only; other engine modules were not audited.
- Deleting one draft leaves its content-free incidents until expiry. Transferring guest work to an
  account leaves earlier incidents with the guest identity.
- When student tools are paused, only the Author can reach these endpoints.
