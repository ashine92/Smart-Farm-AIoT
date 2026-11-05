import sys
import urllib.request
import urllib.error
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))
from app.core.config import settings

print("Checking Azure with max_completion_tokens...")
base = settings.azure_openai_endpoint.rstrip("/")
url = f"{base}/openai/deployments/{settings.azure_openai_model}/chat/completions?api-version={settings.azure_openai_api_version}"
headers = {
    "Content-Type": "application/json",
    "api-key": settings.azure_openai_api_key
}
body = json.dumps({
    "messages": [{"role": "user", "content": "Xin chao! Ban la ai? Hay tra loi ngan gon trong 1 cau."}],
    "max_completion_tokens": 100
}).encode("utf-8")
req = urllib.request.Request(url, data=body, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode())
        print("Azure Success! Content:")
        print(data["choices"][0]["message"]["content"])
        print("Usage:", data.get("usage"))
except urllib.error.HTTPError as e:
    print(f"Azure HTTP Error {e.code}: {e.read().decode()}")
except Exception as e:
    print(f"Other Azure error: {e}")
