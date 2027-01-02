"""Extensible multi-provider AI adapter registry with budget controls, key rotation, and paid-provider gating.

Supports:
  - gemini     (delegates to portal.gemini_router / ai_provider Gemini path)
  - openai     (OpenAI Chat Completions API)
  - claude     (Anthropic Messages API)
  - grok       (xAI OpenAI-compatible API)
  - groq       (Groq OpenAI-compatible API)
  - deepseek   (DeepSeek OpenAI-compatible API)
  - mistral    (Mistral OpenAI-compatible API)
  - openrouter (OpenRouter OpenAI-compatible API)

Safety defaults:
  - Never exposes API key values or secret material.
  - Paid providers are never silently used as automatic fallback unless explicitly authorized
    (SRIT_ALLOW_PAID_PROVIDERS=1, or explicit AI_PROVIDER=<provider> while the flag is unset).
    Legacy OpenAI backup remains compatible when SRIT_ALLOW_PAID_PROVIDERS is unset so existing
    contracts hold. SRIT_ALLOW_PAID_PROVIDERS=0 (or any unrecognised value) disables every paid
    provider, explicit selection included, and limits OpenRouter to verified free models.
    route_allowed() is the single decision point for that restriction. Route selection and every
    transport call it, and it judges the destination host as well as the provider name, so the
    Vertex gateway and custom base URLs aimed at known paid hosts are refused too. Vertex is a
    billed service reached silently with a Gemini key, so it always needs the explicit opt-in.
  - Optional process-level call and token budgets via SRIT_MAX_PROVIDER_CALLS /
    SRIT_MAX_PROVIDER_TOKENS halt cleanly with AI_BUDGET_EXCEEDED before issuing upstream calls.
    That budget counts successful responses. SRIT_MAX_PHYSICAL_ATTEMPTS with SRIT_ATTEMPT_LEDGER
    caps every physical attempt atomically and across restarts (see portal.attempt_ledger).
"""

from __future__ import annotations

import logging
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import unquote, urlsplit

import httpx

from portal import attempt_ledger, job_metrics, model_tiers, openrouter_free

logger = logging.getLogger("srit-portal.providers")
if attempt_ledger.enabled():
    attempt_ledger.install()


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    display_name: str
    protocol: str  # "gemini" | "openai_compatible" | "anthropic"
    default_url: str
    url_env: str
    single_envs: tuple[str, ...]
    multi_envs: tuple[str, ...]
    prefixes: tuple[str, ...]
    capable_model: str
    light_model: str
    model_envs: tuple[str, ...]
    light_model_envs: tuple[str, ...]
    paid: bool
    supports_json_mode: bool = True
    legacy_auto_fallback: bool = False
    extra_headers: dict[str, str] = field(default_factory=dict)


