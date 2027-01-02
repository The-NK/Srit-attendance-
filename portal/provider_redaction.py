"""Remove credentials, their fragments and fingerprints, and account identifiers from provider text."""
import hashlib
import re

MASK = "[REDACTED]"
_PATTERNS = [re.compile(p, re.I) for p in (
    r"\b(?:AQ\.|AIza|sk-|gsk_|xai-|hf_|r8_)[A-Za-z0-9._*•-]{4,}",
    r"\bbearer\s+[A-Za-z0-9._~+/=-]{6,}",
    r"(?<=[?&])(?:key|api_key|apikey|token|access_token)=[^&\s'\"]+",
    r"\b(?:api[_ -]?key|consumer|token|secret)['\"]?\s*[:=]\s*['\"]?[^\s'\",;]+",
    r"\b(?:projects?|organizations?|organisations?|folders?|billingAccounts|accounts?|consumers?|users?|workspaces?)"
    r"[/:][\w.@-]+",
    r"\b(?:org|proj|user|acct|team|project|account|workspace)[-_](?=[\w-]*\d)[A-Za-z0-9_-]{6,}",
    r"\b(?:project|organization|organisation|account|consumer|tenant|workspace|customer|user)"
    r"(?:[ _-]?(?:id|number|name))?\s*[:=#]?\s*['\"`#]?(?=[\w.-]*\d)[\w.-]{4,}['\"`]?",
    r"\b(?:project|organization|organisation|account|consumer|tenant|workspace)(?:[ _-]?(?:id|number|name))?"
    r"\s*[:=]?\s*['\"`][^'\"`\s]{2,}['\"`]",
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+",
    r"[\w-]*(?:\*{3,}|•{3,})[\w-]*",
    r"\b\d{9,}\b",
    r"\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{8,}\b",
    r"\b(?=[\w-]*\d)(?=[\w-]*[a-z])[\w-]{32,}\b",
)]


def _known():
    from portal import providers
    return [key for name in providers.PROVIDERS for _, key in providers.discover_keys(name)]


def _forms(key):
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    forms = [key, digest, digest[:16], digest[:12], digest[:8]]
    if len(key) >= 16:
        forms += [key[:8], key[-8:], key[:6], key[-6:]]
    return forms


def redact(text, *keys, limit=300):
    """One bounded line of provider text that is safe to log."""
    out = str(text if text is not None else "")[:4000]
    for key in sorted({k for k in (*keys, *_known()) if k}, key=len, reverse=True):
        for form in _forms(key):
            out = out.replace(form, MASK)
    for pattern in _PATTERNS:
        out = pattern.sub(MASK, out)
    return re.sub(r"\s+", " ", out).strip()[:limit]
