"""Additional AI providers: Claude and any service with an OpenAI-compatible chat API.

Keys come only from server environment variables. A key is sent only to the provider it is named for,
to the provider its format identifies beyond doubt, or to the address configured beside it.
"""

import asyncio
import hashlib
import logging
import os
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

from . import model_tiers

logger = logging.getLogger("srit-portal.ai")


@dataclass(frozen=True)
class Spec:
    name: str
    env: tuple
    base: str
    prefer: tuple = ()
    fallback: str = ""
    style: str = "openai"


# Patterns pick a model from the provider's own list, so retired model names do not break the setup.
_OPEN = (r"deepseek-v\d", r"kimi-k\d", r"glm-\d", r"gpt-oss-120b", r"qwen\d", r"minimax-m\d", r"llama")
SPECS = (
    Spec("anthropic", ("ANTHROPIC", "CLAUDE"), "https://api.anthropic.com/v1", (r"sonnet", r"opus", r"haiku"),
         "claude-sonnet-4-5", "anthropic"),
    Spec("xai", ("XAI", "GROK"), "https://api.x.ai/v1", (r"^grok-\d", r"grok"), "grok-4"),
    Spec("groq", ("GROQ",), "https://api.groq.com/openai/v1",
         (r"gpt-oss-120b", r"llama-3\.3-70b", r"kimi", r"qwen", r"llama"), "llama-3.3-70b-versatile"),
    Spec("deepseek", ("DEEPSEEK",), "https://api.deepseek.com/v1", (r"deepseek-chat", r"deepseek(?!.*reasoner)", r"deepseek"),
         "deepseek-chat"),
    Spec("openrouter", ("OPENROUTER",), "https://openrouter.ai/api/v1", (r"^openrouter/auto$",), "openrouter/auto"),
    Spec("mistral", ("MISTRAL",), "https://api.mistral.ai/v1", (r"^mistral-(?:large|medium)-latest$", r"mistral"),
         "mistral-large-latest"),
    Spec("together", ("TOGETHER",), "https://api.together.xyz/v1", _OPEN,
         "meta-llama/Llama-3.3-70B-Instruct-Turbo"),
    Spec("cerebras", ("CEREBRAS",), "https://api.cerebras.ai/v1", (r"gpt-oss", r"qwen", r"llama"), "gpt-oss-120b"),
    Spec("fireworks", ("FIREWORKS",), "https://api.fireworks.ai/inference/v1", _OPEN,
         "accounts/fireworks/models/llama-v3p3-70b-instruct"),
    Spec("perplexity", ("PERPLEXITY",), "https://api.perplexity.ai", (r"^sonar-pro$", r"sonar"), "sonar"),
    Spec("nvidia", ("NVIDIA",), "https://integrate.api.nvidia.com/v1", _OPEN,
         "moonshotai/kimi-k3.1-pro"),
    Spec("sambanova", ("SAMBANOVA",), "https://api.sambanova.ai/v1", _OPEN, "gpt-oss-120b"),
    Spec("moonshot", ("MOONSHOT", "KIMI"), "https://api.moonshot.ai/v1", (r"kimi", r"moonshot"),
         "kimi-k2-turbo-preview"),
    Spec("cohere", ("COHERE",), "https://api.cohere.ai/compatibility/v1", (r"^command-a", r"command"),
         "command-a-03-2025"),
    Spec("huggingface", ("HUGGINGFACE",), "https://router.huggingface.co/v1",
_OPEN,
         "openai/gpt-oss-120b"),
)
BY_NAME = {s.name: s for s in SPECS}
ALIASES = {e.lower(): s.name for s in SPECS for e in s.env}
ALIASES.update({"google": "gemini", "claude": "anthropic", "grok": "xai"})