PROVIDERS: dict[str, ProviderSpec] = {
    "gemini": ProviderSpec(
        name="gemini",
        display_name="Google Gemini",
        protocol="gemini",
        default_url="https://generativelanguage.googleapis.com",
        url_env="GEMINI_BASE_URL",
        single_envs=("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        multi_envs=("GEMINI_API_KEYS",),
        prefixes=("GEMINI_API_KEY_",),
        capable_model="gemini-helium",
        light_model="gemini-3.5-flash-lite",
        model_envs=("GEMINI_MODEL",),
        light_model_envs=("GEMINI_LIGHT_MODEL",),
        paid=False,
        supports_json_mode=True,
    ),
    "openai": ProviderSpec(
        name="openai",
        display_name="OpenAI",
        protocol="openai_compatible",
        default_url="https://api.openai.com/v1/chat/completions",
        url_env="OPENAI_BASE_URL",
        single_envs=("OPENAI_API_KEY",),
        multi_envs=("OPENAI_API_KEYS",),
        prefixes=("OPENAI_API_KEY_",),
        capable_model="gpt-4o",
        light_model="gpt-4o-mini",
        model_envs=("OPENAI_MODEL",),
        light_model_envs=("OPENAI_LIGHT_MODEL",),
        paid=True,
        supports_json_mode=True,
        legacy_auto_fallback=True,
    ),
    "claude": ProviderSpec(
        name="claude",
        display_name="Anthropic Claude",
        protocol="anthropic",
        default_url="https://api.anthropic.com/v1/messages",
        url_env="ANTHROPIC_BASE_URL",
        single_envs=("ANTHROPIC_API_KEY", "CLAUDE_API_KEY"),
        multi_envs=("ANTHROPIC_API_KEYS", "CLAUDE_API_KEYS"),
        prefixes=("ANTHROPIC_API_KEY_", "CLAUDE_API_KEY_"),
        capable_model="claude-sonnet-4-5",
        light_model="claude-haiku-4-5",
        model_envs=("ANTHROPIC_MODEL", "CLAUDE_MODEL"),
        light_model_envs=("ANTHROPIC_LIGHT_MODEL", "CLAUDE_LIGHT_MODEL"),
        paid=True,
        supports_json_mode=False,
    ),
    "grok": ProviderSpec(
        name="grok",
        display_name="xAI Grok",
        protocol="openai_compatible",
        default_url="https://api.x.ai/v1/chat/completions",
        url_env="XAI_BASE_URL",
        single_envs=("XAI_API_KEY", "GROK_API_KEY"),
        multi_envs=("XAI_API_KEYS", "GROK_API_KEYS"),
        prefixes=("XAI_API_KEY_", "GROK_API_KEY_"),
        capable_model="grok-3",
        light_model="grok-3-mini",
        model_envs=("XAI_MODEL", "GROK_MODEL"),
        light_model_envs=("XAI_LIGHT_MODEL", "GROK_LIGHT_MODEL"),
        paid=True,
        supports_json_mode=True,
    ),
    "groq": ProviderSpec(
        name="groq",
        display_name="Groq",
        protocol="openai_compatible",
        default_url="https://api.groq.com/openai/v1/chat/completions",
        url_env="GROQ_BASE_URL",
        single_envs=("GROQ_API_KEY",),
        multi_envs=("GROQ_API_KEYS",),
        prefixes=("GROQ_API_KEY_",),
        capable_model="llama-3.3-70b-versatile",
        light_model="llama-3.1-8b-instant",
        model_envs=("GROQ_MODEL",),
        light_model_envs=("GROQ_LIGHT_MODEL",),
        paid=False,
        supports_json_mode=True,
    ),
    "deepseek": ProviderSpec(
        name="deepseek",
        display_name="DeepSeek",
        protocol="openai_compatible",
        default_url="https://api.deepseek.com/chat/completions",
        url_env="DEEPSEEK_BASE_URL",
        single_envs=("DEEPSEEK_API_KEY",),
        multi_envs=("DEEPSEEK_API_KEYS",),
        prefixes=("DEEPSEEK_API_KEY_",),
        capable_model="deepseek-chat",
        light_model="deepseek-chat",
        model_envs=("DEEPSEEK_MODEL",),
        light_model_envs=("DEEPSEEK_LIGHT_MODEL",),
        paid=True,
        supports_json_mode=True,
    ),
    "mistral": ProviderSpec(
        name="mistral",
        display_name="Mistral AI",
        protocol="openai_compatible",
        default_url="https://api.mistral.ai/v1/chat/completions",
        url_env="MISTRAL_BASE_URL",
        single_envs=("MISTRAL_API_KEY",),
        multi_envs=("MISTRAL_API_KEYS",),
        prefixes=("MISTRAL_API_KEY_",),
        capable_model="mistral-large-latest",
        light_model="mistral-small-latest",
        model_envs=("MISTRAL_MODEL",),
        light_model_envs=("MISTRAL_LIGHT_MODEL",),
        paid=True,
        supports_json_mode=True,
    ),
    "openrouter": ProviderSpec(
        name="openrouter",
        display_name="OpenRouter",
        protocol="openai_compatible",
        default_url="https://openrouter.ai/api/v1/chat/completions",
        url_env="OPENROUTER_BASE_URL",
        single_envs=("OPENROUTER_API_KEY",),
        multi_envs=("OPENROUTER_API_KEYS",),
        prefixes=("OPENROUTER_API_KEY_",),
        capable_model="google/gemini-2.5-flash",
        light_model="google/gemini-2.5-flash-lite",
        model_envs=("OPENROUTER_MODEL",),
        light_model_envs=("OPENROUTER_LIGHT_MODEL",),
        paid=True,
        supports_json_mode=True,
    ),
}

DEFAULT_ORDER: tuple[str, ...] = (
    "gemini",
    "groq",
    "openai",
    "claude",
    "grok",
    "deepseek",
    "mistral",
    "openrouter",
)


def _split_multi_keys(raw: str) -> list[str]:
    if not raw:
        return []
    return [tok.strip() for tok in re.split(r"[,;\n]+", raw) if tok.strip()]


_skipped_key_labels: set[str] = set()


def is_known_key_variable(name: str) -> bool:
    upper = str(name or "").upper()
    for spec in PROVIDERS.values():
        if upper in spec.single_envs or upper in spec.multi_envs:
            return True
        if any(upper.startswith(p) and upper[len(p):].isdigit() for p in spec.prefixes):
            return True
    return False


def discover_keys(family: str, environ: Optional[dict[str, str]] = None) -> list[tuple[str, str]]:
    """Return deduplicated (label, key) tuples for a provider family without ever logging values."""
    spec = PROVIDERS[family]
    env = os.environ if environ is None else environ
    entries: list[tuple[tuple[int, int, int, str], str, str]] = []
    for name, value in env.items():
        upper = name.upper()
        if upper in spec.single_envs:
            entries.append(((0, spec.single_envs.index(upper), 0, name), upper, value))
        elif upper in spec.multi_envs:
            mi = spec.multi_envs.index(upper)
            for i, part in enumerate(_split_multi_keys(value), 1):
                entries.append(((1, mi, i, name), f"{upper}[{i}]", part))
        else:
            for pi, prefix in enumerate(spec.prefixes):
                if upper.startswith(prefix) and re.fullmatch(r"[1-9]\d{0,5}", upper[len(prefix):]):
                    entries.append(((2, pi, int(upper[len(prefix):]), name), upper, value))
                    break
    ordered: list[tuple[str, str]] = []
    seen: set[str] = set()
    for _, label, raw in sorted(entries, key=lambda e: e[0]):
        key = str(raw or "").strip()
        if len(key) >= 2 and key[0] == key[-1] and key[0] in "'\"":
            key = key[1:-1].strip()
        if not key or key in seen:
            continue
        if any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in key):
            if label not in _skipped_key_labels:
                _skipped_key_labels.add(label)
                logger.warning("Ignoring %s: the value contains whitespace or control characters", label)
            continue
        seen.add(key)
        ordered.append((label, key))
    return ordered


