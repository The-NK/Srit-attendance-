# AI Agents evidence closure — 2027-01-01

This note records recovery of the successful one-submission AI Agents Mini Project generated on commit `943d3d2`. The six exports were not regenerated. The 48-case live benchmark was not restarted. No merge, deploy, paid inference, or Render change was made.

Generation commit: `943d3d2`. Prior smoke-note commit: `c776f5f`. Previous review head: `7acdc83`. Rollback commit on `origin/main`: `943dc2c2ad01f967b88dd0eadca97c2ad318a6bd`.

The earlier review at `7acdc83` could not open the generating VM. That review recorded the exports, ledger, and printed bibliography as unrecovered. This recovery reopened those original files on the generating VM. It did not regenerate the report.

## Recovered artifacts

Original workspace: `C:\tmp\srit-ai-agents-reliability11\`.

Draft `e4cc3fd9bcb046f1`. Job `c052201a16e4fb3c6dd4b637f58ecfde`. Title `Architectures and Governance of Autonomous AI Agentic Systems`. 17 pages. Harness 328.04 seconds. Job `elapsedSeconds` 327. Review 20/20. The harness `recovered` flag is false because it watches client stage text. The server log recorded one automatic recovery: `ACADEMIC_VERIFICATION_INCOMPLETE` attempt 1.

The six exports were rehashed. Each PDF is 17 pages and has no empty page. The PDF cache copies match the same PDF hashes. Each DOCX opens as a ZIP package, contains `word/document.xml`, and includes References.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `ai-agents-modern.pdf` | 253207 | `cd74f7ccdf07932a3d8f8370a04c5ae45a7e82591a8676ba4924c01ba7464eaa` |
| `ai-agents-modern.docx` | 278630 | `6ec506a8cf8f34dbb415e95e9faf9af859d211ae6c577fe9d8f781d431079d9e` |
| `ai-agents-classic.pdf` | 271040 | `bcc86055097f0c11cf0d46f12ea52fee0bf24f9f102792284ec4373a10ef4b67` |
| `ai-agents-classic.docx` | 536439 | `d9420329d1c3320fe90509f68aeb9e6e39ef28113678ae2878ed30cbe06c7fe4` |
| `ai-agents-original.pdf` | 268070 | `6dd71641615ab7701904a6b5d54504c0834bee9c64cca899554ad76c6fcd9133` |
| `ai-agents-original.docx` | 536412 | `ca7d7f9f2e1c07c605fbf9107205f54085e147b76ccbb4f71e1a18c4ebc429f7` |

Also recovered from the original workspace:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `ai-agents-response.json` | 770270 | `04c362b88180b73a4788bc61ea3f10c35046ffe7284909ce1060244b12b7643d` |
| `summary.json` | 82141 | `8b1dc3bd569934fee9baa2f2c87be0a9e247bb2cc7e1508c348d2a880c3fabe4` |
| `job-final.json` | 139 | `56f31bbd080a7bbf0c6cea3c3b55b7f18108dcf309d9076c7e91392b64b612ac` |
| `draft-meta.json` | 231 | `d4b5af60910e2ea0669cea5cd418d9149501ec1048a75ef0519e8bc1be8ce429` |

The research ledger, the five retrieved sources, the evidence ledger, and the printed bibliography were taken from that saved response and from the reopened PDFs. The shared JSON copies have different hashes because signature values were replaced with `[redacted]`.

Unavailable: checkpoint JSON under `data\pdf_jobs\c052201a16e4fb3c6dd4b637f58ecfde95522a7f2f91dbdf01960ef953763725\`. The directory exists and contains no files. `Job.complete()` unlinks the checkpoint after a successful job. Those checkpoint contents were not reconstructed.

`data\smoke.db` and logs were not shared. The cover uses the isolated synthetic identity Example Student (TEST01) and Example Guide.

## Durable bundle

The binaries are not committed to this repository. The sanitized bundle is:

- `/cursor/stores/self/ai-agents-reliability11-evidence/srit-ai-agents-reliability11-evidence.zip`
- `/opt/cursor/artifacts/srit-ai-agents-reliability11-evidence.zip`

Zip SHA-256: `e79ab876b1bf66b2d38311dbd62c3c0998279e925945616258f99b08a0695310`. Size 2856051 bytes. The archive contains the six exports, sanitized JSON records, source and claim ledgers, retrieved passages, the printed bibliography, original pages 10, 11, 12, 15, and 17, `manifest.json`, and `SHA256SUMS`.

Omitted from the shared copies: contract signature values, the cache owner id, `smoke.db`, logs, and unrelated workspace records. A scan of the shared text files found no API key or session secret.

## Printed bibliography

All three PDFs print the same five DOI values. The original PDF page 17 text is:

- [1] Gong (2026). AI Agents in Financial Markets: Architecture, Applications, and Systemic Implications. `https://doi.org/10.3390/fintech5020034`
- [2] Gelei Xu et al. (2026). A comprehensive survey of AI agents in healthcare. `https://doi.org/10.1016/j.jbi.2026.105045`
- [3] Dinc, Ardic (2026). Clinical AI agents: a short narrative review. `https://doi.org/10.3389/fdgth.2026.1955838`
- [4] Birari (2025). Constitutional AI for Autonomous Systems: Building Ethical Constraints into Decision-Making Agents. `https://doi.org/10.59256/ijsreat.20250506008`
- [5] Lapina et al. (2027). Research of Approaches to Modifying the Architecture of LLM Agents for Planning and Decision-Making. `https://doi.org/10.4018/979-8-3373-9474-9.ch001`

