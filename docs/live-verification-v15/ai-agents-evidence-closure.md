# AI Agents evidence closure — 2027-01-01

This note records the evidence-closure review of the successful one-submission AI Agents Mini Project on commit `943d3d2`. The six exports were not regenerated. The 48-case live benchmark was not restarted. No merge, deploy, or Render change was made.

Candidate code commit reviewed: `c776f5f5e07740c446061f511380f981ca47e2b6`.
Rollback commit on `origin/main`: `943dc2c2ad01f967b88dd0eadca97c2ad318a6bd`.

## Artifact recovery

The generating run saved the six exports on its own VM. Those files were not committed. This review workspace does not contain them, and this review could not confirm whether they still exist on the generating VM.

Original paths, all absent here:

- `C:\tmp\srit-ai-agents-reliability11\out\reports\ai-agents-modern.pdf`
- `C:\tmp\srit-ai-agents-reliability11\out\reports\ai-agents-modern.docx`
- `C:\tmp\srit-ai-agents-reliability11\out\reports\ai-agents-classic.pdf`
- `C:\tmp\srit-ai-agents-reliability11\out\reports\ai-agents-classic.docx`
- `C:\tmp\srit-ai-agents-reliability11\out\reports\ai-agents-original.pdf`
- `C:\tmp\srit-ai-agents-reliability11\out\reports\ai-agents-original.docx`

Also absent: `ai-agents-response.json`, `summary.json`, `job-final.json`, `draft-meta.json`, and the checkpoint directory under `C:\tmp\srit-ai-agents-reliability11\data\pdf_jobs`. GitHub `docs/live-verification-v15/` contains notes only.

Recorded PDF SHA-256 values from the generating session, not rehashed here:

| Style | PDF SHA-256 | DOCX bytes recorded |
| --- | --- | ---: |
| modern | `cd74f7ccdf07932a3d8f8370a04c5ae45a7e82591a8676ba4924c01ba7464eaa` | 278630 |
| classic | `bcc86055097f0c11cf0d46f12ea52fee0bf24f9f102792284ec4373a10ef4b67` | 536439 |
| original | `6dd71641615ab7701904a6b5d54504c0834bee9c64cca899554ad76c6fcd9133` | 536412 |

DOCX SHA-256 values were never recorded. Visual page inspection of the original PDFs could not be repeated.

Recovered from the generating transcript, not from reopened files: draft `e4cc3fd9bcb046f1`, job `c052201a16e4fb3c6dd4b637f58ecfde`, title `Architectures and Governance of Autonomous AI Agentic Systems`, 17 pages, job `elapsedSeconds` 327, harness 328.04 seconds, review 20/20, ledger counts 48 source entries, 38 partially-supported, 10 cited. The printed bibliography was not recovered.

## Ten cited claims

Ledger status `cited` means the recorded passage overlap was insufficient. That status is not a verified claim.

| Location | Claim | Recorded citation | Closure |
| --- | --- | --- | --- |
| 1.2 | Financial market environments as ecosystems of autonomous participants, with a basis for evaluating systemic impacts. | [1] | Open. Printed [1] was not recovered. |
| 3.1 | Healthcare research focuses on adaptation of agentic frameworks to safety-critical environments. | Not recovered; the ledger line was truncated. | Open. |
| 4.4 | Surveyed methods rely on technical validation and proof-of-concept frameworks over prospective clinical evaluations. | [3] | Closed against the recovered citation-3 record and the public source. |
| 5.1 | Reasoning, memory, tool access, and risk control are integrated into one framework. | [5] | Open. Printed [5] was not recovered. |
| 5.2 | The agent adapts actions from observation cycles rather than static responses. | [5] | Open. |
| 6.2 | Human accountability remains a central design imperative for high-stakes clinical deployment. | [2] | Open. Printed [2] was not recovered. |
| 6.5 | Linear modes for simple tasks or branched planning for complex objectives, supported by memory. | [5] | Open. |
| 6.6 | Tool-use modules and procedures for safe human escalation during uncertain tasks. | [5] | Open. |
| 6.7 | Heightened autonomy can lead to memory contamination and environmental risks. | [5] | Open. |
| 6.10 | Trustworthy systems keep complex planning inside established safety boundaries. | [4] | Open. Printed [4] was not recovered. |

### Citation 3, closed

The successful ledger fragment records citation 3 as `Dinc, Ardic (2026). Clinical AI agents: a short narrative review.`, DOI `10.3389/fdgth.2026.1955838`, source status retrieved, match related.

