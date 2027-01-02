"""Strictly free OpenRouter routing.

A model is called only when OpenRouter's official catalog and its endpoint list both show zero
pricing, the id carries the `:free` variant, and every request caps the price at zero. Unknown
pricing, unknown capability and stale catalogs all fail closed.

Substantive stages (planning, writing, verification, citation review, repair and anything
unrecognised) use capable models only. Lightweight models serve only the stages that
`model_tiers` marks LIGHT. Answers pass through the same academic gates as Gemini answers.

Diagnostics hold model ids, fixed reason codes and counts. Upstream messages and keys are never kept.
"""

from __future__ import annotations

import asyncio
import datetime
import hashlib
import json
import logging
import math
import os
import re
import threading
import time
import weakref
from collections import deque
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import httpx

from portal.host_limits import gather
from portal import capabilities, job_metrics, model_health, model_tiers

logger = logging.getLogger("srit-portal.openrouter")

BASE = "https://openrouter.ai/api/v1"
CHAT_URL = BASE + "/chat/completions"
PENDING = "auto:free"

CATALOG_TTL = 1800.0
CATALOG_RETRY = 60.0
QUOTA_TTL = 300.0
META_TIMEOUT = 10.0
PER_MINUTE = 20
MAX_ATTEMPTS = 3
MAX_VERIFIED = 8
CAPABLE_SCORE = 30.0
LIGHT_PARAMS = 20.0
CAPABLE_PARAMS = 100.0

# Reviewed general-purpose models. The catalog must still list them as free and available.
CURATED_CAPABLE = frozenset({
    "z-ai/glm-5.3", "z-ai/glm-5.4", "z-ai/glm-5.2", "z-ai/glm-5.1", "z-ai/glm-5",
    "deepseek/deepseek-v4-flash", "deepseek/deepseek-v4-pro", "deepseek/deepseek-v4.1-flash",
    "deepseek/deepseek-r1-0528", "deepseek/deepseek-chat-v3.1",
    "moonshotai/kimi-k2", "moonshotai/kimi-k2.5", "moonshotai/kimi-k2.6", "moonshotai/kimi-k3",
    "qwen/qwen3-235b-a22b", "qwen/qwen3-235b-a22b-2507", "qwen/qwen3.5-397b-a17b",
})
CURATED_LIGHT = frozenset({
    "nvidia/nemotron-3.5-super-vl", "google/gemma-4-31b-it", "google/gemma-4-26b-a4b-it",
    "meta-llama/llama-3.3-70b-instruct", "openai/gpt-oss-120b", "openai/gpt-oss-20b",
})

_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,60}/[a-z0-9][a-z0-9._-]{0,100}:free")
_SPECIALISED = re.compile(r"coder|code-|toolcall|guard|embed|rerank|whisper|tts|ocr|roleplay|uncensored|safeguard")
_SPECIALISED_TEXT = re.compile(
    r"coding agent|agentic coding|coding model|code generation model|never generates text|embedding model|"
    r"guardrail model|safety classifier|roleplay", re.I)
_DOMAIN = ("engineering_index", "economics_index", "strategy_and_ops_index", "legal_index",
           "healthcare_and_medical_index", "finance_and_accounting_index", "cyber_index")
_STAGE_FIELDS = {
    "technical": ("engineering_index", "coding_index", "intelligence_index"),
    "citation": ("legal_index", "intelligence_index", "decision_index"),
    "planning": ("strategy_and_ops_index", "agentic_index", "intelligence_index"),
    "writing": ("economics_index", "intelligence_index", "engineering_index"),
}
_STAGE_GROUP = {
    "analysis-check": "technical", "analysis-repair": "technical", "technical-check": "technical",
    "figure-repair": "technical", "entailment-check": "citation", "source-screen": "citation",
    "claim-recovery": "citation", "review": "citation", "planning": "planning", "outline": "planning",
    "research-plan": "planning",
}
# (minimum context, minimum output, output requested)
_NEEDS = {model_tiers.CAPABLE: (128000, 16000, 32000), model_tiers.LIGHT: (32000, 4000, 8000)}
_ERRORS = {
    "quota": ("AI_RATE_LIMIT", 429, "The free OpenRouter quota is used up for now."),
    "busy": ("AI_HIGH_DEMAND", 503, "Free OpenRouter models are temporarily busy."),
    "timeout": ("AI_TIMEOUT", 504, "The free OpenRouter model timed out."),
    "network": ("AI_NETWORK", 502, "Could not reach OpenRouter."),
    "invalid": ("AI_INVALID_SCHEMA", 502, "The free OpenRouter model returned an incomplete answer."),
    "credential": ("AI_PERMISSION", 503, "OpenRouter rejected the configured credentials."),
    "unavailable": ("AI_UNAVAILABLE", 503, "No verified free OpenRouter model is available for this step."),
}


