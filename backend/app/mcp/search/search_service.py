"""
Dynamic Tool Search Service (Microsoft Foundry Architecture).
Performs BM25 search with agricultural domain synonym expansion,
strict RBAC permission pre-filtering, and pinned tool inclusion.
"""

import logging
import time
import asyncio
from typing import Dict, List, Optional, Set, Tuple, Any

from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.types import MCPTool
from app.mcp.search.indexer import (
    ToolCatalogIndexer,
    normalize_search_text,
    remove_vietnamese_accents,
    tokenize,
)

logger = logging.getLogger(__name__)

# Domain-specific Vietnamese agricultural synonym & intent mappings
AGRONOMIC_TOOL_SYNONYMS: Dict[str, List[str]] = {
    # Soil moisture & telemetry
    "thông số cảm biến": ["database.query_sensors", "telemetry", "sensor"],
    "chỉ số cảm biến": ["database.query_sensors", "telemetry", "sensor"],
    "số đo cảm biến": ["database.query_sensors", "telemetry", "sensor"],
    "số liệu cảm biến": ["database.query_sensors", "telemetry", "sensor"],
    "dữ liệu cảm biến": ["database.query_sensors", "telemetry", "sensor"],
    "thông số nông trại": ["database.query_sensors", "telemetry"],
    "cảm biến hiện tại": ["database.query_sensors", "telemetry"],
    "quan trắc": ["database.query_sensors", "telemetry"],
    "độ ẩm đất": ["database.query_sensors", "soil_moisture", "telemetry", "cảm biến đất", "thingsboard"],
    "đo ẩm": ["database.query_sensors", "soil_moisture"],
    "độ ẩm": ["database.query_sensors", "telemetry"],
    "nhiệt độ": ["database.query_sensors", "weather.get_current", "telemetry"],
    "cảm biến": ["database.query_sensors", "database.get_devices"],
    "thiết bị": ["database.get_devices"],
    "lịch sử cảm biến": ["database.query_sensors"],
    "telemetry": ["database.query_sensors"],

    # Irrigation & Pump control (real-time farm state & hardware)
    "bơm tưới": ["device.control", "irrigation.analyze_need", "bơm", "tưới"],
    "bật bơm": ["device.control"],
    "tắt bơm": ["device.control"],
    "nút bơm": ["device.control"],
    "công tắc bơm": ["device.control"],
    "nhu cầu nước": ["irrigation.analyze_need", "fao56"],
    "cân bằng nước": ["irrigation.analyze_need", "fao56"],
    "fao56": ["irrigation.analyze_need"],
    "van tưới": ["device.control"],

    # Agronomic Irrigation & Cultivation Guidelines -> RAG Knowledge
    "chu kỳ tưới": ["knowledge.search"],
    "tần suất tưới": ["knowledge.search"],
    "kỹ thuật tưới": ["knowledge.search"],
    "mùa khô": ["knowledge.search"],
    "nắng hạn": ["knowledge.search"],
    "bao nhiêu ngày": ["knowledge.search"],
    "tưới bao lâu": ["knowledge.search"],
    "lên luống": ["knowledge.search"],
    "cách trồng": ["knowledge.search"],
    "kỹ thuật trồng": ["knowledge.search"],
    "kỹ thuật canh tác": ["knowledge.search"],
    "canh tác": ["knowledge.search"],
    "chăm sóc dứa": ["knowledge.search"],
    "cây dứa": ["knowledge.search"],
    "dứa md2": ["knowledge.search"],
    "hướng dẫn": ["knowledge.search"],

    # VietGAP Cultivation Journal (C.1 - C.4)
    "nhật ký": ["vietgap.create_draft", "vietgap.get_form", "vietgap.confirm_record"],
    "vietgap": ["knowledge.search", "vietgap.get_form", "vietgap.create_draft", "vietgap.check_completeness"],
    "bón phân": ["knowledge.search", "vietgap.create_draft", "vietgap.get_form"],
    "phun thuốc": ["vietgap.create_draft", "vietgap.get_form"],
    "thu hoạch": ["vietgap.create_draft", "forecast.predict_yield"],
    "làm đất": ["knowledge.search", "vietgap.create_draft", "vietgap.get_form"],
    "giống dứa": ["knowledge.search", "vietgap.create_draft", "vietgap.get_form"],
    "vật tư": ["vietgap.create_draft", "vietgap.check_completeness"],

    # Pineapple diseases & RAG Knowledge
    "bệnh thối nõn": ["knowledge.search", "classify_pineapple_disease", "phytophthora"],
    "thối nõn": ["knowledge.search", "phytophthora", "classify_pineapple_disease"],
    "thối tim": ["knowledge.search", "classify_pineapple_disease"],
    "héo đỏ": ["knowledge.search", "classify_pineapple_disease"],
    "sâu bệnh": ["knowledge.search", "classify_pineapple_disease"],
    "chẩn đoán bệnh": ["classify_pineapple_disease", "knowledge.search"],
    "triệu chứng": ["knowledge.search", "classify_pineapple_disease"],
    "phytophthora": ["knowledge.search", "DOC-004"],
    "quy trình": ["knowledge.search", "DOC-001"],
    "tra cứu": ["knowledge.search"],
    "tài liệu": ["knowledge.search"],

    # Weather
    "thời tiết": ["weather.get_current", "weather.get_forecast"],
    "dự báo thời tiết": ["weather.get_forecast"],
    "mưa": ["weather.get_forecast", "weather.get_current"],
    "nắng": ["weather.get_current"],

    # Reporting & Filesystem
    "báo cáo": ["filesystem.write_report", "filesystem.list_reports"],
    "xuất báo cáo": ["filesystem.write_report"],
    "danh sách báo cáo": ["filesystem.list_reports"],

    # Traceability & QR

    # Farm & Plot management
    "trang trại": ["farm.list", "farm.get"],
    "nông trại": ["farm.list", "farm.get"],
    "lô": ["plot.list"],
    "thửa": ["plot.list"],
    "phân khu": ["plot.list"],
    "plot": ["plot.list"],

    # User & Administration
    "người dùng": ["user.list", "user.get"],
    "nhân sự": ["user.list", "user.get"],
    "tài khoản": ["user.list", "user.get"],
    "vô hiệu hóa": ["user.deactivate"],
    "khóa tài khoản": ["user.deactivate"],

    # Knowledge Document & Chunks
    "chunks": ["document.get_chunks", "knowledge.search"],
    "đoạn trích": ["document.get_chunks", "knowledge.search"],
    "chi tiết tài liệu": ["document.get", "document.get_chunks"],

    # Pump history & Device detail
    "lịch sử bơm": ["pump.get_history", "device.control"],
    "chi tiết thiết bị": ["database.get_devices"],

    # Notifications & Alarms
    "cảnh báo": ["database.get_alarms", "notification.list", "notification.send"],
    "alarm": ["database.get_alarms"],
    "thông báo": ["notification.list", "notification.mark_read", "notification.send"],
    "hộp thư": ["notification.list", "notification.mark_read"],
    "đã đọc": ["notification.mark_read"],
    "gửi email": ["notification.send"],
    "webhook": ["notification.send"],

    # Web Search & Forecasting
    "tìm trên mạng": ["web.search"],
    "internet": ["web.search"],
    "google": ["web.search"],
    "thị trường": ["web.search"],
    "giá cả": ["web.search"],
    "tin tức": ["web.search"],
    "vi khí hậu": ["weather.get_forecast"],
    "môi trường nhà màng": ["weather.get_forecast"],
    "năng suất": ["forecast.predict_yield"],
    "sản lượng": ["forecast.predict_yield"],

    # Table & TOC & System Tools
    "bảng số liệu": ["table.query"],
    "mục lục": ["toc.query"],
    "chương": ["toc.query"],
    "đọc file": ["filesystem.read_file"],
    "tìm công cụ": ["system.search_tools"],
    "tạo công cụ": ["system.request_tool_creation"],

    # Location & Coordinates
    "tọa độ": ["farm_location_update", "farm_location_get"],
    "vị trí": ["farm_location_update", "farm_location_get"],
    "chuyển vị trí": ["farm_location_update"],
    "đổi tọa độ": ["farm_location_update"],
    "thay đổi tọa độ": ["farm_location_update"],
    "đổi gps": ["farm_location_update"],
    "thay đổi gps": ["farm_location_update"],
    "cập nhật gps": ["farm_location_update"],
    "chỉnh gps": ["farm_location_update"],
    "sửa gps": ["farm_location_update"],
    "vĩ độ": ["farm_location_update"],
    "kinh độ": ["farm_location_update"],
    "gps": ["farm_location_update", "farm_location_get"],
}