def _paid_flag(environ: Optional[dict[str, str]] = None) -> str:
    env = os.environ if environ is None else environ
    return str(env.get("SRIT_ALLOW_PAID_PROVIDERS") or "").strip().lower()


def paid_allowed(environ: Optional[dict[str, str]] = None) -> bool:
    return _paid_flag(environ) in ("1", "true", "yes")


def free_only(environ: Optional[dict[str, str]] = None) -> bool:
    """True when the operator set the flag to anything other than an explicit opt-in."""
    return bool(_paid_flag(environ)) and not paid_allowed(environ)


def free_openrouter(environ: Optional[dict[str, str]] = None) -> bool:
    """Whether OpenRouter runs in verified free mode."""
    env = os.environ if environ is None else environ
    if free_only(env):
        return True
    chosen = openrouter_free.configured(env)
    return not paid_allowed(env) and bool(chosen) and all(m.lower().endswith(":free") for m in chosen)


# Host suffixes of known paid inference services. Subdomains match.
PAID_HOSTS: tuple[str, ...] = (
    "openai.com", "openai.azure.com", "cognitiveservices.azure.com", "services.ai.azure.com",
    "inference.ai.azure.com", "models.ai.azure.com", "models.github.ai",
    "anthropic.com", "x.ai", "deepseek.com", "mistral.ai", "openrouter.ai",
    "together.xyz", "together.ai", "fireworks.ai", "perplexity.ai", "cohere.ai", "cohere.com",
    "deepinfra.com", "replicate.com", "novita.ai", "moonshot.ai", "moonshot.cn", "dashscope.aliyuncs.com",
    "dashscope-intl.aliyuncs.com", "hyperbolic.xyz", "nebius.com", "studio.nebius.ai", "baseten.co",
    "router.huggingface.co",
    "api-inference.huggingface.co", "endpoints.huggingface.cloud", "gateway.ai.cloudflare.com",
    "ai-gateway.vercel.sh", "aihubmix.com", "api.poe.com",
)
_PAID_HOST_RE = re.compile(
    r"(?:^|[.-])(?:aiplatform|prediction\.vertexai|bedrock|bedrock-runtime|bedrock-mantle|"
    r"bedrock-agent-runtime|sagemaker)(?:[.-]|$)")
