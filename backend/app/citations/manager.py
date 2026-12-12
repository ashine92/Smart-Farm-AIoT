"""
Centralized Deterministic Citation & Evidence Management Engine.

Implements the end-to-end provenance pipeline:
Tool Execution -> Evidence Collection -> Evidence Validation -> Response Generation -> Citation Mapping -> Frontend Rendering

Core Guarantees:
1. Zero Hallucinated Sources: Citations are constructed exclusively from real MCP tool execution outputs.
2. Empty on Greetings / Failed / Empty Tools: Conversational turns and empty/failed tool calls produce `[]`.
3. Metadata Fidelity: Preserves document title, author/org, year, physical_page vs printed_page, section,
   chunk_id, similarity/rerank score, IoT station/device/metric/value/unit/recorded_at/query_timestamp/freshness/aggregation,
   and Web title/domain/URL/published_date/retrieved_at without inventing missing values.
4. Security Sanitization: Strips SQL statements, database connection URIs, credentials, and internal schema details.
5. Claim-Level Grounding & Pruning: Strips non-existent `[99]` markers, fixes/removes misattributed markers,
   eliminates unused retrieved chunks, strips unverified LLM URLs, and numbers verified citations sequentially `[1]..[M]`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import urlparse

from app.citations.models import (
    CitationSourceType,
    CitationValidationResult,
    EvidenceCandidate,
    SOURCE_GROUP_LABELS,
    VerifiedCitation,
)
<<<<<<< HEAD
from app.citations.web_sources import valid_source_url
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
from app.sensors.sensor_registry import (
    SENSOR_REGISTRY,
    VIETNAM_TZ,
    format_vn_timestamp,
    parse_any_timestamp,
    project_sensor_results,
    strip_accents,
)

logger = logging.getLogger(__name__)

# Vietnamese + English stopwords excluded when measuring lexical support between a claim sentence and evidence
_VI_STOPWORDS: Set[str] = {
    "cua", "cho", "voi", "trong", "tren", "duoi", "theo", "nhu", "khi", "neu", "thi",
    "la", "va", "hoac", "nhung", "cac", "nhung", "mot", "nay", "do", "tai", "tu", "den",
    "duoc", "can", "phai", "co", "khong", "da", "dang", "se", "rat", "hon", "nhat",
    "muc", "khoang", "중", "theo", "nguon", "tai", "lieu", "thong", "tin", "du", "lieu",
    "ket", "qua", "truy", "van", "hien", "nay", "viec", "nam", "ngay", "gio", "phut",
    "cay", "dua", "nong", "trai", "he", "thong", "cam", "bien", "tram", "quan", "trac",
<<<<<<< HEAD
    "de", "ve", "bi", "ra", "ma", "vi", "ca", "gi", "ai", "ay", "no", "ta", "ho", "di",
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
}

_SENSITIVE_PATTERNS: Tuple[Tuple[re.Pattern, str], ...] = (
    # Database / Broker connection URIs with credentials
    (re.compile(r"\b(?:postgresql(?:\+\w+)?|postgres|mysql|redis|mongodb|amqp)://[^\s\"'`]+", re.IGNORECASE), "[REDACTED_URI]"),
    # Raw SQL statements
    (re.compile(r"\bSELECT\s+.+?\s+FROM\s+[a-zA-Z0-9_.\"]+(?:\s+WHERE\s+.+?)?(?:;|$)", re.IGNORECASE | re.DOTALL), "[REDACTED_SQL]"),
    # Bearer tokens or API keys
    (re.compile(r"\bBearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), "Bearer [REDACTED]"),
    (re.compile(r"\b(?:api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?[A-Za-z0-9\-._~+/]{8,}['\"]?", re.IGNORECASE), "[REDACTED_CREDENTIAL]"),
)

_INSUFFICIENT_RESPONSE_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"du\s*lieu\s*hien\s*co\s*chua\s*de\s*cap", re.IGNORECASE),
    re.compile(r"khong\s*tim\s*thay\s*ban\s*ghi\s*cam\s*bien\s*nao", re.IGNORECASE),
    re.compile(r"thieu\s*du\s*lieu\s*cam\s*bien\s*yeu\s*cau", re.IGNORECASE),
    re.compile(r"khong\s*the\s*truy\s*xuat\s*du\s*lieu", re.IGNORECASE),
    re.compile(r"he\s*thong\s*chua\s*ghi\s*nhan\s*duoc\s*gia\s*tri\s*hop\s*le", re.IGNORECASE),
    re.compile(r"khong\s*tim\s*thay\s*tai\s*lieu\s*phu\s*hop\s*trong\s*co\s*so\s*tri\s*thuc", re.IGNORECASE),
    re.compile(r"loi\s*ket\s*noi\s*azure\s*openai", re.IGNORECASE),
)


def sanitize_public_text(text: Optional[str]) -> str:
    """Remove SQL queries, connection strings, tokens, or credentials before exposing to end users."""
    if not text:
        return ""
    cleaned = str(text)
    for pat, repl in _SENSITIVE_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    return cleaned.strip()


def _normalize_tokens(text: str) -> List[str]:
    norm = strip_accents(text or "")
<<<<<<< HEAD
    words = re.findall(r"[a-z0-9]{2,}", norm)
=======
    words = re.findall(r"[a-z0-9]{3,}", norm)
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
    return [w for w in words if w not in _VI_STOPWORDS]


def _extract_numbers(text: str) -> Set[str]:
    """Extract normalized numeric tokens (unifying comma/dot decimals, e.g. '5,6' -> '5.6')."""
    if not text:
        return set()
    # Ignore citation brackets like [1], [EV2] before extracting numbers
    scrubbed = re.sub(r"\[(?:EV|Nguồn\s*|Tài liệu\s*)?\d+(?:\s*,\s*\d+)*\]", " ", text, flags=re.IGNORECASE)
    raw_nums = re.findall(r"\b\d+(?:[.,]\d+)?\b", scrubbed)
    normalized: Set[str] = set()
    for n in raw_nums:
        # Handle Vietnamese thousands separator like 62.594 vs decimal 28.8
        if re.fullmatch(r"\d{1,3}\.\d{3}", n):
            normalized.add(n)
            normalized.add(n.replace(".", ""))
        else:
            normalized.add(n.replace(",", "."))
    return normalized


def _normalize_url_for_compare(url: str) -> str:
    if not url:
        return ""
    u = url.strip().rstrip(".,;:)]>'\"")
    return u.lower().rstrip("/")


def _extract_domain(url: str) -> str:
    if not url:
        return ""
    try:
        netloc = (urlparse(url).netloc or "").lower().strip()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def _resolve_iot_data_source_label(raw_source: str, is_offline_fallback: bool = False) -> str:
    low = (raw_source or "").lower()
    if is_offline_fallback or "fallback" in low:
        return "PostgreSQL (Bản sao dự phòng)"
    if "postgres" in low or "db" in low or "telemetry" in low:
        return "PostgreSQL"
    if "thingsboard" in low or "tb" in low:
        return "ThingsBoard Cloud"
    return sanitize_public_text(raw_source) or "ThingsBoard Cloud"


def _map_freshness_labels(freshness_code: str, is_out_of_window: bool = False) -> Tuple[str, str]:
    code = (freshness_code or "").upper()
    if is_out_of_window or code in ("STALE_OUT_OF_WINDOW", "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK"):
        return "STALE_OUT_OF_WINDOW", "Dữ liệu quá hạn (ngoài khung truy vấn)"
    if code in ("FRESH", "CURRENT_FRESH", "REALTIME_FRESH"):
        return "REALTIME_FRESH", "Dữ liệu thời gian thực"
    return "IN_WINDOW_HISTORICAL", "Dữ liệu lịch sử (trong khung truy vấn)"


class CentralizedCitationManager:
    """
    Deterministic backend authority for collecting, validating, deduplicating,
    and mapping multi-source citations across RAG, IoT, Weather, and Web tools.
    """

    # ==========================================================================
    # STAGE 1: EVIDENCE COLLECTION FROM EXECUTED TOOL TRACE
    # ==========================================================================
    @classmethod
    def collect_evidence_from_trace(
        cls,
        tool_trace: Optional[Sequence[Dict[str, Any]]],
        default_query_timestamp: Optional[str] = None,
    ) -> List[EvidenceCandidate]:
        if not tool_trace:
            return []

        now_vn_str = default_query_timestamp or format_vn_timestamp(datetime.now(VIETNAM_TZ))
        candidates: List[EvidenceCandidate] = []
        seen_dedup_keys: Set[str] = set()

        def _add_candidate(cand_kwargs: Dict[str, Any], dedup_key: str) -> None:
            if dedup_key in seen_dedup_keys:
                return
            seen_dedup_keys.add(dedup_key)
            idx = len(candidates) + 1
            cand_kwargs["candidate_index"] = idx
            cand_kwargs["evidence_id"] = f"EV{idx}"
            if "snippet" in cand_kwargs:
                cand_kwargs["snippet"] = sanitize_public_text(cand_kwargs["snippet"])
            if "title" in cand_kwargs:
                cand_kwargs["title"] = sanitize_public_text(cand_kwargs["title"])
            candidates.append(EvidenceCandidate(**cand_kwargs))

        for step in tool_trace:
            if not isinstance(step, dict):
                continue

            status_upper = str(step.get("status") or "SUCCESS").upper()
            if status_upper in ("ERROR", "FAIL", "FAILED", "TIMEOUT", "BLOCKED") or step.get("error"):
                continue

            tool_name = str(step.get("tool") or step.get("tool_name") or "").strip()
            raw_payload = step.get("output_data") if step.get("output_data") is not None else step.get("response")
            if isinstance(raw_payload, str):
                try:
                    raw_payload = json.loads(raw_payload)
                except Exception:
                    pass

            if isinstance(raw_payload, dict) and raw_payload.get("status") in (
                "pending_confirmation",
                "error",
                "retrieval_error",
                "no_results",
                "below_threshold",
                "blocked_by_safety_policy",
            ):
                continue
            if isinstance(raw_payload, dict) and raw_payload.get("isError"):
                continue

            # ------------------------------------------------------------------
            # 1A. RAG Knowledge Search (`knowledge.search`)
            # ------------------------------------------------------------------
<<<<<<< HEAD
            candidate_start = len(candidates)
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            if tool_name in ("knowledge.search", "kb.search", "rag_tool.search_knowledge"):
                cls._collect_rag_candidates(raw_payload, tool_name, _add_candidate)

            # ------------------------------------------------------------------
            # 1B. IoT Sensor Telemetry (`database.query_sensors`)
            # ------------------------------------------------------------------
            elif tool_name == "database.query_sensors":
                cls._collect_iot_sensor_candidates(step, raw_payload, tool_name, now_vn_str, _add_candidate)

            # ------------------------------------------------------------------
            # 1C. Web Search (`web.search` / `web_search.search`)
            # ------------------------------------------------------------------
            elif tool_name in ("web.search", "web_search.search"):
                cls._collect_web_candidates(raw_payload, tool_name, now_vn_str, _add_candidate)

            # ------------------------------------------------------------------
            # 1D. Weather Tools (`weather.get_current`, `weather.get_forecast`)
            # ------------------------------------------------------------------
            elif tool_name in ("weather.get_current", "weather.get_forecast"):
                cls._collect_weather_candidates(raw_payload, tool_name, now_vn_str, _add_candidate)

            # ------------------------------------------------------------------
            # 1E. Irrigation / FAO-56 / Devices / Alarms / VietGAP / Vision
            # ------------------------------------------------------------------
            elif tool_name in (
                "irrigation.calculate_balance",
                "irrigation.analyze_need",
                "database.get_devices",
                "database.get_alarms",
                "vietgap.query_records",
                "vietgap.check_completeness",
                "classify_pineapple_disease",
                "vision.detect_disease",
            ):
                cls._collect_auxiliary_tool_candidates(step, raw_payload, tool_name, now_vn_str, _add_candidate)

<<<<<<< HEAD
            receipt=step.get('provenance') or {}
            if (receipt.get('schema_version')==1 and receipt.get('tool')==tool_name
                and (not step.get('request_id') or not receipt.get('request_id') or step['request_id']==receipt['request_id'])):
                ids=[source['source_id'] for source in receipt.get('data_sources',[]) if source.get('source_id')]
                for candidate in candidates[candidate_start:]:
                    candidate.provenance_source_ids=ids
                    candidate.execution_id=receipt.get('execution_id')
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        return candidates

    @classmethod
    def _collect_rag_candidates(
        cls,
        payload: Any,
        tool_name: str,
        add_fn: Any,
    ) -> None:
        if not isinstance(payload, dict):
            return
        if payload.get("has_sufficient_evidence") is False:
            return

        docs = payload.get("documents")
        if not isinstance(docs, list) or not docs:
            docs = payload.get("evidence") if isinstance(payload.get("evidence"), list) else []

        for doc in docs:
            if not isinstance(doc, dict):
                continue
            content = str(doc.get("content") or doc.get("text") or "").strip()
            if not content:
                continue

            meta = dict(doc.get("metadata") or {})
            doc_id = str(doc.get("id") or meta.get("doc_id") or "").strip() or None
            chunk_id = str(doc.get("chunk_id") or meta.get("chunk_id") or "").strip() or None
            doc_code = str(meta.get("document_code") or meta.get("document_id") or "").strip() or None
            if doc_code and doc_code == doc_id:
                doc_code = None

            # Strict non-fabrication rule: never invent title, author, year, or page
            raw_title = (
                meta.get("title")
                or doc.get("source")
                or doc.get("source_title")
                or meta.get("source_title")
                or meta.get("filename")
                or ""
            )
            title = str(raw_title).strip()
            if title.startswith("Tài liệu: "):
                title = title[len("Tài liệu: ") :].strip()
            if not title:
                title = doc_code or doc_id or "Tài liệu cơ sở tri thức"

            author = meta.get("author") or meta.get("source_organization") or meta.get("author_or_organization") or None
            if isinstance(author, str):
                author = author.strip() or None

            organization = meta.get("organization") or meta.get("publisher") or meta.get("source_organization") or None
            if isinstance(organization, str):
                organization = organization.strip() or None

            pub_date = meta.get("publication_date")
            if isinstance(pub_date, str):
                pub_date = pub_date.strip() or None

            pub_year: Optional[int] = None
            raw_year = meta.get("publication_year") or meta.get("source_year")
            if raw_year is not None:
                try:
                    pub_year = int(raw_year)
                except (ValueError, TypeError):
                    pub_year = None
            elif pub_date and len(pub_date) >= 4 and pub_date[:4].isdigit():
                pub_year = int(pub_date[:4])

            phys_page: Optional[int] = None
            raw_phys = meta.get("physical_page") if meta.get("physical_page") is not None else meta.get("page")
            if raw_phys is not None:
                try:
                    p_int = int(raw_phys)
                    if p_int > 0:
                        phys_page = p_int
                except (ValueError, TypeError):
                    phys_page = None

            printed_page = meta.get("printed_page")
            if printed_page is not None:
                printed_page = str(printed_page).strip() or None
                if phys_page is not None and printed_page == str(phys_page):
                    printed_page = None

            sec_path = meta.get("section_path")
            if isinstance(sec_path, list) and sec_path:
                section = " > ".join(str(x).strip() for x in sec_path if str(x).strip())
            else:
                raw_sec = meta.get("section") or meta.get("heading")
                section = str(raw_sec).strip() if raw_sec else None
            if section in ("", "Giới thiệu chung", "Tổng quan"):
                section = section or None

            raw_score = doc.get("score") if doc.get("score") is not None else meta.get("rerank_score")
            score_val: Optional[float] = None
            if isinstance(raw_score, (int, float)) and raw_score > 0:
                score_val = round(float(raw_score), 6)

            score_type = str(doc.get("score_type") or meta.get("score_type") or "").strip() or None
            has_pdf = bool(meta.get("has_original_pdf", False))
            pdf_url = meta.get("pdf_url") or (f"/api/v1/knowledge/documents/{doc_id}/pdf" if (has_pdf and doc_id) else None)
            view_url = meta.get("view_url") or (
                f"{pdf_url}#page={phys_page}" if (pdf_url and phys_page) else (pdf_url or meta.get("source_url") or None)
            )

            # Build concise human-readable subtitle from actually available metadata
            sub_parts: List[str] = []
            if author:
                sub_parts.append(author)
            if pub_year:
                sub_parts.append(f"Năm {pub_year}")
            if printed_page and phys_page:
                sub_parts.append(f"Trang in {printed_page} (PDF tr. {phys_page})")
            elif phys_page:
                sub_parts.append(f"Trang {phys_page}")
            elif printed_page:
                sub_parts.append(f"Trang {printed_page}")
            if section:
                sub_parts.append(section)

            dedup_sig = f"rag:{doc_id or title}:{chunk_id or strip_accents(content[:160])}"
            add_fn(
                {
                    "source_type": CitationSourceType.RAG_DOCUMENT,
                    "group_key": "rag",
                    "group_label": SOURCE_GROUP_LABELS["rag"],
                    "tool_name": tool_name,
                    "title": title,
                    "subtitle": " · ".join(sub_parts) if sub_parts else None,
                    "snippet": content,
                    "document_id": doc_id,
                    "document_code": doc_code,
                    "chunk_id": chunk_id,
                    "author": author,
                    "organization": organization,
                    "publication_year": pub_year,
                    "publication_date": pub_date,
                    "physical_page": phys_page,
                    "printed_page": printed_page,
                    "section": section,
                    "score": score_val,
                    "score_type": score_type,
                    "confidence_tier": meta.get("confidence_tier"),
                    "trust_tier": meta.get("trust_tier"),
                    "has_original_pdf": has_pdf,
                    "pdf_url": pdf_url,
                    "view_url": view_url,
                },
                dedup_sig,
            )

    @classmethod
    def _collect_iot_sensor_candidates(
        cls,
        step: Dict[str, Any],
        raw_payload: Any,
        tool_name: str,
        default_query_ts: str,
        add_fn: Any,
    ) -> None:
        args = step.get("args") or step.get("arguments") or {}
        raw_req_metrics = step.get("requested_metrics") or (step.get("projected_data") or {}).get("requested_metrics") or []
        metric_alias_map = {
            "air_temperature": "temperature",
            "air_temp": "temperature",
            "air_humidity": "humidity",
            "soil_ph": "ph",
            "soil_ec": "ec",
            "soil_temp": "soil_temperature",
        }
        req_metrics = [
            metric_alias_map.get(str(m).strip().lower(), str(m).strip().lower())
            for m in raw_req_metrics
            if m
        ]
        hours_req = int(args.get("hours") or 24)
        target_station = args.get("station_name") or args.get("device_id")

        existing_proj = step.get("projected_data")
        if isinstance(existing_proj, dict) and existing_proj.get("overall_temporal_status"):
            projection = existing_proj
        else:
            if raw_payload is None:
                return
            normalized_payload = raw_payload
            if isinstance(raw_payload, dict) and "data" not in raw_payload and "items" not in raw_payload:
                rec_list = (
                    raw_payload.get("records")
                    if isinstance(raw_payload.get("records"), list)
                    else (raw_payload.get("devices") if isinstance(raw_payload.get("devices"), list) else None)
                )
                if rec_list is not None:
                    prov_in = raw_payload.get("provenance") if isinstance(raw_payload.get("provenance"), dict) else {}
                    normalized_payload = {
                        "data": rec_list,
                        "metadata": {
                            "source": prov_in.get("source") or prov_in.get("data_source") or raw_payload.get("source") or "thingsboard_live",
                            "is_offline_fallback": bool(prov_in.get("is_offline_fallback", raw_payload.get("is_offline_fallback", False))),
                            "query_timestamp": prov_in.get("query_timestamp") or args.get("query_timestamp"),
                        },
                    }
            projection = project_sensor_results(
                raw_tool_output=normalized_payload,
                requested_metrics=req_metrics,
                hours_requested=hours_req,
                query_timestamp=args.get("query_timestamp") or (step.get("projected_data") or {}).get("query_timestamp"),
                target_station=target_station,
                farm_id=str(args.get("farm_id") or ""),
            )

        temporal_status = projection.get("overall_temporal_status", "NO_DATA")
        if temporal_status == "NO_DATA":
            return

        requested_list = projection.get("requested_metrics") or []
        missing_list = projection.get("missing_requested_metrics") or []
        if requested_list and len(missing_list) == len(requested_list):
            return

        prov = projection.get("provenance") or {}
        data_source_label = _resolve_iot_data_source_label(
            str(prov.get("data_source") or "thingsboard_live"),
            bool(prov.get("is_offline_fallback", False)),
        )
        query_ts = projection.get("query_timestamp") or default_query_ts
        win_start = projection.get("window_start_timestamp") or "N/A"
        query_window_str = f"{hours_req} giờ ({win_start} → {query_ts})"

        in_win_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_in_window_by_station") or {}
        hist_by_st: Dict[str, Dict[str, Any]] = projection.get("latest_historical_by_station") or {}
        in_win_records: List[Dict[str, Any]] = projection.get("in_window_records") or []

        # Primary & secondary station latest records
        station_entries: List[Tuple[str, Dict[str, Any], bool]] = []
        if temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK":
            for st_name, rec in hist_by_st.items():
                station_entries.append((st_name, rec, True))
        else:
            for st_name, rec in in_win_by_st.items():
                station_entries.append((st_name, rec, False))
            for st_name, rec in hist_by_st.items():
                if st_name not in in_win_by_st:
                    station_entries.append((st_name, rec, True))

        for st_name, rec, is_out_of_win in station_entries:
            metrics_map: Dict[str, Dict[str, Any]] = rec.get("metrics") or {}
            if not metrics_map:
                continue
            dev_id = str(rec.get("device_id") or "").strip() or None
            rec_at = str(rec.get("recorded_at") or "N/A")
            is_online = bool(rec.get("is_online", False))
            f_code, f_label_vi = _map_freshness_labels(
                str(rec.get("freshness_status") or ""),
                is_out_of_window=is_out_of_win,
            )

            target_keys = requested_list if requested_list else list(metrics_map.keys())
            valid_keys = [k for k in target_keys if k in metrics_map]
            if not valid_keys:
                continue

            # If <= 3 requested metrics, emit granular per-metric station evidence so every value maps 1-to-1;
            # if full-station multi-metric sweep (>3 metrics), emit a consolidated station telemetry evidence card.
            if len(valid_keys) <= 3:
                for m_key in valid_keys:
                    m_obj = metrics_map[m_key]
                    spec = SENSOR_REGISTRY.get(m_key)
                    m_label = m_obj.get("label_vi") or (spec.label_vi if spec else m_key)
                    val = m_obj.get("value")
                    unit = m_obj.get("unit", "")
                    if m_key == "pump":
                        fmt_val = "Đang BẬT (ON)" if float(val or 0) > 0.5 else "Đang TẮT (OFF)"
                    else:
                        sep = "" if unit in ("°C", "%") else (" " if unit else "")
                        fmt_val = f"{val}{sep}{unit}".strip()

                    snippet = (
                        f"Trạm {st_name} (ID: {dev_id or 'N/A'}) — {m_label}: {fmt_val} | "
                        f"Ghi nhận lúc: {rec_at} (GMT+7) | Truy vấn lúc: {query_ts} (GMT+7) | "
                        f"Trạng thái: {f_label_vi} | Nguồn: {data_source_label}"
                    )
                    add_fn(
                        {
                            "source_type": CitationSourceType.IOT_TELEMETRY,
                            "group_key": "iot",
                            "group_label": SOURCE_GROUP_LABELS["iot"],
                            "tool_name": tool_name,
                            "title": f"{m_label} — Trạm {st_name} ({fmt_val})",
                            "subtitle": f"{data_source_label} · Ghi nhận {rec_at} · {f_label_vi}",
                            "snippet": snippet,
                            "data_source": data_source_label,
                            "station_name": st_name,
                            "device_id": dev_id,
                            "metric_key": m_key,
                            "metric_label": m_label,
                            "value": val,
                            "unit": unit,
                            "formatted_value": fmt_val,
                            "recorded_at": rec_at,
                            "query_window": query_window_str,
                            "query_timestamp": query_ts,
                            "freshness_status": f_code,
                            "freshness_label_vi": f_label_vi,
                            "is_online": is_online,
                            "aggregation_method": "LATEST",
                            "sample_count": 1,
                        },
                        f"iot:latest:{st_name}:{m_key}:{rec_at}",
                    )
            else:
                metric_summaries = []
                metric_labels_joined = []
                for m_key in valid_keys:
                    m_obj = metrics_map[m_key]
                    m_label = m_obj.get("label_vi") or m_key
                    val = m_obj.get("value")
                    unit = m_obj.get("unit", "")
                    sep = "" if unit in ("°C", "%") else (" " if unit else "")
                    fmt_val = (
                        ("Đang BẬT (ON)" if float(val or 0) > 0.5 else "Đang TẮT (OFF)")
                        if m_key == "pump"
                        else f"{val}{sep}{unit}".strip()
                    )
                    metric_summaries.append(f"{m_label}: {fmt_val}")
                    metric_labels_joined.append(m_label)

                joined_vals = "; ".join(metric_summaries)
                snippet = (
                    f"Trạm {st_name} (ID: {dev_id or 'N/A'}) — {joined_vals} | "
                    f"Ghi nhận lúc: {rec_at} (GMT+7) | Truy vấn lúc: {query_ts} (GMT+7) | "
                    f"Trạng thái: {f_label_vi} | Nguồn: {data_source_label}"
                )
                add_fn(
                    {
                        "source_type": CitationSourceType.IOT_TELEMETRY,
                        "group_key": "iot",
                        "group_label": SOURCE_GROUP_LABELS["iot"],
                        "tool_name": tool_name,
                        "title": f"Trạm {st_name} — {len(valid_keys)} thông số cảm biến",
                        "subtitle": f"{data_source_label} · Ghi nhận {rec_at} · {f_label_vi}",
                        "snippet": snippet,
                        "data_source": data_source_label,
                        "station_name": st_name,
                        "device_id": dev_id,
                        "metric_key": ",".join(valid_keys),
                        "metric_label": ", ".join(metric_labels_joined),
                        "formatted_value": joined_vals,
                        "recorded_at": rec_at,
                        "query_window": query_window_str,
                        "query_timestamp": query_ts,
                        "freshness_status": f_code,
                        "freshness_label_vi": f_label_vi,
                        "is_online": is_online,
                        "aggregation_method": "LATEST",
                        "sample_count": 1,
                    },
                    f"iot:latest_multi:{st_name}:{rec_at}",
                )

        # Aggregated Historical Statistics Evidence (`MIN`, `AVG`, `MAX`) when multiple in-window records exist
        if len(in_win_records) > 1 and requested_list:
            for m_key in requested_list:
                if m_key == "pump" or m_key not in SENSOR_REGISTRY:
                    continue
                spec = SENSOR_REGISTRY[m_key]
                matching_recs = [
                    r for r in in_win_records if m_key in (r.get("metrics") or {})
                ]
                if len(matching_recs) <= 1:
                    continue
                vals = [float(r["metrics"][m_key]["value"]) for r in matching_recs]
                stations_used = sorted({str(r.get("station_name") or "") for r in matching_recs if r.get("station_name")})
                newest_ts = matching_recs[0].get("recorded_at", "N/A")
                oldest_ts = matching_recs[-1].get("recorded_at", "N/A")
                span_str = f"{oldest_ts} → {newest_ts}"

                u = spec.unit
                sep = "" if u in ("°C", "%") else (" " if u else "")
                min_s = f"{round(min(vals), spec.precision)}{sep}{u}".strip()
                avg_s = f"{round(sum(vals) / len(vals), spec.precision)}{sep}{u}".strip()
                max_s = f"{round(max(vals), spec.precision)}{sep}{u}".strip()

                st_joined = ", ".join(stations_used) if stations_used else "Các trạm"
                snippet = (
                    f"Tổng hợp {spec.label_vi} ({len(vals)} bản ghi từ trạm {st_joined}, khoảng {span_str}): "
                    f"Thấp nhất (MIN) = {min_s}, Trung bình (AVG) = {avg_s}, Cao nhất (MAX) = {max_s} | "
                    f"Khung truy vấn: {query_window_str} | Nguồn: {data_source_label}"
                )
                add_fn(
                    {
                        "source_type": CitationSourceType.IOT_TELEMETRY,
                        "group_key": "iot",
                        "group_label": SOURCE_GROUP_LABELS["iot"],
                        "tool_name": tool_name,
                        "title": f"Thống kê tổng hợp {spec.label_vi} ({len(vals)} mẫu)",
                        "subtitle": f"MIN {min_s} · AVG {avg_s} · MAX {max_s} · {data_source_label}",
                        "snippet": snippet,
                        "data_source": data_source_label,
                        "station_name": st_joined,
                        "metric_key": m_key,
                        "metric_label": spec.label_vi,
                        "unit": u,
                        "formatted_value": f"MIN {min_s} | AVG {avg_s} | MAX {max_s}",
                        "recorded_at": newest_ts,
                        "query_window": query_window_str,
                        "query_timestamp": query_ts,
                        "freshness_status": "IN_WINDOW_HISTORICAL",
                        "freshness_label_vi": f"Tập {len(vals)} bản ghi trong khung {hours_req} giờ",
                        "aggregation_method": "MIN / AVG / MAX",
                        "sample_count": len(vals),
                        "input_time_span": span_str,
                        "aggregated_values": {"min": min_s, "avg": avg_s, "max": max_s},
                    },
                    f"iot:agg:{m_key}:{hours_req}:{len(vals)}:{newest_ts}",
                )

    @classmethod
    def _collect_web_candidates(
        cls,
        payload: Any,
        tool_name: str,
        default_query_ts: str,
        add_fn: Any,
    ) -> None:
        if not isinstance(payload, dict):
            return
        if payload.get("status") != "success":
            return
        results = payload.get("results")
        if not isinstance(results, list) or not results:
            return

        retrieved_at = str(payload.get("retrieved_at") or default_query_ts)

        for item in results:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or item.get("href") or "").strip()
<<<<<<< HEAD
            if not valid_source_url(url):
                continue
            title = str(item.get("title") or "").strip()
            snippet = str(item.get("snippet") or item.get("body") or "").strip()
            if not snippet:
=======
            if not url.startswith(("http://", "https://")):
                continue
            title = str(item.get("title") or "").strip()
            snippet = str(item.get("snippet") or item.get("body") or "").strip()
            if not title and not snippet:
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                continue

            domain = str(item.get("domain") or _extract_domain(url)).strip()
            pub_date = item.get("published_date") or item.get("date") or None
            if isinstance(pub_date, str):
                pub_date = pub_date.strip() or None

            sub_parts = [p for p in (domain, f"Xuất bản: {pub_date}" if pub_date else None, f"Truy xuất: {retrieved_at}") if p]
            add_fn(
                {
                    "source_type": CitationSourceType.WEB_SEARCH,
                    "group_key": "web",
                    "group_label": SOURCE_GROUP_LABELS["web"],
                    "tool_name": tool_name,
                    "title": title or domain or url,
                    "subtitle": " · ".join(sub_parts),
                    "snippet": snippet or title,
                    "url": url,
                    "view_url": url,
                    "domain": domain or None,
                    "published_date": pub_date,
                    "retrieved_at": retrieved_at,
                    "is_trusted_source": bool(item.get("is_trusted_source", False)),
                },
                f"web:{_normalize_url_for_compare(url)}",
            )

    @classmethod
    def _collect_weather_candidates(
        cls,
        payload: Any,
        tool_name: str,
        default_query_ts: str,
        add_fn: Any,
    ) -> None:
        if not isinstance(payload, dict) or not payload:
            return
        src_raw = str(payload.get("source") or "open-meteo")
        src_label = "PostgreSQL Weather Cache (Open-Meteo)" if "cache" in src_raw.lower() else "Open-Meteo Meteorological API"
        loc = str(payload.get("farm_name") or payload.get("location") or "Khu vực canh tác")
        obs_raw = payload.get("observed_at")
        obs_dt = parse_any_timestamp(obs_raw)
        obs_str = format_vn_timestamp(obs_dt) if obs_dt else (str(obs_raw) if obs_raw else default_query_ts)

        if tool_name == "weather.get_current" and payload.get("temperature") is not None:
            temp = payload.get("temperature")
            hum = payload.get("humidity")
            rain = payload.get("rainfall", 0.0)
            cond = payload.get("condition") or ""
            snippet = (
                f"Thời tiết tại {loc}: {cond}, Nhiệt độ {temp}°C, Độ ẩm {hum}%, Lượng mưa {rain} mm | "
                f"Quan trắc lúc: {obs_str} | Nguồn: {src_label}"
            )
            add_fn(
                {
                    "source_type": CitationSourceType.WEATHER,
                    "group_key": "weather",
                    "group_label": SOURCE_GROUP_LABELS["weather"],
                    "tool_name": tool_name,
                    "title": f"Quan trắc khí tượng hiện tại — {loc}",
                    "subtitle": f"{src_label} · {obs_str}",
                    "snippet": snippet,
                    "data_source": src_label,
                    "location": loc,
                    "observed_at": obs_str,
                    "query_timestamp": default_query_ts,
                    "parameters_summary": {
                        "temperature_c": temp,
                        "humidity_pct": hum,
                        "rainfall_mm": rain,
                        "condition": cond,
                    },
                },
                f"weather:current:{loc}:{obs_str}",
            )
        elif tool_name == "weather.get_forecast":
<<<<<<< HEAD
            forecasts = payload.get("forecast") or payload.get("forecasts") or payload.get("daily") or []
=======
            forecasts = payload.get("forecasts") or payload.get("daily") or []
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            if not isinstance(forecasts, list) or not forecasts:
                return
            snippet = f"Dự báo thời tiết {len(forecasts)} mốc tại {loc} từ {src_label} (truy xuất lúc {default_query_ts})."
            add_fn(
                {
                    "source_type": CitationSourceType.WEATHER,
                    "group_key": "weather",
                    "group_label": SOURCE_GROUP_LABELS["weather"],
                    "tool_name": tool_name,
                    "title": f"Dự báo khí tượng — {loc} ({len(forecasts)} mốc)",
                    "subtitle": f"{src_label} · Truy xuất {default_query_ts}",
                    "snippet": snippet,
                    "data_source": src_label,
                    "location": loc,
                    "observed_at": obs_str,
                    "query_timestamp": default_query_ts,
                },
                f"weather:forecast:{loc}:{len(forecasts)}",
            )

    @classmethod
    def _collect_auxiliary_tool_candidates(
        cls,
        step: Dict[str, Any],
        payload: Any,
        tool_name: str,
        default_query_ts: str,
        add_fn: Any,
    ) -> None:
        if not payload:
            return
        if isinstance(payload, dict) and payload.get("error"):
            return

        if tool_name in ("irrigation.calculate_balance", "irrigation.analyze_need") and isinstance(payload, dict):
            et0 = payload.get("et0_mm") or (payload.get("water_balance") or {}).get("et0_mm")
            etc = payload.get("etc_mm") or (payload.get("water_balance") or {}).get("etc_mm")
            rec_mm = payload.get("net_irrigation_mm") or payload.get("recommended_mm")
            snippet = sanitize_public_text(json.dumps(payload, ensure_ascii=False)[:450])
            add_fn(
                {
                    "source_type": CitationSourceType.AGRONOMIC_MODEL,
                    "group_key": "other",
                    "group_label": SOURCE_GROUP_LABELS["other"],
                    "tool_name": tool_name,
                    "title": "Mô hình cân bằng nước vùng rễ FAO-56 (pyfao56)",
                    "subtitle": f"Tính toán xác định · Truy vấn {default_query_ts}",
                    "snippet": snippet,
                    "data_source": "FAO-56 Penman-Monteith Engine",
                    "query_timestamp": default_query_ts,
                    "parameters_summary": {k: v for k, v in {"et0_mm": et0, "etc_mm": etc, "irrigation_mm": rec_mm}.items() if v is not None},
                },
                f"model:fao56:{default_query_ts}",
            )
        elif tool_name in ("classify_pineapple_disease", "vision.detect_disease") and isinstance(payload, dict) and payload.get("scores"):
            pred = payload.get("predicted_class", "Unknown")
            conf = payload.get("confidence", 0.0)
            pct = f"{float(conf) * 100:.1f}%"
            add_fn(
                {
                    "source_type": CitationSourceType.AGRONOMIC_MODEL,
                    "group_key": "other",
                    "group_label": SOURCE_GROUP_LABELS["other"],
                    "tool_name": tool_name,
                    "title": f"Mô hình chẩn đoán hình ảnh Edge Impulse ({pred} — {pct})",
                    "subtitle": f"Edge Impulse Inference · {default_query_ts}",
                    "snippet": f"Phân loại bệnh lá dứa 4 lớp: {pred} (độ tin cậy {pct}).",
                    "data_source": "Edge Impulse Vision Runtime",
                    "query_timestamp": default_query_ts,
                },
                f"model:vision:{pred}:{pct}",
            )
        elif tool_name in ("database.get_devices", "database.get_alarms", "vietgap.query_records", "vietgap.check_completeness"):
            items = None
            if isinstance(payload, list):
                items = payload
            elif isinstance(payload, dict):
                for list_key in ("items", "records", "devices", "alarms", "data"):
                    if list_key in payload and isinstance(payload[list_key], list):
                        items = payload[list_key]
                        break
            if isinstance(items, list) and len(items) == 0:
                return
            label_map = {
                "database.get_devices": ("Danh mục thiết bị IoT nông trại", "iot"),
                "database.get_alarms": ("Nhật ký cảnh báo vi khí hậu", "iot"),
                "vietgap.query_records": ("Hồ sơ nhật ký canh tác VietGAP", "other"),
                "vietgap.check_completeness": ("Kiểm định độ đầy đủ hồ sơ VietGAP", "other"),
            }
            t_title, g_key = label_map.get(tool_name, ("Dữ liệu hệ thống trang trại", "other"))
            preview = sanitize_public_text(step.get("result_preview") or json.dumps(payload, ensure_ascii=False)[:350])
            add_fn(
                {
                    "source_type": CitationSourceType.FARM_DATABASE,
                    "group_key": g_key,
                    "group_label": SOURCE_GROUP_LABELS[g_key],
                    "tool_name": tool_name,
                    "title": t_title,
                    "subtitle": f"PostgreSQL · Truy vấn {default_query_ts}",
                    "snippet": preview,
                    "data_source": "PostgreSQL",
                    "query_timestamp": default_query_ts,
                },
                f"db:{tool_name}:{default_query_ts}",
            )

    # ==========================================================================
    # STAGE 2: FORMAT STRUCTURED EVIDENCE FOR LLM PROMPTING (EVIDENCE IDs)
    # ==========================================================================
    @classmethod
    def format_evidence_for_llm(
        cls,
        candidates: Sequence[EvidenceCandidate],
        max_chars: int = 3400,
    ) -> str:
        """
        Build a structured, Evidence-ID-tagged context block (`[1]`, `[2]`, ...) so the LLM
        cites `[1]`, `[2]` inline instead of inventing document titles, pages, or URLs.
        """
        if not candidates:
            return ""

        blocks: List[str] = []
        used_chars = 0

        for cand in candidates:
            idx = cand.candidate_index
            if cand.source_type == CitationSourceType.RAG_DOCUMENT:
                meta_bits = [f"Tài liệu: {cand.title}"]
                if cand.author:
                    meta_bits.append(f"Tác giả/CQ: {cand.author}")
                if cand.publication_year:
                    meta_bits.append(f"Năm: {cand.publication_year}")
                if cand.printed_page and cand.physical_page:
                    meta_bits.append(f"Trang in: {cand.printed_page} (PDF trang {cand.physical_page})")
                elif cand.physical_page:
                    meta_bits.append(f"Trang: {cand.physical_page}")
                if cand.section:
                    meta_bits.append(f"Mục: {cand.section}")
                header = f"[{idx}] (RAG - {' | '.join(meta_bits)})"
                body = cand.snippet[:900].strip()
            elif cand.source_type == CitationSourceType.IOT_TELEMETRY:
                header = (
                    f"[{idx}] (IoT - {cand.data_source} | Trạm: {cand.station_name} | "
                    f"Phương pháp: {cand.aggregation_method} | {cand.freshness_label_vi})"
                )
                body = cand.snippet
            elif cand.source_type == CitationSourceType.WEB_SEARCH:
<<<<<<< HEAD
                header = f"[{idx}] (Web - {cand.title} | URL: {cand.url})"
=======
                header = f"[{idx}] (Web - {cand.title} | Nguồn: {cand.domain or cand.url})"
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                body = cand.snippet[:500].strip()
            else:
                header = f"[{idx}] ({cand.group_label} - {cand.title})"
                body = cand.snippet[:500].strip()

            entry = f"{header}\n{body}"
            if used_chars + len(entry) > max_chars and blocks:
                break
            blocks.append(entry)
            used_chars += len(entry) + 2

        return "\n\n".join(blocks)

    # ==========================================================================
    # STAGE 3 & 4: EVIDENCE VALIDATION, HALLUCINATION PRUNING & CITATION MAPPING
    # ==========================================================================
    @classmethod
    def _compute_claim_support_score(cls, sentence: str, cand: EvidenceCandidate) -> float:
        """
        Deterministically score how strongly `cand` supports `sentence` in [0.0, 1.0].
        Used to:
        1. Detect misattributed inline citations (LLM wrote `[2]` for a claim from `[1]`).
        2. Prune retrieved RAG chunks / Web results that were NOT used in the answer.
        3. Anchor deterministic sensor lines or unmarked Qwen claims to exact evidence.
        """
        if not sentence or not sentence.strip():
            return 0.0

        norm_sent = strip_accents(sentence)
        sent_nums = _extract_numbers(sentence)
        sent_tokens = set(_normalize_tokens(sentence))

        if cand.source_type == CitationSourceType.IOT_TELEMETRY:
            score = 0.0
            # Station match
            if cand.station_name:
                st_parts = [strip_accents(s.strip()) for s in cand.station_name.split(",") if s.strip()]
                if any(sp and sp in norm_sent for sp in st_parts):
                    score += 0.35
            # Metric label match (strictly checking soil vs air qualifier!)
            if cand.metric_label:
                m_norm = strip_accents(cand.metric_label.split("(")[0].strip())
                if m_norm and m_norm in norm_sent:
                    score += 0.3
            # Aggregated vs Latest match
            if cand.aggregation_method == "MIN / AVG / MAX":
                if any(k in norm_sent for k in ("thap nhat", "cao nhat", "trung binh", "thong ke", "mau")):
                    score += 0.35
                agg_nums: Set[str] = set()
                for v_str in (cand.aggregated_values or {}).values():
                    agg_nums |= _extract_numbers(v_str)
                if sent_nums and agg_nums and (sent_nums & agg_nums):
                    score += 0.45
            else:
                cand_nums = _extract_numbers(str(cand.formatted_value or cand.value or ""))
                if sent_nums and cand_nums and (sent_nums & cand_nums):
                    score += 0.45
                elif cand.metric_key == "pump":
                    is_on = "bat" in strip_accents(cand.formatted_value or "")
                    if (is_on and ("bat" in norm_sent or "on" in norm_sent)) or (
                        not is_on and ("tat" in norm_sent or "off" in norm_sent)
                    ):
                        score += 0.45
            return min(1.0, score)

        # RAG / Web / Weather / Model support scoring
        ev_text = f"{cand.title} {cand.section or ''} {cand.snippet}"
        ev_tokens = set(_normalize_tokens(ev_text))
        ev_nums = _extract_numbers(cand.snippet)

        if not sent_tokens and not sent_nums:
            return 0.0

        common_tokens = sent_tokens & ev_tokens
        token_ratio = len(common_tokens) / max(min(len(sent_tokens), 12), 1) if sent_tokens else 0.0

        num_bonus = 0.0
        if sent_nums:
            # Exclude trivial numbers like 1, 2, 3 unless accompanied by token overlap
            non_trivial_sent = {n for n in sent_nums if len(n) >= 2 or "." in n}
            if non_trivial_sent and (non_trivial_sent & ev_nums):
                num_bonus = 0.35
            elif non_trivial_sent and ev_nums and not (non_trivial_sent & ev_nums):
                # Sentence makes a specific numeric claim NOT present in this chunk!
                token_ratio *= 0.45

        return min(1.0, token_ratio + num_bonus)

    @classmethod
    def _strip_trailing_llm_reference_section(cls, text: str) -> str:
        """
        Remove LLM-generated trailing 'Nguồn trích dẫn' / 'Tài liệu tham khảo' sections
        so unverified free-text bibliographies never conflict with the verified Sources UI.
        """
        if not text:
            return ""
        pattern = re.compile(
            r"\n+(?:#{1,4}\s*|\*\*\s*)?(?:📚\s*)?(?:Nguồn\s+(?:trích\s+dẫn|tham\s+khảo|tham\s+chiếu|tài\s+liệu)|Tài\s+liệu\s+tham\s+khảo)\s*:?\s*(?:\*\*)?\s*\n[\s\S]*$",
            re.IGNORECASE,
        )
        return pattern.sub("", text).rstrip()

    @classmethod
    def validate_and_map_citations(
        cls,
        response_text: str,
        candidates: Sequence[EvidenceCandidate],
        is_deterministic_response: bool = False,
    ) -> CitationValidationResult:
        """
        Validate inline citations, strip hallucinated IDs/URLs, prune unused chunks,
        and map kept citations sequentially `[1], [2], ...`.
        """
        if not response_text or not response_text.strip():
            return CitationValidationResult(sanitized_response=response_text or "", citations=[])

        cleaned_text = sanitize_public_text(response_text)
        cleaned_text = cls._strip_trailing_llm_reference_section(cleaned_text)

        norm_full = strip_accents(cleaned_text)
        is_insufficient = any(pat.search(norm_full) for pat in _INSUFFICIENT_RESPONSE_PATTERNS)

        # Case A: Zero tool evidence OR explicit insufficient-data / empty-result response
        if not candidates or is_insufficient:
            # Strip any stray [1], [EV1], [Nguồn 1], [Tài liệu 1] markers
            dropped = re.findall(
                r"\[(?:EV|Nguồn\s*|Tài liệu\s*)?\d+(?:\s*,\s*(?:EV|Nguồn\s*|Tài liệu\s*)?\d+)*\]",
                cleaned_text,
                flags=re.IGNORECASE,
            )
            scrubbed = re.sub(
                r"\s*\[(?:EV|Nguồn\s*|Tài liệu\s*)?\d+(?:\s*,\s*(?:EV|Nguồn\s*|Tài liệu\s*)?\d+)*\](?!\()",
                "",
                cleaned_text,
                flags=re.IGNORECASE,
            )
            return CitationValidationResult(
                sanitized_response=scrubbed.strip(),
                citations=[],
                dropped_invalid_markers=dropped,
                unused_evidence_ids=[c.evidence_id for c in candidates],
            )

        # Step 1: Scrub unverified external URLs generated by LLM
        allowed_urls: Set[str] = set()
        for c in candidates:
            for u in (c.url, c.view_url):
                if u and str(u).startswith(("http://", "https://")):
                    allowed_urls.add(_normalize_url_for_compare(str(u)))

        stripped_urls: List[str] = []

        def _check_markdown_link(match: re.Match) -> str:
            label, url = match.group(1), match.group(2)
            if not url.startswith(("http://", "https://")):
                return match.group(0)
            if _normalize_url_for_compare(url) in allowed_urls:
                return match.group(0)
            stripped_urls.append(url)
            return label

        cleaned_text = re.sub(r"\[([^\]]+)\]\((https?://[^\s\)]+)\)", _check_markdown_link, cleaned_text)

        def _check_bare_url(match: re.Match) -> str:
            raw_u = match.group(0)
            trimmed_u = raw_u.rstrip(".,;:)]>'\"")
            trailing = raw_u[len(trimmed_u) :]
            if _normalize_url_for_compare(trimmed_u) in allowed_urls:
                return raw_u
            stripped_urls.append(trimmed_u)
            return trailing

        cleaned_text = re.sub(r"(?<!\()https?://[^\s\)\]>]+", _check_bare_url, cleaned_text)

        # Step 2: Normalize multi-index brackets like `[1, 2]`, `[EV1, EV2]`, `[Nguồn 1]` -> `[1][2]`
        def _expand_citation_group(match: re.Match) -> str:
            inner = match.group(1)
            nums = re.findall(r"\d+", inner)
            return "".join(f"[__CITE_{n}__]" for n in nums)

        # Protect fenced code blocks before processing citation markers
        segments = re.split(r"(```[\s\S]*?```)", cleaned_text)
        for s_i in range(0, len(segments), 2):
            seg = segments[s_i]
            seg = re.sub(
                r"\[((?:(?:EV|Nguồn\s*|Tài liệu\s*)?\d+\s*,\s*)+(?:EV|Nguồn\s*|Tài liệu\s*)?\d+)\](?!\()",
                _expand_citation_group,
                seg,
                flags=re.IGNORECASE,
            )
            seg = re.sub(
                r"\[(?:EV|Nguồn\s*|Tài liệu\s*)(\d+)\](?!\()",
                lambda m: f"[__CITE_{m.group(1)}__]",
                seg,
                flags=re.IGNORECASE,
            )
            seg = re.sub(
                r"\[(\d{1,2})\](?!\()",
                lambda m: f"[__CITE_{m.group(1)}__]",
                seg,
            )
            segments[s_i] = seg
        tokenized_text = "".join(segments)

        # Step 3: Validate each `[__CITE_k__]` in its surrounding line/sentence context
        total_cands = len(candidates)
        dropped_markers: List[str] = []
        remapped_markers: List[Dict[str, Any]] = []
        verified_cand_indices: List[int] = []  # 1-based candidate_index in order of appearance
        matched_claims_by_cand: Dict[int, List[str]] = {i: [] for i in range(1, total_cands + 1)}

        lines = tokenized_text.split("\n")
        processed_lines: List[str] = []

        marker_pat = re.compile(r"\[__CITE_(\d+)__\]")

        for line in lines:
            if "```" in line or not marker_pat.search(line):
                processed_lines.append(line)
                continue

            # Split line into sentences while keeping delimiters
            parts = re.split(r"((?<=[.!?])\s+)", line)
            rebuilt_parts: List[str] = []

            for part in parts:
                if not marker_pat.search(part):
                    rebuilt_parts.append(part)
                    continue

                plain_claim = marker_pat.sub("", part).strip()

                def _validate_single_marker(m: re.Match) -> str:
                    raw_idx = int(m.group(1))
                    if raw_idx < 1 or raw_idx > total_cands:
                        dropped_markers.append(f"[{raw_idx}]")
                        return ""

                    target_cand = candidates[raw_idx - 1]
                    sup_score = cls._compute_claim_support_score(plain_claim, target_cand)

                    # Check if the LLM misattributed `[raw_idx]` (zero support) while another candidate strongly matches
                    if sup_score < 0.10 and total_cands > 1 and len(plain_claim) >= 12:
                        best_alt_idx = None
                        best_alt_score = 0.0
                        for alt_i, alt_c in enumerate(candidates, start=1):
                            if alt_i == raw_idx:
                                continue
                            sc = cls._compute_claim_support_score(plain_claim, alt_c)
                            if sc > best_alt_score:
                                best_alt_score = sc
                                best_alt_idx = alt_i

                        if best_alt_idx is not None and best_alt_score >= 0.28:
                            remapped_markers.append({"from": raw_idx, "to": best_alt_idx, "claim": plain_claim[:120]})
                            if best_alt_idx not in verified_cand_indices:
                                verified_cand_indices.append(best_alt_idx)
                            if plain_claim and plain_claim not in matched_claims_by_cand[best_alt_idx]:
                                matched_claims_by_cand[best_alt_idx].append(plain_claim[:180])
                            return f"[__VALID_{best_alt_idx}__]"

                        # Unsupported claim with zero lexical/numeric overlap to cited source -> strip marker
                        dropped_markers.append(f"[{raw_idx}]")
                        return ""

                    if raw_idx not in verified_cand_indices:
                        verified_cand_indices.append(raw_idx)
                    if plain_claim and plain_claim not in matched_claims_by_cand[raw_idx]:
                        matched_claims_by_cand[raw_idx].append(plain_claim[:180])
                    return f"[__VALID_{raw_idx}__]"

                rebuilt_parts.append(marker_pat.sub(_validate_single_marker, part))

            processed_lines.append("".join(rebuilt_parts))

        validated_text = "\n".join(processed_lines)

        # Step 4: Deterministic Sentence-to-Evidence Grounding for UNMARKED claims only
        # (Lines that already carry an explicit verified inline citation `[__VALID_k__]` are NOT re-tagged with extra candidates)
        raw_lines = validated_text.split("\n")
        candidate_best_line: Dict[int, Tuple[int, float]] = {}

        for ln_idx, ln in enumerate(raw_lines):
            stripped_ln = ln.strip()
            if (
                not stripped_ln
                or stripped_ln.startswith("#")
                or stripped_ln.startswith("```")
                or stripped_ln.startswith("|---")
                or re.search(r"\[__VALID_\d+__\]", stripped_ln)
            ):
                continue
            clean_ln = stripped_ln
            if len(clean_ln) < 12:
                continue

            for c_idx, cand in enumerate(candidates, start=1):
                sc = cls._compute_claim_support_score(clean_ln, cand)
                prev_best = candidate_best_line.get(c_idx, (-1, 0.0))[1]
                if sc > prev_best:
                    candidate_best_line[c_idx] = (ln_idx, sc)

        # Decide which un-cited candidates genuinely support the response
        for c_idx, cand in enumerate(candidates, start=1):
            if c_idx in verified_cand_indices:
                continue
            best_ln_idx, best_sc = candidate_best_line.get(c_idx, (-1, 0.0))
            min_required = (
                0.55
                if cand.source_type == CitationSourceType.IOT_TELEMETRY
                else (0.28 if is_deterministic_response else 0.30)
            )
            if best_ln_idx >= 0 and best_sc >= min_required:
                verified_cand_indices.append(c_idx)
                clean_claim = re.sub(r"\[__VALID_\d+__\]", "", raw_lines[best_ln_idx]).strip()
                if clean_claim:
                    matched_claims_by_cand[c_idx].append(clean_claim[:180])
                # Attach inline marker at the end of the best-supported line if not already present on that line
                tag = f"[__VALID_{c_idx}__]"
                if tag not in raw_lines[best_ln_idx]:
                    r_ln = raw_lines[best_ln_idx].rstrip()
                    if r_ln.endswith((".", "!", "?")):
                        raw_lines[best_ln_idx] = f"{r_ln[:-1]} {tag}{r_ln[-1]}"
                    else:
                        raw_lines[best_ln_idx] = f"{r_ln} {tag}"

        validated_text = "\n".join(raw_lines)

        # Step 5: Sequential Renumbering `[1]..[M]` and Unused Evidence Tracking
        old_to_new: Dict[int, int] = {}
        final_citations: List[VerifiedCitation] = []

        for new_idx, old_c_idx in enumerate(verified_cand_indices, start=1):
            old_to_new[old_c_idx] = new_idx
            cand = candidates[old_c_idx - 1]
            cand_data = cand.model_dump()
            final_citations.append(
                VerifiedCitation(
                    **cand_data,
                    citation_index=new_idx,
                    matched_claims=matched_claims_by_cand.get(old_c_idx, []),
                )
            )

        unused_ids = [
            c.evidence_id
            for idx_1, c in enumerate(candidates, start=1)
            if idx_1 not in old_to_new
        ]

        def _replace_valid_tag(m: re.Match) -> str:
            old_i = int(m.group(1))
            new_i = old_to_new.get(old_i)
            return f"[{new_i}]" if new_i else ""

        final_text = re.sub(r"\[__VALID_(\d+)__\]", _replace_valid_tag, validated_text)
        # Deduplicate repeated adjacent markers like `[1][1]` or `[1] [1]` -> `[1]`
        final_text = re.sub(r"(\[\d+\])(?:\s*\1)+", r"\1", final_text)
        # Clean extra spaces before punctuation caused by stripped invalid markers
        final_text = re.sub(r"[ \t]+([.,;:!?])", r"\1", final_text)
        final_text = re.sub(r"\n{3,}", "\n\n", final_text).strip()

<<<<<<< HEAD
        # Links originate only from evidence supporting the response, never LLM bibliographies.
        web_links = []
        for citation in final_citations:
            if citation.source_type == CitationSourceType.WEB_SEARCH and valid_source_url(citation.url):
                if citation.url not in final_text:
                    label = re.sub(r'[\[\]\\\r\n]', ' ', citation.title or citation.domain or "Nguồn web").strip()
                    web_links.append(f"- [{label}](<{citation.url}>)")
        if web_links:
            final_text += "\n\nNguồn web kiểm chứng:\n\n" + "\n".join(web_links)

=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        return CitationValidationResult(
            sanitized_response=final_text,
            citations=final_citations,
            dropped_invalid_markers=dropped_markers,
            remapped_markers=remapped_markers,
            unused_evidence_ids=unused_ids,
            stripped_unverified_urls=stripped_urls,
        )


_STREAM_CITATIONS_RE = re.compile(r"\[AGENT_CITATIONS\]([\s\S]*?)\[/AGENT_CITATIONS\]")
_STREAM_SANITIZED_RE = re.compile(r"\[AGENT_SANITIZED_CONTENT\]([\s\S]*?)\[/AGENT_SANITIZED_CONTENT\]")
<<<<<<< HEAD
_STREAM_EXEC_CTX_RE = re.compile(r"\[AGENT_EXEC_CONTEXT\]([\s\S]*?)\[/AGENT_EXEC_CONTEXT\]")
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140


def unpack_stream_chunk(chunk: str) -> Dict[str, Any]:
    """