Crossref and the Frontiers article confirm authors Rasit Dinc and Nurittin Ardic, title, DOI, and publication date 20 November 2026. The public abstract states that existing evidence remains largely based on technical validation studies, proof-of-concept systems, and conceptual frameworks, with relatively limited prospective evaluation in routine clinical practice. That passage supports the 4.4 claim.

### Bibliography and research requirements

Printed references [1], [2], [4], and [5] were not recovered. Titles, authors, DOI or URL, and claim alignment for those four references remain unverified from the successful report.

Public texts can be related to recovered claim wording, but they are not accepted as the report bibliography:

- Hui Gong, `AI Agents in Financial Markets: Architecture, Applications, and Systemic Implications`, DOI `10.3390/fintech5020034`, University College London, discusses financial market environments, autonomous participation, and systemic implications. The report sentence is a paraphrase. This paper is not confirmed as printed reference [1].
- Lapina, Volkov, Martynov, and Sherzodjon, `Research of Approaches to Modifying the Architecture of LLM Agents for Planning and Decision-Making`, DOI `10.4018/979-8-3373-9474-9.ch001`, discusses reasoning, memory, tool calls, risk control, observation, linear and branched planning, safe escalation, and memory contamination. This chapter is not confirmed as printed reference [5].

The 48-source research ledger was not recovered, so textbook and university-publication coverage of this report cannot be confirmed. A university affiliation or a later public match does not close that requirement.

## Page 15, contrast, and code placement

Original pages were not reopened. Judgement uses recovered QA metrics and plan extracts only.

| Style | Page 15 fill | Band coverage | Internal gap | Underutilized flag |
| --- | ---: | ---: | ---: | --- |
| modern | 88.34% | 54.32% | 25.1 pt | no |
| classic | 83.37% | 47.81% | 36.5 pt | yes |
| original | 82.03% | 47.67% | 36.5 pt | yes |

Modern page 15 meets the 88–95% target. Classic and original page 15 are below the 85% investigation line and still above the 76% fill gate, the 45% band gate, and the 100 pt gap gate. The style difference is recorded. Without the original pages it is not classified as a confirmed layout defect, and no layout gate was lowered.

The scorecard flagged this contrast: `Conversely, the clinical domain is defined by its focus on individual patient outcomes, where…`. The preceding sentence was not recovered, so the transition cannot be confirmed as coherent or incoherent.

The recovered plan places the executed `check_policy` listing after the section 1.3 paragraph and before heading 1.4, with no following explanatory paragraph in that dump. Extracted PDF context shows the listing followed by Table 2. The interpreter executed the listing; printed output was empty, and the execution note is written only when printed output is nonempty. The original pages were not reopened, so this remains an open presentation limitation rather than a repaired defect.

No engine change was made.

## Production safeguards

Public checks on `https://srit-ecap-attendance.onrender.com`:

- `/api/health` 200 `{"status":"ok"}`
- `/`, `/tools/assignments`, `/tools/ppt` 200
- `/tools/notes`, `/tools/assistant`, `/api/tools/notes`, `/api/tools/assistant/history`, `/static/tools/notes.js`, `/static/tools/assistant.js` 404
- `/api/diagnose` 401

`render.yaml` names service `srit-ecap-attendance`, `autoDeploy: true`, and health path `/api/health`. It pins `ENABLE_NOTES_SHARING` and `ENABLE_AI_ASSISTANT` to `false`, and keeps provider keys and session secrets as `sync: false`. It does not pin `SRIT_ALLOW_PAID_PROVIDERS` or the deployed branch. This VM has no Render dashboard access, so the live branch, auto-deploy switch, and live environment variables were not confirmed.

Before any owner-approved deployment, set `SRIT_ALLOW_PAID_PROVIDERS=0`. If that variable is unset, the current provider gate keeps the legacy OpenAI auto-fallback. `0` blocks paid fallback.

Rollback target is current `main` at `943dc2c`. Live Render rollback was not exercised.

## Release recommendation

Do not merge or deploy. The successful generation record stands, and hosted CI on `c776f5f` passed, but the six original exports, the full ledger, and printed references [1], [2], [4], and [5] were not recovered. Nine of the ten cited claims remain open. Page 15, the contrast transition, and the code explanation were not rechecked on the original pages. Owner approval is still required, and `SRIT_ALLOW_PAID_PROVIDERS=0` must be set before any deployment.