def _fp(key):
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _int(value):
    value = _num(value)
    return int(value) if value and value > 0 else 0


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def free_id(model):
    return isinstance(model, str) and bool(_ID.fullmatch(model)) and not model.startswith("openrouter/")


def pricing_state(pricing):
    """"free", "paid" or "unverified". Every listed charge must be exactly zero."""
    if not isinstance(pricing, dict) or "prompt" not in pricing or "completion" not in pricing:
        return "unverified"
    state = "free"
    for name, raw in pricing.items():
        if name == "discount":
            continue  # A discount is not a charge.
        if name == "overrides":
            if raw not in (None, [], {}):
                state = "unverified"
            continue
        if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
            state = "unverified"
            continue
        try:
            value = Decimal(str(raw).strip())
        except InvalidOperation:
            state = "unverified"
            continue
        if not value.is_finite() or value < 0:
            state = "unverified"
        elif value > 0:
            return "paid"
    return state


def _params(model, text):
    """(total, active) parameters in billions, when stated."""
    total = active = None
    m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)b(?![a-z])", model)
    if m:
        total = float(m.group(1))
    m = re.search(r"-a(\d+(?:\.\d+)?)b(?![a-z])", model)
    if m:
        active = float(m.group(1))
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(B|T|billion|trillion)\b[- ]?(?:total[- ])?(active|param|total)?", text, re.I):
        value = float(m.group(1)) * (1000 if m.group(2).lower().startswith("t") else 1)
        tail = text[m.end():m.end() + 20].lower()
        if (m.group(3) or "").lower() == "active" or "activ" in tail:
            active = active or value
        elif total is None or value > total:
            total = value
    return total, active


def _scores(entry):
    raw = _dict(_dict(entry.get("benchmarks")).get("artificial_analysis"))
    return {k: float(v) for k, v in raw.items() if _num(v) is not None and k != "openness_index"}


def _score(scores):
    domain = [scores[k] for k in _DOMAIN if k in scores]
    if len(domain) >= 2:
        return sum(domain) / len(domain)
    return scores.get("intelligence_index")


@dataclass
class FreeModel:
    id: str
    tier: str
    context: int
    output: int
    structured: bool
    params: frozenset
    reasoning: dict
    scores: dict
    score: float
    uptime: float = 100.0

    def rank(self, stage):
        group = _STAGE_GROUP.get(stage, "writing")
        picked = [self.scores[k] for k in _STAGE_FIELDS[group] if k in self.scores]
        fit = sum(picked) / len(picked) if picked else self.score
        return (fit + self.score) / 2 + (3 if self.structured else 0) - (100 - self.uptime) / 5


