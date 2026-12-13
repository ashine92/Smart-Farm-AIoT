"""Host-side export of structured model events; raw Docker logs never saved."""
import json
import subprocess
from pathlib import Path

root = Path("backend/reports/ragas-web-20261210")
ann = json.loads((root / "run-annotations.json").read_text(encoding="utf-8"))
captures = json.loads((root / "web-captures.json").read_text(encoding="utf-8"))
ids = {x.get("request_id") for x in ann.values()} | {x.get("observability", {}).get("request_id") for x in captures}
ids.discard(None)
result = subprocess.run(["docker", "logs", "--since", "2026-12-10T17:13:00Z", "smartfarm-backend"], capture_output=True, text=True, encoding="utf-8", errors="replace")
private = {"password", "token", "confirmation_token", "api_key", "access_token", "authorization", "image_data", "image_url", "action_id"}
def redact(v):
    if isinstance(v, dict):return {k: "REDACTED" if k.lower() in private else redact(x) for k,x in v.items()}
    if isinstance(v, list):return [redact(x) for x in v]
    return v
events = {i: [] for i in ids}
decoder = json.JSONDecoder()
for line in (result.stdout + result.stderr).splitlines():
    if "qwen_turn {" not in line:continue
    try:
        obj, _ = decoder.raw_decode(line[line.index("{", line.index("qwen_turn ")):])
        if obj.get("request_id") in ids:events[obj["request_id"]].append(redact(obj))
    except (ValueError, TypeError):continue
(root / "qwen-model-events.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({k:len(v) for k,v in events.items()}))
