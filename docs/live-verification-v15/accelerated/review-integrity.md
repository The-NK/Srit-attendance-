# Section-review integrity

Base revision `f7f15d8`. No live model calls were made.

## Background

A live 9-page run repeatedly stopped with `s3.0: claim refers to an unknown report statement`. That section held a code listing (`3.3`), which had no statement ID, and a table (`3.4`). The reviewer's actual output was not recorded, so the exact malformed ID is unknown. Commit `3ef692a` then discarded some unlocatable claims after retries. That fallback is removed.

## Design

- **Addressable content.** Prose keeps one ID per sentence and tables keep one ID per row, with the header as row 1. A code listing now has one ID, `block#1`, marked `kind: code`.
- **Code claims.** A claim on a listing is recorded as `scope`, keeping the reviewer's label in `reviewerBasis`. Prose evidence rules no longer raise findings on program text. The deterministic execution and assertion checks still apply, and findings the reviewer reports on code still block.
- **Stable claim IDs.** Every claim returned by `review_sections` carries `claimId`, derived from its text, basis and citation, and `statementId`, the index entry that holds it (or the block when it spans several).
- **Snapshot binding.** Each request carries a `snapshot` digest of the candidate, sources and review scope. Issued IDs have the form `3.1#2@<snapshot>`. A response naming another snapshot is refused. On the meaning-based review path, an untagged positional ID is accepted only if the response carries the current snapshot.
- **Resolution.** Only unambiguous references resolve: wrapped or quoted IDs, an ID followed by its own exact text, a block with one candidate statement, and a unique exact excerpt, including table rows and titles. For invented forms such as `s3.0_st1`, the ordinal is ignored and only the block and citation count. Out-of-range canonical IDs on prose and tables stay rejected.
- **Duplicates.** Identical evaluations collapse into one. Conflicting evaluations are both kept, so an unsupported one still blocks.
- **Item-level retries.** Valid claims and findings are kept. The retry lists `unresolvedItems` and only the missing citations. Each unresolved item needs a correction, named with `resolves` or matched one-to-one. An omitted item keeps the review incomplete. A finding the reviewer itself retracted may be omitted. A claim held only for a malformed quote stands as unsupported if it is not replaced.
- **Coverage.** Before returning, `review_sections` checks that every selected section has a review and that every required citation in a passing review is covered.
- **Provider outages.** A provider failure other than `AI_INVALID_SCHEMA` ends retries at once. The `RecoverableAcademicError` carries `provider_failure = True` and `provider_code`.

## Historical replay

`python scripts/replay_review_references.py [rev]` replays 3,089 statement references from 249 responses in 79 runs.

| Reference shape | Matched | Resolved at `70c2d85` | Resolved at `f7f15d8` | Resolved now | No saved plan |
|---|---:|---:|---:|---:|---:|
| Bare block ID | 52 | 0 | 28 | 28 | 9 |
| Other ID form | 18 | 2 | 2 | 9 | 8 |
| Prose excerpt | 60 | 0 | 32 | 33 | 10 |
| Canonical ID absent from block | 65 | 0 | 1 | 1 | n/a |
| **Total** | **195** | **2** | **63** | **71** | **27** |

Four resolved references point at code and one at a table or figure. Most of the gain over `70c2d85` came from `fa289ef`. This change adds 8. The remaining references are ambiguous or absent and now go to item-level retry. How many malformed IDs the new prompt avoids cannot be measured without live calls.

## Limitations

- Recorded prompts hold only 500 characters, so responses were matched to the final saved plan of the same run. Intermediate drafts and failed runs are missing, and some "absent" IDs may reflect later repairs.
- The call path (`call(prompt, payload)`) has no schema or enum support, so output is constrained only by the prompt and validation.
- Outside the meaning-based path, and in direct calls to `_validate_reviews`, untagged IDs are still accepted for compatibility. A response that uses only exact excerpts is bound by its text alone.
- Requiring a correction for every unresolved item, and a snapshot on the meaning-based path, may cause more incomplete reviews if a model ignores those instructions. This is untested live.
- Coverage means every required prose citation. Citations inside tables and uncited sentences are not individually required. The existing post-retry step that judges an omitted citation from its source passage remains.
- A `published` claim on a code listing is not checked against a source.
