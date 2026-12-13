"""Snapshot public Microsoft meters only; does not authorize paid evaluation."""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

query = "productName eq 'Azure OpenAI GPT5' and armRegionName eq 'japaneast'"
url = "https://prices.azure.com/api/retail/prices?" + urllib.parse.urlencode({"$filter": query, "currencyCode": "USD"})
items = []
source = url
while url:
    with urllib.request.urlopen(url, timeout=30) as response:
        data = json.load(response)
    items.extend(data["Items"])
    url = data.get("NextPageLink")
snapshot = {"verified_at": datetime.now(timezone.utc).isoformat(), "source": source, "status": "RETAIL_ONLY_PENDING_USER_ACCEPTANCE", "items": items}
Path("backend/reports/ragas-web-20261210/retail-pricing-snapshot.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps([{"sku": i["skuName"], "meter": i["meterName"], "unit": i["unitOfMeasure"], "price": i["retailPrice"], "effective": i["effectiveStartDate"]} for i in items]))