Public records confirm those titles, authors, and DOI values. [1] is Hui Gong, FinTech, MDPI, University College London affiliation. [2] is Gelei Xu and coauthors, Journal of Biomedical Informatics, PMC13435129. [3] is Rasit Dinc and Nurittin Ardic, Frontiers in Digital Health. [4] is Tanvi Birari, IJSREAT, volume 5 issue 6, pages 45-54. [5] is Maria Lapina, Aleksandr Volkov, Andrey Martynov, and Sherzodjon Sherzodjon, IGI Global chapter in *New Frontiers in Autonomous AI Agents*. Crossref lists the chapter print date as 26 January 2027. This report is dated 1 January 2027, so that print date is a bibliographic caveat. The DOI resolves and the public abstract matches the retrieved passage.

Evidence scope in the recovered research ledger: [1], [2], and [3] are abstract and open-access full-text excerpts. [4] and [5] are abstract only.

## Ten cited claims

Ledger status `cited` means the recorded passage overlap was insufficient. The independent-review quotes were rechecked against the printed references and the retrieved passages. A claim is closed here only when that recheck supports the printed sentence.

| Location | Printed claim | Citation | Recheck |
| --- | --- | --- | --- |
| 1.2 | Financial market environments as ecosystems of autonomous participants, with a basis for evaluating systemic impacts. | [1] | Closed as supported in substance. The retrieved passage describes financial market environments in which autonomous or semi-autonomous systems participate, and it states the systemic implications of those architectures. The word `ecosystems` is a paraphrase. The public MDPI article uses `ecosystems` for interacting human and machine decision-makers. The retrieved passage does not contain that word. |
| 3.1 | Healthcare research focuses heavily on adapting agentic frameworks to safety-critical environments where autonomy and tool-use must be strictly bounded. | [2] | Not fully supported. The retrieved abstract says the survey addresses the need to adapt general-purpose agentic frameworks to high-stakes, safety-critical constraints. It does not say healthcare research focuses heavily on that adaptation, and it does not say autonomy and tool-use must be strictly bounded. The public PMC text says safety-critical constraints influence autonomy. `Strictly bounded` remains stronger than the retrieved passage. |
| 4.4 | Surveyed methods rely on technical validation and proof-of-concept frameworks over prospective clinical evaluations. | [3] | Remains closed. The public abstract states that existing evidence remains largely based on technical validation studies, proof-of-concept systems, and conceptual frameworks, with relatively limited prospective evaluation in routine clinical practice. |
| 5.1 | Reasoning, memory, tool access, and risk control are integrated into one framework. | [5] | Closed. The retrieved abstract says reasoning, memory, tool calls, and risk control are combined by a common state protocol in a managed agent architecture. |
| 5.2 | The agent adapts actions from observation cycles rather than static responses, supporting more reliable performance. | [5] | Not fully supported. The abstract describes a move from the `goal - plan - action - observation` contour to a managed architecture, and a sequence of actions to be checked. It does not say the agent adapts actions from observation cycles, and it does not claim more reliable performance. |
| 6.2 | Human accountability remains a central design imperative for high-stakes clinical deployment. | [2] | Closed. The retrieved passage states: `Under prevailing regulatory and professional norms, identifiable human accountability is required in clinical decision-making and system deployment.` The same sentence is in PMC section 8.3. `Central design imperative` is a mild strengthening of `required`. |
| 6.5 | Linear modes for simple tasks or branched planning for complex objectives, supported by memory. | [5] | Not fully supported. The abstract says linear and branched planning modes and long-term memory are considered. It does not assign linear planning to simple tasks or branched planning to complex, multi-stage objectives. |
| 6.6 | Tool-use modules and procedures for safe human escalation during uncertain tasks. | [5] | Not fully supported. The abstract considers instrumental interaction and procedures for safe escalation to a person. It does not say that escalation is used during uncertain tasks. |
| 6.7 | Heightened autonomy can lead to memory contamination and environmental risks. | [5] | Closed in context. The abstract states that an increase in autonomy without additional verification mechanisms leads to error accumulation, memory contamination, and increased risk with the external environment. The preceding printed sentence states the missing verification condition. `Such heightened autonomy` refers to that condition. |
| 6.10 | Trustworthy systems keep complex planning inside established safety boundaries. | [4] | Not fully supported. The abstract describes constitutional constraints and a foundation for trustworthy autonomous systems that can operate safely. It does not state that complex planning processes adhere to established safety boundaries during execution. The abstract-only scope does not supply a further passage. The engine citation verdict marked this claim `ok` and quoted the trustworthy-systems sentence. That engine mark is not academic closure. |

