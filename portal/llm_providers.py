"""Any AI provider: Claude and every service with an OpenAI-compatible chat API.

Keys come only from server environment variables. One universal setting (AI_API_KEYS) takes keys from
any mix of providers. A key whose format names its provider goes straight there. Any other key in that
setting is checked against the well-known providers that issue keys of that shape.
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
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
    check: str = ""  # Authenticated GET used to test a key; "POST" tests with a one-token request.


# Patterns pick a model from the provider's own list, so retired model names do not break the setup.
_OPEN = (r"deepseek-v\d", r"kimi-k\d", r"glm-\d", r"gpt-oss-120b", r"qwen\d", r"minimax-m\d", r"llama")
_ANY = (r"claude.*sonnet", r"^gpt-\d", r"gemini.*pro", r"grok") + _OPEN
SPECS = (
    Spec("anthropic", ("ANTHROPIC", "CLAUDE"), "https://api.anthropic.com/v1", (r"sonnet", r"opus", r"haiku"),
         "claude-sonnet-4-5", "anthropic"),
    Spec("xai", ("XAI", "GROK", "X_AI"), "https://api.x.ai/v1", (r"^grok-\d", r"grok"), "grok-4"),
    Spec("groq", ("GROQ",), "https://api.groq.com/openai/v1",
         (r"gpt-oss-120b", r"llama-3\.3-70b", r"kimi", r"qwen", r"llama"), "llama-3.3-70b-versatile"),
    Spec("deepseek", ("DEEPSEEK",), "https://api.deepseek.com/v1", (r"deepseek-chat", r"deepseek(?!.*reasoner)", r"deepseek"),
         "deepseek-chat"),
    Spec("openrouter", ("OPENROUTER", "OPEN_ROUTER"), "https://openrouter.ai/api/v1", (r"^openrouter/auto$",),
         "openrouter/auto", check="https://openrouter.ai/api/v1/key"),
    Spec("mistral", ("MISTRAL", "MISTRALAI"), "https://api.mistral.ai/v1",
         (r"^mistral-(?:large|medium)-latest$", r"mistral"), "mistral-large-latest"),
    Spec("together", ("TOGETHER", "TOGETHERAI", "TOGETHER_AI"), "https://api.together.xyz/v1", _OPEN,
         "meta-llama/Llama-3.3-70B-Instruct-Turbo"),
    Spec("cerebras", ("CEREBRAS",), "https://api.cerebras.ai/v1", (r"gpt-oss", r"glm", r"qwen", r"llama"), "gpt-oss-120b"),
    Spec("fireworks", ("FIREWORKS", "FIREWORKS_AI"), "https://api.fireworks.ai/inference/v1", _OPEN,
         "accounts/fireworks/models/llama-v3p3-70b-instruct"),
    Spec("perplexity", ("PERPLEXITY", "PPLX"), "https://api.perplexity.ai", (r"^sonar-pro$", r"sonar"), "sonar",
         check="POST"),
    Spec("nvidia", ("NVIDIA", "NIM", "NVIDIA_NIM"), "https://integrate.api.nvidia.com/v1", _OPEN,
         "moonshotai/kimi-k3.1-pro", check="POST"),
    Spec("sambanova", ("SAMBANOVA",), "https://api.sambanova.ai/v1", _OPEN, "gpt-oss-120b", check="POST"),
    Spec("moonshot", ("MOONSHOT", "KIMI", "MOONSHOTAI"), "https://api.moonshot.ai/v1", (r"kimi", r"moonshot"),
         "kimi-k2-turbo-preview"),
    Spec("cohere", ("COHERE",), "https://api.cohere.ai/compatibility/v1", (r"^command-a", r"command"),
         "command-a-03-2025", check="https://api.cohere.com/v1/models"),
    Spec("huggingface", ("HUGGINGFACE", "HUGGING_FACE", "HF"), "https://router.huggingface.co/v1", _OPEN,
         "openai/gpt-oss-120b", check="https://huggingface.co/api/whoami-v2"),
    Spec("qwen", ("DASHSCOPE", "QWEN", "ALIBABA"), "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
         (r"^qwen-plus$", r"^qwen.*max", r"qwen"), "qwen-plus"),
    Spec("zai", ("ZAI", "Z_AI", "GLM"), "https://api.z.ai/api/paas/v4", (r"glm-\d",), "glm-4.6"),
    Spec("zhipu", ("ZHIPU", "ZHIPUAI", "BIGMODEL"), "https://open.bigmodel.cn/api/paas/v4", (r"glm-\d",), "glm-4.6"),
    Spec("minimax", ("MINIMAX",), "https://api.minimax.io/v1", (r"minimax-m\d",), "MiniMax-M2"),
    Spec("siliconflow", ("SILICONFLOW",), "https://api.siliconflow.com/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("deepinfra", ("DEEPINFRA",), "https://api.deepinfra.com/v1/openai", _OPEN, "openai/gpt-oss-120b"),
    Spec("novita", ("NOVITA",), "https://api.novita.ai/v3/openai", _OPEN, "openai/gpt-oss-120b",
         check="https://api.novita.ai/v3/user"),
    Spec("nebius", ("NEBIUS",), "https://api.tokenfactory.nebius.com/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("hyperbolic", ("HYPERBOLIC",), "https://api.hyperbolic.xyz/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("chutes", ("CHUTES",), "https://llm.chutes.ai/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("baseten", ("BASETEN",), "https://inference.baseten.co/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("featherless", ("FEATHERLESS",), "https://api.featherless.ai/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("upstage", ("UPSTAGE",), "https://api.upstage.ai/v1", (r"solar-pro", r"solar"), "solar-pro2"),
    Spec("inception", ("INCEPTION",), "https://api.inceptionlabs.ai/v1", (r"mercury",), "mercury-2", check="POST"),
    Spec("sarvam", ("SARVAM",), "https://api.sarvam.ai/v1", (r"sarvam",), "sarvam-105b", check="POST"),
    Spec("venice", ("VENICE",), "https://api.venice.ai/api/v1", _OPEN, "zai-org-glm-5",
         check="https://api.venice.ai/api/v1/api_keys/rate_limits"),
    Spec("ollama", ("OLLAMA", "OLLAMA_CLOUD"), "https://ollama.com/v1",
         (r"deepseek-v\d", r"kimi-k\d", r"glm-\d", r"gpt-oss", r"qwen"), "gpt-oss:120b", check="POST"),
    Spec("stepfun", ("STEPFUN",), "https://api.stepfun.ai/v1", (r"step",), "step-2-16k"),
    Spec("mimo", ("MIMO", "XIAOMI"), "https://api.xiaomimimo.com/v1", (r"mimo",), "mimo-v2-flash"),
    Spec("byteplus", ("BYTEPLUS", "ARK"), "https://ark.ap-southeast.bytepluses.com/api/v3", (r"seed", r"deepseek"),
         "seed-1-6-250915"),
    Spec("vercel", ("AI_GATEWAY", "VERCEL_AI_GATEWAY"), "https://ai-gateway.vercel.sh/v1", _ANY,
         "openai/gpt-oss-120b", check="https://ai-gateway.vercel.sh/v1/credits"),
    Spec("poe", ("POE",), "https://api.poe.com/v1", _ANY, "Claude-Sonnet-4.5"),
    Spec("requesty", ("REQUESTY",), "https://router.requesty.ai/v1", _ANY, "openai/gpt-4o-mini"),
    Spec("opencode", ("OPENCODE",), "https://opencode.ai/zen/v1", _OPEN, "glm-4.6"),
    Spec("writer", ("WRITER",), "https://api.writer.com/v1", (r"palmyra",), "palmyra-x5"),
    Spec("parasail", ("PARASAIL",), "https://api.parasail.io/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("nscale", ("NSCALE",), "https://inference.api.nscale.com/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("gmi", ("GMI",), "https://api.gmi-serving.com/v1", _OPEN, "openai/gpt-oss-120b"),
    Spec("arcee", ("ARCEE",), "https://api.arcee.ai/api/v1", (r"trinity",), "trinity-large-preview"),
    Spec("ap", ("AP", "AP_AI", "AILIVINGLABS"), "https://inference-dashboard.ailivinglabs.ap.gov.in/v1",
         _OPEN + (r"gemma", r"sarvam"), "Qwen4-35B-A3B"),
    Spec("moonshot_cn", ("MOONSHOT_CN",), "https://api.moonshot.cn/v1", (r"kimi", r"moonshot"), "kimi-k2-turbo-preview"),
    Spec("qwen_cn", ("DASHSCOPE_CN",), "https://dashscope.aliyuncs.com/compatible-mode/v1",
         (r"^qwen-plus$", r"^qwen.*max", r"qwen"), "qwen-plus"),
    Spec("siliconflow_cn", ("SILICONFLOW_CN",), "https://api.siliconflow.cn/v1", _OPEN, "Qwen/Qwen3-32B"),
)
# Used only when OPENAI_BASE_URL points elsewhere, so a genuine OpenAI key never reaches that address.
_OPENAI = Spec("openai_direct", (), "https://api.openai.com/v1", (r"^gpt-\d",), "gpt-4o-mini")
BY_NAME = {s.name: s for s in (*SPECS, _OPENAI)}
ALIASES = {e.lower(): s.name for s in SPECS for e in s.env}
ALIASES.update({"google": "gemini", "chatgpt": "openai", "openai_direct": "openai_direct"})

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
    ("openai", re.compile(r"sk-(?:proj|svcacct)-|sk-[A-Za-z0-9]{20}T3BlbkFJ")),
    ("huggingface", re.compile(r"hf_[A-Za-z]{20,}$")),
    ("chutes", re.compile(r"cpk_")),
    ("vercel", re.compile(r"vck_")),
    ("featherless", re.compile(r"rc_[0-9a-f]{40,}$")),
    ("minimax", re.compile(r"sk-(?:api|cp)-")),
)
SECRET_PATTERN = r"(?:xai-|gsk_|csk-|pplx-|nvapi-|tgp_v1_|hf_|cpk_|vck_)"

# Credentials of services that are not AI providers are never sent anywhere.
_FOREIGN = re.compile(r"(?:sk|rk|pk)_(?:live|test)_|whsec_|rzp_|gh[pousr]_|github_pat_|glpat-|xox[a-z]-|SG\.|"
                      r"AKIA|ASIA[A-Z0-9]{16}|tvly-|sbp_|sb_secret_|npm_|dop_v1_|re_[A-Za-z0-9]{8}_")

# Providers that issue keys of each shape, most likely first.
_SHAPES = (
    (re.compile(r"sk-[0-9a-f]{32}$"), ("deepseek", "qwen", "qwen_cn")),
    (re.compile(r"sk-[a-z]{48}$"), ("siliconflow", "siliconflow_cn")),
    (re.compile(r"sk-"), ("moonshot", "deepseek", "qwen", "openai", "siliconflow", "moonshot_cn", "qwen_cn",
                          "mimo", "inception", "opencode", "siliconflow_cn")),
    (re.compile(r"sk_"), ("novita", "sarvam")),
    (re.compile(r"up_"), ("upstage",)),
    (re.compile(r"rqsty-"), ("requesty",)),
    (re.compile(r"[0-9a-f]{32}\.[A-Za-z0-9]{16}$"), ("zai", "zhipu")),
    (re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$"), ("sambanova", "byteplus", "writer")),
    (re.compile(r"[0-9a-f]{64}$"), ("together",)),
    (re.compile(r"eyJ"), ("nebius", "hyperbolic", "minimax", "gmi")),
)
_EVERYONE = ("mistral", "deepinfra", "cohere", "poe", "stepfun", "baseten", "fireworks", "openai", "venice",
             "ollama", "nscale", "parasail", "arcee", "gmi", "hyperbolic", "nebius", "writer", "requesty")

# Settings that take keys from any provider.
_UNIVERSAL = ("AI", "LLM", "GENAI", "UNIVERSAL", "UNIVERSAL_AI", "ANY_AI", "")
_BUILTIN_CUSTOM = ("CUSTOM_AI", "LLM", "AI", "GENAI", "UNIVERSAL", "UNIVERSAL_AI")
_NOT_AI = re.compile(r"(?:^|_)(?:STRIPE|RAZORPAY|PAYPAL|PAYU|CASHFREE|PHONEPE|TWILIO|SENDGRID|RESEND|MAILGUN|"
                     r"GITHUB|GH|GIT|GITLAB|SLACK|AWS|S3|R2|SUPABASE|FIREBASE|MAPS?|MAPBOX|ECAP|PORTAL|ADMIN|"
                     r"PAYMENTS?|SMS|MAIL|EMAIL|SMTP|AUTH|OAUTH|DATABASE|DB|MONGO|REDIS|UPSTASH|STORAGE|"
                     r"CLOUDINARY|SENTRY|RENDER|VERCEL|NETLIFY|CLOUDFLARE|NOTION|TELEGRAM|DISCORD|WHATSAPP|"
                     r"SEARCH|TAVILY|SERP|SERPAPI|SERPER|BRAVE|EXA|JINA|FIRECRAWL|PINECONE|QDRANT|ELEVENLABS|"
                     r"DEEPGRAM|ASSEMBLYAI|SECRET|PRIVATE|PUBLIC|ENCRYPTION|SIGNING|JWT|SESSION|WEBHOOK|MASTER|"
                     r"CURSOR|ANALYTICS|POSTHOG|UNSPLASH|PEXELS|WEATHER|YOUTUBE|RECAPTCHA|TURNSTILE|CLERK|"
                     r"INTERNAL|BACKEND|APP|SRIT|SSH|GPG|LICENSE)(?:_|$)")
_KEY_NAME = re.compile(r"(?:(.+?)_)?(API_|ACCESS_)?(?:KEY|TOKEN)(?:S|_?[1-9]\d{0,5})?")
PENDING = "detecting"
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
    return re.sub(r"^Bearer\s+", "", key)


def _split(raw):
    return [p for p in (_clean(x) for x in re.split(r"[,;\s]+", re.sub(r"Bearer\s+", "", _clean(raw)))) if p]


def _usable(label, key, prefix):
    if any(ord(c) < 33 or ord(c) > 126 for c in key):
        _warn(label, "the value contains unsupported characters")
        return False
    if re.match(r"https?://", key, re.I):
        _warn(label, f"the value is an address; put it in {prefix or 'AI'}_BASE_URL")
        return False
    return True


def _named(env, prefix, short=False, tokens=False):
    """(label, raw value) from PREFIX_API_KEY, PREFIX_API_KEYS and PREFIX_API_KEY_<n>."""
    lead = f"{prefix}_" if prefix else ""
    stems = [lead + "API_KEY"] + ([lead + "KEY"] if short else [])
    if tokens:
        stems += [lead + "TOKEN", lead + "API_TOKEN", lead + "ACCESS_TOKEN"]
    found = []
    for name, value in env.items():
        if not value or not name.startswith(lead):
            continue
        for rank, stem in enumerate(stems):
            if not name.startswith(stem):
                continue
            rest = name[len(stem):]
            if rest == "":
                found.append(((0, rank, 0), name, value))
            elif rest == "S":
                found += [((1, rank, i), f"{name}[{i}]", part) for i, part in enumerate(_split(value), 1)]
            elif re.fullmatch(r"_?[1-9]\d{0,5}", rest):
                found.append(((2, rank, int(rest.lstrip("_"))), name, value))
    return [(label, raw) for _, label, raw in sorted(found, key=lambda f: f[0])]


def _keys(env, prefix, short=False, tokens=False):
    out = {}
    for label, raw in _named(env, prefix, short, tokens):
        key = _clean(raw)
        if key and key not in out and _usable(label, key, prefix):
            out[key] = (label, key)
    return list(out.values())


def endpoint(raw):
    """The API root for a configured address, or "" when it is unsafe or malformed."""
    raw = _clean(raw).rstrip("/")
    try:
        u = urlparse(raw)
        host = (u.hostname or "").lower()
        u.port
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
    known = set(ALIASES) | {"gemini", "openai", "auto", PENDING}
    out = []
    for name, value in env.items():
        m = re.fullmatch(r"([A-Z][A-Z0-9_]{0,40}?)_(?:BASE_URL|API_BASE|API_URL)", name)
        if not m or not value or m[1].lower() in known or m[1] in out:
            continue
        prefix = m[1]
        path = urlparse(_clean(value) if endpoint(value) else "").path.lower().rstrip("/")
        styled = bool(re.search(r"(?:/v\d+(?:beta\d*)?|/chat/completions|/openai)$", path))
        if prefix in listed or prefix in _BUILTIN_CUSTOM or (styled and not _NOT_AI.search(prefix)):
            out.append(prefix)
    return sorted(out)


def _stray(name, value):
    """True for a recognisable AI key stored under some other variable name."""
    m = _KEY_NAME.fullmatch(name)
    if not m or not m[1] or _NOT_AI.search(m[1]):
        return False
    keys = _split(value)
    return bool(keys) and all(identify(k) and len(k) >= 20 for k in keys)


def _ai_named(name):
    """True for other clearly AI-related names, such as MY_AI_KEY or CHAT_API_KEY."""
    m = _KEY_NAME.fullmatch(name)
    prefix = (m[1] or "") if m else ""
    return bool(prefix and "_KEY" in name and prefix not in _UNIVERSAL and prefix.lower() not in ALIASES
                and not _NOT_AI.search(prefix)
                and re.search(r"(?:^|_)(?:AI|LLM|GPT|GENAI|INFERENCE|CHAT|CHATBOT|MODEL|UNIVERSAL)(?:_|$)", prefix))


def is_key_variable(name, environ=None):
    upper = name.upper()
    m = _KEY_NAME.fullmatch(upper)
    if not m:
        return False
    prefix = m[1] or ""
    if prefix in _UNIVERSAL or prefix in _BUILTIN_CUSTOM or ALIASES.get(prefix.lower()) in BY_NAME:
        return True
    source = os.environ if environ is None else environ
    if _stray(upper, source.get(name, "")) or _ai_named(upper):
        return True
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


def canonical(name):
    name = name.strip().lower()
    return ALIASES.get(name, name)


def _fp(key):
    return hashlib.sha256(key.encode()).hexdigest()[:16]


# ------------------------------------------------------------------ universal keys

_detected = {}   # fingerprint -> provider name, or "" when no provider accepted the key
_retry_at = {}   # fingerprint -> when an unresolved key may be checked again
_loaded = False


def _probing(env):
    return env.get("AI_AUTO_DETECT", "1").lower() not in ("0", "false", "no", "off")


def _cache_file():
    return Path(os.getenv("PORTAL_DB_PATH") or Path(__file__).resolve().parent.parent / "data" / "x").parent / \
        "ai_key_providers.json"


def _load():
    global _loaded
    if _loaded:
        return
    _loaded = True
    try:
        saved = json.loads(_cache_file().read_text(encoding="utf-8"))
        _detected.update({k: v for k, v in saved.items() if v in BY_NAME or v in ("openai", "gemini")})
    except (OSError, ValueError, AttributeError):
        pass


def _save():
    try:
        path = _cache_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({k: v for k, v in _detected.items() if v}), encoding="utf-8")
    except OSError:
        pass


def _entry(raw):
    """(key, provider, address, model) from `key`, `provider:key` or `key|https://host/v1|model`."""
    raw = _clean(raw)
    m = re.fullmatch(r"(.+?)@(https?://.+)", raw)
    parts = [m[1], m[2]] if m else [p.strip() for p in raw.split("|") if p.strip()]
    address = next((p for p in parts if re.match(r"https?://", p, re.I)), "")
    rest = [p for p in parts if p != address]
    if not rest:
        return raw, "", "", ""
    key, model = rest[0], (rest[1] if address and len(rest) > 1 else "")
    name, sep, tail = key.partition(":")
    if sep and tail and (canonical(name) in BY_NAME or canonical(name) in ("gemini", "openai")):
        return tail, canonical(name), address, model
    return key, "", address, model


def _target(name, env):
    return "openai_direct" if name == "openai" and env.get("OPENAI_BASE_URL") else name


def _misfiled(family, key, env):
    """Whether a key filed under Gemini or OpenAI plainly belongs elsewhere."""
    if env.get(f"{family.upper()}_BASE_URL"):
        return False
    other = identify(key)
    if other:
        return other != family
    return family == "gemini" and key.startswith("sk-") and _probing(env)


def rerouted(family, environ=None, env=None):
    """Keys filed under Gemini or OpenAI whose format shows they belong to another provider."""
    env = _env(environ) if env is None else env
    from .ai_provider import provider_key_sources

    return _remembered(family, env, environ, lambda: {
        key: label for label, key in provider_key_sources(family, environ) if _misfiled(family, key, env)})


_memo = {}


def _remembered(kind, env, environ, build):
    """Reuse a result while the environment and detection results are unchanged."""
    if environ is not None:
        return build()
    stamp = (env, len(_detected), _loaded)
    hit = _memo.get(kind)
    if hit and hit[0] == stamp:
        return hit[1]
    value = build()
    _memo[kind] = ((env, len(_detected), _loaded), value)
    return value


def _scan(env, environ=None):
    return _remembered("scan", env, environ, lambda: _scan_now(env, environ))


def _scan_now(env, environ=None):
    """(routes, inline custom providers, keys awaiting detection) for every universally supplied key."""
    routes, inline, waiting, seen = {}, {}, [], set()
    chosen = [canonical(p) for p in env.get("AI_PROVIDER", "").split(",") if p.strip()]
    only = chosen[0] if len(chosen) == 1 and (chosen[0] in BY_NAME or chosen[0] in ("gemini", "openai")) else ""
    entries = []
    for prefix in _UNIVERSAL:
        if prefix and _base_of(env, prefix):
            continue
        entries += _named(env, prefix, short=bool(prefix))
    custom = set(_custom_prefixes(env))
    for name, value in env.items():
        if value and _ai_named(name) and not _base_of(env, _KEY_NAME.fullmatch(name)[1]):
            entries += [(name, k) for k in _split(value)]
    for family in ("gemini", "openai"):
        entries += [(label, key) for key, label in rerouted(family, environ, env).items()]
    taken = set(_UNIVERSAL) | custom
    for name, value in env.items():
        if value and _stray(name, value):
            prefix = _KEY_NAME.fullmatch(name)[1]
            if prefix not in taken and prefix.lower() not in ALIASES and prefix not in ("gemini", "openai"):
                entries += [(name, k) for k in _split(value)]

    for label, raw in entries:
        key, target, address, model = _entry(raw)
        if not key or key in seen or not _usable(label, key, "AI"):
            continue
        seen.add(key)
        if address:
            base = endpoint(address)
            if not base:
                _warn(label, "use an https address without credentials or a query")
                continue
            if base not in inline:
                name = "custom_" + re.sub(r"\W+", "_", urlparse(base).hostname)
                inline[base] = Provider(name, base, [], (model,) if model else (), (), Spec(name, ("AI",), base, ()))
            inline[base].keys.append((label, key))
            continue
        if _FOREIGN.match(key):
            _warn(label, "this is a credential for a service that is not an AI provider")
            continue
        target = target or identify(key) or only
        if not target:
            if not _probing(env):
                _warn(label, "automatic detection is off; write it as provider:key")
                continue
            _load()
            target = _detected.get(_fp(key))
            if target is None:
                waiting.append((label, key))
                continue
        if target:
            routes.setdefault(_target(target, env), []).append((label, key))
    return routes, list(inline.values()), waiting


def _routed(env, environ=None):
    return _scan(env, environ)[0]


def pending(environ=None):
    return _scan(_env(environ), environ)[2]


def candidates(key):
    for shape, names in _SHAPES:
        if shape.match(key):
            return list(names)
    return list(_EVERYONE)


def _headers(p, key):
    if p.spec.style == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    if p.spec.name == "sarvam":
        headers["api-subscription-key"] = key
    return headers


async def _accepts(client, name, key):
    """True or False, or None when the provider could not be asked."""
    spec = _OPENAI if name == "openai" else BY_NAME[name]
    p = Provider(spec.name, spec.base, spec=spec)
    try:
        if spec.check == "POST":
            r = await client.post(f"{spec.base}/chat/completions", headers=_headers(p, key), timeout=8.0,
                                  json={"model": spec.fallback, "max_tokens": 1,
                                        "messages": [{"role": "user", "content": "hi"}]})
        else:
            r = await client.get(spec.check or f"{spec.base}/models", headers=_headers(p, key), timeout=8.0)
    except httpx.HTTPError:
        return None
    if r.status_code >= 500 or r.status_code in (402, 429):
        return None
    if r.status_code != 200:
        return False
    try:
        return isinstance(r.json(), (dict, list))
    except ValueError:
        return False


async def _detect_one(client, label, key):
    names, unsure = candidates(key), False
    for i in range(0, len(names), 4):
        wave = names[i:i + 4]
        results = await asyncio.gather(*(_accepts(client, n, key) for n in wave))
        for name, ok in zip(wave, results):
            if ok:
                _detected[_fp(key)] = name
                logger.info("%s was recognised as a %s key", label, name)
                return
        unsure = unsure or None in results
    _warn(label, "no known AI provider accepted this key; for a private service write it as key|https://host/v1")
    if unsure:
        _retry_at[_fp(key)] = time.monotonic() + 300
    else:
        _detected[_fp(key)] = ""


async def detect(client=None):
    """Find the provider of every universal key that is still unresolved."""
    now = time.monotonic()
    todo = [(l, k) for l, k in pending() if _retry_at.get(_fp(k), 0) <= now]
    if not todo:
        return
    gate = asyncio.Semaphore(4)

    async def run(c):
        async def one(label, key):
            async with gate:
                await _detect_one(c, label, key)
        await asyncio.gather(*(one(l, k) for l, k in todo))

    try:
        if client is None:
            async with httpx.AsyncClient(timeout=8.0) as c:
                await run(c)
        else:
            await run(client)
    except asyncio.CancelledError:
        _retry_at.update({_fp(k): time.monotonic() + 60 for _, k in todo if _fp(k) not in _detected})
        raise
    finally:
        _save()


def discover(environ=None):
    """Configured additional providers, in default order."""
    env = _env(environ)
    return [replace(p) for p in _remembered("discover", env, environ, lambda: _discover(env, environ))]


def _discover(env, environ):
    routed, inline, _ = _scan(env, environ)
    found = []
    for spec in (*SPECS, _OPENAI):
        keys = [k for p in spec.env for k in _keys(env, p, short=True, tokens=True)] + routed.get(spec.name, [])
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
    return found + inline


# ------------------------------------------------------------------ calls

_models = {}      # (provider, base) -> (expires, [ids])
_cooldown = {}    # fingerprint -> ready time
_roots = {}       # (provider, base) -> root found under /v1
_refused = set()  # fingerprints of keys the provider rejected
_dropped = {}     # (base, model) -> optional fields the model rejected
_last = {}        # provider -> model that last answered
_turn = 0
_TRANSIENT = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}
_NOT_CHAT = re.compile(r"embed|whisper|tts|audio|speech|transcri|image|vision-only|imagen|dall|moderation|guard|"
                       r"rerank|ocr|video|realtime|veo|sora|search|compound|codex|coder|code|multi-agent|reward|"
                       r"safety|parse|clip|diffusion|flux|allam|orpheus|playai|math|vision|detector|retriever|"
                       r"asr|translat|decision|decider|calibration", re.I)
_SMALL = re.compile(r"(?:^|[-_./:])(?:lite|nano|mini|tiny|small|haiku|instant|e?\d(?:\.\d+)?b)(?:$|[-_.:])", re.I)
_JSON_RULE = "\n\nReply with one valid JSON object only, without commentary or code fences."


def reset():
    global _loaded
    _loaded = False
    for store in (_models, _cooldown, _dropped, _last, _detected, _retry_at, _roots, _memo):
        store.clear()
    _refused.clear()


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
        if spec.prefer is _ANY and pattern in _ANY[:4]:
            hits = hits[:1]
        elif spec.style != "anthropic":  # Anthropic already lists the newest first.
            hits.sort(key=lambda i: (not _SMALL.search(i), _version(i), -len(i)), reverse=True)
        ranked += hits[:1] if spec.prefer in (_OPEN, _ANY) else hits
    if not ranked:
        ranked = sorted(chat, key=lambda i: (bool(_SMALL.search(i)),
                                             not any(re.search(p, i, re.I) for p in _ANY)))
    return (ranked or ([spec.fallback] if spec.fallback else []))[:3]


async def _available(client, p, keys):
    slot = (p.name, p.base)
    p.base = _roots.get(slot, p.base)
    hit = _models.get(slot)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    ids = []
    for key in [] if p.name in ("openrouter", "perplexity") else keys[:3]:
        try:
            r = await client.get(f"{p.base}/models", headers=_headers(p, key), timeout=8.0)
            if (r.status_code != 200 or "html" in r.headers.get("content-type", "")) and not urlparse(p.base).path:
                r = await client.get(f"{p.base}/v1/models", headers=_headers(p, key), timeout=8.0)
                if r.status_code == 200:
                    p.base = _roots[slot] = f"{p.base}/v1"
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
                    for slot in [s for s in _models if s[0] == p.name]:
                        del _models[slot]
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
