"""
Web Search Tool - Controlled Web Search (RAG-First, Trusted Web Fallback).
Enforces agricultural safety guardrails:
- Prioritizes trusted domains (gov.vn, edu.vn, fao.org, scientific institutions).
- Blocks high-risk open-web queries (unverified pesticide dosage, chemical recipes).
- Instructs RAG-first for all MD2 VietGAP pineapple agronomy.
"""

from datetime import datetime, timedelta, timezone
<<<<<<< HEAD
import asyncio
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
import logging
import re
from typing import List, Optional
from urllib.parse import urlparse

from ddgs import DDGS

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.citations.web_sources import normalize_web_payload, valid_source_url

logger = logging.getLogger(__name__)
VIETNAM_TZ = timezone(timedelta(hours=7))
<<<<<<< HEAD
_provider_job = None
_provider_key = None
# DDGS auto includes encyclopedia engines that interpret wt-wt as language
# "wt" and construct wt.wikipedia.org. Use global-capable Web engines only;
# source trust and publisher policy remain independent of search providers.
WEB_SEARCH_BACKENDS = ('duckduckgo', 'mojeek', 'yahoo')
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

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


<<<<<<< HEAD
def _search_provider(query: str, max_results: int):
    with DDGS(timeout=10) as ddgs:
        # The request may be Vietnamese while its authoritative source is not.
        # A Vietnamese country/language restriction silently excludes those
        # results; source-host/publisher validation below still enforces policy.
        return list(ddgs.text(query, max_results=max(max_results * 2, 8), region="wt-wt",
                              backend=','.join(WEB_SEARCH_BACKENDS)))


async def _query_provider(query, max_results):
    """Retain one provider job after cancellation instead of spawning retries."""
    global _provider_job, _provider_key
    key=(query,max_results)
    if _provider_job is not None and not _provider_job.done():
        if key!=_provider_key:raise RuntimeError('WEB_SEARCH_WORKER_BUSY')
    else:
        _provider_key=key
        _provider_job=asyncio.create_task(asyncio.to_thread(_search_provider,query,max_results))
        _provider_job.add_done_callback(lambda task:None if task.cancelled() else task.exception())
    return await asyncio.shield(_provider_job)

async def verify_publisher(source, *, client=None):
    """A domain prior alone is not proof. Record the fetched page's issuer claim."""
    from app.core.http_client import background_http_client
    from html.parser import HTMLParser
    class Metadata(HTMLParser):
        issuer=None
        def handle_starttag(self,tag,attrs):
            values=dict(attrs)
            if tag=='meta' and values.get('property')=='og:site_name':self.issuer=(values.get('content') or '').strip()[:300]
    if not source['is_trusted_source']:return None
    try:
        if client is None:
            async with background_http_client(timeout=3,follow_redirects=False) as owned:
                return await verify_publisher(source,client=owned)
        import codecs
        parser=Metadata();decoder=codecs.getincrementaldecoder('utf-8')(errors='replace');read=0
        async with client.stream('GET',source['url']) as response:
            response.raise_for_status()
            if 'text/html' not in response.headers.get('content-type',''):return None
            async for chunk in response.aiter_bytes():
                part=chunk[:max(0,100000-read)];read+=len(part)
                parser.feed(decoder.decode(part))
                if parser.issuer:
                    return {'name':parser.issuer,'source_url':source['url'],'basis':'issuer claimed in fetched og:site_name + institutional domain prior; not independent accreditation'}
                if read>=100000:break
    except Exception:pass
    return None