# Only formats that belong to one provider. A bare "sk-" is shared by several.
_FORMATS = (
    ("anthropic", re.compile(r"sk-ant-")),
    ("openrouter", re.compile(r"sk-or-")),
    ("xai", re.compile(r"xai-")),
    ("groq", re.compile(r"gsk_")),
    ("cerebras", re.compile(r"csk-")),
    ("perplexity", re.compile(r"pplx-")),
    ("nvidia", re.compile(r"nvapi-")),
    ("fireworks", re.compile(r"fw_")),
    ("together", re.compile(r"tgp_")),
    ("gemini", re.compile(r"AIza|AQ\.")),
    ("openai", re.compile(r"sk-(?:proj|svcacct)-")),
)
SECRET_PATTERN = r"(?:xai-|gsk_|csk-|pplx-|nvapi-|tgp_v1_)"

_GENERIC = "AI"
_BUILTIN_CUSTOM = ("CUSTOM_AI", "LLM", "AI", "AP")
# Other names are picked up on their own only when they clearly describe an AI service.
_LOOKS_AI = re.compile(r"(?:^|_)(?:AI|LLM|GPT|GENAI|INFERENCE|OLLAMA|VLLM|LMSTUDIO|LITELLM|CHATBOT)(?:_|$)")
_NOT_AI = re.compile(r"(?:^|_)(?:STRIPE|RAZORPAY|TWILIO|SENDGRID|RESEND|GITHUB|GITLAB|SLACK|AWS|S3|SUPABASE|"
                     r"FIREBASE|MAPS?|ECAP|PORTAL|ADMIN|PAYMENTS?|SMS|MAIL|EMAIL|AUTH|DATABASE|DB|REDIS|STORAGE|"
                     r"CLOUDINARY|SENTRY|RENDER|VERCEL|CLOUDFLARE|NOTION|TELEGRAM|DISCORD|SEARCH|TAVILY|SERP|"
                     r"SERPER|BRAVE|EXA|PINECONE|ELEVENLABS|DEEPGRAM)(?:_|$)")
_warned = set()


def identify(key):
    return next((name for name, pattern in _FORMATS if pattern.match(key)), "")


def _warn(label, why):
    if (label, why) not in _warned:
        _warned.add((label, why))
        logger.warning("Ignoring %s: %s", label, why)


def _env(environ=None):
    return {k.upper(): str(v or "").strip() for k, v in (os.environ if environ is None else environ).items()}


def _clean(raw):
    key = str(raw or "").strip()
    if len(key) >= 2 and key[0] == key[-1] and key[0] in "'\"":
        key = key[1:-1].strip()
    return key


def _keys(env, prefix, short=False):
    """(label, key) from PREFIX_API_KEY, PREFIX_API_KEYS and PREFIX_API_KEY_<n>."""
    stems = [f"{prefix}_API_KEY"] + ([f"{prefix}_KEY"] if short else [])
    found = []
    for stem in stems:
        found.append(((0, 0), stem, env.get(stem, "")))
        found += [((1, i), f"{stem}S[{i}]", part)
                  for i, part in enumerate(re.split(r"[,;\n]+", env.get(stem + "S", "")), 1)]
        for name, value in env.items():
            m = re.fullmatch(re.escape(stem) + r"_([1-9]\d{0,5})", name)
            if m:
                found.append(((2, int(m[1])), name, value))
    out, seen = [], set()
    for _, label, raw in sorted(found, key=lambda f: f[0]):
        key = _clean(raw)
        if not key or key in seen:
            continue
        if any(c.isspace() or ord(c) < 33 or ord(c) > 126 for c in key):
            _warn(label, "the value contains whitespace or unsupported characters")
            continue
        if re.match(r"https?://", key, re.I):
            _warn(label, f"the value is an address; put it in {prefix}_BASE_URL")
            continue
        seen.add(key)
        out.append((label, key))
    return out


def endpoint(raw):
    """The API root for a configured address, or "" when it is unsafe or malformed."""
    raw = _clean(raw).rstrip("/")
    try:
        u = urlparse(raw)
        host = (u.hostname or "").lower()
    except ValueError:
        return ""
    local = host in ("localhost", "127.0.0.1", "::1")
    if not host or u.username or u.password or u.query or u.fragment:
        return ""
    if u.scheme != "https" and not (u.scheme == "http" and local):
        return ""
    return re.sub(r"/(?:chat/completions|messages|models)$", "", raw)


