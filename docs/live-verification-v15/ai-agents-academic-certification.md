# AI Agents academic reliability certification — 2027-01-01

This note records the final automatic academic reliability certification of the saved AI Agents Mini Project on PR #6. The report was not regenerated. The 48-case live benchmark was not restarted. No merge, deploy, paid inference, or Render change was made. Paid providers stayed disabled with `SRIT_ALLOW_PAID_PROVIDERS=0`.

Recommendation: do not merge or deploy. Owner approval is still required. Merging may trigger Render auto-deploy because `render.yaml` sets `autoDeploy: true`. Before any deployment, set `SRIT_ALLOW_PAID_PROVIDERS=0`. If that variable is unset, the provider gate keeps the legacy OpenAI auto-fallback.

Certification baseline before this pass: `192f83d64cc30d80fa99306a0e8b597b86426d23`. Generation commit: `943d3d2`. Rollback target: `origin/main` `943dc2c2ad01f967b88dd0eadca97c2ad318a6bd`.

## Why the earlier review accepted five insufficient citations

The original entailment verdicts marked claims 3.1, 5.2, 6.5, 6.6, and 6.10 as supported. Each accepted quote was a neighboring sentence from the cited abstract. Those sentences shared the topic, but they did not state the added strength, condition, mechanism, or result:

- 3.1 added `heavily` and `strictly bounded`.
- 5.2 added more reliable performance.
- 6.5 added simple tasks and complex multi-stage objectives.
- 6.6 added uncertain tasks.
- 6.10 added adherence to safety boundaries during execution.

`quote_supports_claim` and `supporting_passage_quote` then trusted a saved `ok` verdict and skipped the older term checks. A permissive model verdict was enough for the automated review to pass.

The generator now rejects a cited sentence when it adds one of those strength, condition, result, or mechanism words and the cited passage does not contain that word. The check runs even when a model or saved verdict says the claim is supported. It applies to every report type and topic. A faithful paraphrase that adds none of those words is left to the entailment judgment. The check is a fail-closed addition test. It is not a complete proof of entailment.

Offline replay fed the five original sentences to a judge that always answered supported. Each sentence was rejected. The five earlier qualified replacements were accepted. A same-submission fixture then detected one of those failures, replaced it with a supported paraphrase, and passed review without starting a new submission.

## Corrected saved report

The six repaired artifacts from the previous pass were reopened first. Their hashes matched the repair record. A fresh reading of that repaired text found further cited sentences that added facts absent from the cited passages, including `complex workflows`, `simple`, `verified solutions`, and `restricted`. Those sentences were qualified to the retrieved passages. Later paraphrases were also rewritten so they no longer copied a source's wording without quotation marks. One sentence about constitutional constraints and interpretability was rejected by the partial model review and was then rewritten to the two facts the abstract states. No new reference was added.

The corrected saved response was re-exported in Modern, Classic, and Original with zero language-model calls. The evidence contract verified with the live server signing secret. The secret was not printed or committed.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `ai-agents-modern.pdf` | 253283 | `d4df37d25db2eb953d7d9db705ba48e090a93c0e6fd0e93eb549512942479700` |
| `ai-agents-modern.docx` | 278791 | `6cf90d26c0a006d169fbdf41652161a6b416a22d49f4b8aa681e5bff89a281d3` |
| `ai-agents-classic.pdf` | 271039 | `4219152316e4113e3600520d3cf4d5fb45fa7d7f28f7fe27a45c6fdaa4024d7c` |
| `ai-agents-classic.docx` | 536605 | `3348a7862f3cc8592bef972da78a3937804e0a10dddcde7937d7075bcb41b557` |
| `ai-agents-original.pdf` | 268053 | `3c6b303b06ee9b26817d9c11b49e559c7e0e10700f97ad477c4acd655bf0f896` |
| `ai-agents-original.docx` | 536579 | `fbe60ae67351517b594be884ba7541ee2663f09a0dff1778d28d9fb1ef8e0555` |

Each PDF is 17 pages with no empty page. Plan-aware audit returned `ok`. Minimum body fill is modern 90.68, classic 90.08, and original 89.18. The academic scorecard records `research_and_references` 9.5. It also records that 4 cited claims could not be matched to a recorded source passage by overlap: 1.2, 1.5, 6.2, and 6.7. Those four sentences were compared with the cited passages. The overlap status is not the academic decision.

The restricted interpreter executed the `check_policy` listing. The assertion `['trade', 'query_db']` held, and the listing printed no output. Independent arithmetic gives `100 * 0.9 - (5 * 2) = 80`. The reopened PDFs contain the qualified claims, the code explanation, and the result 80. They do not contain the earlier unsupported phrases `focuses heavily`, `strictly bounded`, `simple research assistants`, or `verified solutions`.