def assess(entry, siblings=None, today=None):
    """(FreeModel | None, reason) for one catalog entry."""
    entry = _dict(entry)
    model = entry.get("id")
    state = pricing_state(entry.get("pricing"))
    if state != "free":
        return None, "paid" if state == "paid" else "unverified-pricing"
    if not free_id(model):
        return None, "not-a-fixed-free-variant"
    base = model[:-5]
    arch = _dict(entry.get("architecture"))
    if _list(arch.get("output_modalities")) != ["text"] or "text" not in _list(arch.get("input_modalities")):
        return None, "not-text"
    if "endpoints" in entry and "/api/v1/chat/completions" not in _list(entry.get("endpoints")):
        return None, "no-chat-endpoint"
    expires = entry.get("expiration_date")
    if expires:
        try:
            if datetime.date.fromisoformat(str(expires)[:10]) <= (today or datetime.datetime.now(datetime.timezone.utc).date()) \
                    + datetime.timedelta(days=1):
                return None, "expiring"
        except ValueError:
            return None, "unverified-expiry"
    text = str(entry.get("description") or "")[:600]
    if _SPECIALISED.search(base) or _SPECIALISED_TEXT.search(text):
        return None, "specialised"
    params = frozenset(p for p in _list(entry.get("supported_parameters")) if isinstance(p, str))
    if "response_format" not in params:
        return None, "no-json-mode"
    top = _dict(entry.get("top_provider"))
    context = min([c for c in (_int(entry.get("context_length")), _int(top.get("context_length"))) if c] or [0])
    output = min(_int(top.get("max_completion_tokens")), context)
    scores = _scores(entry)
    if _score(scores) is None and siblings and base in siblings:
        scores = _scores(siblings[base]) or scores
    score = _score(scores)
    total, active = _params(base, text)
    small = (total is not None and total < CAPABLE_PARAMS) or (active is not None and active < 10) \
        or model_tiers.is_light(base) or bool(re.search(r"(?:^|[-_.])(?:mini|tiny|small)(?:$|[-_.])", base))
    roomy = context >= _NEEDS[model_tiers.CAPABLE][0] and output >= _NEEDS[model_tiers.CAPABLE][1]
    if base in CURATED_CAPABLE:
        capable = roomy and (score is None or score >= CAPABLE_SCORE)
    else:
        capable = roomy and not small and base not in CURATED_LIGHT and score is not None and score >= CAPABLE_SCORE
    if capable:
        tier = model_tiers.CAPABLE
    elif context < _NEEDS[model_tiers.LIGHT][0] or output < _NEEDS[model_tiers.LIGHT][1]:
        return None, "insufficient-capacity"
    elif base in CURATED_LIGHT or base in CURATED_CAPABLE or (score is not None and score >= 20) \
            or (score is None and total is not None and total >= LIGHT_PARAMS):
        tier = model_tiers.LIGHT
    else:
        return None, "insufficient-capability"
    return FreeModel(model, tier, context, output, "structured_outputs" in params, params,
                     _dict(entry.get("reasoning")), scores,
                     score if score is not None else (CAPABLE_SCORE if capable else 20.0 if base in CURATED_LIGHT else 15.0)), tier


def verify_endpoints(model, payload):
    """Narrow a model to what its live, zero-priced endpoints support. Returns a rejection reason or ""."""
    data = _dict(_dict(payload).get("data"))
    if data.get("id") != model.id:
        return "unverified-endpoints"
    endpoints = [_dict(e) for e in _list(data.get("endpoints"))]
    if not endpoints:
        return "no-endpoints"
    for e in endpoints:
        state = pricing_state(e.get("pricing"))
        if state != "free":
            return "paid-endpoint" if state == "paid" else "unverified-pricing"
        if e.get("model_id") not in (None, model.id):
            return "unverified-endpoints"
    live = []
    for e in endpoints:
        status, uptime = _num(e.get("status")), _num(e.get("uptime_last_30m"))
        if status is None or status < 0 or (uptime is not None and uptime < 50):
            continue
        if "response_format" in _list(e.get("supported_parameters")):
            live.append(e)
    if not live:
        return "endpoints-down"
    need_context, need_output, _ = _NEEDS[model.tier]
    live = [e for e in live if _int(e.get("context_length")) >= need_context
            and _int(e.get("max_completion_tokens")) >= need_output]
    if not live:
        return "insufficient-capacity"
    model.context = min(model.context, *(_int(e.get("context_length")) for e in live))
    model.output = min(model.output, *(_int(e.get("max_completion_tokens")) for e in live))
    for e in live:
        model.params = model.params & frozenset(p for p in _list(e.get("supported_parameters")) if isinstance(p, str))
    model.structured = "structured_outputs" in model.params
    model.uptime = max(_num(e.get("uptime_last_30m")) or 90.0 for e in live)
    return ""


def parse_object(text):
    """A complete, non-empty JSON object. Only a surrounding code fence or leading thought is removed."""
    cleaned = text.lstrip("\ufeff").strip()
    cleaned = re.sub(r"^<think>.*?</think>\s*", "", cleaned, flags=re.S)
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.S | re.I)
    if fenced:
        cleaned = fenced.group(1)

    def unique(pairs):
        out = dict(pairs)
        if len(out) != len(pairs):
            raise ValueError("Duplicate key")
        return out

    def constant(_):
        raise ValueError("Non-finite number")

    parsed = json.loads(cleaned, object_pairs_hook=unique, parse_constant=constant)
    if not isinstance(parsed, dict) or not parsed:
        raise ValueError("Missing JSON object")
    return parsed


