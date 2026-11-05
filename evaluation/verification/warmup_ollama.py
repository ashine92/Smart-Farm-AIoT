import urllib.request
import json
import time

print("Warming up Qwen2.5:1.5b with 90s timeout...")
t0 = time.time()
body = json.dumps({"model": "qwen2.5:1.5b", "prompt": "Xin chào!", "stream": False}).encode("utf-8")
req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body, headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=90) as r:
    data = json.loads(r.read().decode())
    dur = round(time.time() - t0, 2)
    resp = data.get("response", "").strip()
    print(f"Model loaded and responded in {dur}s!")
    print(f"Response: {resp}")

