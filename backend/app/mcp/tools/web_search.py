"""
Web Search Tool - Controlled Web Search (RAG-First, Trusted Web Fallback).
Enforces agricultural safety guardrails:
- Prioritizes trusted domains (gov.vn, edu.vn, fao.org, scientific institutions).
- Blocks high-risk open-web queries (unverified pesticide dosage, chemical recipes).
- Instructs RAG-first for all MD2 VietGAP pineapple agronomy.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from html import unescape
import asyncio
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlparse
import xml.etree.ElementTree as ET

from ddgs import DDGS
from ddgs.exceptions import DDGSException
import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.citations.web_sources import normalize_web_payload, valid_source_url

logger = logging.getLogger(__name__)
VIETNAM_TZ = timezone(timedelta(hours=7))
WEB_SEARCH_BACKENDS = ("duckduckgo", "mojeek", "yahoo")
_PROVIDER_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="web-search")
_provider_job: Optional[Tuple[Tuple[str, int], asyncio.Future]] = None

# High-risk agronomic keywords that must NEVER be resolved via open web search
HIGH_RISK_AGRONOMIC_PATTERNS = [
    r"liều lượng.*thuốc",
    r"thuốc trừ sâu",
    r"thuốc bvtv",
    r"bảo vệ thực vật",
    r"hoạt chất.*trị",
    r"phun thuốc.*nồng độ",
    r"liều lượng.*phân bón",
    r"kích thích ra hoa.*hóa chất",
    r"xử lý bệnh.*hóa chất",
]

# Trusted scientific and governmental domains
TRUSTED_DOMAINS = [
    "gov.vn",
    "edu.vn",
    "fao.org",
    "iasvn.org",      # Viện KHKT Nông nghiệp Miền Nam
    "vaas.vn",        # Viện Khoa học Nông nghiệp Việt Nam
    "mard.gov.vn",    # Bộ Nông nghiệp & PTNT
    "sofri.org.vn",   # Viện Cây ăn quả Miền Nam
]

BLOCKED_SPAM_DOMAINS = [
    "shopee.vn",
    "lazada.vn",
    "facebook.com",
    "tiktok.com",
    "pinterest.com",
]


def _extract_clean_domain(url: str) -> str:
    if not url:
        return ""
    try:
        netloc = (urlparse(url).netloc or "").lower().strip()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def _strip_html(text: str) -> str:
    clean = re.sub(r"<[^>]+>", " ", unescape(text or ""))
    return re.sub(r"\s+", " ", clean).strip()


def _fallback_http_search(query: str, max_results: int) -> List[Dict[str, Any]]:
    """Fallback search via RSS feeds and Wikipedia API when DDGS fails inside Docker."""
    results: List[Dict[str, Any]] = []
    limit = min(max(max_results * 2, 5), 10)
    headers = {"User-Agent": "SmartFarmAIoT/1.0 (https://smartfarm.local)"}
    encoded_q = quote_plus(query)
    rss_urls = [
        f"https://news.google.com/rss/search?q={encoded_q}&hl=vi&gl=VN&ceid=VN:vi",
        f"https://www.bing.com/news/search?q={encoded_q}&format=rss",
    ]
    with httpx.Client(timeout=8.0, follow_redirects=True, headers=headers) as client:
        for rss_url in rss_urls:
            if len(results) >= limit:
                break
            try:
                resp = client.get(rss_url)
                if resp.status_code != 200 or not resp.text:
                    continue
                root = ET.fromstring(resp.text)
                for item in root.findall(".//item"):
                    title = _strip_html(item.findtext("title") or "")
                    link = (item.findtext("link") or "").strip()
                    desc = _strip_html(item.findtext("description") or "") or title
                    pub_date = (item.findtext("pubDate") or "").strip() or None
                    if not valid_source_url(link) or not title:
                        continue
                    results.append({
                        "title": title,
                        "href": link,
                        "body": desc,
                        "published": pub_date,
                    })
                    if len(results) >= limit:
                        break
            except Exception as exc:
                logger.debug("RSS fallback failed for %s: %s", rss_url, exc)

        if len(results) < max_results:
            for lang in ("vi", "en"):
                if len(results) >= limit:
                    break
                try:
                    wiki_url = f"https://{lang}.wikipedia.org/w/api.php"
                    resp = client.get(
                        wiki_url,
                        params={
                            "action": "query",
                            "list": "search",
                            "srsearch": query,
                            "srlimit": max_results,
                            "format": "json",
                            "utf8": 1,
                        },
                    )
                    if resp.status_code != 200:
                        continue
                    items = ((resp.json() or {}).get("query") or {}).get("search") or []
                    for entry in items:
                        title = (entry.get("title") or "").strip()
                        snippet = _strip_html(entry.get("snippet") or "")
                        if not title or not snippet:
                            continue
                        href = f"https://{lang}.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
                        results.append({
                            "title": title,
                            "href": href,
                            "body": snippet,
                            "published": entry.get("timestamp"),
                        })
                except Exception as exc:
                    logger.debug("Wikipedia fallback (%s) failed: %s", lang, exc)
    return results


def _search_provider(query: str, max_results: int):
    real_ddgs = getattr(DDGS, "__module__", "").startswith("ddgs")
    ddgs_exc: Optional[Exception] = None
    try:
        with DDGS(timeout=10) as ddgs:
            results = list(
                ddgs.text(
                    query,
                    max_results=min(max(max_results * 2, 6), 10),
                    region="wt-wt",
                    backend=",".join(WEB_SEARCH_BACKENDS),
                )
            )
        if results or not real_ddgs:
            return results
    except Exception as exc:
        ddgs_exc = exc
        if not real_ddgs:
            raise
        logger.warning("DDGS search failed (%s); trying HTTP fallback", exc)

    fallback_results = _fallback_http_search(query, max_results)
    if fallback_results:
        return fallback_results
    if ddgs_exc is not None:
        raise ddgs_exc
    return []


async def _query_provider(query: str, max_results: int):
    global _provider_job
    key = (query, max_results)
    if _provider_job is not None:
        active_key, active_fut = _provider_job
        if not active_fut.done():
            if active_key != key:
                raise RuntimeError("WORKER_BUSY")
            return await asyncio.shield(active_fut)

    loop = asyncio.get_running_loop()
    fut = loop.run_in_executor(_PROVIDER_EXECUTOR, _search_provider, query, max_results)
    _provider_job = (key, fut)

    def _clear(done_fut):
        global _provider_job
        if _provider_job is not None and _provider_job[1] is done_fut:
            _provider_job = None

    fut.add_done_callback(_clear)
    return await asyncio.shield(fut)


async def verify_publisher(source: Dict[str, Any], client: Optional[httpx.AsyncClient] = None) -> Optional[Dict[str, str]]:
    if not source or not source.get("is_trusted_source"):
        return None
    url = (source.get("url") or "").strip()
    if not valid_source_url(url):
        return None

    async def _fetch(active_client: httpx.AsyncClient) -> Optional[Dict[str, str]]:
        buf = bytearray()
        async with active_client.stream("GET", url, follow_redirects=True, timeout=5.0) as resp:
            if resp.status_code >= 400:
                return None
            async for chunk in resp.aiter_bytes():
                buf.extend(chunk)
                text = buf.decode("utf-8", errors="ignore")
                match = re.search(
                    r'<meta[^>]+(?:property|name)=["\']og:site_name["\'][^>]+content=["\']([^"\']+)["\']',
                    text,
                    re.I,
                ) or re.search(
                    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']og:site_name["\']',
                    text,
                    re.I,
                )
                if match:
                    return {"name": unescape(match.group(1)).strip(), "url": url}
                if "</head>" in text.lower() or len(buf) >= 16384:
                    break
        return None

    try:
        if client is not None:
            return await _fetch(client)
        async with httpx.AsyncClient() as owned:
            return await _fetch(owned)
    except Exception:
        return None


async def search_web(
    query: str,
    max_results: int = 5,
    limit: Optional[int] = None,
    farm_id: Optional[str] = None,
    official_only: bool = False,
    **_extra_kwargs,
) -> MCPToolResult:
    """
    Search the internet using DuckDuckGo under Controlled Web Search policy.
    Ensures safe, verifiable, and relevant results with exact retrieval provenance.
    """
    if limit is not None and isinstance(limit, int) and limit > 0:
        max_results = limit
    max_results = max(1, min(max_results, 5))
    clean_query = (query or "").strip()
    if not clean_query:
        return MCPToolResult.error("Vui lòng cung cấp từ khóa tìm kiếm (query).")

    retrieved_dt = datetime.now(VIETNAM_TZ)
    retrieved_at_str = retrieved_dt.strftime("%d/%m/%Y %H:%M:%S")
    retrieved_at_iso = retrieved_dt.isoformat()

    # 1. Guardrail: Block high-risk chemical/pesticide queries on open web
    lower_query = clean_query.lower()
    for pattern in HIGH_RISK_AGRONOMIC_PATTERNS:
        if re.search(pattern, lower_query):
            logger.warning(f"Blocked high-risk web search query: '{clean_query}'")
            return MCPToolResult.json_result({
                "status": "blocked_by_safety_policy",
                "policy": "RAG-FIRST_AGRONOMIC_SAFETY",
                "message": (
                    "Hệ thống Smart Farm áp dụng chính sách 'Controlled Web Search (RAG-First)': "
                    "Tuyệt đối không sử dụng tìm kiếm web mở để đưa ra khuyến nghị về liều lượng phân bón, "
                    "thuốc BVTV, hoặc hóa chất kích thích sinh trưởng chưa được kiểm chứng. "
                    "Vui lòng sử dụng công cụ 'knowledge.search' để tra cứu tài liệu quy trình VietGAP đã được thẩm định "
                    "hoặc tham vấn ý kiến kỹ sư nông nghiệp phụ trách."
                ),
                "query": clean_query,
                "suggested_action": "knowledge.search",
            })

    # 2. Execute search with single-flight provider + HTTP fallback
    try:
        raw_results = []
        provider_results = await _query_provider(clean_query, max_results)
        for r in provider_results:
            url = (r.get("href") or r.get("url") or "").strip()
            if not valid_source_url(url):
                continue
            domain = _extract_clean_domain(url)
            if any(domain == bad or domain.endswith("." + bad) for bad in BLOCKED_SPAM_DOMAINS):
                continue
            pub_date = r.get("date") or r.get("published") or None
            if isinstance(pub_date, str):
                pub_date = pub_date.strip() or None
            raw_results.append({
                "title": (r.get("title") or "").strip(),
                "snippet": (r.get("body") or r.get("snippet") or "").strip(),
                "url": url,
                "domain": domain,
                "published_date": pub_date,
                "retrieved_at": retrieved_at_str,
                "retrieved_at_iso": retrieved_at_iso,
                "is_trusted_source": any(domain == dom or domain.endswith("." + dom) for dom in TRUSTED_DOMAINS),
            })

        if official_only:
            raw_results = [r for r in raw_results if r["is_trusted_source"]]
            if not raw_results:
                return MCPToolResult.json_result({
                    "status": "no_results",
                    "message": "Không tìm thấy nguồn chính thống (.gov.vn, .edu.vn, fao.org) phù hợp.",
                    "warnings": ["Không tìm thấy nguồn chính thống đã xác minh cho truy vấn này."],
                    "results": [],
                    "query": clean_query,
                    "retrieved_at": retrieved_at_str,
                })

        if not raw_results:
            return MCPToolResult.json_result({
                "status": "no_results",
                "message": "Không tìm thấy kết quả phù hợp trên Internet.",
                "results": [],
                "query": clean_query,
                "retrieved_at": retrieved_at_str,
            })

        # Sort trusted sources (.gov.vn, .edu.vn, fao.org) first
        sorted_results = sorted(raw_results, key=lambda x: x["is_trusted_source"], reverse=True)
        final_results = sorted_results[:max_results]

        return MCPToolResult.json_result(normalize_web_payload({
            "status": "success",
            "results": final_results,
            "count": len(final_results),
            "query": clean_query,
            "retrieved_at": retrieved_at_str,
            "retrieved_at_iso": retrieved_at_iso,
            "provenance": {
                "engine": "DuckDuckGo/RSS/Wiki",
                "policy": "CONTROLLED_WEB_SEARCH",
                "trusted_count": sum(1 for r in final_results if r["is_trusted_source"]),
                "retrieved_at": retrieved_at_str,
            },
        }))
    except DDGSException as e:
        if "no results" in str(e).lower():
            return MCPToolResult.json_result({
                "status": "no_results",
                "message": "Không tìm thấy kết quả phù hợp trên Internet.",
                "results": [],
                "query": clean_query,
                "retrieved_at": retrieved_at_str,
            })
        logger.error(f"Web search provider error: {e}")
        return MCPToolResult.json_result({
            "status": "error",
            "message": f"Tìm kiếm web thất bại hoặc bị gián đoạn: {str(e)}",
            "results": [],
            "query": clean_query,
            "retrieved_at": retrieved_at_str,
        })
    except Exception as e:
        logger.error(f"Web search error: {e}")
        return MCPToolResult.json_result({
            "status": "error",
            "message": f"Tìm kiếm web thất bại hoặc bị gián đoạn: {str(e)}",
            "results": [],
            "query": clean_query,
            "retrieved_at": retrieved_at_str,
        })


def register_web_search_tools() -> None:
    """Register controlled web search tool."""
    tool_registry.register(
        name="web.search",
        description=(
            "Tìm kiếm thông tin động trên Internet (giá cả thị trường nông sản, thời tiết, văn bản quy định mới). "
            "CHÍNH SÁCH: Ưu tiên knowledge.search cho mọi kỹ thuật canh tác dứa MD2 VietGAP. "
            "KHÔNG sử dụng để tìm kiếm liều lượng phân bón, thuốc bảo vệ thực vật hoặc phác đồ xử lý bệnh."
        ),
        handler=search_web,
        input_schema=ToolInputSchema(
            properties={
                "query": {
                    "type": "string",
                    "description": "Từ khóa tìm kiếm (ví dụ: 'giá dứa MD2 Tiền Giang tuần này', 'quy định nhập khẩu dứa EU 2026')",
                },
                "max_results": {"type": "integer", "description": "Số lượng kết quả tối đa (mặc định 5)", "default": 5},
            },
            required=["query"],
        ),
        required_permission="ai.web_search.use",
        category="knowledge",
        tags=["web", "search", "market", "policy"],
    )