def _base_of(env, prefix):
    return env.get(f"{prefix}_BASE_URL") or env.get(f"{prefix}_API_BASE") or env.get(f"{prefix}_API_URL") or ""


def _custom_prefixes(env):
    listed = [p.strip().upper() for p in env.get("AI_CUSTOM_PROVIDERS", "").split(",") if p.strip()]
    known = set(ALIASES) | {"gemini", "google", "openai", "auto"}
    out = []
    for name, value in env.items():
        m = re.fullmatch(r"([A-Z][A-Z0-9_]{0,40}?)_(?:BASE_URL|API_BASE|API_URL)", name)
        if not m or not value or m[1].lower() in known or m[1] in out:
            continue
        prefix = m[1]
        path = urlparse(_clean(value) if endpoint(value) else "").path.lower().rstrip("/")
        styled = bool(re.search(r"(?:/v\d+(?:beta\d*)?|/chat/completions|/openai)$", path))
        likely = _LOOKS_AI.search(prefix) or re.search(r"/chat/completions$|/openai(?:/|$)", path)
        if prefix in listed or prefix in _BUILTIN_CUSTOM or (styled and likely and not _NOT_AI.search(prefix)):
            out.append(prefix)
    return sorted(out)


def is_key_variable(name, environ=None):
    upper = name.upper()
    m = re.fullmatch(r"(.+?)_(API_)?KEY(?:S|_[1-9]\d{0,5})?", upper)
    if not m:
        return False
    prefix = m[1]
    if m[2] and (prefix == _GENERIC or prefix.lower() in ALIASES and ALIASES[prefix.lower()] in BY_NAME
                 or prefix in _BUILTIN_CUSTOM):
        return True
    source = os.environ if environ is None else environ
    if not any(k.upper().startswith(prefix + "_") and k.upper().endswith(("_BASE_URL", "_API_BASE", "_API_URL"))
               for k in source):
        return False
    return prefix in _custom_prefixes(_env(environ))


@dataclass
class Provider:
    name: str
    base: str
    keys: list = field(default_factory=list, repr=False)
    models: tuple = ()
    light: tuple = ()
    spec: Spec = None
    max_tokens: int = 0


def _list(value):
    return tuple(v.strip() for v in str(value or "").split(",") if v.strip())


def _int(value):
    return int(value) if str(value).isdigit() else 0


def rerouted(family, environ=None, env=None):
    """Keys filed under Gemini or OpenAI whose format shows they belong to another provider."""
    env = _env(environ) if env is None else env
    if env.get(f"{family.upper()}_BASE_URL"):
        return {}
    from .ai_provider import provider_key_sources

    return {key: (label, other) for label, key in provider_key_sources(family, environ)
            if (other := identify(key)) and other != family}


def _routed(env, environ):
    """target -> keys from AI_API_KEY(S), or misfiled under Gemini or OpenAI, that belong to it."""
    out = {}
    if not _base_of(env, _GENERIC):
        for label, key in _keys(env, _GENERIC):
            target = identify(key)
            if target:
                out.setdefault(target, []).append((label, key))
            else:
                _warn(label, "its provider cannot be told from the key; use <PROVIDER>_API_KEY or set AI_BASE_URL")
    for family in ("gemini", "openai"):
        for key, (label, target) in rerouted(family, environ, env).items():
            out.setdefault(target, []).append((label, key))
    return out


