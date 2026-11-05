import urllib.request
import json
import time
import sys

sys.stdout.reconfigure(encoding='utf-8')

prompt = """Bạn là Bộ điều phối công cụ Farm AI Agent. Dựa trên câu hỏi của người dùng, hãy xác định xem có cần gọi công cụ để lấy dữ liệu thực tế hay không.
Danh sách công cụ khả dụng:
1. database.query_sensors: Truy vấn cảm biến đất, ẩm độ, nhiệt độ, pH, EC.
2. database.get_devices: Tra cứu thiết bị.
3. knowledge.search: Tra cứu tài liệu kỹ thuật nông học dứa MD2, sâu bệnh.

QUY TẮC: Chỉ xuất JSON:
```json
{
  "action": "call_tool",
  "tool_name": "tên_công_cụ",
  "arguments": {"param": "value"}
}
```
Câu hỏi: Độ ẩm đất của khu vực zone_1 hiện tại là bao nhiêu?
JSON:"""

body = json.dumps({
    "model": "qwen2.5:1.5b",
    "messages": [{"role": "user", "content": prompt}],
    "stream": False
}).encode("utf-8")

t0 = time.time()
req = urllib.request.Request("http://127.0.0.1:11434/api/chat", data=body, headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=30) as r:
    data = json.loads(r.read().decode())
    dur = round(time.time() - t0, 2)
    content = data["message"]["content"]
    print(f"Qwen Decision in {dur}s:\n{content}")

