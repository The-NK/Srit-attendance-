import asyncio, calendar, contextvars, copy, hashlib, logging, math, re, time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import httpx

from . import host_limits, job_metrics, model_health, model_tiers, provider_redaction

log = logging.getLogger("srit-portal.ai")
MODELS = (
    "gemini-helium",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-3.5-flash",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",

)


@dataclass
class Health:
    healthy: bool = True
    cooldown_until: float = 0
    consecutive_failures: int = 0
    last_success_at: float = 0
    probing: bool = False
    rate_limited: bool = False


def rate_limit_delay(response):
    """Read both HTTP and Gemini JSON retry instructions."""
    value = response.headers.get("Retry-After", "")
    if value:
        try:
            delay = (
                float(value)
                if re.fullmatch(r"\d+(?:\.\d+)?", value)
                else max(0, parsedate_to_datetime(value).timestamp() - time.time())
            )
            if math.isfinite(delay):
                return max(0, delay)
        except (ValueError, TypeError, OverflowError):
            pass
    try:
        err = response.json().get("error", {})
        for detail in err.get("details", []) or []:
            if isinstance(detail, dict) and detail.get("retryDelay"):
                match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail["retryDelay"]))
                if match:
                    return float(match[1]) + 0.5
        match = re.search(r"retry in\s+(\d+(?:\.\d+)?)\s*s", str(err.get("message", "")), re.I)
        if match:
            return float(match[1]) + 0.5
        match = re.search(r"retry in\s+(?:(\d+)h)?(?:(\d+)m(?!s))?(?:(\d+(?:\.\d+)?)s)?", str(err.get("message", "")), re.I)
        if match and (match[1] or match[2]):
            return int(match[1] or 0) * 3600 + int(match[2] or 0) * 60 + float(match[3] or 0) + 0.5
    except (ValueError, TypeError, AttributeError):
        pass
    return 45


def fingerprint(key):
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:8]


RATE_LIMIT = "rate_limit"
DAILY_QUOTA = "daily_quota"
CREDENTIAL = "credential"
MODEL_UNAVAILABLE = "model_unavailable"
OVERLOAD = "overload"
# Upper bound on switching keys for one model within a single request.
MAX_KEY_SWITCHES = 4
# How long report stages prefer another model of the same class after repeated timeouts or failures.
STRAIN_WINDOW = 900
RETIRED_TTL = 86400
# Ceiling on any stage's attempt deadline while another model of its class is still untried.
ATTEMPT_CAP = 65.0
# A deadline cancellation after this long counts as a timeout of the model.
SLOW_CANCEL = 20.0
# Process-local ordinal per key, so logs can tell keys apart without carrying a fingerprint.
_aliases = {}


def alias(fp):
    return f"k{_aliases.setdefault(fp, len(_aliases) + 1)}"


deadline = contextvars.ContextVar("gemini_deadline", default=None)


def _error_details(response):
    try:
        err = response.json().get("error", {})
        return err, [d for d in err.get("details", []) or [] if isinstance(d, dict)]
    except (ValueError, TypeError, AttributeError):
        return {}, []


def failure_kind(response):
    """Classify a failed Gemini response so the router pauses the right thing."""
    code = response.status_code
    text = response.text.lower()
    if code == 429:
        err, details = _error_details(response)
        ids = " ".join(
            f"{v.get('quotaId', '')} {v.get('quotaMetric', '')}"
            for d in details
            for v in d.get("violations", []) or []
            if isinstance(v, dict)
        ).lower()
        message = str(err.get("message", "")).lower()
        daily = "perday" in ids or "per_day" in ids or "per day" in message or "daily" in message
        return DAILY_QUOTA if daily else RATE_LIMIT
    if code in (401, 403) or (code == 400 and ("api key not valid" in text or "api_key_invalid" in text)):
        return CREDENTIAL
    if code == 404:
        return MODEL_UNAVAILABLE
    if code >= 500:
        return OVERLOAD
    return None


