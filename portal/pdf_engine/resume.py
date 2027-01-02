"""Run via python -m portal.pdf_engine.resume INPUT.json --job-id ID [--force].

Input is a prepared render input dictionary from _prepare_render_input.
Pass base64 strings for seminar photos. Outputs go into --output.
"""

import argparse
import asyncio
import base64
import json
from pathlib import Path

from portal.ai_provider import refresh_models
from portal.routes_assignments import _render_binaries_sync
from .checkpoints import scope, stage
from .planner import build_plan_async


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("reports"))
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    data["photos"] = [
        base64.b64decode(x, validate=True) for x in data.get("photos", [])
    ]
    data.setdefault("style", "modern")
    discovery = asyncio.create_task(refresh_models())
    try:
        with scope(("cli", args.job_id), data, args.force):
            plan = await stage("validated_plan", build_plan_async, data)
            from . import independent_review, publication

            if data.get("source") == "ai" and publication.required() and not publication.reviewable(plan):
                raise ValueError("The signed research evidence is unavailable. Run again with --force.")
            if data.get("source") == "ai" and publication.reviewable(plan):
                from .checkpoints import current
                from .planner import provider_call

                job = current.get()
                plan, verdict = await independent_review.enforce(
                    independent_review.review_input(plan, job), data, provider_call, grounded=True)
                if not publication.approves(verdict, independent_review.content_digest(plan)):
                    raise ValueError("The academic review does not cover the content to be exported.")
            reports, *_ = _render_binaries_sync(
                data, plan, ["modern", "classic", "original"], {}
            )
            from .paired_export import stamp_pdfs

            reports = stamp_pdfs(plan, reports)
            args.output.mkdir(parents=True, exist_ok=True)
            for style, content in reports.items():
                from portal.reliability import atomic_write

                atomic_write(args.output / f"{style}.pdf", content)
    finally:
        discovery.cancel()
        await asyncio.gather(discovery, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
