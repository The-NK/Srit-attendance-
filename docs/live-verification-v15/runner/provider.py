import os, sys, json, time
sys.path.insert(0, r"C:\agent\repos\Srit-attendance-")
os.chdir(r"C:\agent\repos\Srit-attendance-")
import httpx
from portal.ai_provider import get_ai_provider_status

status = get_ai_provider_status()
print(json.dumps(status, indent=2, default=str))
key = os.environ.get("GEMINI_API_KEY", "")
start=time.time()
r=httpx.get("https://generativelanguage.googleapis.com/v1beta/models",headers={"x-goog-api-key":key},params={"pageSize":1000},timeout=30)
print("models status",r.status_code,round(time.time()-start,2))
if r.status_code==200:
 for m in r.json().get("models",[]):
  if "generateContent" in m.get("supportedGenerationMethods",[]):
   print(m["name"])