def discover(environ=None):
    """Configured additional providers, in default order."""
    env = _env(environ)
    routed = _routed(env, environ)
    found = []
    for spec in SPECS:
        keys = [k for p in spec.env for k in _keys(env, p)] + routed.get(spec.name, [])
        keys = list({k: (label, k) for label, k in reversed(keys)}.values())[::-1]
        if not keys:
            continue
        setting = lambda suffix: next((env[f"{p}_{suffix}"] for p in spec.env if env.get(f"{p}_{suffix}")), "")
        custom = next((_base_of(env, p) for p in spec.env if _base_of(env, p)), "")
        base = endpoint(custom) if custom else spec.base
        if not base:
            _warn(f"{spec.env[0]}_BASE_URL", "use an https address without credentials or a query")
            continue
        found.append(Provider(spec.name, base, keys, _list(setting("MODEL")), _list(setting("LIGHT_MODEL")), spec,
                              _int(setting("MAX_TOKENS"))))
    for prefix in _custom_prefixes(env):
        keys = _keys(env, prefix, short=True)
        if not keys:
            continue
        base = endpoint(_base_of(env, prefix))
        if not base:
            _warn(f"{prefix}_BASE_URL", "use an https address without credentials or a query")
            continue
        name = prefix.lower()
        found.append(Provider(name, base, keys, _list(env.get(f"{prefix}_MODEL")),
                              _list(env.get(f"{prefix}_LIGHT_MODEL")), Spec(name, (prefix,), base),
                              _int(env.get(f"{prefix}_MAX_TOKENS"))))
    return found


def canonical(name):
    name = name.strip().lower()
    return ALIASES.get(name, name)


# ------------------------------------------------------------------ calls

_models = {}      # (provider, base) -> (expires, [ids])
_cooldown = {}    # fingerprint -> ready time
_refused = set()  # fingerprints of keys the provider rejected
_dropped = {}     # (base, model) -> optional fields the model rejected
_last = {}        # provider -> model that last answered
_turn = 0
_TRANSIENT = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}
_NOT_CHAT = re.compile(r"embed|whisper|tts|audio|speech|transcri|image|vision-only|imagen|dall|moderation|guard|"
                       r"rerank|ocr|video|realtime|veo|sora|search|compound|codex|coder|code|multi-agent|reward|"
                       r"safety|parse|clip|diffusion|flux|allam|orpheus|playai|math|vision|detector|retriever|"
                       r"translat|decision|decider|calibration", re.I)
_SMALL = re.compile(r"(?:^|[-_./:])(?:lite|nano|mini|tiny|small|haiku|instant|e?\d(?:\.\d+)?b)(?:$|[-_.:])", re.I)
_JSON_RULE = "\n\nReply with one valid JSON object only, without commentary or code fences."


def reset():
    for store in (_models, _cooldown, _dropped, _last):
        store.clear()
    _refused.clear()


def _fp(key):
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def _headers(p, key):
    if p.spec.style == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _version(model):
    # Parameter counts and release dates are not versions.
    name = re.sub(r"(?<![a-z])[ae]?\d+(?:\.\d+)?[bmk](?![a-z])|\d+x\d+|\d{3,}", "", model.split("/")[-1].lower())
    return [int(n) for n in re.findall(r"\d+", name)[:2]]


def choose(spec, ids):
    """Up to three chat models from a provider's list."""
    chat = [i for i in ids if not _NOT_CHAT.search(i)]
    ranked = []
    for pattern in spec.prefer:
        hits = [i for i in chat if re.search(pattern, i, re.I) and i not in ranked]
        if spec.style != "anthropic":  # Anthropic already lists the newest first.
            hits.sort(key=lambda i: (not _SMALL.search(i), _version(i), -len(i)), reverse=True)
        ranked += hits[:1] if spec.prefer is _OPEN else hits
    if not ranked and not spec.prefer:
        ranked = sorted(chat, key=lambda i: bool(_SMALL.search(i)))
    return (ranked or ([spec.fallback] if spec.fallback else []))[:3]


