#!/usr/bin/env python3
"""Safe multi-provider readiness probe. Never prints API key values or secret material."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx

from portal import ai_provider, providers


async def _probe_live(names: list[str]) -> dict[str, dict]:
    results: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=5.0)) as client:
        for name in names:
            spec = providers.PROVIDERS[name]
            if not providers.discover_keys(name):
                results[name] = {"status": "unconfigured"}
                continue
            if not providers.is_authorized(spec, explicit=False):
                results[name] = {"status": "skipped_paid_unauthorized"}
                continue
            try:
                if name == "gemini":
                    body = {
                        "contents": [{"role": "user", "parts": [{"text": 'Return {"ok":true}'}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    }
                    resp, _gw, model, _key = await ai_provider._call_gemini_resilient(client, body, total_budget=15.0)
                    results[name] = {
                        "status": "ok" if resp is not None and resp.status_code == 200 else "unavailable",
                        "http": resp.status_code if resp is not None else None,
                        "model": model,
                    }
                else:
                    adapter = providers.ADAPTERS[name]
                    resp, model, _key = await adapter.complete_json(
                        client, "Return JSON only.", 'Return {"ok":true}', total_budget=15.0, retry_rounds=1
                    )
                    results[name] = {
                        "status": "ok" if resp is not None and resp.status_code == 200 else "unavailable",
                        "http": resp.status_code if resp is not None else None,
                        "model": model,
                    }
            except TimeoutError:
                results[name] = {"status": "timeout", "http": None, "model": spec.capable_model}
            except httpx.HTTPError:
                results[name] = {"status": "network_error", "http": None, "model": spec.capable_model}
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect multi-provider readiness safely.")
    parser.add_argument("--live", action="store_true", help="Send one minimal JSON probe per authorized configured provider.")
    parser.add_argument("--show-var-names", action="store_true", help="Owner-only: list matched env variable names (never values).")
    args = parser.parse_args()

    summary = {
        "activeChain": providers.configured_chain(),
        "budget": providers.BUDGET.remaining(),
        "providers": providers.provider_readiness_summary(include_var_names=args.show_var_names),
    }
    if args.live:
        summary["liveProbe"] = asyncio.run(_probe_live(list(providers.DEFAULT_ORDER)))
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
