"""
Query Processor & Decomposition Module for Smart Farm AIoT.
Classifies queries into atomic vs complex, performs context-preserving sub-query decomposition with timeouts and fallback.
"""

import asyncio
import json
import logging
import re
import uuid
from typing import List, Optional

from app.core.config import settings
from app.rag.models import SubQuery
from app.rag.errors import QueryDecompositionError

logger = logging.getLogger(__name__)


class QueryProcessor:
    """Analyzes and conditionally decomposes user agronomy queries."""

    COMPLEX_INDICATORS = [
        " và ", " đồng thời ", " kết hợp ", " so sánh ", " khác gì ",
        " nếu ", " thì ", " giai đoạn ", " quy trình ", " ngoài ra "
    ]

    OTHER_CROP_MARKERS = (
        ("xà lách", "lettuce"),
        ("cà chua", "tomato"),
        ("lúa", "rice"),
        ("cà phê", "coffee"),
        ("sầu riêng", "durian"),
        ("thanh long", "dragon fruit"),
    )

    @classmethod
    def supports_explicit_crop(cls, query: str, candidate_text: str) -> bool:
        """Reject off-crop chunks when user explicitly asks about pineapple (or another specific crop)."""
        q = (query or "").casefold()
        c = (candidate_text or "").casefold()
        if not q or not c:
            return True
        asks_pineapple = any(term in q for term in ("dứa", "khóm", "thơm", "pineapple", "md2", "queen"))
        if asks_pineapple:
            has_pineapple = any(term in c for term in ("dứa", "khóm", "thơm", "pineapple", "ananas", "md2", "queen"))
            if has_pineapple:
                return True
            for vi_term, en_term in cls.OTHER_CROP_MARKERS:
                if vi_term in c or en_term in c:
                    return False
        return True

    def __init__(
        self,
        enabled: Optional[bool] = None,
        max_sub_queries: Optional[int] = None,
        timeout: Optional[int] = None
    ):
        self.enabled = enabled if enabled is not None else settings.query_decomposition_enabled
        self.max_sub_queries = max_sub_queries or settings.max_sub_queries
        self.timeout = timeout or settings.query_decomposition_timeout

    def is_complex_query(self, query: str) -> bool:
        """Heuristic check to determine if a query is complex or atomic."""
        q_lower = query.lower()
        if len(query.split()) < 7:
            # Short questions are almost always atomic
            return False

        has_conjunction = any(ind in q_lower for ind in self.COMPLEX_INDICATORS)
        has_multiple_questions = query.count("?") > 1 or query.count(",") >= 2
        return has_conjunction or has_multiple_questions

    def _extract_context(self, query: str) -> dict:
        """Infers agronomic context from query text."""
        q_lower = query.lower()
        
        # Cultivar
        cultivar = "MD2" if "md2" in q_lower or "md-2" in q_lower else ("Queen" if "queen" in q_lower else None)
        
        # Crop
        crop = "lettuce" if "xà lách" in q_lower or "lettuce" in q_lower else "pineapple"

        # Growth stage
        growth_stage = None
        if "ra hoa" in q_lower or "xử lý hoa" in q_lower or "flowering" in q_lower:
            growth_stage = "flowering"
        elif ("chồi" in q_lower or "lên líp" in q_lower or "trồng" in q_lower
              or re.search(r'\b(?:shoots?|suckers?|slips?|crowns?|seedlings?|planting)\b', q_lower)):
            growth_stage = "planting"
        elif "thu hoạch" in q_lower or "chín" in q_lower or "brix" in q_lower or "harvest" in q_lower:
            growth_stage = "harvest"

        # Topic
        topic = None
        if re.search(r'\bph\b|\bsoil\b', q_lower) or "đất" in q_lower:
            topic = "soil"
        elif "nhiệt độ" in q_lower or "độ ẩm" in q_lower or "thời tiết" in q_lower:
            topic = "environment"
        elif "bệnh" in q_lower or "héo đỏ" in q_lower or "rệp sáp" in q_lower:
            topic = "diseases"
        elif "phân" in q_lower or "đạm" in q_lower or "kali" in q_lower or "npk" in q_lower:
            topic = "fertilizer"
            
        # Additional Context Extractors
        plant_age = None
        age_match = re.search(r'(\d+)\s*tháng(?:\s*tuổi)?', q_lower)
        if age_match:
            plant_age = age_match.group(1)
            
        production_system = None
        if "thủy canh" in q_lower:
            production_system = "hydroponics"
        elif "nhà kính" in q_lower:
            production_system = "greenhouse"
            
        transport_method = None
        if "vận chuyển xa" in q_lower or "xuất khẩu" in q_lower:
            transport_method = "export"

        return {
            "crop": crop,
            "cultivar": cultivar,
            "growth_stage": growth_stage,
            "region": "Vietnam",
            "topic": topic,
            "applicability": {
                "plant_age": plant_age,
                "production_system": production_system,
                "transport_method": transport_method
            }
        }

    async def process(self, query: str) -> List[SubQuery]:
        """Analyzes query and produces structured sub-queries with context preservation."""
        clean_query = query.strip()
        context = self._extract_context(clean_query)

        # 1. If decomposition is disabled or query is atomic -> return single SubQuery
        if not self.enabled or not self.is_complex_query(clean_query):
            return [
                SubQuery(
                    id=str(uuid.uuid4())[:8],
                    query=clean_query,
                    crop=context["crop"],
                    cultivar=context["cultivar"],
                    growth_stage=context["growth_stage"],
                    region=context["region"],
                    topic=context["topic"],
                    applicability=context.get("applicability", {})
                )
            ]

        # 2. Complex query with decomposition enabled -> try decomposition
        try:
            return await asyncio.wait_for(
                self._decompose_with_llm(clean_query, context),
                timeout=self.timeout
            )
        except Exception as e:
            logger.warning(
                "Query decomposition failed or timed out (%s). Falling back to original query.",
                str(e)
            )
            return [
                SubQuery(
                    id=str(uuid.uuid4())[:8],
                    query=clean_query,
                    crop=context["crop"],
                    cultivar=context["cultivar"],
                    growth_stage=context["growth_stage"],
                    region=context["region"],
                    topic=context["topic"],
                    applicability=context.get("applicability", {})
                )
            ]

    async def _decompose_with_llm(self, query: str, context: dict) -> List[SubQuery]:
        """Calls LLM to decompose complex query into distinct atomic sub-queries."""
        # Simple heuristic split if LLM client is not passed
        # Or parse clauses using conjunction patterns
        if re.search(r'\b(?:how|what|which|why|when|pineapples?|shoots?|suckers?|planting)\b', query, re.I):
            # Comma lists share a subject: "shoots be classified, weighed, and selected".
            # Keep them intact; split only independent English questions/clauses.
            parts = re.split(r';|\?\s+(?=(?:how|what|which|why|when)\b)', query, flags=re.I)
        else:
            parts = re.split(r'[,;]|\s+và\s+|\s+đồng thời\s+', query)
        parts = [p.strip() for p in parts if len(p.strip()) > 5]

        if not parts:
            parts = [query]

        sub_queries = []
        for p in parts[:self.max_sub_queries]:
            # Guarantee agronomic entity preservation in every sub-query
            augmented_query = p
            if context["cultivar"] and context["cultivar"].lower() not in p.lower():
                augmented_query = f"{augmented_query} cho dứa {context['cultivar']}"
            elif context["crop"] and context["crop"].lower() not in p.lower() and "dứa" not in p.lower():
                augmented_query = f"{augmented_query} cây {context['crop']}"

            sub_queries.append(
                SubQuery(
                    id=str(uuid.uuid4())[:8],
                    query=augmented_query,
                    crop=context["crop"],
                    cultivar=context["cultivar"],
                    growth_stage=context["growth_stage"],
                    region=context["region"],
                    topic=context["topic"],
                    applicability=context.get("applicability", {})
                )
            )

        return sub_queries or [
            SubQuery(
                id=str(uuid.uuid4())[:8],
                query=query,
                crop=context["crop"],
                cultivar=context["cultivar"],
                growth_stage=context["growth_stage"],
                region=context["region"],
                topic=context["topic"],
                applicability=context.get("applicability", {})
            )
        ]