def quota_scope(response):
    """(project_wide, zero) facts of a 429. Only an explicit per-project id without a model is project-wide."""
    err, details = _error_details(response)
    message = str(err.get("message", "")) if isinstance(err, dict) else ""
    violations = [v for d in details if isinstance(d.get("violations"), list)
                  for v in d["violations"] if isinstance(v, dict)]
    ids = [str(v.get("quotaId") or "").lower() for v in violations]
    wide = any("perproject" in i and "permodel" not in i and "peruser" not in i and "search" not in i
               for i in ids) and not re.search(r"model:\s*\S", message)
    zero = bool(re.search(r"limit:\s*0(?![\d.])", message)) or any(
        str(v.get("quotaValue", "")) == "0" for v in violations)
    return wide, zero


def key_specific(response):
    """Quota and credential rejections belong to one key's project, not the model."""
    return failure_kind(response) in (RATE_LIMIT, DAILY_QUOTA, CREDENTIAL)


def project_of(response):
    """The consumer project Google names in an error, as a fingerprint, when it names one."""
    for detail in _error_details(response)[1]:
        consumer = (detail.get("metadata") or {}).get("consumer") if isinstance(detail.get("metadata"), dict) else None
        if consumer:
            return fingerprint(str(consumer))
    return None


def _nth_sunday(year, month, n):
    return 1 + (6 - calendar.weekday(year, month, 1)) % 7 + 7 * (n - 1)


def seconds_until_quota_reset(now=None):
    """Seconds until the next midnight in US Pacific time, when Gemini daily quotas reset."""
    now = time.time() if now is None else now
    year = time.gmtime(now).tm_year
    dst_start = calendar.timegm((year, 3, _nth_sunday(year, 3, 2), 10, 0, 0))
    dst_end = calendar.timegm((year, 11, _nth_sunday(year, 11, 1), 9, 0, 0))
    offset = 7 * 3600 if dst_start <= now < dst_end else 8 * 3600
    local = now - offset
    return 86400 - (local % 86400)


def error(response, key):
    try:
        obj = response.json()["error"]
        status, message = obj.get("status"), obj.get("message")
    except (ValueError, KeyError, TypeError, AttributeError):
        status, message = "unknown", "missing JSON error"
    log.warning(
        "Gemini HTTP %s key=%s status=%s message=%s",
        response.status_code,
        alias(fingerprint(key)),
        provider_redaction.redact(status, key, limit=60),
        provider_redaction.redact(message, key),
    )


def sanitize(model, body):
    body = copy.deepcopy(body)
    cfg = body.get("generationConfig", {})
    for field in ("topK", "top_k", "thinkingConfig"):
        cfg.pop(field, None)
    for field, limit in (("temperature", 2), ("topP", 1), ("top_p", 1)):
        if field in cfg and (
            type(cfg[field]) not in (int, float) or not 0 <= cfg[field] <= limit
        ):
            cfg.pop(field)
    body.pop("cachedContent", None)
    if model in MODELS[:2]:
        while body.get("contents") and body["contents"][-1].get("role") == "model":
            body["contents"].pop()
    return body


