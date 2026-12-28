"""One minimal generateContent request; prints only the status, the model, the key length and any retry delay."""
import json, os, urllib.error, urllib.request

MODEL = "gemini-3.5-flash-lite"
key = os.environ.get("GEMINI_API_KEY", "")
body = json.dumps({
    "contents": [{"parts": [{"text": "Reply with OK."}]}],
    "generationConfig": {"maxOutputTokens": 4},
}).encode()
request = urllib.request.Request(
    f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
    data=body, headers={"Content-Type": "application/json", "x-goog-api-key": key},
)
retry = ""
try:
    with urllib.request.urlopen(request, timeout=60) as response:
        status = response.status
except urllib.error.HTTPError as exc:
    status = exc.code
    try:
        details = json.loads(exc.read().decode()).get("error", {}).get("details", [])
        retry = next((d.get("retryDelay", "") for d in details if "RetryInfo" in d.get("@type", "")), "")
    except Exception:
        retry = ""
print(f"status={status} model={MODEL} key_length={len(key)}" + (f" retry_after={retry}" if retry else ""))