<<<<<<< HEAD
    Intercept internal citation, execution-context & sanitized-content control envelopes on the backend
    before SSE / WebSocket serialization so raw `[AGENT_...]` tags NEVER leak
=======
    Intercept internal citation & sanitized-content control envelopes on the backend
    before SSE / WebSocket serialization so raw `[AGENT_CITATIONS]...` tags NEVER leak
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
    into `data.content` (even on unrefreshed browser tabs, WebSockets, or TTS consumers).
    """
    if not chunk:
        return {}

<<<<<<< HEAD
    controls = {}
    remainder = chunk
    _TOOL_EVENT_ALLOWED_KEYS = (
        'event_id', 'request_id', 'turn_id', 'tool_call_id', 'step', 'phase', 'phase_category',
        'tool', 'tool_name', 'arguments', 'status', 'started_offset_ms', 'duration_ms',
        'output_data', 'error_message', 'evidence_id', 'record_count', 'retry_attempt', 'retry_reason',
    )
    for marker, field in (
        ('CHAT_INTERACTION', 'interaction'),
        ('ACTION_REQUIRED', 'interaction'),
        ('CHAT_DEBUG', 'debug'),
        ('AGENT_PROGRESS', 'progress'),
        ('AGENT_TOOL_EVENT', 'tool_event'),
        ('AGENT_TRACE_EVENT', 'trace_event'),
    ):
        opening, closing = '[' + marker + ']', '[/' + marker + ']'
        if opening in remainder and closing in remainder:
            before, body = remainder.split(opening, 1)
            encoded, after = body.split(closing, 1)
            remainder = before + after
            try:
                value = json.loads(encoded.strip())
                if field == 'interaction':
                    from app.core.action_confirmation import get_pending_action
                    from app.mcp.core.context import current_tool_context
                    pending = get_pending_action(value.get('action_id')) if isinstance(value, dict) else None
                    ctx = current_tool_context.get()
                    if pending and ctx and pending.user_id == str(ctx.user_id):
                        from app.core.action_confirmation import public_interaction
                        controls[field] = public_interaction(pending) if getattr(pending, 'interaction', None) else {'kind':'approval','action_id':pending.action_id,'title':'Xác nhận thao tác','status':pending.status,'expires_at':pending.expires_at.isoformat()}
                elif field == 'progress' and isinstance(value, dict):
                    controls[field] = {key:value.get(key) for key in ('phase','step','label','request_id','event_id')}
                elif field == 'trace_event' and isinstance(value, dict):
                    controls[field] = value
                elif field == 'tool_event' and isinstance(value, dict):
                    controls[field] = {key: value.get(key) for key in _TOOL_EVENT_ALLOWED_KEYS if key in value}
                elif isinstance(value, dict):
                    controls[field] = {key:value.get(key) for key in ('tool','error_code','request_id')}
            except (ValueError, TypeError, AttributeError):
                pass
    if controls or remainder != chunk:
        payload = unpack_stream_chunk(remainder) if remainder.strip() else {}
        payload.update(controls)
        return payload

    extracted_citations: Optional[List[Dict[str, Any]]] = None
    extracted_sanitized: Optional[str] = None
    extracted_exec_ctx: Optional[Dict[str, Any]] = None
=======
    extracted_citations: Optional[List[Dict[str, Any]]] = None
    extracted_sanitized: Optional[str] = None
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
    clean_text = chunk

    if "[AGENT_CITATIONS]" in clean_text:
        for m in _STREAM_CITATIONS_RE.finditer(clean_text):
            try:
                parsed = json.loads(m.group(1).strip())
                if isinstance(parsed, list):
                    extracted_citations = parsed
            except Exception:
                extracted_citations = []
        clean_text = _STREAM_CITATIONS_RE.sub("", clean_text)

    if "[AGENT_SANITIZED_CONTENT]" in clean_text:
        for m in _STREAM_SANITIZED_RE.finditer(clean_text):
            try:
                parsed_str = json.loads(m.group(1).strip())
                if isinstance(parsed_str, str):
                    extracted_sanitized = parsed_str
            except Exception:
                pass
        clean_text = _STREAM_SANITIZED_RE.sub("", clean_text)

<<<<<<< HEAD
    if "[AGENT_EXEC_CONTEXT]" in clean_text:
        for m in _STREAM_EXEC_CTX_RE.finditer(clean_text):
            try:
                parsed_ctx = json.loads(m.group(1).strip())
                if isinstance(parsed_ctx, dict):
                    extracted_exec_ctx = parsed_ctx
            except Exception:
                pass
        clean_text = _STREAM_EXEC_CTX_RE.sub("", clean_text)

    payload: Dict[str, Any] = {}
    if extracted_citations is not None or extracted_sanitized is not None or extracted_exec_ctx is not None:
=======
    payload: Dict[str, Any] = {}
    if extracted_citations is not None or extracted_sanitized is not None:
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        # Control envelope chunk: only include `content` if non-whitespace prose remains
        if clean_text.strip():
            payload["content"] = clean_text
        if extracted_citations is not None:
            payload["citations"] = extracted_citations
        if extracted_sanitized is not None:
            payload["sanitized_content"] = extracted_sanitized
<<<<<<< HEAD
        if extracted_exec_ctx is not None:
            payload["execution_context"] = extracted_exec_ctx
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        return payload

    payload["content"] = chunk
    return payload