class Router:
    def __init__(self):
        self.health = {m: Health() for m in MODELS}
        self.allowed = set(MODELS)
        self.expires = 0
        self.gateway = None
        self.recent_failures = {}
        # (model or "*" for every model, key fingerprint) -> monotonic time when that key may be used again.
        self.key_cooldown = {}
        self.key_reason = {}
        # key fingerprint -> fingerprint of the Google Cloud project an error named for it.
        self.key_project = {}
        # model -> recent timeouts, kept across successes so one good reply does not hide a pattern.
        self.timeouts = {}
        self.served = set()
        self.retired = {}
        self.tracker = model_health.Tracker()

    def retire(self, model):
        """Drop a model the provider reports as gone, including from later discovery results."""
        self.allowed.discard(model)
        self.retired[model] = time.monotonic() + RETIRED_TTL

    def strained(self, model, now):
        recent = [t for t in self.timeouts.get(model, ()) if now - t < STRAIN_WINDOW]
        if len(recent) >= 2:
            return True
        h = self.health[model]
        return model not in self.served and h.consecutive_failures >= 2 and not h.rate_limited

    def key_ready_at(self, model, key):
        fp = fingerprint(key)
        return max(self.key_cooldown.get((model, fp), 0), self.key_cooldown.get(("*", fp), 0))

    def ready_keys(self, model, keys, now):
        return [k for k in keys if self.key_ready_at(model, k) <= now]

    def learn_projects(self, projects):
        """Record which keys share a project and extend that project's quota pauses to all of them."""
        self.key_project.update(projects)
        for project in set(projects.values()):
            members = [k for k, p in self.key_project.items() if p == project]
            if len(members) < 2:
                continue
            for (scope, fp), until in list(self.key_cooldown.items()):
                reason = self.key_reason.get((scope, fp))
                if fp in members and reason in (RATE_LIMIT, DAILY_QUOTA):
                    for other in members:
                        if until > self.key_cooldown.get((scope, other), 0):
                            self.key_cooldown[(scope, other)] = until
                            self.key_reason[(scope, other)] = reason

    def quota_groups(self, keys):
        return len({self.key_project.get(fingerprint(k), fingerprint(k)) for k in keys})

    def pause_key(self, model, key, response, single_gateway=True):
        """Pause a key after a quota or credential rejection; return the pause in seconds.

        A daily quota pauses the key for that model until the Pacific-midnight reset, so an
        exhausted project is not retried. A rejected key (401, invalid key) is paused for every model
        when there is no other gateway to try it on.
        Keys that an error showed to share a project share its quota pauses.
        """
        kind = failure_kind(response)
        fp = fingerprint(key)
        project = project_of(response)
        if project:
            self.learn_projects({fp: project})
        if kind == CREDENTIAL:
            # 403 can deny a single model to a project, and a key rejected by one gateway may be
            # valid on the other; otherwise a rejected key holds for every model.
            key_wide = single_gateway and response.status_code != 403
            scope, wait = ("*" if key_wide else model), 3600.0
        else:
            wide, zero = quota_scope(response)
            scope = "*" if wide else model
            if kind == DAILY_QUOTA or zero:
                # A quota of zero does not refill within the minute.
                kind, wait = DAILY_QUOTA, max(rate_limit_delay(response), seconds_until_quota_reset())
            else:
                wait = rate_limit_delay(response)
        targets = {fp}
        if kind in (RATE_LIMIT, DAILY_QUOTA) and self.key_project.get(fp):
            targets |= {k for k, p in self.key_project.items() if p == self.key_project[fp]}
        until = time.monotonic() + wait
        for target in targets:
            if until >= self.key_cooldown.get((scope, target), 0):
                self.key_cooldown[(scope, target)] = until
                self.key_reason[(scope, target)] = kind
        log.warning(
            "Gemini key %s paused for %s for %.0f s (%s)",
            alias(fp), "all-models" if scope == "*" else model, wait, kind,
        )
        if len(targets) > 1:
            log.warning("Gemini key %s shares its project with %d paused key(s)", alias(fp), len(targets) - 1)
        return wait

    def _daily_blocked(self, model, key, now):
        fp = fingerprint(key)
        return any(
            self.key_cooldown.get((scope, fp), 0) > now
            and self.key_reason.get((scope, fp)) in (DAILY_QUOTA, CREDENTIAL)
            for scope in (model, "*")
        )

    def eligible(self, keys=None):
        """Models the active stage may use."""
        models = set(self.allowed)
        if model_tiers.tier() != model_tiers.CAPABLE:
            return models
        capable = {m for m in models if not model_tiers.is_light(m)}
        if model_tiers.strict():
            return capable
        now = time.monotonic()
        # Outside strict mode a lightweight model serves only when every capable model is out of
        # quota or has failed repeatedly.
        for m in capable:
            if keys and all(self._daily_blocked(m, k, now) for k in keys):
                continue
            if self.health[m].consecutive_failures < 2 and self.health[m].cooldown_until <= now:
                return capable
        return models

    def daily_exhausted(self, keys):
        """True when every key is out of daily quota (or rejected) for every available model."""
        now = time.monotonic()
        models = self.eligible(keys)
        return bool(keys and models) and all(
            self._daily_blocked(m, k, now) for m in models for k in keys
        )

    def wait_seconds(self, keys=None):
        """Seconds until some available model has a usable key; 0 when one is ready now."""
        now = time.monotonic()
        models = self.eligible(keys)
        if not models:
            return 0.0
        ready = [
            max(self.health[m].cooldown_until, min((self.key_ready_at(m, k) for k in keys), default=0))
            if keys
            else self.health[m].cooldown_until
            for m in models
        ]
        return max(0.0, min(ready) - now)

    def capacity(self, keys):
        """Counts only: keys ready on some model, and keys paused on every model by reason."""
        now = time.monotonic()
        paused = {}
        ready = 0
        for key in keys:
            if not self.allowed or any(self.key_ready_at(m, key) <= now for m in self.allowed):
                ready += 1
                continue
            fp = fingerprint(key)
            reasons = {
                self.key_reason.get((scope, fp))
                for m in self.allowed
                for scope in (m, "*")
                if self.key_cooldown.get((scope, fp), 0) > now
            }
            reason = next((r for r in (CREDENTIAL, DAILY_QUOTA, RATE_LIMIT) if r in reasons), RATE_LIMIT)
            paused[reason] = paused.get(reason, 0) + 1
        return {
            "readyKeys": ready,
            "pausedKeys": paused,
            "models": len(self.allowed),
            "coolingModels": sum(1 for m in self.allowed if self.health[m].cooldown_until > now),
        }

    async def discover(self, base, key):
        from .providers import route_allowed

        if not route_allowed("gemini", base):
            log.warning("Model discovery skipped: the configured endpoint is a paid route")
            return
        if time.monotonic() < self.expires:
            return
        self.expires = time.monotonic() + 21600
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(25, connect=5)
            ) as client:
                r = await asyncio.wait_for(
                    client.get(
                        base.rstrip("/") + "/models",
                        headers={"x-goog-api-key": key},
                        params={"pageSize": 1000},
                    ),
                    60,
                )
                if r.status_code != 200:
                    error(r, key)
                    return
                self.allowed = set(MODELS) & {
                    m["name"].removeprefix("models/")
                    for m in r.json()["models"]
                    if "generateContent" in m.get("supportedGenerationMethods", [])
                } - {m for m, until in self.retired.items() if until > time.monotonic()}
        except (
            httpx.HTTPError,
            TimeoutError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            log.warning("Model discovery unavailable, retaining last allowlist")

    def availability_message(self, keys=None):
        if not self.allowed:
            return "No supported Gemini model is available. The portal administrator needs to check model access."
        choices = [self.health[m] for m in self.allowed]
        if any(h.probing for h in choices):
            return "Gemini is checking model availability. Please retry shortly."
        wait = math.ceil(self.wait_seconds(keys))
        if wait > 0 and keys and self.daily_exhausted(keys):
            return (
                "Every configured Gemini key has used its daily quota. Quotas reset at midnight Pacific time, "
                f"in about {math.ceil(wait / 60)} minutes. Your saved work is kept; retry after the reset."
            )
        if wait > 0:
            return f"Gemini models are temporarily unavailable. The next retry window opens in {wait} seconds."
        return "Gemini did not complete this request. Please retry to resume generation."

    async def run(self, keys, gateways, body, post, tune, *, validate=None):
        from .providers import authorized_gateways

        gateways = authorized_gateways(gateways)
        if model_tiers.tier() is not None and deadline.get() is None and not body.get("tools"):
            limit = model_tiers.budget()[1]
            token = deadline.set(time.monotonic() + limit)
            try:
                return await asyncio.wait_for(self._serve(keys, gateways, body, post, tune, validate), limit)
            finally:
                deadline.reset(token)
        return await self._serve(keys, gateways, body, post, tune, validate)

    async def _serve(self, keys, gateways, body, post, tune, validate):
        tried = self.eligible(keys)
        result = await self._run(keys, gateways, body, post, tune, validate=validate)
        response = result[0]
        if (response is None or response.status_code in (404, 429) or response.status_code >= 500) \
                and self.eligible(keys) - tried:
            result = await self._run(keys, gateways, body, post, tune, validate=validate)
            response = result[0]
        if response is not None and response.status_code == 200:
            return result
        if response is not None and response.status_code in (400, 401, 403):
            return result
        if not any(self.health[m].probing for m in self.allowed):
            return result
        # Another concurrent request is checking whether a model has recovered.
        # Wait for that check instead of consuming this request's retry attempts.
        deadline = time.monotonic() + 26
        while time.monotonic() < deadline:
            now = time.monotonic()
            available = any(
                not self.health[m].probing and self.health[m].cooldown_until <= now
                for m in self.eligible(keys)
            )
            if available:
                return await self._run(keys, gateways, body, post, tune, validate=validate)
            if not any(self.health[m].probing for m in self.allowed):
                return result
            await asyncio.sleep(0.1)
        return result

    async def _run(self, keys, gateways, body, post, tune, *, validate=None):
        from .providers import authorized_gateways

        gateways = authorized_gateways(gateways)
        last = (None, "", "", keys[0])
        count = 0
        attempts = 0
        invalid_responses = 0
        route = self.gateway if self.gateway in gateways else gateways[0]
        now = time.monotonic()
        tier = model_tiers.tier()
        models = self.eligible(keys)
        stage = model_tiers.stage() if not body.get("tools") else None
        levels = {}
        if stage is not None:
            usable = [m for m in sorted(models, key=MODELS.index) if not self.health[m].probing
                      and self.health[m].cooldown_until <= now and self.ready_keys(m, keys, now)]
            for light_class in (False, True):
                peers = [m for m in usable if model_tiers.is_light(m) == light_class]
                levels.update(self.tracker.levels(peers, now, advance=True))
        stalls = 0
        expired = False

        def priority(model):
            # Avoid immediately returning to a model that recently failed while
            # another model is known to be working.
            failed = self.recent_failures.get(model, 0)
            alternatives = any(
                m != model and self.health[m].healthy and self.health[m].last_success_at
                and self.health[m].cooldown_until <= now
                for m in models
            )
            deferred = bool(failed and now - failed < 300 and alternatives)
            if tier is None:
                return (1 if deferred else 0, MODELS.index(model))
            light = model_tiers.is_light(model)
            mismatch = light != (tier == model_tiers.LIGHT)
            if not deferred and self.strained(model, now):
                # Only reorder within one class: eligibility and the class preference are untouched.
                deferred = any(
                    m != model and model_tiers.is_light(m) == light and self.health[m].healthy
                    and self.health[m].last_success_at and self.health[m].cooldown_until <= now
                    and not self.strained(m, now) and self.ready_keys(m, keys, now)
                    for m in models
                )
            level = levels.get(model, 0)
            if deferred and level >= 0:
                level = max(level, model_health.POOR)
            return (1 if mismatch else 0, level, MODELS.index(model))

        order = sorted(models, key=priority)
        for position, model in enumerate(order):
            h = self.health[model]
            if h.probing or h.cooldown_until > time.monotonic():
                continue
            ready = self.ready_keys(model, keys, time.monotonic())
            if not ready:
                continue
            if count >= 3:
                break
            if deadline.get() is not None and time.monotonic() >= deadline.get():
                raise TimeoutError("Request deadline passed")
            start = attempts % len(ready)
            ready = ready[start:] + ready[:start]
            key = ready[0]
            attempts += 1
            gw, base = route
            count += 1
            probe = not h.healthy
            h.probing = probe
            payload = tune(model, body)
            cap = None
            continue_to_next = False
            delay = None
            try:
                attempt = 0
                switches = 0
                while attempt < 2:
                    attempt += 1
                    began = time.monotonic()
                    cap = None
                    end = deadline.get()
                    if end is not None and began >= end:
                        expired = True
                        break
                    # Every model, proven or not, leaves time for the next one of its class.
                    if stage is not None and end is not None and (count < 3 or model_tiers.strict()) and any(
                        model_tiers.is_light(m) == model_tiers.is_light(model)
                        and not self.health[m].probing and self.health[m].cooldown_until <= began
                        and self.ready_keys(m, keys, began) for m in order[position + 1:]
                    ):
                        cap = model_health.attempt(stage, end - began, True, tier == model_tiers.LIGHT, stalls)
                        if cap is not None:
                            cap = min(cap, ATTEMPT_CAP)
                    try:
                        if cap is None:
                            r = await post(base, model, key, payload)
                        else:
                            # Metrics count the cancellation this limit causes as a timeout.
                            with job_metrics.limited(cap):
                                r = await asyncio.wait_for(post(base, model, key, payload), cap)
                    except (httpx.HTTPError, TimeoutError, asyncio.CancelledError) as exc:
                        if isinstance(exc, asyncio.CancelledError) and host_limits.abandoned():
                            raise
                        took = time.monotonic() - began
                        slow = SLOW_CANCEL if stage is None else min(
                            SLOW_CANCEL, model_health.deadlines(stage, tier == model_tiers.LIGHT)[2])
                        if isinstance(exc, (httpx.TimeoutException, TimeoutError)) or (
                                isinstance(exc, asyncio.CancelledError) and took >= slow):
                            self.timeouts[model] = [*self.timeouts.get(model, ())[-3:], time.monotonic()]
                            if stage is not None:
                                self.tracker.timeout(model)
                                model_health.note_timeout()
                                stalls += 1
                        elif stage is not None and not isinstance(exc, asyncio.CancelledError):
                            self.tracker.failure(model)
                        model_tiers.record(model, False, took)
                        raise
                    took = time.monotonic() - began
                    model_tiers.record(model, r.status_code == 200, took)
                    last = (r, gw, model, key)
                    code = r.status_code
                    if code == 200:
                        if validate is not None and not validate(r):
                            log.warning("Incomplete structured response from %s", model)
                            if stage is not None:
                                self.tracker.failure(model)
                            # A single bad completion is request-specific. Try the next
                            # model without cooling down healthy models for other jobs.
                            if not probe:
                                continue_to_next = True
                            break
                        self.health[model] = Health(last_success_at=time.monotonic())
                        self.served.add(model)
                        if stage is not None:
                            self.tracker.success(model, stage, took)
                        self.recent_failures.pop(model, None)
                        self.gateway = (gw, base)
                        return last
                    error(r, key)
                    if len(gateways) > 1 and (
                        code in (401, 403)
                        or (code == 400 and "api key not valid" in r.text.lower())
                    ):
                        route = gateways[1] if route == gateways[0] else gateways[0]
                    if code == 400:
                        fixed = sanitize(model, payload)
                        if "thinking level" in r.text.lower() and "not supported" in r.text.lower():
                            fixed = copy.deepcopy(payload)
                            fixed.setdefault("generationConfig", {})["thinkingConfig"] = {"thinkingLevel": "LOW"}
                            if fixed == payload:
                                fixed = sanitize(model, payload)
                        if (
                            attempt == 1
                            and fixed != payload
                            and not probe
                            and "api key not valid" not in r.text.lower()
                        ):
                            payload = fixed
                            continue
                        log.warning("Check payload configuration for %s", model)
                    if code == 403:
                        log.error("Check API key and billing permissions for %s", model)
                    if code == 503 and tier is not None and attempt == 1 and not probe and h.last_success_at \
                            and not body.get("tools") and h.cooldown_until <= time.monotonic():
                        # A brief overload on a model that was just serving is retried once before a cooldown.
                        await asyncio.sleep(1.5)
                        if h.cooldown_until > time.monotonic():
                            break  # A concurrent request has meanwhile found this model unavailable.
                        key = ready[1] if len(ready) > 1 else key
                        if self.key_ready_at(model, key) > time.monotonic():
                            usable_now = self.ready_keys(model, ready, time.monotonic())
                            if not usable_now:
                                delay = max(0.0, min(self.key_ready_at(model, k) for k in keys) - time.monotonic())
                                break  # A concurrent request has meanwhile found this quota spent.
                            key = usable_now[0]
                        continue
                    if stage is not None and code in (408, 504):
                        self.tracker.timeout(model)
                    elif stage is not None and code >= 500:
                        self.tracker.failure(model)
                    if key_specific(r):
                        self.pause_key(model, key, r, single_gateway=len(gateways) == 1)
                        switches += 1
                        remaining = self.ready_keys(model, ready, time.monotonic())
                        # A rejected request consumes no quota, and the pause is remembered.
                        limit = len(keys) if tier is not None else MAX_KEY_SWITCHES
                        if remaining and switches <= limit:
                            key = remaining[0]
                            attempt = 0
                            continue
                        delay = max(
                            0.0,
                            min(self.key_ready_at(model, k) for k in keys) - time.monotonic(),
                        )
                    elif code == 404:
                        # A listed model may still be unavailable to this account.
                        self.retire(model)
                        delay = 3600
                    break
            except asyncio.CancelledError:
                # The enclosing deadline expired while this model was responding.
                if self.health[model] is h and not host_limits.abandoned():
                    h.healthy = False
                    h.consecutive_failures += 1
                    h.cooldown_until = time.monotonic() + 60
                    self.recent_failures[model] = time.monotonic()
                raise
            except (httpx.HTTPError, TimeoutError):
                last = (None, gw, model, key)
                log.warning("Network failure for %s", model)
            finally:
                h.probing = False
            if expired:
                raise TimeoutError("Request deadline passed")
            if continue_to_next:
                invalid_responses += 1
                if invalid_responses >= 3:
                    break
                if not body.get("tools"):
                    count -= 1
                continue
            # Quota rejections and retired models should not prevent trying the
            # remaining supported models. The outer request deadline still applies.
            response = last[0]
            if response is None and cap is not None and tier is not None and model_tiers.strict():
                count -= 1  # A capped wait must not use up the attempts of the remaining models.
            if response is not None and (
                response.status_code in (404, 429)
                or (response.status_code == 503 and not body.get("tools"))
            ):
                count -= 1
            self.recent_failures[model] = time.monotonic()
            if self.health[model] is h and (probe or h.healthy):
                h.healthy = False
                h.consecutive_failures += 1
                h.rate_limited = response is not None and response.status_code == 429
                steps = (60, 120, 300)
                if tier is not None and model_tiers.strict() and response is not None and response.status_code == 503:
                    # With no lighter fallback, a passing overload spike should not idle the report for minutes.
                    steps = (10, 20, 45)
                h.cooldown_until = time.monotonic() + (
                    delay
                    if delay is not None
                    else steps[min(2, h.consecutive_failures - 1)]
                )
        return last
