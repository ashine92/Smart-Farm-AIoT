"""Keep web provenance tied to actual search results, never model-generated links."""

from urllib.parse import urlsplit


def valid_source_url(value) -> bool:
    if not isinstance(value, str) or any(c.isspace() or ord(c) < 32 or c in '<>"\\' for c in value):
        return False
    try:
        parsed = urlsplit(value)
        return bool(parsed.scheme in {"http", "https"} and parsed.hostname
                    and not parsed.username and not parsed.password)
    except ValueError:
        return False


def normalize_web_payload(payload):
    """Preserve URLs/snippets from the provider; discard unusable evidence."""
    if not isinstance(payload, dict) or payload.get("status") != "success":
        return payload
    results, seen = [], set()
    for item in payload.get("results", []) if isinstance(payload.get("results"), list) else []:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or item.get("href")
        snippet = item.get("snippet") or item.get("body")
        if not valid_source_url(url) or not isinstance(snippet, str) or not snippet.strip() or url in seen:
            continue
        seen.add(url)
        results.append({**item, "url": url, "snippet": snippet.strip()})
    normalized = {**payload, "results": results, "count": len(results)}
    if not results:
        normalized.update(status="no_results", message="Không có kết quả web kèm URL hợp lệ và trích đoạn để kiểm chứng.")
    return normalized