async def _available(client, p, keys):
    slot = (p.name, p.base)
    hit = _models.get(slot)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    ids = []
    for key in [] if p.name in ("openrouter", "perplexity") else keys[:3]:
        try:
            r = await client.get(f"{p.base}/models", headers=_headers(p, key), timeout=8.0)
            if r.status_code in (401, 403):
                continue
            if r.status_code == 200:
                data = r.json()
                rows = data.get("data") or data.get("models") if isinstance(data, dict) else data
                ids = [str(x.get("id") or x.get("name")) for x in rows or []
                       if isinstance(x, dict) and (x.get("id") or x.get("name"))
                       and not re.search(r"embed|image|audio|rerank|moderation|transcri", str(x.get("type") or ""))]
        except (httpx.HTTPError, ValueError, TypeError, AttributeError):
            pass
        break
    chosen = choose(p.spec, ids)
    if p.name == "openrouter":
        chosen.append("openrouter/free")  # Serves accounts without credit.
    _models[slot] = (time.monotonic() + (21600 if ids else 600), chosen)
    return chosen


def configured_model(p):
    return _last.get(p.name) or (p.models[0] if p.models else p.spec.fallback or "auto")


def ready(p):
    now = time.monotonic()
    return any(_cooldown.get(_fp(k), 0) <= now for _, k in p.keys)


async def _models_for(client, p, keys):
    tier = model_tiers.tier()
    models = list(p.light if tier == model_tiers.LIGHT and p.light else p.models) or await _available(client, p, keys)
    if tier == model_tiers.CAPABLE and model_tiers.strict() and not p.models:
        models = [m for m in models if not _SMALL.search(m)]
    return models


def _request(p, model, system, user):
    drop = _dropped.get((p.base, model), ())
    if p.spec.style == "anthropic":
        body = {"model": model, "max_tokens": p.max_tokens or 8192, "system": system + _JSON_RULE,
                "messages": [{"role": "user", "content": user}]}
        return f"{p.base}/messages", body
    body = {"model": model, "messages": [{"role": "system", "content": system + _JSON_RULE},
                                         {"role": "user", "content": user}]}
    if "response_format" not in drop:
        body["response_format"] = {"type": "json_object"}
    if "temperature" not in drop:
        body["temperature"] = 0.35
    if p.max_tokens:
        body["max_tokens"] = p.max_tokens
    return f"{p.base}/chat/completions", body


def _text(p, data):
    if p.spec.style == "anthropic":
        if data.get("stop_reason") not in (None, "end_turn", "stop_sequence"):
            raise ValueError("incomplete")
        text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
    else:
        choice = data["choices"][0]
        if choice.get("finish_reason") not in (None, "stop", "eos", "end_turn", "STOP"):
            raise ValueError("incomplete")
        text = choice["message"]["content"]
        if isinstance(text, list):
            text = "".join(str(b.get("text", "")) for b in text if isinstance(b, dict))
    if not isinstance(text, str):
        raise ValueError("empty")
    return re.sub(r"^\s*(?:<think>)?.*?</think>\s*", "", text, count=1, flags=re.S).strip() \
        if "</think>" in text and not text.lstrip().startswith("{") else text.strip()


def _pause(key, seconds):
    _cooldown[_fp(key)] = time.monotonic() + seconds


def _retry_after(r, default):
    try:
        return min(3600.0, max(1.0, float(r.headers.get("retry-after", default))))
    except ValueError:
        return default


def _error(kind):
    from .ai_provider import AIProviderError

    return {
        "rate": AIProviderError("AI provider rate limit reached. Your inputs are saved; please retry shortly.",
                                "AI_RATE_LIMIT", 429),
        "busy": AIProviderError("AI servers are momentarily busy. Your inputs are saved; please retry shortly.",
                                "AI_HIGH_DEMAND", 503),
        "timeout": AIProviderError("AI generation timed out. Your existing draft was preserved; please retry.",
                                   "AI_TIMEOUT", 504),
        "invalid": AIProviderError("The AI returned an incomplete section. Click Generate again to resume.",
                                   "AI_INVALID_SCHEMA", 502),
        "config": AIProviderError("The AI provider refused the request. Your saved work is preserved. "
                                  "Ask the portal administrator to check the AI key and model settings.",
                                  "AI_UPSTREAM_ERROR", 502),
    }[kind]


