"""Replay a captured failed generation through the current engine without any provider.

Usage: python scripts/replay_failed_report.py <capture_dir> <output_dir> [--course NAME] [--cold]

The capture holds outcome.json, the private checkpoint under data/pdf_jobs and, optionally,
reviews.jsonl. The checkpoint is loaded into a throwaway database and re-signed with a throwaway
secret. Every deterministic gate, repair, layout and export step is the real one. Model answers
come from the captured review where the section is unchanged and from a permissive stand-in
otherwise, so a pass here shows that the engine can finish the draft. It is not an academic
verdict and not a timing measurement. Its output is labelled non-evidence. For replay that fails
on unmatched requests see scripts/strict_replay.py and scripts/replay_anchors.py.
"""

import argparse
import collections
import copy
import json
import os
import re
import secrets
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def offline_environment(out):
    for name in [n for n in os.environ if "API_KEY" in n or n == "AI_PROVIDER"]:
        del os.environ[name]
    (out / "data").mkdir(parents=True, exist_ok=True)
    os.environ.update(PORTAL_DATA_DIR=str(out / "data"), PORTAL_DB_PATH=str(out / "data" / "replay.db"),
                      ENABLE_STUDENT_TOOLS="true", SRIT_ALLOW_PAID_PROVIDERS="0",
                      PORTAL_SESSION_SECRET=secrets.token_hex(32))
    sys.path.insert(0, str(ROOT))


def content_key(section):
    return json.dumps([section.get("id"), section.get("section"), section.get("blocks")], sort_keys=True, default=str)


def captured_reviews(path):
    """The latest captured answer for each exact section content."""
    found = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            for sid, answer in (row.get("answer", {}).get("reviews") or {}).items():
                section = (row.get("sections") or {}).get(sid)
                if section and isinstance(answer, dict) and not row.get("unresolved"):
                    found[content_key(section)] = (row.get("snapshot"), answer)
    return found


NON_EVIDENCE = dict(evidenceClass="non-evidence", releaseEvidence=False,
                    evidenceNote="Permissive stand-in replies. Use scripts/strict_replay.py for bound replay.")