# Vertex-style resource paths, which also catch a proxy that forwards them unchanged.
_VERTEX_PATH_RE = re.compile(r"/publishers/|/projects/[^/]+/locations/|aiplatform")
_FREE_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
_FREE_OPENROUTER_FIELDS = frozenset({"model", "messages", "response_format", "provider", "max_tokens",
                                     "temperature", "reasoning"})
_FREE_OPENROUTER_ROUTING = frozenset({"require_parameters", "allow_fallbacks", "max_price"})


def _normal_host(host: str) -> str:
    host = unquote(unquote(host)).strip().lower()
    host = host.translate(str.maketrans("\u3002\uff0e\uff61", "...")).strip(".")
    try:
        return host.encode("idna").decode("ascii").lower().strip(".")
    except UnicodeError:
        return host


def _paid_host(host: str) -> bool:
    host = _normal_host(host)
    if not host:
        return False
    return bool(_PAID_HOST_RE.search(host)) or any(host == h or host.endswith("." + h) for h in PAID_HOSTS)


def _paid_url(url: str) -> bool:
    """True when a destination is a known paid host, or is too ambiguous to judge."""
    text = str(url).strip()
    if "\\" in text or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return True
    try:
        parsed = httpx.URL(text)
        split = urlsplit(text)
        hosts = {parsed.host, parsed.raw_host.decode("ascii", "replace"), split.hostname or ""}
    except (httpx.InvalidURL, ValueError, TypeError, UnicodeError):
        return True
    if "://" in text and not parsed.host:
        return True
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        return True
    if any(_paid_host(h) for h in hosts):
        return True
    return bool(_VERTEX_PATH_RE.search(unquote(unquote(split.path)).lower()))


def _vertex(url: Optional[str], gateway: str) -> bool:
    if "vertex" in str(gateway or "").lower():
        return True
    text = unquote(unquote(str(url or ""))).lower()
    return bool(re.search(r"aiplatform|vertexai|/publishers/|/projects/[^/]+/locations/", text))


def _zero_priced(body: Any) -> bool:
    """Whether a request body has the exact shape of a verified free OpenRouter call."""
    if not isinstance(body, dict) or not set(body) <= _FREE_OPENROUTER_FIELDS:
        return False
    routing = body.get("provider")
    if not openrouter_free.free_id(body.get("model")) or not isinstance(routing, dict) \
            or not set(routing) <= _FREE_OPENROUTER_ROUTING:
        return False
    cap = routing.get("max_price")
    return isinstance(cap, dict) and {"prompt", "completion", "request", "image"} <= set(cap) and all(
        type(v) in (int, float) and v == 0 for v in cap.values())


def route_allowed(name: str, url: Optional[str] = None, *, gateway: str = "", free_body: Any = None,
                  environ: Optional[dict[str, str]] = None) -> bool:
    """Central decision on whether one inference request may leave this server.

    `name` is the provider, `url` the destination, `gateway` a Gemini gateway label. `free_body`
    is supplied only by the verified free OpenRouter transport.
    """
    if not free_only(environ):
        return paid_allowed(environ) or not _vertex(url, gateway)
    name = str(name or "").strip().lower()
    if free_body is not None:
        return name == "openrouter" and url == _FREE_OPENROUTER_URL and _zero_priced(free_body)
    spec = PROVIDERS.get(name)
    if spec is None or spec.paid or name == "openrouter":
        return False
    if "vertex" in str(gateway or "").lower():
        return False
    return url is None or not _paid_url(url)