Final plan content hash: `8178927029f94aec32e56851937ff97620564f2af713197b70e1966d0ac71897`. The preserved 20/20 review hash `31267786a3f035da3ad4dc62e2cc8e4d2971984516e97dd668645a279b6e648b` is the unrepaired plan. The previous repair hash `f92fd16819c9e23afd08f72c84f740126786c1213e4272896503bf5b355f8ab0` is also not the final plan. Neither earlier review is evidence for the corrected text.

## Fresh review

A fresh free-model citation review was started on the paraphrased plan before the last interpretability rewrite. Both Gemini keys then returned free-tier daily quota errors. Paid fallback stayed disabled. The partial review judged 46 cited sentences supported, left the mini-project sentence and the bibliography markers unjudged, and rejected this sentence:

`These constraints are integral to the system architecture for high-stakes environments where interpretability for decisions made during operation is necessary [4].`

That sentence was replaced with:

`The paper embeds constitutional constraints in autonomous agent architectures, and its interpretability features are crucial in high-stakes settings because they explain the decisions [4].`

The replacement was compared with the Birari abstract. The abstract embeds constitutional constraints in autonomous systems and says the interpretability features provide clear explanations and are crucial for high-stakes deployment.

A later free-tier review of the final plan `8178927029f94aec32e56851937ff97620564f2af713197b70e1966d0ac71897` completed after flash-lite quota was available. `gemini-helium` and `gemini-3.8-flash` still returned free-tier daily quota errors. Paid providers stayed disabled. The old 20/20 review was not reused. The report was not regenerated.

The entailment review judged 48 cited sentences supported. It did not judge this sentence, because the sentence begins as a statement about the report itself:

`This mini project explores the integrative framework for analysing agentic finance, where autonomous systems actively participate in monitoring and execution [1].`

The Gong passage does develop an integrative framework for agentic finance in which autonomous or semi-autonomous systems participate in monitoring and execution. The opening clause is still the report's own aim.

The first complete section review passed 18 sections and failed section 4.1 and the conclusion for unsupported calculated results. A later review of those two sections passed. The section verdict is not stable. The saved contract has no analysis specification, so a reviewer that labels a numeric claim as computed cannot accept it from a checked analysis. Independent arithmetic still gives `100 * 0.9 - (5 * 2) = 80`.

Independent comparison of the final text found claims that the model review accepted and the saved passages do not establish:

| Location | Printed claim | Passage comparison |
| --- | --- | --- |
| 1.3 | That design choice determines whether the agent mainly assists research, supports a portfolio, or acts more autonomously [1]. | The preceding sentence is about healthcare coordination. Gong says the design of a financial agent layer determines whether the agent functions as a research assistant, a portfolio co-pilot, or a more autonomous decision system. |
| 2.4 | Current literature provides illustrative examples of these systems, though many remain in the proof-of-concept phase rather than serving as comprehensive comparative surveys [3]. | Dinc and Ardic say the Mini Review itself provides five illustrative examples rather than a comprehensive survey. The passage does not say current literature consists of such examples. |
| 3.2 | These components reflect an exponential growth in the number of agents developed to assist clinical researchers and practitioners [2]. | Xu reports exponential growth in the healthcare-agent field. The passage does not say memory and tool-use units reflect that growth. |
| Abstract | A worked analysis demonstrates the application of constitutional constraints on agent logic, illustrating how rule-based modules filter autonomous actions. | The worked analysis computes `P = 80` from illustrative inputs. It does not execute a constitutional reasoning module. |
| 4.1 | Historical continuity preserves intermediate results across execution stages, preventing the disruption of ongoing operations. This persistent state architecture ensures that sequential execution steps retain necessary background information without requiring repeated stimulus prompts. | Lapina says mechanisms of long-term memory are considered. The passage does not state these continuity or stimulus claims. |
| 4.2 | Human supervisors audit internal decision-making processes, and auditors can verify whether outcomes stem from valid operational rules. | Birari says the interpretability features provide clear explanations for ethical decisions. The passage does not describe this audit procedure. |
| Conclusion | High-autonomy configurations offer superior task performance. The constitutional architecture restricts harmful outcomes without sacrificing core operational utility. | No saved passage says high autonomy offers superior task performance. Birari reports a 73% reduction in ethical violations while maintaining 94% of task performance. |

The corrected report does not pass this academic review. The earlier repair of the five added-fact citations still stands. The files were not rewritten in this review.

Independent comparison of the four overlap-unmatched sentences:

| Location | Printed claim | Passage support |
| --- | --- | --- |
| 1.2 | The framework treats financial markets as settings in which autonomous systems take part, and it uses that view when discussing systemic implications [1]. | Gong: the integrative framework analyses financial market environments in which autonomous or semi-autonomous AI systems participate, and it discusses systemic implications. |
| 1.5 | The cited healthcare agents can follow goals across several reasoning steps and revise later actions from intermediate results, rather than stopping after one pass [2, 3]. | Xu: unlike single-pass systems, agents can pursue goals through multi-step reasoning. Dinc and Ardic: agents pursue goals through multi-step workflows and adapt subsequent actions to intermediate results. |
| 6.2 | Clinical deployment still requires a person who can be held accountable for the decision [2]. | Xu: identifiable human accountability is required in clinical decision-making and system deployment. |
| 6.7 | The comparison finds that raising autonomy without extra verification allows errors to build up along a long trajectory [5]. | Lapina: an increase in autonomy without additional verification mechanisms leads to the accumulation of errors in a long trajectory. |

## Source hierarchy

The printed bibliography remains four journal articles and one book chapter. No textbook, university publication, standard, government publication, statistical database, or primary archival text is cited in the saved report.

Active discovery on 2027-01-01:

- Recognized textbook sample: Russell and Norvig, *Artificial Intelligence: A Modern Approach*, chapter 2, hosted at `https://aima.cs.berkeley.edu/4th-ed/pdfs/newchap02.pdf`. The retrieved chapter defines an agent as perceiving an environment through sensors and acting through actuators. That chapter was not added to the saved report. The unsupported claims above need qualification against the passages already retrieved. A new bibliography entry was not required for that comparison.
- Open textbook: OpenStax *Introduction to Computer Science*, section 13.4, `https://openstax.org/books/introduction-computer-science/pages/13-4-towards-intelligent-autonomous-networked-super-systems`. The retrieved passage discusses intelligent autonomous networked supersystems. It was not cited, because it does not state the architecture claims in this report.
- University publication: Andronache and Scheutz, University of Notre Dame, `https://hrilab.tufts.edu/publications/andronache2004a.pdf`. The abstract presents the APOC framework for analysing, comparing, and designing agent architectures. It was not added, because the saved claims do not depend on APOC.
- Textbook section matching previously accepted a section when the title shared one generic word. A request for `artificial intelligence` retrieved a business-intelligence section, and `autonomous systems` retrieved a file-systems section. Matching now requires the distinctive requested words. `Introduction to Computer Science` still returns section 13.4 for `autonomous systems`, and that passage remains unused.

Unavailable or not used for this report: technical standards, official government publications, statistical databases, and primary archival texts. IEEE/ACM research was discoverable in university repositories and was not added without a claim that needed it. No irrelevant citation was inserted to fill a category.

## Checks

Targeted local tests: 166 passed and 9 subtests passed. Full offline Python suite with `SRIT_ALLOW_PAID_PROVIDERS=0`: 1614 passed and 69 subtests passed. Unittest discovery: 179 tests, OK. Frontend syntax check passed. Frontend regression tests: 16 passed. Offline assignment PDF/DOCX verification and offline student-tools verification passed. Hosted CI is recorded on the pull request after this commit.

The binaries are not committed. The sanitized bundle is `/cursor/stores/self/ai-agents-reliability11-certification/srit-ai-agents-reliability11-certification.zip` and `/opt/cursor/artifacts/srit-ai-agents-reliability11-certification.zip`. Zip SHA-256 `08f831d1d4cd4c8e317c6bdb6aa842dfbd4346845805ee919f3c61a195be5d83`. Size 2189107 bytes. Signature values in the shared response copy were redacted.

The preserved academic-review field on the re-export is still the earlier review. It was not used as proof of the corrected content.

## Remaining caveats

- The completed academic review of the final plan does not pass. The model review accepted cited sentences that the saved passages do not establish, and the abstract describes the worked calculation as a constitutional-constraint demonstration.
- The section-review verdict for section 4.1 and the conclusion was not stable across two free-tier reviews.
- The evidence ledger still marks 1.2, 1.5, 6.2, and 6.7 `cited` because recorded overlap was insufficient.
- The saved report cites no textbook and no university publication.
- Checkpoint JSON from the original job remains unavailable.
- The added-fact check catches the observed class of unsupported additions. Other unsupported paraphrases still depend on entailment review.
- `render.yaml` sets `autoDeploy: true` and does not pin `SRIT_ALLOW_PAID_PROVIDERS`.
- Do not merge or deploy without separate owner approval.

## Rollback

If a later approved deploy is rolled back, use Render rollback to `943dc2c` and recheck `/api/health`, `/`, and `/api/diagnose`. This certification did not exercise a live rollback. No schema migration is required.
