"""One minimal generateContent request per configured Gemini key.

Prints labels, lengths, SHA-256 fingerprints (8 hex) and sanitized outcomes only.
"""
import hashlib, json, os, sys, time
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from portal.ai_provider import provider_key_sources

MODEL = sys.argv[1] if len(sys.argv) > 1 else "gemini-3.5-flash-lite"
OUT = sys.argv[2] if len(sys.argv) > 2 else None
SOURCES = provider_key_sources("gemini")
LABELS = [label for label, _ in SOURCES]
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
BODY = {"contents": [{"role": "user", "parts": [{"text": "Reply OK"}]}],
        "generationConfig": {"maxOutputTokens": 4}}

secrets = [key for _, key in SOURCES]


def clean(text):
    text = str(text)
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


rows = []
seen = {}
for label, key in zip(LABELS, secrets):
    row = {"label": label, "length": len(key),
           "sha256_8": hashlib.sha256(key.encode()).hexdigest()[:8] if key else None,
           "model": MODEL, "at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    if not key:
        row["outcome"] = "missing"
    elif key in seen:
        row["outcome"] = f"duplicate of {seen[key]}"
    else:
        seen[key] = label
        try:
            r = httpx.post(URL, headers={"x-goog-api-key": key}, json=BODY, timeout=60)
            row["http"] = r.status_code
            if r.status_code != 200:
                try:
                    err = r.json().get("error", {})
                except ValueError:
                    err = {}
                row["status"] = err.get("status")
                row["message"] = clean(err.get("message", ""))[:160]
                for d in err.get("details", []) or []:
                    t = d.get("@type", "")
                    if t.endswith("QuotaFailure"):
                        row["quota"] = [{"metric": v.get("quotaMetric"), "id": v.get("quotaId"),
                                         "value": v.get("quotaValue"),
                                         "dims": v.get("quotaDimensions")}
                                        for v in d.get("violations", [])]
                    elif t.endswith("RetryInfo"):
                        row["retryDelay"] = d.get("retryDelay")
                    elif t.endswith("ErrorInfo"):
                        row["reason"] = d.get("reason")
                        consumer = (d.get("metadata") or {}).get("consumer")
                        if consumer:
                            row["project_sha256_8"] = hashlib.sha256(consumer.encode()).hexdigest()[:8]
            row["outcome"] = "ok" if r.status_code == 200 else "error"
        except httpx.HTTPError as exc:
            row["outcome"] = f"network: {type(exc).__name__}"
    rows.append(row)
    print(json.dumps(row))
if OUT:
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=1)