def require_authorized(name: str, url: Optional[str] = None, *, gateway: str = "", free_body: Any = None) -> None:
    """Last check before a request leaves for a paid provider."""
    if not route_allowed(name, url, gateway=gateway, free_body=free_body):
        from portal.ai_provider import AIProviderError

        raise AIProviderError("Paid AI providers are disabled on this server. Your saved work is preserved.",
                              "AI_PERMISSION", 503)


def authorized_gateways(gateways) -> list:
    """The Gemini gateways that may be used now. Raises when every offered gateway is refused."""
    allowed = [g for g in gateways if route_allowed("gemini", g[1], gateway=g[0])]
    if gateways and not allowed:
        require_authorized("gemini", gateways[0][1], gateway=gateways[0][0])
    return allowed


def no_redirects(client: Any) -> dict[str, bool]:
    """Keep a checked request from being redirected to an unchecked host."""
    if not paid_allowed() and getattr(client, "follow_redirects", False) is True:
        return {"follow_redirects": False}
    return {}


def _configured_url(spec: ProviderSpec, env) -> str:
    return str(env.get(spec.url_env) or "").strip() or spec.default_url


def select_model(spec: ProviderSpec, *, environ: Optional[dict[str, str]] = None, want_tier: Optional[str] = None) -> str:
    env = os.environ if environ is None else environ
    tier = want_tier if want_tier is not None else model_tiers.tier()
    if spec.name == "openrouter" and free_openrouter(env):
        return openrouter_free.ROUTER.selected(tier)
    if tier == model_tiers.LIGHT and not model_tiers.strict():
        for var in spec.light_model_envs:
            val = str(env.get(var) or "").strip()
            if val:
                return val
        return spec.light_model
    for var in spec.model_envs:
        val = str(env.get(var) or "").strip()
        if val:
            return val
    return spec.capable_model


def is_paid_model(spec: ProviderSpec, model: Optional[str] = None) -> bool:
    if not spec.paid:
        return False
    chosen = (model or select_model(spec)).strip().lower()
    if spec.name == "openrouter" and chosen.endswith(":free"):
        return False
    return True


def is_authorized(spec: ProviderSpec, *, explicit: bool = False, environ: Optional[dict[str, str]] = None) -> bool:
    """Return True if a provider may be called under current paid-provider policy."""
    env = os.environ if environ is None else environ
    if spec.name == "openrouter" and free_openrouter(env):
        return openrouter_free.allowed_config(env)
    if free_only(env):
        return route_allowed(spec.name, _configured_url(spec, env), environ=env)
    if not route_allowed(spec.name, _configured_url(spec, env), environ=env):
        return False
    model = select_model(spec, environ=env)
    if not is_paid_model(spec, model):
        return True
    if explicit:
        return True
    flag = str(env.get("SRIT_ALLOW_PAID_PROVIDERS") or "").strip().lower()
    if flag in ("1", "true", "yes"):
        return True
    if flag in ("0", "false", "no"):
        return False
    # Preserve existing OpenAI backup failover contract when unset.
    return bool(spec.legacy_auto_fallback)