def _until_utc_midnight():
    return 86400 - (time.time() % 86400) + 5


def _reset_wait(resp, meta):
    headers = {k.lower(): v for k, v in _dict(meta.get("headers")).items() if isinstance(k, str)}
    headers.update({k.lower(): v for k, v in resp.headers.items()})
    try:
        reset = float(headers.get("x-ratelimit-reset"))
        wait = (reset / 1000 if reset > 1e11 else reset) - time.time()
        if 0 < wait <= 90000:
            return max(1.0, wait + 1)
    except (TypeError, ValueError):
        pass
    try:
        wait = float(headers.get("retry-after"))
        if 0 < wait <= 90000:
            return max(1.0, wait)
    except (TypeError, ValueError):
        pass
    return None


def _body(resp):
    try:
        return _dict(resp.json())
    except (ValueError, RecursionError):
        return {}


def configured(environ=None):
    """Operator-chosen model ids, or an empty list for automatic discovery."""
    env = os.environ if environ is None else environ
    raw = ",".join(str(env.get(n) or "") for n in ("OPENROUTER_MODEL", "OPENROUTER_FREE_MODELS"))
    return [t for t in re.split(r"[,;\s]+", raw.strip()) if t]


def allowed_config(environ=None):
    """False when the operator pinned only models that cannot be free, or moved the endpoint."""
    env = os.environ if environ is None else environ
    url = str(env.get("OPENROUTER_BASE_URL") or "").strip().rstrip("/")
    if url and url != CHAT_URL:
        return False
    chosen = configured(env)
    return not chosen or any(free_id(t) for t in chosen)


@dataclass
class Outcome:
    answer: dict | None = None
    model: str = ""
    failure: str = ""
    reason: str = ""
    sent: int = 0

    def error(self):
        from portal.ai_provider import AIProviderError
        code, status, text = _ERRORS[self.failure]
        return AIProviderError(f"{text} Your saved work is preserved.", code, status)


