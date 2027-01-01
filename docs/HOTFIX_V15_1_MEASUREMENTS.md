# V15.1 assignment generation reliability

This branch targets the assignment generator on main at 943dc2c2ad01f967b88dd0eadca97c2ad318a6bd. It has no migrations, dependencies, deployment changes or feature flag changes. The release remains on hold pending the original incident evidence and review.

## What was reproduced

The reported failure text is “Measured claims require a documented method, dataset and results.” No production trace or corresponding job was available in the repository. The original sentence, deployed revision, recovery history and HTTP response remain unknown. The examples below are synthetic.

In the offline seminar fixture the student supplies an assumed 28.87 m rise. The generated sentence “We measured a rise of 28.87 m.” falsely converts that example into an observation. The original code correctly rejected that sentence. It also combined a paragraph-wide first-person test with sets of quantities and published values. Those sets could reject an unrelated sentence or authorize a different statement that repeated the same number. Separately verified DOI passages were absent from the local published set.

On 943dc2c the measured-claim guard in provenance.verify_claims raised a plain ValueError. The generation-only handler in claim_recovery.verify_generated caught UnsupportedQuantity alone. A time-of-render failure went through the length-repair classifier, which could not repair a measurement. In the default V15 flow routes_assignments._render_impl discarded assembled stages and mapped the error to ACADEMIC_VERIFICATION_INCOMPLETE. The direct test got HTTP 503. The background test got HTTP 202 on submission, then an error with statusCode 503 in the job. That distinction matters for diagnosis.

## Changes

- Verify measurement support per statement, with additional clause boundaries for actor changes, and per table row including units from column labels. Bind a cited number to its local marker, exact source URL and matching verified evidence. Reject unverified, out-of-period, conflicting and unrelated measurement evidence. Keep existing equivalence, calculation, integrity, entailment and independent review gates.
- Keep student notes separate from teaching material when checking method, dataset and result documentation. A model-supplied measurement record cannot certify its own assertion. A matching value in an illustration remains an illustration.
- Repair generated text on a detached copy. Preserve supported statements and withdraw unsupported observations and directly dependent conclusions. A paragraph with insufficient remaining substance gets a targeted limitation or proposed check. Explicit requirements for original data can block that substitution. Numerical repair still validates citations, values and protected tables. Edited plans remain subject to strict checks without automatic rewriting.
- On reflow or resume, permit one additional claim correction on a matching server-trusted contract. Recheck document rules, tables, semantics, provenance and integrity before replacing the saved plan. Discard superseded review state. Re-run layout and independent review before delivery.
- Persist checkpoint entries using a temporary file, flush and atomic replacement. Revert in-memory changes on a failed write. Ignore malformed encodings and reject writes from superseded scopes within the configured single-worker process. Existing owner, draft, input and stage keys remain in place.
- Prepare each complete set of PDF variants in a private staging directory. Publish together and only then retire the prior set. Check the snapshot revision and PDF digest when loading a download. Validate the Word package before responding. A local truncated file or timeout gets one local rebuild. The provider is never called by this local export retry.
- Keep progress monotonic until delivery. Record aggregate measurement and quantity recoveries, plus sanitized failure reference, HTTP status and code for background errors. These records do not contain student prose.

## Recovery boundaries and retained work