class ProviderBudget:
    """Process-local optional call and token budget guard."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.calls = 0
        self.tokens = 0

    def reset(self) -> None:
        with self._lock:
            self.calls = 0
            self.tokens = 0

    def _limit(self, env_name: str) -> Optional[int]:
        raw = os.getenv(env_name, "").strip()
        if not raw:
            return None
        try:
            val = int(raw)
            return val if val >= 0 else None
        except ValueError:
            return None

    def check_before_call(self) -> None:
        from portal.ai_provider import AIProviderError

        attempt_ledger.require()
        max_calls = self._limit("SRIT_MAX_PROVIDER_CALLS")
        max_tokens = self._limit("SRIT_MAX_PROVIDER_TOKENS")
        with self._lock:
            if max_calls is not None and self.calls >= max_calls:
                raise AIProviderError(
                    f"Provider call budget reached ({self.calls}/{max_calls}). "
                    "Raise SRIT_MAX_PROVIDER_CALLS or resume after review.",
                    code="AI_BUDGET_EXCEEDED",
                    status_code=429,
                )
            if max_tokens is not None and self.tokens >= max_tokens:
                raise AIProviderError(
                    f"Provider token budget reached ({self.tokens}/{max_tokens}). "
                    "Raise SRIT_MAX_PROVIDER_TOKENS or resume after review.",
                    code="AI_BUDGET_EXCEEDED",
                    status_code=429,
                )

    def record(self, tokens: int = 0) -> None:
        with self._lock:
            self.calls += 1
            if tokens > 0:
                self.tokens += int(tokens)

    def remaining(self) -> dict[str, Optional[int]]:
        max_calls = self._limit("SRIT_MAX_PROVIDER_CALLS")
        max_tokens = self._limit("SRIT_MAX_PROVIDER_TOKENS")
        physical = attempt_ledger.remaining()
        with self._lock:
            left = None if max_calls is None else max(0, max_calls - self.calls)
            if physical is not None:
                left = physical if left is None else min(left, physical)
            return {
                "callsUsed": self.calls,
                "callsRemaining": left,
                "tokensUsed": self.tokens,
                "tokensRemaining": None if max_tokens is None else max(0, max_tokens - self.tokens),
            }


BUDGET = ProviderBudget()


def _retry_after_seconds(resp: httpx.Response, default: float = 30.0) -> float:
    raw = str(resp.headers.get("Retry-After") or "").strip()
    if raw and re.fullmatch(r"\d+(?:\.\d+)?", raw):
        return max(1.0, min(300.0, float(raw)))
    return default


def _extract_tokens_usage(data: Any) -> int:
    if not isinstance(data, dict):
        return 0
    usage = data.get("usage")
    if not isinstance(usage, dict):
        return 0
    total = usage.get("total_tokens")
    if isinstance(total, int) and total >= 0:
        return total
    inp = usage.get("input_tokens") or usage.get("prompt_tokens") or 0
    out = usage.get("output_tokens") or usage.get("completion_tokens") or 0
    if isinstance(inp, int) and isinstance(out, int):
        return max(0, inp + out)
    return 0


class ProviderAdapter:
    """Common async adapter interface for structured JSON completions."""

    def __init__(self, spec: ProviderSpec) -> None:
        self.spec = spec
        self._key_cooldowns: dict[str, float] = {}
        self._held: dict[str, int] = {}
        self._rr_idx = 0

    def endpoint(self, environ: Optional[dict[str, str]] = None) -> str:
        env = os.environ if environ is None else environ
        return _configured_url(self.spec, env)

    def ordered_keys(self, environ: Optional[dict[str, str]] = None) -> list[str]:
        """Keys that may be used now. Keys in cooldown are left out."""
        keys = [k for _, k in discover_keys(self.spec.name, environ=environ)]
        if len(keys) > 1:
            start = self._rr_idx % len(keys)
            self._rr_idx = (self._rr_idx + 1) % len(keys)
            keys = keys[start:] + keys[:start]
        return [k for k in keys if not self.cooling(k)]

    def cooling(self, key: str) -> bool:
        return self._key_cooldowns.get(key, 0.0) > time.monotonic()

    def cooldown(self, key: str, seconds: float, status: int = 429) -> None:
        self._key_cooldowns[key] = max(self._key_cooldowns.get(key, 0.0), time.monotonic() + seconds)
        self._held[key] = status

    def clear_cooldowns(self) -> None:
        self._key_cooldowns.clear()
        self._held.clear()

    def build_request(
        self, system_prompt: str, user_prompt: str, model: str, api_key: str, *, json_mode: bool = True
    ) -> tuple[dict[str, str], dict[str, Any]]:
        raise NotImplementedError

    def extract_text(self, data: dict[str, Any]) -> str:
        raise NotImplementedError

    async def complete_json(
        self,
        client: httpx.AsyncClient,
        system_prompt: str,
        user_prompt: str,
        *,
        total_budget: float = 60.0,
        retry_rounds: int = 2,
    ) -> tuple[Optional[httpx.Response], str, str]:
        """Issue a budgeted, circuit-broken, key-rotated completion request.

        Returns (response_or_none, used_model, used_key).
        """
        from portal.reliability import provider_gate

        url = self.endpoint()
        require_authorized(self.spec.name, url)
        keys = self.ordered_keys()
        if not keys:
            held = [k for _, k in discover_keys(self.spec.name)]
            if held:  # Every key is cooling down, so answer as the provider last did.
                status = 429 if any(self._held.get(k) == 429 for k in held) else self._held.get(held[0], 429)
                return httpx.Response(status, json={"error": {"message": "Cooldown in effect"}}), \
                    select_model(self.spec), ""
            return None, select_model(self.spec), ""
        model = select_model(self.spec)
        gate = provider_gate(self.spec.name)
        deadline = time.monotonic() + max(5.0, float(total_budget))
        last_resp: Optional[httpx.Response] = None
        last_key = ""

        for _round in range(max(1, retry_rounds)):
            for api_key in keys:
                if time.monotonic() >= deadline:
                    return last_resp, model, last_key
                if self.cooling(api_key):
                    continue
                BUDGET.check_before_call()
                headers, payload = self.build_request(
                    system_prompt, user_prompt, model, api_key, json_mode=self.spec.supports_json_mode
                )
                last_key = api_key
                try:
                    async with gate.slot():
                        require_authorized(self.spec.name, url)
                        if self.cooling(api_key):
                            continue
                        resp = await job_metrics.measure(
                            lambda: client.post(url, headers=headers, json=payload, **no_redirects(client)),
                            provider=self.spec.name)
                except httpx.HTTPError:
                    continue
                last_resp = resp
                if resp.status_code == 200:
                    try:
                        tokens = _extract_tokens_usage(resp.json())
                    except ValueError:
                        tokens = 0
                    BUDGET.record(tokens)
                    return resp, model, api_key
                if resp.status_code in (401, 403):
                    self.cooldown(api_key, 3600.0, resp.status_code)
                    continue
                if resp.status_code == 429:
                    self.cooldown(api_key, _retry_after_seconds(resp, 45.0))
                    continue
                if resp.status_code == 404:
                    return resp, model, api_key
                if resp.status_code >= 500:
                    continue
                return resp, model, api_key
        return last_resp, model, last_key


class OpenAICompatibleAdapter(ProviderAdapter):
    def build_request(
        self, system_prompt: str, user_prompt: str, model: str, api_key: str, *, json_mode: bool = True
    ) -> tuple[dict[str, str], dict[str, Any]]:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            **self.spec.extra_headers,
        }
        if self.spec.name == "openrouter":
            referer = os.getenv("OPENROUTER_SITE_URL", "").strip()
            title = os.getenv("OPENROUTER_APP_TITLE", "SRIT Academic Portal").strip()
            if referer:
                headers["HTTP-Referer"] = referer
            if title:
                headers["X-Title"] = title
        payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode and self.spec.supports_json_mode:
            payload["response_format"] = {"type": "json_object"}
        return headers, payload

    def extract_text(self, data: dict[str, Any]) -> str:
        choice = data["choices"][0]
        if choice.get("finish_reason") not in (None, "stop"):
            raise ValueError("Incomplete completion")
        content = choice["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Empty completion")
        return content


class OpenRouterAdapter(OpenAICompatibleAdapter):
    async def complete_json(self, client, system_prompt, user_prompt, *, total_budget=60.0, retry_rounds=2):
        if not free_openrouter():
            return await super().complete_json(client, system_prompt, user_prompt,
                                               total_budget=total_budget, retry_rounds=retry_rounds)
        import json

        out = await openrouter_free.ROUTER.generate(client, system_prompt, user_prompt, total_budget,
                                                    max_attempts=min(openrouter_free.MAX_ATTEMPTS, max(1, retry_rounds)))
        if out.answer is not None:
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
                "content": json.dumps(out.answer, ensure_ascii=False)}}]}), out.model, ""
        if out.failure in ("timeout", "network", "busy"):
            return None, out.model, ""
        return httpx.Response(out.error().status_code if out.failure != "credential" else 401,
                              json={"error": {"message": out.reason}}), out.model, ""


class AnthropicAdapter(ProviderAdapter):
    def build_request(
        self, system_prompt: str, user_prompt: str, model: str, api_key: str, *, json_mode: bool = True
    ) -> tuple[dict[str, str], dict[str, Any]]:
        headers = {
            "x-api-key": api_key,
            "anthropic-version": os.getenv("ANTHROPIC_VERSION", "2023-06-01").strip(),
            "Content-Type": "application/json",
        }
        max_tokens = 4096
        try:
            max_tokens = max(256, min(16384, int(os.getenv("ANTHROPIC_MAX_TOKENS", "4096"))))
        except ValueError:
            pass
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        return headers, payload

    def extract_text(self, data: dict[str, Any]) -> str:
        stop_reason = data.get("stop_reason")
        if stop_reason not in (None, "end_turn", "stop_sequence"):
            raise ValueError("Incomplete completion")
        blocks = data.get("content")
        if not isinstance(blocks, list):
            raise ValueError("Missing content blocks")
        texts = [b.get("text") or "" for b in blocks if isinstance(b, dict) and b.get("type") == "text"]
        if not all(isinstance(t, str) for t in texts):
            raise ValueError("Non-text content block")
        joined = "".join(texts).strip()
        if not joined:
            raise ValueError("Empty completion")
        return joined


ADAPTERS: dict[str, ProviderAdapter] = {
    name: (
        AnthropicAdapter(spec)
        if spec.protocol == "anthropic"
        else OpenRouterAdapter(spec)
        if name == "openrouter"
        else OpenAICompatibleAdapter(spec)
        if spec.protocol == "openai_compatible"
        else ProviderAdapter(spec)
    )
    for name, spec in PROVIDERS.items()
}


# Providers with an implemented grounded web search path. Others serve generation only.
SEARCH_PROVIDERS = frozenset({"gemini", "openai"})


def supports(provider: str, capability: str) -> bool:
    if capability == "search":
        return provider in SEARCH_PROVIDERS and route_allowed(provider, _configured_url(PROVIDERS[provider], os.environ))
    return capability == "generation" and provider in PROVIDERS


def configured_chain(environ: Optional[dict[str, str]] = None) -> list[str]:
    """Return ordered list of authorized configured provider IDs."""
    env = os.environ if environ is None else environ
    pref = str(env.get("AI_PROVIDER") or "auto").strip().lower()
    if pref and pref != "auto":
        if pref in PROVIDERS and discover_keys(pref, environ=env) and (
                not free_only(env) or is_authorized(PROVIDERS[pref], explicit=True, environ=env)):
            chain = [pref]
        else:
            return []
    else:
        chain = [
            name for name in DEFAULT_ORDER
            if discover_keys(name, environ=env) and is_authorized(PROVIDERS[name], explicit=False, environ=env)
        ]
    extra_raw = str(env.get("AI_FALLBACK_PROVIDERS") or "").strip()
    if extra_raw:
        for tok in re.split(r"[,;\s]+", extra_raw.lower()):
            if (
                tok in PROVIDERS
                and tok not in chain
                and discover_keys(tok, environ=env)
                and is_authorized(PROVIDERS[tok], explicit=False, environ=env)
            ):
                chain.append(tok)
    return chain


def provider_readiness_summary(*, include_var_names: bool = False, environ: Optional[dict[str, str]] = None) -> dict[str, Any]:
    """Safe provider readiness report exposing counts and authorization status — never key values."""
    env = os.environ if environ is None else environ
    out: dict[str, Any] = {}
    for name in DEFAULT_ORDER:
        spec = PROVIDERS[name]
        found = discover_keys(name, environ=env)
        model = select_model(spec, environ=env)
        paid = is_paid_model(spec, model)
        item: dict[str, Any] = {
            "displayName": spec.display_name,
            "protocol": spec.protocol,
            "adapterImplemented": True,
            "keyCount": len(found),
            "capableModel": select_model(spec, environ=env, want_tier=model_tiers.CAPABLE),
            "lightModel": select_model(spec, environ=env, want_tier=model_tiers.LIGHT),
            "paid": paid,
            "authorized": is_authorized(spec, explicit=(str(env.get("AI_PROVIDER") or "").strip().lower() == name), environ=env),
        }
        if name == "openrouter" and free_openrouter(env):
            item["freeRouting"] = openrouter_free.ROUTER.diagnostics()
        if include_var_names:
            item["keyVarNames"] = [label for label, _ in found]
        out[name] = item
    return out