=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
async def search_web(
    query: str,
    max_results: int = 5,
    limit: Optional[int] = None,
    farm_id: Optional[str] = None,
<<<<<<< HEAD
    official_only: bool = False,
    **_extra_kwargs,
) -> MCPToolResult:
    """
    Search the internet using DDGS Web engines under Controlled Web Search policy.
=======
    **_extra_kwargs,
) -> MCPToolResult:
    """
    Search the internet using DuckDuckGo under Controlled Web Search policy.
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
    Ensures safe, verifiable, and relevant results with exact retrieval provenance.
    """
    if limit is not None and isinstance(limit, int) and limit > 0:
        max_results = limit
<<<<<<< HEAD
    max_results = max(1, min(max_results, 5))
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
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

    # 2. Execute search with DuckDuckGo
    try:
        raw_results = []
<<<<<<< HEAD
        search_query=clean_query+(' (site:fao.org OR site:gov.vn OR site:edu.vn)' if official_only else '')
        provider_results = await _query_provider(search_query, max_results)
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
=======
        with DDGS() as ddgs:
            for r in ddgs.text(clean_query, max_results=max(max_results * 2, 8), region="vn-vi"):
                url = (r.get("href") or r.get("url") or "").strip()
                if not url.startswith(("http://", "https://")):
                    continue
                if any(bad in url.lower() for bad in BLOCKED_SPAM_DOMAINS):
                    continue

                domain = _extract_clean_domain(url)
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
                    "is_trusted_source": any(dom in url.lower() for dom in TRUSTED_DOMAINS),
                })
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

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
        if official_only:
            inspected=[source for source in sorted_results if source['is_trusted_source']][:max_results]
            from app.core.http_client import background_http_client
            claims=[]
            if inspected:
                async with background_http_client(timeout=3,follow_redirects=False) as client:
                    claims=await asyncio.gather(*(verify_publisher(source,client=client) for source in inspected))
            sorted_results=[{**source,'publisher':claim['name'],'publisher_provenance':claim} for source,claim in zip(inspected,claims) if claim]
        final_results = sorted_results[:max_results]

        return MCPToolResult.json_result(normalize_web_payload({
            "status": "success" if final_results else "no_results",
            "results": final_results,
            "count": len(final_results),
            "official_only":official_only,
            "source_assessment":'Institutional host and fetched publisher claim; snippet only, not full-text verification' if official_only else 'Search results; official status not established',
            "warnings":['Chưa xác minh được nguồn chính thức phù hợp; không nâng nguồn thương mại thành chính thức.'] if official_only and not final_results else [],
            "query": clean_query,
            "retrieved_at": retrieved_at_str,
            "retrieved_at_iso": retrieved_at_iso,
            "provenance": {
                "engine": "DDGS (explicit Web backend pool)",
                "configured_backends": list(WEB_SEARCH_BACKENDS),
                "policy": "CONTROLLED_WEB_SEARCH",
                "trusted_count": sum(1 for r in final_results if r["is_trusted_source"]),
                "retrieved_at": retrieved_at_str,
            },
        }))
    except Exception as e:
        logger.error(f"Web search error: {e}")
        from ddgs.exceptions import DDGSException
        empty=isinstance(e,DDGSException) and str(e).strip().casefold().rstrip('.')=='no results found'
        return MCPToolResult.json_result({
            "status": "no_results" if empty else "error",
            "message": "Lượt tìm kiếm này chưa tìm thấy nguồn phù hợp; không chứng minh thông tin không tồn tại." if empty else f"Tìm kiếm web thất bại hoặc bị gián đoạn: {str(e)}",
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
            "Bổ sung nguồn công khai cho phần câu hỏi mà knowledge.search chưa có đủ bằng chứng, nếu chính sách cho phép. "
            "CHÍNH SÁCH: Ưu tiên knowledge.search cho mọi kỹ thuật canh tác dứa MD2 VietGAP. "
            "KHÔNG sử dụng để tìm kiếm liều lượng phân bón, thuốc bảo vệ thực vật hoặc phác đồ xử lý bệnh."
        ),
        handler=search_web,
        input_schema=ToolInputSchema(
            properties={
                "query": {
                    "type": "string",
                    "description": "Từ khóa cho thông tin người dùng đang hỏi hoặc phần dữ liệu còn thiếu; giữ đúng đối tượng, đại lượng và thời gian của yêu cầu.",
                },
                "max_results": {"type": "integer", "description": "Số lượng kết quả tối đa (mặc định 5)", "default": 5},
                "official_only":{"type":"boolean","default":True,"description":"Chỉ nguồn tổ chức có provenance cơ quan phát hành; không đủ nguồn thì trả ít hơn và cảnh báo."},
            },
            required=["query"],
        ),
        required_permission="ai.web_search.use",
        category="knowledge",
        tags=["web", "search", "market", "policy"],
    )