Supported or previously closed: 1.2, 4.4, 5.1, 6.2, and 6.7. Not fully supported by the retrieved passages: 3.1, 5.2, 6.5, 6.6, and 6.10. The engine pass on those five claims is not treated as academic closure.

## Textbook and university coverage

The recovered research ledger has five sources: four journal articles and one book chapter. The evidence ledger lists the same five retrieved sources. No printed reference is a textbook. No printed reference is a university publication.

Author affiliations include University College London, the University of Notre Dame, Johns Hopkins University, Pune University, North Caucasus Federal University, and other universities. An author affiliation is not a university publication. The recovered `institutional` flag is true for all five sources because each URL host is `doi.org`. That flag is not evidence of a university publication.

The original V15.1 research hierarchy remains in force: recognized textbooks, university publications and repositories, peer-reviewed journals, scholarly books, IEEE/ACM research where relevant, official government and institutional publications, technical standards, authoritative documentation, credible statistical databases, and primary sources. No source category was removed or downgraded.

Printed coverage of this report:

| Category | Printed coverage |
| --- | --- |
| Journal articles | [1] FinTech, [2] Journal of Biomedical Informatics, [3] Frontiers in Digital Health, [4] IJSREAT. Crossref types each as a journal article. This recovery did not separately re-prove each venue's peer-review process. |
| Scholarly book | [5] is an IGI Global book chapter |
| Recognized textbooks | none |
| University publications and repositories | none |
| IEEE/ACM research | none cited |
| Official government and institutional publications | none cited |
| Technical standards | none cited |
| Authoritative documentation | none cited |
| Credible statistical databases | none cited |
| Primary sources | none cited |

The acceptance preference for textbooks and university publications is not met by this report. No textbook or other missing category was invented to close that gap. Journal and book-chapter sources were kept.

## Page 15, contrast, and code placement

Original pages were reopened. The plan-aware PDF audit was rerun on the three recovered PDFs. Each style returned `ok` with no errors. Layout gates remain 76% fill, 45% band coverage, and 100 pt internal gap. No gate was lowered.

| Style | Page 15 fill | Band coverage | Internal gap |
| --- | ---: | ---: | ---: |
| modern | 88.34% | 54.32% | 25.1 pt |
| classic | 83.37% | 47.81% | 36.5 pt |
| original | 82.03% | 47.67% | 36.5 pt |

The reopened original page 15 contains Chapter 4, section 4.1, Table 4, section 4.2, and the formula `P = T * A - (V * C)`. The lower area is open space, and the page remains above the engine gates. Classic and original page 15 remain below the 85% investigation line. This is recorded as a style difference that still meets the gates.

The completed calculation is printed on original page 11: inputs `T = 100`, `A = 0.9`, `V = 5`, `C = 2`, and `P = T * A - (V * C) = 80`. Page 15 repeats the formula without those inputs or the result. Table 4 prints Baseline 80, High Risk 60, and High Auton. 90. The reopened pages show a derivation only for the baseline value 80.

The flagged contrast sentence is on original page 12. The preceding sentence is: `In financial markets, the emphasis lies on managing systemic risk arising from coupled, heterogeneous agents whose collective behaviors impact liquidity and pricing.` The next sentence is: `Conversely, the clinical domain is defined by its focus on individual patient outcomes, where every autonomous decision must be auditable and compliant with medical standards.` The transition connects the two domain emphases. The earlier scorecard extract had truncated that sentence.

On original page 10, the executed `check_policy` listing follows the section 1.3 paragraph and is followed immediately by Table 2. No explanatory paragraph follows the listing. The preceding paragraph discusses coordination, memory, and the design layer. It does not explain the listing. The interpreter executed the listing. The printed output was empty. This placement remains a presentation limitation. No engine change was made.

## Production safeguards

Public checks recorded by the previous review remain the production baseline: health, home, assignments, and PPT returned 200; notes and assistant routes returned 404; unauthenticated diagnose returned 401. This recovery did not repeat a production probe and did not deploy.

`render.yaml` names service `srit-ecap-attendance`, `autoDeploy: true`, and health path `/api/health`. It pins `ENABLE_NOTES_SHARING` and `ENABLE_AI_ASSISTANT` to `false`. It does not pin `SRIT_ALLOW_PAID_PROVIDERS` or the deployed branch.

Before any owner-approved deployment, set `SRIT_ALLOW_PAID_PROVIDERS=0`. If that variable is unset, the current provider gate keeps the legacy OpenAI auto-fallback. `0` blocks paid fallback.

Rollback target is current `main` at `943dc2c`. Live Render rollback was not exercised.

## Release recommendation

Do not merge or deploy. The original exports were recovered and rehashed, and the printed bibliography was verified. Five of the ten cited claims remain not fully supported by the retrieved passages. The report cites no textbook and no university publication. Page 15 meets the engine gates and still repeats the formula without the worked inputs. The code listing still has no following explanation. Owner approval is still required, and `SRIT_ALLOW_PAID_PROVIDERS=0` must be set before any deployment.
