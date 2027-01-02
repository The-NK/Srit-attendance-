"""Expiring, capability-specific provider state and bounded routing for grounded search.

An entry is scoped by provider, capability, model and project ("*" means any). Projects are opaque
in-memory identifiers; nothing here is persisted and summaries expose counts only.
"""

import asyncio
import logging
import os
import re
import threading
import time
import weakref

import httpx

from . import gemini_router as gr
from . import host_limits, job_metrics, model_tiers

log = logging.getLogger("srit-portal.ai")

SEARCH = "search"
GENERATION = "generation"
ANY = "*"
UNSUPPORTED = "unsupported"
EXHAUSTED = "exhausted"
RATE_LIMITED = "rate_limited"
UNAVAILABLE = "unavailable"

UNSUPPORTED_TTL = 6 * 3600.0
MODEL_TTL = 24 * 3600.0
# Repeated unexplained refusals of a project that never served search. The cap keeps every block temporary.
REFUSAL_STEPS = (900.0, 3600.0, 6 * 3600.0)
PROVEN_TTL = 3600.0
MAX_SEARCH_ATTEMPTS = 6
MAX_REFUSED_PROJECTS = 3
MAX_TRANSIENT = 2
BREAKER_STEPS = (60.0, 300.0, 900.0)


class CapabilityCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._entries = {}

    def block(self, provider, capability, state, ttl, model=ANY, project=ANY):
        key = (provider, capability, model, project)
        until = time.monotonic() + max(0.0, min(float(ttl), 2 * 86400.0))
        with self._lock:
            held = self._entries.get(key)
            if held is None or until >= held[1]:
                self._entries[key] = (state, until)

    def lookup(self, provider, capability, model=ANY, project=ANY):
        """(state, seconds left) of the longest-lived block covering this route, or None."""
        now = time.monotonic()
        best = None
        with self._lock:
            for cap in {capability, ANY}:
                for m in {model, ANY}:
                    for p in {project, ANY}:
                        key = (provider, cap, m, p)
                        held = self._entries.get(key)
                        if held is None:
                            continue
                        if held[1] <= now:
                            del self._entries[key]
                        elif best is None or held[1] - now > best[1]:
                            best = (held[0], held[1] - now)
        return best

    def summary(self):
        now = time.monotonic()
        out = {}
        with self._lock:
            for (provider, cap, _m, _p), (state, until) in self._entries.items():
                if until > now:
                    row = out.setdefault(f"{provider}.{cap}", {})
                    row[state] = row.get(state, 0) + 1
        return out

    def clear(self):
        with self._lock:
            self._entries.clear()


def search_enabled():
    return os.getenv("SRIT_GROUNDED_SEARCH", "1").strip().lower() not in ("0", "false", "no", "off")


def declared_projects(sources):
    """key fingerprint -> project id from SRIT_GEMINI_KEY_PROJECTS="GEMINI_API_KEY=a,GEMINI_API_KEY_2=a"."""
    groups = {}
    for part in re.split(r"[,;\s]+", os.getenv("SRIT_GEMINI_KEY_PROJECTS", "")):
        label, _, group = part.partition("=")
        if label and group:
            groups[label.strip().upper()] = gr.fingerprint("declared:" + group.strip())
    return {gr.fingerprint(key): groups[label.upper()] for label, key in sources if label.upper() in groups}


_SEARCH_WORDS = re.compile(r"search|grounding|grounded|retrieval|tool", re.I)
_UNSUPPORTED_WORDS = re.compile(r"not (?:be )?(?:supported|available|enabled|allowed)|unsupported|does not support|"
                                r"isn't supported|cannot be used|unknown name|billing", re.I)


def _quota_facts(response):
    err, details = gr._error_details(response)
    message = str(err.get("message", "")) if isinstance(err, dict) else ""
    violations = [v for d in details for v in (d.get("violations") or []) if isinstance(v, dict)]
    ids = " ".join(f"{v.get('quotaId', '')} {v.get('quotaMetric', '')}" for v in violations).lower()
    metric = re.search(r"metric:\s*([\w./-]+)", message)
    ids = (ids + " " + (metric[1].lower() if metric else "")).strip()
    zero = bool(re.search(r"limit:\s*0(?![\d.])", message)) or any(
        str(v.get("quotaValue", "")) == "0" for v in violations)
    retry = bool(response.headers.get("Retry-After")) or any(d.get("retryDelay") for d in details) \
        or bool(re.search(r"retry in", message, re.I))
    per_model = "permodel" in ids or "per_model" in ids or bool(re.search(r"model:\s*\S", message))
    return dict(ids=ids, zero=zero, retry=retry, per_model=per_model,
                search=bool(re.search(r"search|grounding", ids)))


def retired_model(response):
    """A 404 that says the model itself is gone, whichever capability asked for it."""
    text = response.text.lower()
    return response.status_code == 404 and not re.search(r"search|grounding|tool", text) and bool(
        re.search(r"no longer available|is not found|not found for api version|has been (?:retired|deprecated|discontinued)",
                  text))