class FreeRouter:
    def __init__(self):
        self.lock = threading.RLock()
        self.models: dict[str, FreeModel] = {}
        self.rejected: dict[str, str] = {}
        self.catalog_until = 0.0
        self.catalog_retry = 0.0
        self.catalog_state = "not-loaded"
        self.cool: dict[str, tuple[float, str]] = {}   # model, "key:<fp>" or "*" -> (until, reason)
        self.strikes: dict[str, int] = {}
        self.tracker = model_health.Tracker()
        self.flying: dict[str, int] = {}
        self.window: deque = deque()
        self.daily_left = None
        self.daily_day = None
        self.quota_until = 0.0
        self.counts: dict[str, int] = {}
        self.last = ""
        self._locks = weakref.WeakKeyDictionary()

    # ---- state ----
    def _count(self, name):
        with self.lock:
            self.counts[name] = self.counts.get(name, 0) + 1

    def _block(self, scope, seconds, reason):
        with self.lock:
            until = time.monotonic() + seconds
            if until > self.cool.get(scope, (0.0, ""))[0]:
                self.cool[scope] = (until, reason)
            self._count(reason)
        logger.warning("OpenRouter free route paused (%s) for %ds: %s",
                       "key" if scope.startswith("key:") else "all" if scope == "*" else scope, seconds, reason)

    def _strike(self, model, reason, base=30.0):
        with self.lock:
            n = self.strikes[model] = self.strikes.get(model, 0) + 1
        self._block(model, min(900.0, base * 2 ** (n - 1)), reason)

    def _blocked(self, scope):
        until, reason = self.cool.get(scope, (0.0, ""))
        wait = until - time.monotonic()
        return (wait, reason) if wait > 0 else (0.0, "")

    def _fresh(self):
        return time.monotonic() < self.catalog_until

    def _keys(self):
        from portal import providers
        return [k for _, k in providers.discover_keys("openrouter")]

    def _loop_lock(self):
        loop = asyncio.get_running_loop()
        return self._locks.setdefault(loop, asyncio.Lock())

    def candidates(self, stage="other", tier=model_tiers.CAPABLE):
        with self.lock:
            if not self._fresh():
                return []
            chosen = configured()
            pool = [m for m in self.models.values() if not chosen or m.id in chosen]
            capable = sorted((m for m in pool if m.tier == model_tiers.CAPABLE), key=lambda m: -m.rank(stage))
            if tier != model_tiers.LIGHT:
                return capable
            pinned = os.getenv("OPENROUTER_LIGHT_MODEL", "").strip()
            light = sorted((m for m in self.models.values() if m.tier == model_tiers.LIGHT
                            and (not chosen or m.id in chosen or m.id == pinned)), key=lambda m: -m.rank(stage))
            ordered = light + capable
            return sorted(ordered, key=lambda m: m.id != pinned) if pinned else ordered

    def selected(self, tier=model_tiers.CAPABLE):
        found = self.candidates("other", tier or model_tiers.CAPABLE)
        return found[0].id if found else PENDING

    def _quota_wait(self):
        now = time.monotonic()
        while self.window and self.window[0] <= now - 60:
            self.window.popleft()
        if self.daily_day is not None and self.daily_day != int(time.time() // 86400):
            self.daily_left, self.daily_day, self.quota_until = None, None, 0.0
        wait, reason = self._blocked("*")
        if wait:
            return wait, reason
        if self.daily_left is not None and self.daily_left <= 0:
            return _until_utc_midnight(), "daily-quota"
        if len(self.window) >= PER_MINUTE:
            return self.window[0] + 60 - now, "minute-quota"
        return 0.0, ""

    def status(self, stage="other", tier=model_tiers.CAPABLE):
        """(capability state, seconds to wait, reason) from cached state only."""
        keys = self._keys()
        with self.lock:
            if not keys:
                return capabilities.UNSUPPORTED, 0.0, "no-credentials"
            wait, reason = self._quota_wait()
            if wait:
                return self._state(reason), wait, reason
            key_waits = [self._blocked("key:" + _fp(k)) for k in keys]
            if all(w for w, _ in key_waits):
                wait, reason = min(key_waits)
                return self._state(reason), wait, reason
            if not self._fresh():
                retry = self.catalog_retry - time.monotonic()
                return (capabilities.UNAVAILABLE, retry, "catalog-unavailable") if retry > 0 else ("unknown", 0.0, "")
            pool = self.candidates(stage, tier)
            if not pool:
                return capabilities.UNSUPPORTED, max(0.0, self.catalog_until - time.monotonic()), "no-eligible-model"
            waits = [self._blocked(m.id) for m in pool]
            if any(not w for w, _ in waits):
                return "available", 0.0, ""
            wait, reason = min(waits)
            return self._state(reason), wait, reason

    @staticmethod
    def _state(reason):
        if reason == "daily-quota":
            return capabilities.EXHAUSTED
        if "quota" in reason or "rate" in reason:
            return capabilities.RATE_LIMITED
        if reason in ("credential", "unexpected-charge", "credit"):
            return capabilities.UNSUPPORTED
        return capabilities.UNAVAILABLE

    def diagnostics(self):
        with self.lock:
            state, wait, reason = self.status()
            now = time.monotonic()
            return {
                "mode": "free-only", "state": state, "reason": reason, "retryAfterSeconds": math.ceil(wait),
                "catalog": self.catalog_state if self._fresh() or self.catalog_state != "verified" else "stale",
                "capableModels": [m.id for m in self.candidates()],
                "lightModels": [m.id for m in self.candidates("classification", model_tiers.LIGHT)
                                if m.tier == model_tiers.LIGHT],
                "coolingModels": {k: {"reason": r, "seconds": math.ceil(u - now)} for k, (u, r) in self.cool.items()
                                  if u > now and free_id(k)},
                "dailyRemaining": self.daily_left, "outcomes": dict(self.counts), "lastModel": self.last,
            }

    # ---- discovery ----
    async def _get(self, client, path, headers=None, timeout=META_TIMEOUT):
        from portal.providers import no_redirects

        return await asyncio.wait_for(
            client.get(BASE + path, headers=headers or {}, timeout=timeout, **no_redirects(client)), timeout)

    async def discover(self, client, timeout=META_TIMEOUT):
        async with self._loop_lock():
            if self._fresh() or time.monotonic() < self.catalog_retry:
                return self._fresh()
            try:
                await asyncio.wait_for(self._load(client, timeout), timeout)
            except (httpx.HTTPError, TimeoutError, asyncio.TimeoutError, ValueError, RecursionError):
                with self.lock:
                    self.catalog_state, self.catalog_retry = "unavailable", time.monotonic() + CATALOG_RETRY
                self._count("catalog-unavailable")
                logger.warning("OpenRouter model catalog unavailable; free routing stays off")
                return False
            return True

    async def _load(self, client, timeout):
        resp = await self._get(client, "/models", timeout=timeout)
        if resp.status_code != 200:
            raise ValueError("catalog")
        rows = _body(resp).get("data")
        if not isinstance(rows, list) or not rows:
            raise ValueError("catalog")
        rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)]
        siblings = {r["id"]: r for r in rows}
        chosen = configured()
        pinned = os.getenv("OPENROUTER_LIGHT_MODEL", "").strip()
        found, rejected = [], {}
        for r in rows:
            model, reason = assess(r, siblings)
            if model:
                if not chosen or model.id in chosen or model.id == pinned:
                    found.append(model)
            elif r["id"].endswith(":free") and re.fullmatch(r"[~a-z0-9._/:-]{1,170}", r["id"]):
                rejected[r["id"]] = reason
        for wanted in chosen:
            if free_id(wanted) and wanted not in siblings:
                rejected[wanted] = "not-listed"
        found.sort(key=lambda m: (m.tier != model_tiers.CAPABLE, -m.rank("other")))
        found = found[:MAX_VERIFIED]

        async def check(model):
            try:
                r = await self._get(client, f"/models/{model.id}/endpoints", timeout=timeout)
                return verify_endpoints(model, _body(r)) if r.status_code == 200 else "unverified-endpoints"
            except (httpx.HTTPError, TimeoutError, asyncio.TimeoutError):
                return "unverified-endpoints"

        verdicts = await gather(*(check(m) for m in found))
        if found and all(v == "unverified-endpoints" for v in verdicts):
            raise ValueError("endpoints")
        with self.lock:
            self.models = {m.id: m for m, v in zip(found, verdicts) if not v}
            self.rejected = {**rejected, **{m.id: v for m, v in zip(found, verdicts) if v}}
            self.catalog_until = time.monotonic() + (300.0 if any(verdicts) else CATALOG_TTL)
            self.catalog_state = "verified"

    async def _refresh_quota(self, client, key, timeout):
        async with self._loop_lock():
            if time.monotonic() < self.quota_until:
                return
            self.quota_until = time.monotonic() + QUOTA_TTL
            try:
                resp = await self._get(client, "/key", {"Authorization": f"Bearer {key}"}, min(timeout, 5.0))
            except (httpx.HTTPError, TimeoutError, asyncio.TimeoutError):
                return
            if resp.status_code == 401:
                self._block("key:" + _fp(key), 3600.0, "credential")
                self.quota_until = 0.0
                return
            if resp.status_code != 200:
                return
            daily = _dict(_dict(_body(resp).get("data")).get("free_model_daily_requests"))
            left = _num(daily.get("remaining"))
            if left is None and _num(daily.get("limit")) is not None and _num(daily.get("used")) is not None:
                left = daily["limit"] - daily["used"]
            if left is not None:
                with self.lock:
                    self.daily_left, self.daily_day = max(0, int(left)), int(time.time() // 86400)

    # ---- generation ----
    def request(self, model, system, user, stage, tier):
        limit = min(model.output, _NEEDS[tier][2])
        body = {
            "model": model.id,
            "messages": [{"role": "system", "content": system + "\nRespond with one valid JSON object only."},
                         {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            # One model, no fallback list, no plugins, and a hard zero price ceiling.
            "provider": {"require_parameters": True, "allow_fallbacks": True,
                         "max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}},
        }
        if "max_tokens" in model.params:
            body["max_tokens"] = limit
        if "temperature" in model.params:
            body["temperature"] = 0.2
        if "reasoning" in model.params:
            efforts = _list(model.reasoning.get("supported_efforts"))
            reasoned = stage in model_tiers.REASONED
            if model.reasoning.get("mandatory") is False and not reasoned:
                body["reasoning"] = {"enabled": False}
            else:
                wanted = ("medium", "low", "high") if reasoned else ("low", "minimal", "medium")
                effort = next((e for e in wanted if e in efforts), None)
                if effort:
                    body["reasoning"] = {"effort": effort, "exclude": True}
        return body

    def _reserve(self, model):
        with self.lock:
            wait, reason = self._quota_wait()
            if wait:
                return reason
            if self._blocked(model.id)[0]:
                return "cooling"
            if not self._fresh() or self.models.get(model.id) is not model:
                return "cooling"
            self.window.append(time.monotonic())
            if self.daily_left is not None:
                self.daily_left -= 1
            self.flying[model.id] = self.flying.get(model.id, 0) + 1
            return ""

    def _idle(self, stage, tier, out):
        state, _, reason = self.status(stage, tier)
        if out.failure and not reason:
            return out
        out.reason = reason or out.reason
        if state in (capabilities.EXHAUSTED, capabilities.RATE_LIMITED):
            out.failure = "quota"
        elif reason in ("credential", "credit"):
            out.failure = "credential"
        elif not out.failure:
            out.failure = "unavailable" if reason in ("no-eligible-model", "no-credentials", "unexpected-charge",
                                                      "catalog-unavailable", "model-gone") else "busy"
        return out

    async def generate(self, client, system, user, budget=60.0, max_attempts=MAX_ATTEMPTS):
        from portal import providers
        from portal.privacy import sanitize
        from portal.reliability import provider_gate

        deadline = time.monotonic() + max(0.0, float(budget))
        stage, tier = model_tiers.current.get() or model_tiers.classify(system)
        if not model_tiers.enabled():
            tier = model_tiers.CAPABLE
        out = Outcome()
        keys = self._keys()
        if not keys:
            return Outcome(failure="credential", reason="no-credentials")
        if not allowed_config():
            return Outcome(failure="unavailable", reason="config-rejected")
        if self.status(stage, tier)[2]:
            self._count("skipped-known-outage")
            return self._idle(stage, tier, out)
        providers.BUDGET.check_before_call()
        left = lambda: deadline - time.monotonic()  # noqa: E731
        if not await self.discover(client, max(0.1, min(META_TIMEOUT, left() / 2))):
            return self._idle(stage, tier, out)
        for key in keys[:3]:
            if not self._blocked("key:" + _fp(key))[0] and left() > 1:
                await self._refresh_quota(client, key, left() / 3)
                if not self._blocked("key:" + _fp(key))[0]:
                    break
        user = sanitize(user)
        need = (len(system) + len(user)) // 3
        tried, attempts = set(), 0
        gate = provider_gate("openrouter")
        while attempts < max_attempts:
            if self.status(stage, tier)[2]:
                break
            key = next((k for k in keys if not self._blocked("key:" + _fp(k))[0]), None)
            pool = [m for m in self.candidates(stage, tier) if m.id not in tried and not self._blocked(m.id)[0]
                    and need + min(m.output, _NEEDS[tier][2]) <= m.context]
            if key is None or not pool:
                break
            if left() < min(2.0, budget / 10):
                out.failure = out.failure or "timeout"
                break
            # Spread concurrent requests over comparably ranked models.
            best = pool[0]
            near = [m for m in pool if m.tier == best.tier and best.rank(stage) - m.rank(stage) <= 5]
            staged = model_tiers.current.get() is not None
            levels = self.tracker.levels([m.id for m in near]) if staged else {}
            model = min(near, key=lambda m: (levels.get(m.id, 0), self.flying.get(m.id, 0)))
            providers.BUDGET.check_before_call()
            per_try = min(left(), model_tiers.budget()[0] if model_tiers.current.get() else
                          (55.0 if tier == model_tiers.CAPABLE else 25.0))
            if len(pool) > 1 and attempts + 1 < max_attempts:
                per_try = min(per_try, max(left() * 0.6, min(left(), model_health.scaled(20.0))))
                if staged:
                    # Free hosted models run slower than Gemini, so they get a wider attempt.
                    wider = model_health.deadlines(stage, tier != model_tiers.CAPABLE)[0] * 1.5
                    per_try = min(per_try, max(wider, model_health.scaled(20.0)))
            body = self.request(model, system, user, stage, tier)
            began = time.monotonic()
            reserved = False

            async def send():
                nonlocal reserved
                async with gate.slot(timeout=max(0.1, left())):
                    providers.require_authorized("openrouter", CHAT_URL, free_body=body)
                    refused = self._reserve(model)
                    if refused:
                        return refused
                    reserved = True
                    return await job_metrics.measure(lambda: asyncio.wait_for(client.post(
                        CHAT_URL, json=body, timeout=httpx.Timeout(per_try, connect=min(5.0, per_try)),
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                 "X-Title": "SRIT Academic Portal"}, **providers.no_redirects(client)), per_try), provider="openrouter")

            try:
                resp = await asyncio.wait_for(send(), max(0.1, left()))
            except (httpx.TimeoutException, TimeoutError, asyncio.TimeoutError):
                out.failure, out.reason = "timeout", "timeout"
                if not reserved:
                    break
                attempts += 1
                out.sent += 1
                tried.add(model.id)
                self._strike(model.id, "timeout")
                self.tracker.timeout(model.id)
                model_tiers.record(model.id, False, time.monotonic() - began)
                continue
            except httpx.HTTPError:
                attempts += 1
                out.sent += 1
                out.failure, out.reason = "network", "network"
                self._block("*", 5.0, "network")
                model_tiers.record(model.id, False, time.monotonic() - began)
                break
            finally:
                if reserved:
                    with self.lock:
                        self.flying[model.id] -= 1
            if isinstance(resp, str):
                tried.add(model.id)
                continue
            attempts += 1
            out.sent += 1
            data = _body(resp)
            usage = _dict(data.get("usage"))
            cost = usage.get("cost")
            if cost is not None and pricing_state({"prompt": cost, "completion": 0}) != "free":
                self._block("*", 86400.0, "unexpected-charge")
                return Outcome(failure="unavailable", reason="unexpected-charge", sent=out.sent)
            choice = _dict((_list(data.get("choices")) or [None])[0])
            error = _dict(data.get("error")) or _dict(choice.get("error"))
            code = resp.status_code
            if code == 200 and error:
                code = _int(error.get("code")) or 502
            if code == 200:
                providers.BUDGET.record(providers._extract_tokens_usage(data))
                try:
                    if choice.get("finish_reason") not in (None, "stop"):
                        raise ValueError("Incomplete completion")
                    out.answer = parse_object(_dict(choice.get("message"))["content"])
                except (KeyError, TypeError, AttributeError, ValueError, RecursionError):
                    out.failure, out.reason = "invalid", "invalid-output"
                    tried.add(model.id)
                    self._strike(model.id, "invalid-output")
                    self.tracker.failure(model.id)
                    model_tiers.record(model.id, False, time.monotonic() - began)
                    continue
                with self.lock:
                    self.strikes.pop(model.id, None)
                    self.last = model.id
                self._count("ok")
                self.tracker.success(model.id, stage, time.monotonic() - began)
                model_tiers.record(model.id, True, time.monotonic() - began)
                out.model, out.failure, out.reason = model.id, "", ""
                return out
            model_tiers.record(model.id, False, time.monotonic() - began)
            meta = _dict(error.get("metadata"))
            message = str(error.get("message") or "").lower()
            if code == 401:
                out.failure, out.reason = "credential", "credential"
                self._block("key:" + _fp(key), 3600.0, "credential")
                continue
            if code == 402:
                out.failure, out.reason = "credential", "credit"
                self._block("key:" + _fp(key), 3600.0, "credit")
                continue
            tried.add(model.id)
            if code == 429:
                out.failure, out.reason = "quota", "rate-limited"
                wait = _reset_wait(resp, meta)
                # OpenRouter counts free usage globally, so another key would not help.
                if re.search(r"per[- _]?day|daily", message) or (wait and wait > 3600 and "free-models" in message):
                    self._block("*", wait or _until_utc_midnight(), "daily-quota")
                elif re.search(r"free-models-per-min|per[- _]?min", message) and not meta.get("provider_name"):
                    self._block("*", min(wait or 60.0, 120.0), "minute-quota")
                elif wait:
                    self._block(model.id, min(wait, 3600.0), "rate-limited")
                else:
                    self._strike(model.id, "rate-limited")
            elif code == 404:
                out.failure, out.reason = "unavailable", "model-gone"
                self._block(model.id, 1800.0, "model-gone")
            elif code in (408, 504):
                out.failure, out.reason = "timeout", "timeout"
                self._strike(model.id, "timeout")
                self.tracker.timeout(model.id)
            elif code >= 500:
                self.tracker.failure(model.id)
                out.failure, out.reason = "busy", "overloaded"
                self._strike(model.id, "overloaded", 20.0)
            else:
                out.failure, out.reason = "unavailable", "rejected"
                self._block(model.id, 600.0, "rejected")
        if not out.failure and not self.status(stage, tier)[2]:
            out.failure, out.reason = "unavailable", "prompt-too-large"
        return self._idle(stage, tier, out)


ROUTER = FreeRouter()