class ToolSearchService:
    """Orchestrates dynamic tool discovery with RBAC enforcement and BM25 ranking."""

    def __init__(self, indexer: Optional[ToolCatalogIndexer] = None, semantic_index=None):
        self.indexer = indexer or ToolCatalogIndexer()
        self.semantic_index = semantic_index
        self._catalog_signature = None
        self._known_external_tools = {}

    def update_catalog(self, tools: List[MCPTool]) -> None:
        """Re-indexes the tool catalog."""
        self.indexer.build_index(tools)
        self._catalog_signature = self._signature(tools)

    @staticmethod
    def _signature(tools):
        from app.mcp.search.semantic_index import tool_search_text
        return tuple(sorted((t.name, tool_search_text(t)) for t in tools))

    def _expand_query_synonyms(self, query: str) -> List[str]:
        """Expands user query with agricultural domain synonyms."""
        query_norm = normalize_search_text(query)
        expanded_terms = tokenize(query)

        for phrase, targets in AGRONOMIC_TOOL_SYNONYMS.items():
            phrase_norm = normalize_search_text(phrase)
            if phrase_norm in query_norm:
                for target in targets:
                    expanded_terms.extend(tokenize(target))

        return list(set(expanded_terms))

    def _check_permission(self, tool: MCPTool, context: Optional[ToolExecutionContext]) -> bool:
        """
        Enforces Zero-Trust: If user lacks tool's required_permission,
        it is NEVER exposed in the search candidates.
        """
        if not tool.required_permission:
            return True
        if not context:
            # When context is missing, only allow L0 tools without permission
            return False
        # Admin has broad execution permissions
        if getattr(context, "user_role", "").lower() == "admin":
            return True
        user_perms = set(getattr(context, "permissions", []))
        return tool.required_permission in user_perms

    def search_tools(
        self,
        query: str,
        all_tools: List[MCPTool],
        context: Optional[ToolExecutionContext] = None,
        top_k: int = 5,
        min_score: float = 0.05,
        expand_query: bool = True,
        include_pinned: bool = True,
    ) -> Tuple[List[MCPTool], Dict[str, Any]]:
        """
        Discovers the most relevant tools for a given user query.
        Returns (ranked_tools, diagnostic_metadata).
        """
        t0 = time.perf_counter()
        if self._signature(all_tools) != self._catalog_signature:
            self.update_catalog(all_tools)

        # 1. Expand query with domain synonyms
        query_tokens = self._expand_query_synonyms(query) if expand_query else tokenize(query)

        # 2. Strict RBAC Pre-Filtering
        authorized_tools = [t for t in all_tools if self._check_permission(t, context)]
        unauthorized_count = len(all_tools) - len(authorized_tools)

        # 3. Score all authorized tools
        scores: Dict[str, float] = {}
        for tool in authorized_tools:
            bm25_score = self.indexer.score(query_tokens, tool.name)
            
            # Name exact/sub-match boost
            norm_name = normalize_search_text(tool.name)
            if any(t in norm_name for t in query_tokens):
                bm25_score += 1.5

            # Pinned read-only tools get a gentle boost
            if tool.pin and include_pinned:
                bm25_score += 0.5

            if bm25_score >= min_score or tool.pin and include_pinned:
                scores[tool.name] = bm25_score

        # 4. Rank by relevance score descending
        sorted_names = sorted(scores.keys(), key=lambda n: scores[n], reverse=True)
        top_names = sorted_names[:top_k]

        current_tools = {t.name: t for t in authorized_tools}
        ranked_tools = [current_tools[name] for name in top_names]

        # 5. Measure latency & metadata
        dur_ms = round((time.perf_counter() - t0) * 1000, 2)
        meta = {
            "query": query,
            "query_tokens": query_tokens,
            "total_tools_in_catalog": len(all_tools),
            "authorized_tools_count": len(authorized_tools),
            "unauthorized_filtered_count": unauthorized_count,
            "candidates_found": len(ranked_tools),
            "search_latency_ms": dur_ms,
            "top_scores": {name: round(scores.get(name, 0.0), 3) for name in top_names},
            "top_k": top_k,
        }

        return ranked_tools, meta

    def _semantic(self):
        if self.semantic_index is None:
            from pathlib import Path
            from app.core.config import settings
            from app.mcp.search.semantic_index import ToolSemanticIndex
            self.semantic_index = ToolSemanticIndex(cache_path=Path(settings.tool_search_embedding_cache))
        return self.semantic_index

    async def warmup(self, tools):
        from app.core.config import settings
        if settings.tool_search_embedding_enabled:
            catalog = {t.name: t for t in tools if t.name != "system.search_tools"}
            catalog.update(self._known_external_tools)
            await self._semantic().rank(None, list(catalog.values()))

    async def search_tools_hybrid(
        self, query: str, all_tools: List[MCPTool],
        context: Optional[ToolExecutionContext] = None, top_k: int = 3,
    ) -> Tuple[List[MCPTool], Dict[str, Any]]:
        """RBAC-filtered lexical/vector rankings fused by rank, never raw scores."""
        from app.core.config import settings
        started = time.perf_counter()
        tools = [t for t in all_tools if t.name != "system.search_tools" and t.availability_status == "READY"]
        self._known_external_tools.update({t.name: t for t in tools if t.source_type == "EXTERNAL"})
        lexical, meta = self.search_tools(query, tools, context, top_k=max(1, len(tools)),
                                          expand_query=True, include_pinned=False)
        authorized = {t.name: t for t in tools if self._check_permission(t, context)}
        meta["retrieval_method"] = "bm25"
        semantic = []
        if settings.tool_search_embedding_enabled and authorized and query.strip():
            try:
                scores = await asyncio.wait_for(
                    self._semantic().rank(query, tools, ready_only=True), timeout=settings.tool_search_embedding_timeout,
                )
                semantic = sorted(
                    (name for name, score in scores.items()
                     if name in authorized and score >= settings.tool_search_semantic_min_score),
                    key=lambda name: scores[name], reverse=True,
                )
                meta["semantic_scores"] = {name: round(scores[name], 4) for name in semantic[:top_k]}
                meta["retrieval_method"] = "hybrid_rrf"
            except Exception as exc:
                meta["semantic_fallback"] = type(exc).__name__
                meta["semantic_fallback_reason"] = "embedding_timeout" if isinstance(exc, TimeoutError) else {
                    "Tool catalog warmup pending":"catalog_not_ready",
                    "Tool embedding worker busy":"worker_busy",
                    "Tool embedding model changed; warmup pending":"model_changed",
                }.get(str(exc), "embedding_error")
                logger.warning("Tool semantic search unavailable (%s); using BM25", type(exc).__name__)
        fused = {}
        for ranking in ([t.name for t in lexical], semantic):
            for rank, name in enumerate(ranking, 1):
                fused[name] = fused.get(name, 0.0) + 1.0 / (60 + rank)
        # Telemetry-first policy for live/field sensor reading queries (never route live sensor checks to knowledge.search)
        from app.agents.intent_router import is_agronomic_knowledge_query
        from app.sensors.sensor_registry import extract_requested_metrics

        norm_q_no_acc = remove_vietnamese_accents(normalize_search_text(query))
        is_knowledge_q = is_agronomic_knowledge_query(query) or any(
            kw in norm_q_no_acc
            for kw in (
                "thich hop", "phu hop", "ly tuong", "toi uu", "tieu chuan",
                "khuyen nghi", "tu van", "so sanh", "cach trong", "ky thuat", "quy trinh",
            )
        )
        is_device_list_q = any(
            kw in norm_q_no_acc
            for kw in ("liet ke", "danh sach", "co nhung", "bao nhieu thiet bi", "bao nhieu cam bien", "thiet bi nao", "cam bien nao")
        )
        has_live_sensor_intent = (
            not is_knowledge_q
            and not is_device_list_q
            and (
                any(
                    kw in norm_q_no_acc
                    for kw in (
                        "thong so cam bien", "chi so cam bien", "so do cam bien", "so lieu cam bien",
                        "du lieu cam bien", "cam bien hien tai", "cam bien moi nhat", "quan trac",
                        "thong so moi truong", "thong so nong trai", "sensor data", "latest sensor",
                    )
                )
                or (
                    "cam bien" in norm_q_no_acc
                    and any(kw in norm_q_no_acc for kw in ("hien tai", "moi nhat", "gan nhat", "thong so", "chi so", "du lieu", "so do", "gio qua"))
                )
                or (
                    bool(extract_requested_metrics(query, allow_history_fallback=False))
                    and any(kw in norm_q_no_acc for kw in ("hien tai", "moi nhat", "gan nhat", "gio qua", "ngay qua", "do tai", "do duoc", "tram"))
                    and not any(kw in norm_q_no_acc for kw in ("du bao", "thoi tiet", "tuoi", "fao", "bom"))
                )
            )
        )
        if has_live_sensor_intent and "database.query_sensors" in fused:
            top_score = max(fused.values(), default=0.0)
            if fused["database.query_sensors"] <= top_score:
                fused["database.query_sensors"] = top_score + 0.005
        elif is_knowledge_q and "knowledge.search" in fused and "database.query_sensors" in fused:
            if fused["database.query_sensors"] >= fused["knowledge.search"]:
                fused["knowledge.search"] = fused["database.query_sensors"] + 0.005

        # RAG-first policy: prioritize knowledge.search over web.search unless query explicitly asks for web/news/market prices
        norm_q = normalize_search_text(query)
        explicit_web = any(
            kw in norm_q
            for kw in (
                "internet", "google", "tren mang", "tren web", "tim web", "tra web",
                "web search", "tin tuc", "gia ca", "gia dua", "thi truong", "xuat khau",
            )
        )
        if explicit_web and "web.search" in fused:
            top_score = max(fused.values(), default=0.0)
            if fused["web.search"] <= top_score:
                fused["web.search"] = top_score + 0.005
        elif not explicit_web and "knowledge.search" in fused and "web.search" in fused:
            if fused["web.search"] >= fused["knowledge.search"]:
                fused["knowledge.search"] = fused["web.search"] + 0.005
        names = sorted(fused, key=lambda name: fused[name], reverse=True)[:max(1, top_k)]
        meta["top_scores"] = {name: round(fused[name], 6) for name in names}
        meta["top_k"] = top_k
        meta["candidates_found"] = len(names)
        meta["search_latency_ms"] = round((time.perf_counter() - started) * 1000, 2)
        return [authorized[name] for name in names], meta