def _envelope(response):
    try:
        data = response.json()
    except (ValueError, RecursionError):
        return False
    if not isinstance(data, dict):
        return False
    found = data.get("candidates") or []
    return isinstance(found, list) and all(
        isinstance(c, dict) and isinstance(c.get("groundingMetadata") or {}, dict)
        and isinstance((c.get("groundingMetadata") or {}).get("groundingChunks") or [], list) for c in found)


class SearchRouter:
    """Routes grounded search. While no route is proven, one caller probes and the others wait for it."""

    def __init__(self, generation=None):
        self.cache = CapabilityCache()
        self.generation = generation
        self.projects = {}
        self.proven = {}      # (model, project) -> monotonic expiry
        self.refusals = {}    # project -> consecutive unexplained refusals
        self.probed = {}      # project -> order of its last probe
        self.breakers = {}    # frozenset of projects -> [open_until, trips]
        self.served = set()   # projects that have served search in this process
        self.gateway = None
        self._order = 0
        self._probes = weakref.WeakKeyDictionary()

    def project(self, key):
        fp = gr.fingerprint(key)
        known = getattr(self.generation, "key_project", {})
        return self.projects.get(fp) or known.get(fp) or fp

    def models(self):
        allowed = set(gr.MODELS)
        if self.generation is not None:
            allowed &= set(self.generation.allowed)
        return [m for m in gr.MODELS if m in allowed]

    def _blocked(self, model, key):
        held = self.cache.lookup("gemini", SEARCH, model, self.project(key))
        if held:
            return held
        gen = self.generation
        now = time.monotonic()
        if gen is not None and gen._daily_blocked(model, key, now):
            return EXHAUSTED, gen.key_ready_at(model, key) - now
        return None

    def _is_proven(self, model, project):
        return self.proven.get((model, project), 0) > time.monotonic()

    def _pool(self, keys):
        return frozenset(self.project(k) for k in keys)

    def _breaker_left(self, keys):
        held = self.breakers.get(self._pool(keys))
        return max(0.0, held[0] - time.monotonic()) if held else 0.0

    def routes(self, keys):
        out = []
        for i, model in enumerate(self.models()):
            for j, key in enumerate(keys):
                if self._blocked(model, key):
                    continue
                project = self.project(key)
                out.append(((not self._is_proven(model, project), self.probed.get(project, 0), i, j), model, key))
        return [(m, k) for _, m, k in sorted(out)]

    def has_proven(self, keys):
        return any(self._is_proven(m, self.project(k)) for m, k in self.routes(keys))

    def status(self, keys):
        """(state, seconds until a retry may help). States: available, unknown, disabled or a block state."""
        if not search_enabled():
            return "disabled", 0.0
        left = self._breaker_left(keys)
        routes = self.routes(keys)
        if routes and not left:
            return ("available" if self._is_proven(routes[0][0], self.project(routes[0][1])) else "unknown"), 0.0
        if routes:
            return UNAVAILABLE, left
        blocks = [b for m in self.models() for k in keys if (b := self._blocked(m, k))]
        if not blocks:
            return UNSUPPORTED, 0.0
        state, wait = min(blocks, key=lambda b: b[1])
        return state, max(wait, left)

    def _refuse(self, model, key, response):
        """Cache a refusal. Returns True when the whole project refused without explanation."""
        learned = gr.project_of(response)
        fp = gr.fingerprint(key)
        if learned and fp not in self.projects:
            self.projects[fp] = learned
            if self.generation is not None:
                self.generation.learn_projects({fp: learned})
        project = self.project(key)
        code = response.status_code
        kind = gr.failure_kind(response)
        self.proven.pop((model, project), None)

        def block(state, ttl, m=model, p=project, cap=SEARCH):
            self.cache.block("gemini", cap, state, ttl, m, p)
            log.warning("Grounded search paused (%s, %s scope) for %.0f s", state,
                        "provider" if m == p == ANY else "model" if p == ANY else "project" if m == ANY
                        else "project-model", ttl)

        if code == 429:
            facts = _quota_facts(response)
            scope = model if facts["per_model"] or not facts["search"] else ANY
            if facts["zero"]:
                block(UNSUPPORTED, UNSUPPORTED_TTL, scope if facts["per_model"] else ANY)
            elif kind == gr.DAILY_QUOTA:
                wait = max(gr.rate_limit_delay(response), gr.seconds_until_quota_reset())
                block(EXHAUSTED, wait, scope)
                if self.generation is not None and "generate" in facts["ids"] and not facts["search"]:
                    self.generation.pause_key(model, key, response)
            elif facts["ids"] or facts["retry"]:
                block(RATE_LIMITED, max(1.0, gr.rate_limit_delay(response)), scope)
            elif project in self.served:
                block(RATE_LIMITED, 60.0)
            else:
                count = self.refusals.get(project, 0)
                self.refusals[project] = count + 1
                block(EXHAUSTED, REFUSAL_STEPS[min(count, len(REFUSAL_STEPS) - 1)], ANY)
                return True
        elif code == 404:
            if retired_model(response):
                block(UNSUPPORTED, MODEL_TTL, p=ANY, cap=ANY)
                if self.generation is not None:
                    self.generation.retire(model)
            else:
                block(UNSUPPORTED, UNSUPPORTED_TTL, p=ANY)
        elif kind == gr.CREDENTIAL:
            block(UNSUPPORTED, 3600.0, ANY if code != 403 or _SEARCH_WORDS.search(response.text) else model)
        elif _SEARCH_WORDS.search(response.text) and _UNSUPPORTED_WORDS.search(response.text):
            block(UNSUPPORTED, UNSUPPORTED_TTL, p=ANY)
        else:
            block(UNAVAILABLE, 300.0, p=ANY)
        return False

    async def run(self, keys, gateways, body, post, tune):
        from .providers import authorized_gateways

        gateways = authorized_gateways(gateways)
        empty = (None, "", "", keys[0] if keys else "")
        if not keys or self.status(keys)[0] not in ("available", "unknown"):
            job_metrics.event("search_skipped")
            return empty
        loop = asyncio.get_running_loop()
        probes = self._probes.setdefault(loop, {})
        pool = self._pool(keys)
        while not self.has_proven(keys):
            running = probes.get(pool)
            if running is None:
                future = probes[pool] = loop.create_future()
                job_metrics.event("search_probe")
                outcome = None
                try:
                    result = await self._attempt(keys, gateways, body, post, tune)
                    outcome = result[0] is not None and result[0].status_code == 200
                    return result
                finally:
                    probes.pop(pool, None)
                    future.set_result(outcome)
            outcome = await asyncio.shield(running)
            if outcome is False:
                job_metrics.event("search_skipped")
                return empty
            # A cancelled probe decided nothing, so one waiter takes over.
        return await self._attempt(keys, gateways, body, post, tune)

    async def _attempt(self, keys, gateways, body, post, tune):
        from .providers import authorized_gateways

        gateways = authorized_gateways(gateways)
        last = (None, "", "", keys[0])
        attempts = refused = transient = 0
        tried = set()
        while attempts < MAX_SEARCH_ATTEMPTS and refused < MAX_REFUSED_PROJECTS and transient < MAX_TRANSIENT:
            choice = next(((m, k) for m, k in self.routes(keys) if (m, self.project(k)) not in tried), None)
            if choice is None:
                break
            model, key = choice
            project = self.project(key)
            tried.add((model, project))
            self._order += 1
            self.probed[project] = self._order
            known = self.gateway or getattr(self.generation, "gateway", None)
            gw, base = known if known in gateways else gateways[0]
            attempts += 1
            began = time.monotonic()
            try:
                r = await post(base, model, key, tune(model, body))
                if r.status_code in (400, 401, 403) and gr.failure_kind(r) == gr.CREDENTIAL \
                        and len(gateways) > 1 and known not in gateways and attempts < MAX_SEARCH_ATTEMPTS \
                        and not _SEARCH_WORDS.search(r.text):
                    gw, base = gateways[1]
                    attempts += 1
                    r = await post(base, model, key, tune(model, body))
            except asyncio.CancelledError:
                # The search deadline expired on a slow model. A prompt cancellation says nothing about it.
                if time.monotonic() - began >= 8 and not host_limits.abandoned():
                    self.proven.pop((model, project), None)
                    self.cache.block("gemini", SEARCH, UNAVAILABLE, 60.0, model)
                raise
            except (httpx.HTTPError, TimeoutError, asyncio.TimeoutError):
                last = (None, gw, model, key)
                self.proven.pop((model, project), None)
                self.cache.block("gemini", SEARCH, UNAVAILABLE, 60.0, model)
                transient += 1
                continue
            last = (r, gw, model, key)
            if r.status_code == 200 and not _envelope(r):
                self.proven.pop((model, project), None)
                self.cache.block("gemini", SEARCH, UNAVAILABLE, 60.0, model)
                last, transient = (None, gw, model, key), transient + 1
                continue
            if r.status_code == 200:
                self.proven[(model, project)] = time.monotonic() + PROVEN_TTL
                self.served.add(project)
                self.refusals.pop(project, None)
                self.probed.pop(project, None)
                self.breakers.pop(self._pool(keys), None)
                self.gateway = (gw, base)
                return last
            gr.error(r, key)
            if r.status_code >= 500:
                self.proven.pop((model, project), None)
                self.cache.block("gemini", SEARCH, UNAVAILABLE, 60.0, model)
                transient += 1
            elif self._refuse(model, key, r):
                refused += 1
        if attempts and not self.has_proven(keys):
            pool = self._pool(keys)
            trips = self.breakers.get(pool, [0.0, 0])[1]
            self.breakers[pool] = [time.monotonic() + BREAKER_STEPS[min(trips, len(BREAKER_STEPS) - 1)], trips + 1]
            job_metrics.event("search_breaker_open")
        return last
