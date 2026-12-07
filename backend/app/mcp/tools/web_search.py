"""
Web Search Tool - Controlled Web Search (RAG-First, Trusted Web Fallback).
Enforces agricultural safety guardrails:
- Prioritizes trusted domains (gov.vn, edu.vn, fao.org, scientific institutions).
- Blocks high-risk open-web queries (unverified pesticide dosage, chemical recipes).
- Instructs RAG-first for all MD2 VietGAP pineapple agronomy.
"""

from datetime import datetime, timedelta, timezone
import asyncio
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


def _search_provider(query: str, max_results: int):
    with DDGS(timeout=10) as ddgs:
        return list(ddgs.text(query, max_results=max(max_results * 2, 8), region="vn-vi"))


async def search_web(
    query: str,
    max_results: int = 5,
    limit: Optional[int] = None,
    farm_id: Optional[str] = None,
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

    # 2. Execute search with DuckDuckGo
    try:
        raw_results = []
        provider_results = await asyncio.to_thread(_search_provider, clean_query, max_results)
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
                "engine": "DuckDuckGo",
                "policy": "CONTROLLED_WEB_SEARCH",
                "trusted_count": sum(1 for r in final_results if r["is_trusted_source"]),
                "retrieved_at": retrieved_at_str,
            },
        }))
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