async def generate(client, p, system, user, budget):
    """One JSON object from this provider, or an AIProviderError."""
    from .reliability import provider_gate

    breaker = provider_gate(p.name).breaker
    if not breaker.acquire():
        raise _error("busy")
    try:
        result = await asyncio.wait_for(_attempts(client, p, system, user), max(0.1, budget))
        breaker.success()
        return result
    except asyncio.TimeoutError:
        breaker.failure()
        raise _error("timeout") from None
    except Exception as exc:
        if getattr(exc, "code", "") in ("AI_HIGH_DEMAND", "AI_TIMEOUT"):
            breaker.failure()
        raise
    finally:
        breaker.release()


async def _attempts(client, p, system, user):
    global _turn
    from .ai_provider import _metered_provider_call, _parse_llm_json_lenient
    from .privacy import sanitize

    user = sanitize(user)
    now = time.monotonic()
    start = _turn % len(p.keys)
    _turn += 1
    usable = [(l, k) for l, k in p.keys[start:] + p.keys[:start] if _cooldown.get(_fp(k), 0) <= now]
    if not usable:
        raise _error("config" if all(_fp(k) in _refused for _, k in p.keys) else "rate")
    models = await _models_for(client, p, [k for _, k in usable])
    if not models:
        logger.warning("No model found for AI provider %s; set %s_MODEL", p.name, p.spec.env[0])
        raise _error("config")
    failure, calls, invalid = "config", 0, 0
    for model in models:
        for label, key in usable[:4]:
            if _cooldown.get(_fp(key), 0) > time.monotonic():
                continue
            while calls < 6:
                calls += 1
                url, body = _request(p, model, system, user)
                began = time.monotonic()
                try:
                    r = await _metered_provider_call(
                        p.name, lambda: client.post(url, headers=_headers(p, key), json=body))
                except httpx.HTTPError as exc:
                    model_tiers.record(model, False, time.monotonic() - began)
                    failure = "timeout" if isinstance(exc, httpx.TimeoutException) else "busy"
                    logger.warning("%s request failed: %s", p.name, type(exc).__name__)
                    if calls >= 2:
                        raise _error(failure)
                    continue
                code = r.status_code
                parsed = None
                if code == 200:
                    try:
                        parsed = _parse_llm_json_lenient(_text(p, r.json()))
                    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
                        parsed = None
                ok = isinstance(parsed, dict) and bool(parsed)
                model_tiers.record(model, ok, time.monotonic() - began)
                if ok:
                    _last[p.name] = model
                    return parsed
                if code == 200:
                    failure, invalid = "invalid", invalid + 1
                    if invalid >= 2:
                        raise _error(failure)
                    if model == models[-1] and (label, key) == usable[:4][-1]:
                        continue
                    break
                # Upstream text can echo credentials, so only the status and label are logged.
                logger.warning("%s upstream HTTP %s (model=%s, key=%s)", p.name, code, model, label)
                if code in (400, 422) and ("response_format" in body or "temperature" in body):
                    detail = r.text[:2000].lower()
                    drop = _dropped.setdefault((p.base, model), set())
                    named = {f for f in ("response_format", "temperature") if f in body and f in detail}
                    if "json" in detail and "response_format" in body:
                        named.add("response_format")
                    drop |= named or {"response_format", "temperature"}
                    continue
                if code == 429:
                    failure = "rate"
                    _refused.discard(_fp(key))
                    _pause(key, _retry_after(r, 30.0))
                elif code in _TRANSIENT:
                    failure = "busy"
                    if calls >= 3:
                        raise _error(failure)
                elif code == 402 and model == "openrouter/auto" and not p.models:
                    failure = "config"
                    break
                elif code in (401, 402, 403):
                    failure = "config"
                    _refused.add(_fp(key))
                    _pause(key, 600.0)
                elif code in (404, 410):
                    _models.pop((p.name, p.base), None)
                    failure = "config"
                    break
                else:
                    failure = "config"
                    break
                break
            else:
                raise _error(failure)
            if calls >= 6:
                raise _error(failure)
    raise _error(failure)
