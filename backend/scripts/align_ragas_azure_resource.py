"""Align existing local credentials with the verified resource. Never print keys.

Management read only: no key regeneration, resource creation or inference.
Run on the Windows host with the existing Azure CLI login.
"""
import json
import subprocess
import re
from pathlib import Path
from datetime import datetime, timezone

command = [r"C:/Program Files/Microsoft SDKs/Azure/CLI2/python.exe", "-IBm", "azure.cli", "cognitiveservices", "account", "keys", "list", "-g", "ai-agents", "-n", "ai-agents-datn", "-o", "json"]
result = subprocess.run(command, capture_output=True, text=True)
if result.returncode:
    codes = re.findall(r"\((AuthorizationFailed|Forbidden|ResourceNotFound|InvalidAuthenticationToken|AuthenticationFailed|InvalidApiVersionParameter)\)", result.stderr)
    safe_error = re.sub(r"[A-Za-z0-9+/=_-]{32,}", "[REDACTED]", result.stderr)
    raise SystemExit("Cannot read verified resource keys; no configuration changed. Code: " + (codes[0] if codes else "CLI_FAILURE") + "\n" + safe_error[:600])
try:
    key = json.loads(result.stdout)["key1"]
    if not key or len(key) < 20:
        raise ValueError("Invalid key")
except Exception:
    raise SystemExit("Azure key response was invalid; no configuration changed") from None
path = Path(".env")
lines = path.read_text(encoding="utf-8").splitlines()
updates = {"AZURE_OPENAI_API_KEY": key, "AZURE_OPENAI_ENDPOINT": "https://ai-agents-datn.openai.azure.com/", "RAGAS_AZURE_ENDPOINT": "https://ai-agents-datn.openai.azure.com/"}
seen, output = set(), []
matched_before = False
for line in lines:
    name, _, value = line.partition("=")
    if name in updates:
        if name == "AZURE_OPENAI_API_KEY":
            matched_before = value.strip() == key
        output.append(name + "=" + updates[name]); seen.add(name)
    else:
        output.append(line)
output.extend(name + "=" + value for name, value in updates.items() if name not in seen)
path.write_text("\n".join(output) + "\n", encoding="utf-8")
receipt = {"time": datetime.now(timezone.utc).isoformat(), "resource": "ai-agents-datn", "group": "ai-agents", "endpoint": updates["AZURE_OPENAI_ENDPOINT"], "credential_matched_resource_before": matched_before, "operation": "read existing key1, update ignored .env; no key rotation"}
Path("backend/reports/ragas-web-20261210/azure-auth-alignment.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
print(json.dumps(receipt))