| Boundary | Correction and limit | Retained state and terminal outcome |
| --- | --- | --- |
| Invalid form, access, conflicting draft | Validate owner and revision before use. No automatic resubmission. | Preserve the current draft. Reject invalid input, unauthorized access or a changed draft. |
| Source discovery and planning | Use existing verified research stages, evidence screening and bounded plan repairs. Never create missing source material. | Retain valid research and planning results. Missing mandatory academic evidence blocks delivery. |
| Draft batches and outline | Existing page-specific redraft and two outline attempts, followed by targeted verification. | Keep independent batches when possible. Unclassified failures can still take the existing broader invalidation path. |
| Measurement and model-supplied evidence | One local withdrawal pass. Up to two constrained requests for unresolved items, with different feedback. | Commit only after strict verification. If a measurement still needs documentation, explain the requirement and withhold the file. |
| Unsupported numeric values | Verify exact passages or edit only affected occurrences. Retry rejected replacements once with explicit constraints. | Preserve unaffected statements and checked analysis tables. Reject unsupported residuals. |
| Mathematics, technical claims, citations, completeness and diagrams | Existing analysis solver, formula checks, diagram recovery, page guards and independent review. Review normally permits two correction rounds within the route timeout. | Retain prerequisite stages and pending review. Do not mark an unresolved V15 review as passed. |
| Pagination and institutional fields | Existing 12-pass outer bound, density cap of three, at most two attempts per sparse page. Fixed fields use the existing fitting rules. | Leave validated inputs intact. Explain field overflow. Do not fill pages with invented observations. |
| Provider limits and outages | Preserve existing model and quota policy. Avoid a second provider retry loop around exhausted calls. | Preserve checkpoints. Distinguish rate limit (429), invalid service response (502), service unavailable (503) and timeout (504). |
| Corrupt stages, interruption and cancellation | Ignore invalid entries. Resume under the same owner and request fingerprint. Cancelled or superseded workers cannot overwrite a later scope's checkpoint. | Keep readable entries. The in-process writer guard does not coordinate multiple worker processes. |
| PDF and DOCX | One local rebuild on timeout or truncated output. Check the completed export before delivery. | Keep the last complete set until replacement. Reject failed, stale or altered files. |
| Unexpected failures | Existing safe internal error and correlation path. Avoid automatic retries of unknown operations. | Never expose an unverified result as successful. Investigate the diagnostic reference privately. |

The categories summarize the implemented and retained paths. They do not establish exhaustive fault injection for every dynamic exception or every possible topic. A lexical check cannot prove arbitrary natural-language entailment. Independent review, verified source evidence and the existing academic policy remain necessary.

## Reproduction and regression

Use Python 3.12 with the pinned requirements and pytest 9.2.0. Use an isolated database and temporary output paths with no real provider credentials. In a disposable copy of the base revision, apply only the new tests in tests/test_v15_integration.py to reproduce the old failures. Run the same tests with the implementation in place.

    python -m pytest -q tests/test_v15_integration.py -k "measurement or late or background"
    python -m pytest -q tests/test_v15_claim_hotfix.py
    python -m pytest -q --tb=short tests/
    python -m unittest discover -v
    node --test tests/assignment_preview.test.js tests/draft_recovery.test.js tests/notes_assistant_ui.test.js
    python scripts/replay_saved_provenance.py --exports
    python scripts/verify_assignment_pdfs.py --cases all /tmp/srit-offline-reports
    python scripts/verify_student_tools.py /tmp/srit-offline-tools

The integration tests supply offline provider and research responses. They exercise the actual assignment routes, planner, validators, review orchestration, renderer and downloads. Another injection adds the unsupported observation at the end of assembly. For each repaired document the tests check all three PDFs and all three Word files for retention of the legitimate figure and absence of the invented measurement. The tests also compare preview and download bytes and inspect embedded fonts.

The archive command checks the case identifiers against the V15.1 release scorecard. It chooses the last successful numbered response for each original case. These saved plans can predate later polish. It treats the archived evidence as offline test inputs, without signing the contracts or persisting them as jobs. It does not repeat live discovery or model review. It uses two synthetic repository photos for each seminar because original uploads are unavailable. It checks page audits, PDF text and counts, and Word package structure, title and tables. These are automated checks. They cannot prove visual identity to every final production export.

## Review and rollback

Keep the PR in draft until the original incident is traced or its evidence gap is resolved with the owner, the PR checks pass on the reviewed revision, and the remaining release requirements have evidence. Do not publish raw logs or private checkpoint files. No live generation, production writes, merge or deployment is required to run this suite.

If rollback is later approved, revert the focused hotfix commit through the usual review process. No database rollback is needed. Existing checkpoint files retain the input and outputs keys used by V15.1. Engine fingerprints invalidate cached layouts across revisions. Recheck interrupted jobs, PDF and DOCX, owner isolation, the default-off pages, Attendance and PPT in isolation before an approved release. Never delete production jobs as a rollback step.