class StandIn:
    """NON-EVIDENCE. Approves whatever it is shown, so it supports structural checks only."""

    evidence_class = "non-evidence"

    def __init__(self, captured):
        self.captured = captured
        self.calls = collections.Counter()
        self.replayed = self.invented = 0
        self.reviewed = []

    async def __call__(self, prompt, payload, *args, **kwargs):
        from scripts.bench_critical_path import stage

        name = stage(prompt)
        self.calls[name] += 1
        if name == "entailment":
            return {"results": [dict(id=c["id"], supported=True, evidence=[1], reason="") for c in payload["claims"]]}
        if name == "substance":
            return {"defects": []}
        if name == "review":
            return self.review(payload)
        if isinstance(payload, dict) and "statements" in payload:
            return {"results": [dict(id=s["id"], correct=True, figures=[], reason="") for s in payload["statements"]]}
        if name in ("rewrite", "repair"):
            return {"changes": {}}
        return {}

    def review(self, payload):
        from portal.pdf_engine import independent_review as review

        out, snapshot = {}, payload.get("snapshot")
        self.reviewed.append(sorted(payload["sections"]))
        for sid, section in payload["sections"].items():
            hit = self.captured.get(content_key(section))
            if hit and not payload.get("retry"):
                self.replayed += 1
                old, answer = hit
                out[sid] = json.loads(json.dumps(answer).replace(f"@{old}", f"@{snapshot}"))
                continue
            self.invented += 1
            claims = []
            for ref, item in (section.get("statementIndex") or {}).items():
                prose = isinstance(section["blocks"].get(item["block"]), str) and \
                    item["block"] not in section.get("codeBlocks", [])
                cited = review.citation_numbers(item["text"]) if prose else []
                claims.append(dict(statement=ref, basis="published", citation=str(cited[0]), quote="")
                              if cited else dict(statement=ref, basis="illustrative", citation=None, quote=""))
            out[sid] = dict(verdict="pass", assessment="Offline stand-in.", claims=claims, findings=[])
        return {"snapshot": snapshot, "reviews": out} if snapshot else {"reviews": out}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--course", default="Computer Science")
    parser.add_argument("--cold", action="store_true", help="ignore saved verdicts and the saved review draft")
    args = parser.parse_args()
    offline_environment(args.out.resolve())

    from fastapi.testclient import TestClient
    from portal import ai_provider, routes_assignments as routes
    from portal.pdf_engine import (analysis_chain, checkpoints, content_recovery, evidence,
                                   independent_review as review, planner, research_ledger, verified_analysis)
    from scripts import verify_assignment_pdfs as verify

    outcome = json.loads((args.capture / "outcome.json").read_text(encoding="utf-8"))
    state = json.loads(next((args.capture / "data" / "pdf_jobs").glob("*/*.json")).read_text(encoding="utf-8"))
    saved = {k: checkpoints.unpack(v[1]) for k, v in state["outputs"].items()}

    def reseal(plan):
        plan["evidenceContract"] = evidence.seal({k: v for k, v in plan["evidenceContract"].items()
                                                  if k != "signature"})
        return plan

    original = reseal(copy.deepcopy(saved["validated_plan"]))
    pending = saved.get(review.PENDING_REVIEW)
    if pending:
        reseal(pending["plan"])
    draft = original if args.cold or not pending else pending["plan"]
    contract = evidence.trusted(original["evidenceContract"])
    analysis = verified_analysis.from_contract(contract)
    kind = contract["kind"]
    figures = [f["caption"] for f in review.figure_index(draft).values()]
    report = dict(offlineReplay=True, **NON_EVIDENCE, mode="cold" if args.cold else "resume", capturedCommit=outcome.get("commit"),
                  missingBefore=verified_analysis.missing(draft, analysis, kind), figuresBefore=len(figures),
                  preflight=verified_analysis.preflight(contract["analysisSpec"], dict(
                      kind=kind, input=contract["topic"], notes=""), review.source_evidence(original, {})[1]))

    model = StandIn({} if args.cold else captured_reviews(args.capture / "reviews.jsonl"))
    real_scope = checkpoints.scope

    def seeded(identity, key, force=False):
        with real_scope(identity, key, force):
            job = checkpoints.current.get()
            for name, value in saved.items():
                if name.startswith(("render_pdf:", "diagrams[")):
                    continue
                if args.cold and not name.startswith(("research", "verified-research", "expanded-research",
                                                      "academic-plan", "validated_plan")):
                    continue
                job.put(name, original if name == "validated_plan" else value)
        return real_scope(identity, key, force)

    async def same(plan):
        return plan

    async def no_rebuild(*a, **k):
        raise ValueError("The replay has no provider to rebuild the plan.")

    post, final = TestClient.post, {}

    def watch(self, url, *a, **k):
        response = post(self, url, *a, **k)
        if str(url).endswith("/render-pdf"):
            final.update(status=response.status_code, body=response.json())
        return response

    configured = lambda *a, **k: {"configured": True, "providerChain": []}
    _, case = verify.custom_case("replay", dict(kind=outcome["kind"], pages=outcome["pages"],
                                                topic=outcome["topic"], course=args.course, mode="topic"))
    with patch.object(ai_provider, "get_ai_provider_status", configured), \
            patch.object(routes, "get_ai_provider_status", configured), \
            patch.object(routes, "build_plan_async", no_rebuild), \
            patch.object(checkpoints, "scope", seeded), \
            patch.object(planner, "provider_call", model), \
            patch.object(research_ledger, "refresh_incomplete_authors", same), \
            patch.object(TestClient, "post", watch):
        try:
            verify.verify(args.out / "out", True, ["replay"], {"replay": case})
            report["exportsVerified"] = True
        except (SystemExit, AssertionError) as exc:
            report.update(exportsVerified=False, exportError=repr(exc)[:300])
    report.update(status=final.get("status"), standInCalls=dict(model.calls), sectionsReplayed=model.replayed,
                  sectionsStandIn=model.invented, reviewRounds=[len(r) for r in model.reviewed])
    body = final.get("body") or {}
    if final.get("status") == 200:
        import pymupdf

        plan = body["reportPlan"]
        after = [f["caption"] for f in review.figure_index(plan).values()]
        analysis_chain.validate_plan_tables(plan, analysis)
        inventory = review.sections(plan, kind)
        verdict = body["qa"]["academicReview"]
        styles = {}
        for style, qa in body["qa"]["styles"].items():
            with pymupdf.open(args.out / "out" / "reports" / f"replay-{style}.pdf") as doc:
                text = " ".join(" ".join(page.get_text().split()) for page in doc)
            styles[style] = dict(
                ok=qa["ok"], pages=qa["pages"],
                figuresPrinted=sum(bool(re.search(rf"Figure\s*{n}\b", text)) for n in range(1, len(after) + 1)),
                resultsPrinted=all(row[-1].split()[0] in text for row in analysis["table"]["rows"][1:]),
                docx=(args.out / "out" / "reports" / f"replay-{style}.docx").exists())
        report.update(
            figuresAfter=len(after), figureInventoryKept=after == figures,
            unreferencedFigures=content_recovery.missing_figure_references(plan),
            missingAfter=verified_analysis.missing(plan, analysis, kind),
            protectedBlocks=len(review.protected_blocks(plan, analysis, kind)),
            dependentSections=[inventory[s]["section"] for s in sorted(review._summary_ids(inventory))],
            integrityIssues=evidence.integrity_issues(plan, dict(input=contract["topic"], kind=kind, notes="")),
            review={k: verdict.get(k) for k in ("status", "reviewedSections", "totalSections")}, styles=styles)
    else:
        report["error"] = str(body.get("detail"))[:600]
    (args.out / "replay.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0 if report.get("exportsVerified") and not report.get("missingAfter") else 1


if __name__ == "__main__":
    raise SystemExit(main())
