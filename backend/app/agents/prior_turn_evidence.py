"""Verified prior-turn telemetry extraction and cross-source metric/freshness guards.

Only completed `database.query_sensors` execution traces (or hash-verified evidence
artifacts) within the active farm/device scope may become evidence candidates.
Assistant prose is never treated as evidence.
"""
from __future__ import annotations

from datetime import datetime
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Set

from app.citations.manager import (
    CentralizedCitationManager as Citations,
    _extract_numbers,
    _resolve_iot_data_source_label,
     sanitize_public_text,
)
from app.citations.models import CitationSourceType, EvidenceCandidate, SOURCE_GROUP_LABELS
from app.core.tool_evidence import load_result
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.sensors.sensor_registry import (
     _COMPOUND_METRIC_PATTERNS,
    SENSOR_REGISTRY,
    TemporalFreshnessPolicy,
    VIETNAM_TZ,
    extract_requested_metrics,
    format_age_human_vi,
    format_vn_timestamp,
    parse_any_timestamp,
    project_sensor_results,
    strip_accents,
)

ZERO_UUID_STR = "00000000-0000-0000-0000-000000000000"
_VALID_EXECUTION_STATUSES = {"returned", "success"}
_ERROR_PAYLOAD_STATUSES = {
    "error",
    "failed",
    "fail",
    "timeout",
    "blocked",
    "pending",
    "pending_confirmation",
    "waiting_user",
    "clarification_required",
    "missing_fields",
    "no_results",
    "below_threshold",
    "retrieval_error",
}

# Explicit follow-up reference / cross-turn comparison cues (evaluated on accent-stripped lowercase text)
_PRIOR_ANAPHORA_RE = re.compile(
    r"\b(?:muc|chi\s*so|gia\s*tri|so\s*do|so\s*lieu|ket\s*qua|thong\s*so|du\s*lieu"
    r"|do\s*am(?:\s*dat|\s*khong\s*khi)?|nhiet\s*do(?:\s*dat|\s*khong\s*khi)?|ph|ec|nito|lan|kali)\s+"
    r"(?:nay|do|vua\s*roi|tren|vua\s*do|truoc\s*do|o\s*tren)\b"
    r"|\b(?:luot\s*truoc|lan\s*do\s*truoc|vua\s*do|vua\s*xem|vua\s*kiem\s*tra|vua\s*doc|o\s*luot\s*truoc|hoi\s*nay|luc\s*nay)\b"
    r"|\b(?:this|that|previous|prior)\s+(?:level|value|reading|measurement|moisture|humidity|temperature)\b"
)
_PRIOR_THRESHOLD_COMPARE_RE = re.compile(
    r"\b(?:so\s*voi|doi\s*chieu(?:\s*voi)?|so\s*sanh\s*voi)\s+"
    r"(?:nguong|tieu\s*chuan|muc\s*(?:toi\s*uu|phu\s*hop|thich\s*hop|chuan)|khuyen\s*nghi|tai\s*lieu|quy\s*trinh|yeu\s*cau)\b"
)
_PRIOR_EVAL_WITH_COMPARE_RE = re.compile(
    r"\b(?:so\s*voi|doi\s*chieu)\b.*\b(?:co\s*(?:dang\s*lo|on|binh\s*thuong|phu\s*hop|dat|vuot|thap|cao|nguy\s*hiem)|nhu\s*vay|the\s*nay)\b"
    r"|\b(?:co\s*(?:dang\s*lo|on|binh\s*thuong|dat\s*nguong|vuot\s*nguong))\b.*\b(?:muc|so\s*do|chi\s*so|gia\s*tri)\b"
)

# Present-state assertions forbidden on stale/historical prior telemetry
_CURRENT_STATE_CLAIM_RE = re.compile(
    r"\b(?:hien\s*trang|trang\s*thai\s*hien\s*tai|ngay\s*luc\s*nay|bay\s*gio\s*dang"
    r"|(?:hien\s*tai|hien\s*nay|bay\s*gio)\b[^.?!]{0,80}?\b(?:la|dang|o\s*muc|dat|ghi\s*nhan)\b"
    r"|hien\s*dang(?:\s*la|\s*o\s*muc|\s*dat))\b"
)
_NEGATED_CURRENT_STATE_RE = re.compile(
    r"\b(?:khong\s*phai\s*(?:la\s*)?(?:hien\s*trang|trang\s*thai\s*hien\s*tai|so\s*do\s*hien\s*tai|du\s*lieu\s*hien\s*tai)"
    r"|chua\s*phan\s*anh\s*(?:hien\s*trang|trang\s*thai\s*hien\s*tai)"
    r"|hien\s*tai\s*chua\s*co\s*(?:so\s*do|du\s*lieu)\s*moi"
    r"|khong\s*goi\s*la\s*(?:hien\s*trang|trang\s*thai\s*hien\s*tai)"
    r"|(?:can|phai|nen)\s+(?:doc|do|kiem\s*tra|lay|truy\s*van)(?:\s+lai)?[^.?!]{0,60}?\b(?:hien\s*trang|trang\s*thai\s*hien\s*tai)\b"
    r"|(?:chua|khong)\s+(?:du|the)[^.?!]{0,50}?\b(?:danh\s*gia|phan\s*anh|ket\s*luan)[^.?!]{0,30}?\b(?:hien\s*trang|trang\s*thai\s*hien\s*tai)\b)\b"
)

# Normative / optimal threshold cues vs descriptive / climatological stats
_OPTIMAL_CLAIM_RE = re.compile(
    r"\b(?:nguong\s*toi\s*uu|muc\s*toi\s*uu|khoang\s*toi\s*uu|do\s*am\s*(?:dat\s*|khong\s*khi\s*)?toi\s*uu"
    r"|nhiet\s*do\s*(?:dat\s*|khong\s*khi\s*)?toi\s*uu|ph\s*toi\s*uu|ly\s*tuong|nguong\s*chuan|muc\s*chuan|optimal\s*threshold)\b"
)
_NEGATED_OPTIMAL_RE = re.compile(
    r"\b(?:khong\s*(?:phai|khang\s*dinh|nêu|neu|quy\s*dinh)(?:\s+la)?\s*(?:nguong\s*)?toi\s*uu"
    r"|chua\s*(?:neu|co|khang\s*dinh|quy\s*dinh)\s*(?:nguong\s*)?toi\s*uu)\b"
)
_NORMATIVE_SOURCE_RE = re.compile(
    r"\b(?:toi\s*uu|ly\s*tuong|thich\s*hop|phu\s*hop|nguong|tieu\s*chuan|yeu\s*cau|can\s*dat|khuyen\s*nghi"
    r"|optimal|ideal|suitable|recommended|threshold)\b"
)

# Agronomic intervention recommendations
_INTERVENTION_PATTERNS: tuple[tuple[re.Pattern, tuple[str, ...]], ...] = (
    (
        re.compile(
            r"\b(?:can|nen|phai|hay|khuyen\s*nghi)\s+(?:bat\s*bom|tat\s*bom|tuoi(?:\s*ngay|\s*nuoc|\s*bo\s*sung|\s*them)?|ngung\s*tuoi|giam\s*tuoi)\b"
            r"|\b(?:bat\s*bom|tuoi\s*ngay|tuoi\s*bo\s*sung\s*ngay|ngung\s*tuoi\s*ngay)\b"
        ),
        ("tuoi", "bom", "irrigat"),
    ),
    (
        re.compile(
            r"\b(?:can|nen|phai|hay|khuyen\s*nghi)\s+(?:bon\s*phan|bon\s*them|bon\s*bo\s*sung|ngung\s*bon)\b"
            r"|\b(?:bon\s*bo\s*sung\s*ngay|bon\s*phan\s*ngay)\b"
        ),
        ("bon", "phan", "fertiliz"),
    ),
    (
        re.compile(
            r"\b(?:can|nen|phai|hay|khuyen\s*nghi)\s+(?:phun\s*thuoc|phun\s*am|phun\s*suong|che\s*luoi|thoat\s*nuoc)\b"
        ),
        ("phun", "thuoc", "che luoi", "thoat nuoc"),
    ),
)
_NEGATED_INTERVENTION_RE = re.compile(
    r"\b(?:khong\s*(?:nen|can|khuyen\s*nghi|tu\s*y)|chua\s*(?:du\s*(?:co\s*so|bang\s*chung)|the|can)\s*(?:de\s*)?(?:khuyen\s*nghi|ket\s*luan|can\s*thiep|tuoi|bon))\b"
)

# Verdict assertions forbidden when telemetry & RAG metrics are incompatible
_COMPARISON_VERDICT_RE = re.compile(
    r"\b(?:rat\s*dang\s*lo|dang\s*lo(?:\s*ngai)?|khong\s*dang\s*lo|chua\s*dang\s*lo|khong\s*co\s*gi\s*dang\s*lo"
    r"|an\s*tam|yen\s*tam|hoan\s*toan\s*on|nam\s*trong\s*(?:nguong|khoang\s*toi\s*uu|gioi\s*han)"
    r"|vuot\s*nguong|thap\s*hon\s*(?:nhieu\s*)?(?:so\s*voi\s*)?nguong|cao\s*hon\s*(?:nhieu\s*)?(?:so\s*voi\s*)?nguong"
    r"|dat\s*(?:nguong|chuan|yeu\s*cau)|phu\s*hop\s*voi\s*nguong|binh\s*thuong\s*so\s*voi)\b"
)
_NEGATED_VERDICT_RE = re.compile(
    r"\b(?:chua\s*the\s*ket\s*luan|khong\s*the\s*(?:so\s*sanh|doi\s*chieu|ket\s*luan|danh\s*gia)"
    r"|chua\s*du\s*(?:bang\s*chung|co\s*so|du\s*lieu)\s*(?:de\s*)?(?:ket\s*luan|so\s*sanh|danh\s*gia))\b"
)

_FIELD_CAPACITY_SCALE_RE = re.compile(
    r"\b(?:do\s*am\s*dong\s*ruong|suc\s*chua\s*am(?:\s*toi\s*da)?(?:\s*dong\s*ruong)?|field\s*capacity)\b"
)


def has_prior_turn_reference(query: str) -> bool:
    """Return True iff the current query explicitly references or compares against a prior reading."""
    if not query or not query.strip():
        return False
    norm = strip_accents(query)
    return bool(
        _PRIOR_ANAPHORA_RE.search(norm)
        or _PRIOR_THRESHOLD_COMPARE_RE.search(norm)
        or _PRIOR_EVAL_WITH_COMPARE_RE.search(norm)
    )


def detect_explicit_metrics(text: str) -> Set[str]:
    """Detect explicitly qualified canonical metrics (never mapping bare 'độ ẩm' to air/soil)."""
    if not text:
        return set()
    working = strip_accents(text)
    found: Set[str] = set()
    for pattern, metric_keys in _COMPOUND_METRIC_PATTERNS:
        if pattern.search(working):
            for mk in metric_keys:
                if mk != "pump":
                    found.add(mk)
            working = pattern.sub(" ", working)
    return found


def detect_metric_families(text: str) -> Set[str]:
    """Detect broad physical families ('moisture', 'temperature', or specific metric keys)."""
    if not text:
        return set()
    norm = strip_accents(text)
    families: Set[str] = set()
    explicit = detect_explicit_metrics(text)
    for mk in explicit:
        if mk in {"soil_moisture", "humidity"}:
            families.add("moisture")
        elif mk in {"soil_temperature", "temperature"}:
            families.add("temperature")
        else:
            families.add(mk)
    if re.search(r"\b(?:do\s*am|am\s*do|moisture|humidity)\b", norm):
        families.add("moisture")
    if re.search(r"\b(?:nhiet\s*do|temperature|temp)\b", norm):
        families.add("temperature")
    return families


def _msg_field(msg: Any, key: str, default: Any = None) -> Any:
    if isinstance(msg, dict):
        return msg.get(key, default)
    return getattr(msg, key, default)


def _resolve_turn_history(turn: Any) -> List[Any]:
    exec_ctx = getattr(turn, "execution_context", None)
    conv_ctx = getattr(exec_ctx, "conversation_context", None)
    hist = getattr(conv_ctx, "db_history", None)
    if hist is None:
        hist = getattr(turn, "db_history", None)
    if hist is None:
        hist = getattr(turn, "conversation_history", None)
    return list(hist) if isinstance(hist, (list, tuple)) else []


def _resolve_current_scope(turn: Any) -> Dict[str, Any]:
    ctx = current_tool_context.get()
    exec_ctx = getattr(turn, "execution_context", None)
    farm_ctx = getattr(exec_ctx, "farm_context", None)
    auth_ctx = getattr(exec_ctx, "authorization", None)
    ident_ctx = getattr(exec_ctx, "identity", None)

    active_farm = (
        getattr(farm_ctx, "active_farm_id", None)
        or getattr(turn, "active_farm_id", None)
        or getattr(ctx, "active_farm_id", None)
    )
    active_farm_str = str(active_farm).strip().lower() if active_farm else None
    if active_farm_str == ZERO_UUID_STR:
        active_farm_str = None

    raw_allowed = (
        getattr(auth_ctx, "allowed_farm_ids", None)
        if getattr(auth_ctx, "allowed_farm_ids", None) is not None
        else getattr(ctx, "allowed_farm_ids", None)
    )
    allowed_farms: Optional[Set[str]] = (
        {str(f).strip().lower() for f in raw_allowed if f and str(f).strip() != ZERO_UUID_STR}
        if raw_allowed is not None
        else None
    )

    conv_id = (
        getattr(ident_ctx, "conversation_id", None)
        or getattr(ctx, "conversation_id", None)
    )

    # Check if the current turn explicitly targets a specific device/station
    target_tokens: Set[str] = set()
    sel_dev = getattr(turn, "selected_device_id", None) or getattr(ctx, "selected_device_id", None)
    if sel_dev and str(sel_dev).strip().upper() != "ALL":
        target_tokens.add(strip_accents(str(sel_dev).strip()))

    matched_devs = getattr(farm_ctx, "matched_device_mentions", None) or []
    for md in matched_devs:
        if isinstance(md, dict):
            for k in ("id", "tb_id", "name"):
                if md.get(k):
                    target_tokens.add(strip_accents(str(md[k]).strip()))

    query_text = getattr(getattr(turn, "state", None), "original", "") or ""
    if query_text:
        from app.agents.unified_router import EntityVerifier
        mention = EntityVerifier.extract_device_mention(query_text)
        if mention:
            target_tokens.add(strip_accents(mention.strip()))

    now_dt = (
        parse_any_timestamp(getattr(turn, "current_time", None))
        or parse_any_timestamp(getattr(ident_ctx, "created_at_iso", None))
        or datetime.now(VIETNAM_TZ)
    )

    return {
        "active_farm_id": active_farm_str,
        "active_farm_name": getattr(farm_ctx, "active_farm_name", None),
        "allowed_farm_ids": allowed_farms,
        "conversation_id": str(conv_id) if conv_id else None,
        "target_device_tokens": target_tokens - {""},
        "now_dt": now_dt,
    }


def _extract_verified_step_payload(step: Dict[str, Any], conversation_id: Optional[str]) -> Optional[Any]:
    """Load and verify structured JSON tool output from evidence_artifact or trace output_data."""
    prov = step.get("provenance")
    if isinstance(prov, dict):
        if str(prov.get("status") or "").strip().lower() in _ERROR_PAYLOAD_STATUSES:
            return None
        receipt = prov.get("evidence_artifact")
        if isinstance(receipt, dict):
            if not receipt.get("execution_id") or not receipt.get("sha256"):
                return None
            try:
                loaded = load_result(receipt)
            except FileNotFoundError:
                loaded = None
            except Exception:
                # Hash mismatch or corrupted receipt -> fail closed
                return None
            if loaded is not None:
                if loaded.get("isError"):
                    return None
                art_conv = loaded.get("conversation_id")
                if conversation_id and art_conv and str(art_conv) != str(conversation_id):
                    return None
                content = loaded.get("content")
                if isinstance(content, list):
                    joined = "\n".join(
                        str(it.get("text", "")) for it in content if isinstance(it, dict) and "text" in it
                    ).strip()
                    if not joined:
                        return None
                    try:
                        return json.loads(joined)
                    except Exception:
                        return None
                return None

    raw_out = step.get("output_data") if step.get("output_data") is not None else step.get("response")
    if raw_out is None or raw_out == "" or raw_out == [] or raw_out == {}:
        return None
    if isinstance(raw_out, str):
        if "[nội dung rút gọn]" in raw_out:
            return None
        try:
            raw_out = json.loads(raw_out)
        except Exception:
            return None

    if isinstance(raw_out, dict):
        if raw_out.get("isError") or raw_out.get("error") or raw_out.get("omitted") is True:
            return None
        st = str(raw_out.get("status") or "").strip().lower()
        if st in _ERROR_PAYLOAD_STATUSES:
            return None
    elif not isinstance(raw_out, list):
        return None

    return raw_out


def _unpack_records(payload: Any) -> List[Dict[str, Any]]:
    if isinstance(payload, list):
        return [r for r in payload if isinstance(r, dict)]
    if isinstance(payload, dict):
        for key in ("data", "items", "records"):
            if isinstance(payload.get(key), list):
                return [r for r in payload[key] if isinstance(r, dict)]
    return []


def _matches_target_device(rec: Dict[str, Any], target_tokens: Set[str]) -> bool:
    if not target_tokens:
        return True
    st_norm = strip_accents(str(rec.get("station_name") or "").strip())
    rec_ids = {
        strip_accents(str(rec.get("device_id") or "").strip()),
        strip_accents(str(rec.get("tb_device_id") or "").strip()),
        strip_accents(str(rec.get("device_uuid") or "").strip()),
        st_norm,
    } - {""}
    for tok in target_tokens:
        if tok in rec_ids or (st_norm and (tok in st_norm or st_norm in tok)):
            return True
    return False


def collect_prior_telemetry_candidates(turn: Any) -> List[EvidenceCandidate]:
    """
    Collect verified `IOT_TELEMETRY` evidence candidates from the most recent prior turn
    ONLY when:
      1. The current user query explicitly references/compares against a prior reading.
      2. The current turn has not already executed a fresh `database.query_sensors` call
         (unless explicitly asking about 'lượt trước' / 'lần đo trước').
      3. A completed (`status in {'returned', 'success'}`) `database.query_sensors` execution
         trace exists in `db_history` with verified output, matching farm & device scope.
    """
    query = getattr(getattr(turn, "state", None), "original", "") or ""
    if not has_prior_turn_reference(query):
        return []

    current_obs = getattr(getattr(turn, "state", None), "observations", []) or []
    has_current_sensor_obs = any(
        o.get("tool") == "database.query_sensors" and not o.get("is_error")
        for o in current_obs
        if isinstance(o, dict)
    )
    if has_current_sensor_obs and not re.search(r"\b(?:luot\s*truoc|lan\s*do\s*truoc)\b", strip_accents(query)):
        return []

    history = _resolve_turn_history(turn)
    if not history:
        return []

    scope = _resolve_current_scope(turn)
    active_farm_id: Optional[str] = scope["active_farm_id"]
    allowed_farm_ids: Optional[Set[str]] = scope["allowed_farm_ids"]
    target_device_tokens: Set[str] = scope["target_device_tokens"]
    now_dt: datetime = scope["now_dt"]
    policy = TemporalFreshnessPolicy.from_settings()

    for idx in range(len(history) - 1, -1, -1):
        msg = history[idx]
        raw_role = _msg_field(msg, "role", "")
        role = str(getattr(raw_role, "value", raw_role) or "").strip().lower()
        if role != "assistant":
            continue

        trace_data = _msg_field(msg, "trace_data", None)
        if not isinstance(trace_data, list) or not trace_data:
            # Assistant prose without structured tool trace is never evidence
            continue

        # Locate preceding user message in the same exchange (for requested_metrics scoping only, never values)
        prior_user_metrics: List[str] = []
        if idx > 0:
            prev_msg = history[idx - 1]
            prev_role = _msg_field(prev_msg, "role", "")
            if str(getattr(prev_role, "value", prev_role) or "").strip().lower() == "user":
                prev_text = str(_msg_field(prev_msg, "content", "") or "")
                prior_user_metrics = [
                    m for m in extract_requested_metrics(prev_text, allow_history_fallback=False)
                    if m != "pump"
                ]

        saw_sensor_step_in_turn = False
        candidates: List[EvidenceCandidate] = []
        seen_keys: Set[str] = set()

        for step in reversed(trace_data):
            if not isinstance(step, dict):
                continue
            phase = step.get("phase")
            if phase is not None and str(phase) != "execution":
                continue

            raw_tool = str(step.get("tool") or step.get("tool_name") or "").strip()
            if not raw_tool:
                continue
            canonical_tool = tool_registry.resolve_name(raw_tool)
            if canonical_tool != "database.query_sensors":
                continue

            saw_sensor_step_in_turn = True
            status_norm = str(step.get("status") or "").strip().lower()
            if status_norm not in _VALID_EXECUTION_STATUSES:
                continue
            if step.get("is_error") or step.get("error") or step.get("error_message"):
                continue

            args = step.get("arguments") if isinstance(step.get("arguments"), dict) else (
                step.get("args") if isinstance(step.get("args"), dict) else {}
            )
            prov = step.get("provenance") if isinstance(step.get("provenance"), dict) else {}
            payload = _extract_verified_step_payload(step, scope["conversation_id"])
            if payload is None:
                continue

            records = _unpack_records(payload)
            if not records:
                continue

            # --- Strict Farm Scope Verification ---
            step_farm_ids: Set[str] = set()
            if args.get("farm_id") and str(args["farm_id"]).strip() != ZERO_UUID_STR:
                step_farm_ids.add(str(args["farm_id"]).strip().lower())
            prov_farm = (prov.get("scope") or {}).get("farm_id") if isinstance(prov.get("scope"), dict) else None
            if prov_farm and str(prov_farm).strip() != ZERO_UUID_STR:
                step_farm_ids.add(str(prov_farm).strip().lower())
            rec_farm_ids = {
                str(r.get("farm_id")).strip().lower()
                for r in records
                if r.get("farm_id") and str(r.get("farm_id")).strip() != ZERO_UUID_STR
            }
            all_seen_farms = step_farm_ids | rec_farm_ids

            if active_farm_id:
                # Active farm is known: prior trace MUST explicitly match it and never mix other farms
                if not all_seen_farms or any(fid != active_farm_id for fid in all_seen_farms):
                    continue
            elif len(all_seen_farms) > 1:
                continue

            if allowed_farm_ids is not None and all_seen_farms:
                if not (all_seen_farms <= allowed_farm_ids):
                    continue

            # --- Strict Device Scope Verification ---
            step_dev_arg = args.get("device_id") or args.get("station_name")
            if target_device_tokens and step_dev_arg and str(step_dev_arg).strip().upper() != "ALL":
                arg_norm = strip_accents(str(step_dev_arg).strip())
                if not any(tok == arg_norm or tok in arg_norm or arg_norm in tok for tok in target_device_tokens):
                    # Also verify against records before rejecting (in case device_id was UUID while query named station)
                    if not any(_matches_target_device(r, target_device_tokens) for r in records):
                        continue

            scoped_records = [r for r in records if _matches_target_device(r, target_device_tokens)]
            if not scoped_records:
                continue

            # Reconstruct normalized payload with filtered records
            if isinstance(payload, dict):
                scoped_payload: Any = {**payload, "data": scoped_records}
            else:
                scoped_payload = scoped_records

            step_req_metrics = step.get("requested_metrics")
            if isinstance(step_req_metrics, list) and step_req_metrics:
                req_metrics = [str(m).strip().lower() for m in step_req_metrics if m and str(m) != "pump"]
            elif args.get("sensor_type") and str(args["sensor_type"]).strip().lower() in SENSOR_REGISTRY:
                req_metrics = [str(args["sensor_type"]).strip().lower()]
            else:
                req_metrics = prior_user_metrics

            hours_req = int(args.get("hours") or 24)
            msg_created = _msg_field(msg, "created_at", None)
            orig_query_ts = (
                args.get("query_timestamp")
                or prov.get("retrieved_at")
                or (scoped_records[0].get("provenance") or {}).get("query_timestamp")
                or (payload.get("query_timestamp") if isinstance(payload, dict) else None)
                or msg_created
            )

            projection = project_sensor_results(
                raw_tool_output=scoped_payload,
                requested_metrics=req_metrics,
                hours_requested=hours_req,
                query_timestamp=orig_query_ts,
                freshness_policy=policy,
                farm_id=active_farm_id or (next(iter(all_seen_farms)) if all_seen_farms else ""),
            )
            temporal_status = projection.get("overall_temporal_status", "NO_DATA")
            if temporal_status == "NO_DATA":
                continue

            prov_meta = projection.get("provenance") or {}
            data_source_label = _resolve_iot_data_source_label(
                str(prov_meta.get("data_source") or "thingsboard_live"),
                bool(prov_meta.get("is_offline_fallback", False)),
            )
            query_ts_fmt = str(projection.get("query_timestamp") or format_vn_timestamp(now_dt))
            win_start = str(projection.get("window_start_timestamp") or "N/A")
            query_window_str = f"{hours_req} giờ ({win_start} → {query_ts_fmt})"

            in_win_by_st = projection.get("latest_in_window_by_station") or {}
            hist_by_st = projection.get("latest_historical_by_station") or {}
            station_entries: List[tuple[str, Dict[str, Any], bool]] = []
            if temporal_status == "NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK":
                for st_name, rec_p in hist_by_st.items():
                    station_entries.append((st_name, rec_p, True))
            else:
                for st_name, rec_p in in_win_by_st.items():
                    station_entries.append((st_name, rec_p, False))
                for st_name, rec_p in hist_by_st.items():
                    if st_name not in in_win_by_st:
                        station_entries.append((st_name, rec_p, True))

            exec_id = str(prov.get("execution_id")) if prov.get("execution_id") else None
            prov_source_ids = [
                str(s["source_id"])
                for s in (prov.get("data_sources") or [])
                if isinstance(s, dict) and s.get("source_id")
            ]
            resolved_farm_id = active_farm_id or (next(iter(all_seen_farms)) if all_seen_farms else None)

            for st_name, rec_p, was_out_of_win in station_entries:
                if target_device_tokens and not _matches_target_device(rec_p, target_device_tokens):
                    continue
                metrics_map: Dict[str, Dict[str, Any]] = rec_p.get("metrics") or {}
                if not metrics_map:
                    continue

                rec_dt = (
                    parse_any_timestamp(rec_p.get("measurement_timestamp_iso"))
                    or parse_any_timestamp(rec_p.get("recorded_at"))
                )
                age_now_s = (
                    max(0.0, (now_dt - rec_dt).total_seconds())
                    if rec_dt is not None
                    else None
                )
                orig_stale = (
                    was_out_of_win
                    or not bool(rec_p.get("is_fresh", False))
                    or str(rec_p.get("freshness_status") or "").upper() != "FRESH"
                )
                is_stale = orig_stale or (age_now_s is None) or (age_now_s > policy.max_fresh_age_seconds)
                age_human = format_age_human_vi(age_now_s)

                if is_stale:
                    if was_out_of_win or (age_now_s is not None and age_now_s > hours_req * 3600.0):
                        f_code = "STALE_OUT_OF_WINDOW"
                    else:
                        f_code = "IN_WINDOW_HISTORICAL"
                    f_label_vi = f"Số đo lịch sử từ lượt trước (đã cũ, cách hiện tại {age_human}; không phải hiện trạng)"
                    prefix_vi = "Số đo lịch sử ở lượt trước (dữ liệu đã cũ, không phải trạng thái hiện tại)"
                else:
                    f_code = "IN_WINDOW_HISTORICAL"
                    f_label_vi = f"Số đo từ lượt trước (ghi nhận cách hiện tại {age_human})"
                    prefix_vi = "Số đo từ lượt trước"

                rec_at = str(rec_p.get("recorded_at") or "N/A")
                dev_id = str(rec_p.get("device_id") or "").strip() or None
                is_online = bool(rec_p.get("is_online", False))
                ordered_keys = req_metrics if req_metrics else list(metrics_map.keys())

                for m_key in ordered_keys:
                    if m_key == "pump" or m_key not in metrics_map:
                        continue
                    dedup_key = f"{st_name}:{m_key}:{rec_at}"
                    if dedup_key in seen_keys:
                        continue
                    seen_keys.add(dedup_key)

                    m_obj = metrics_map[m_key]
                    spec = SENSOR_REGISTRY.get(m_key)
                    m_label = str(m_obj.get("label_vi") or (spec.label_vi if spec else m_key))
                    val = m_obj.get("value")
                    unit = str(m_obj.get("unit") or "")
                    sep = "" if unit in ("°C", "%") else (" " if unit else "")
                    fmt_val = f"{val}{sep}{unit}".strip()

                    snippet = sanitize_public_text(
                        f"{prefix_vi} — Trạm {st_name} — {m_label}: {fmt_val} | "
                        f"Ghi nhận lúc: {rec_at} (GMT+7) | Truy vấn lượt trước lúc: {query_ts_fmt} (GMT+7) | "
                        f"Nguồn: {data_source_label}"
                    )
                    title = sanitize_public_text(f"{m_label} — Trạm {st_name} ({fmt_val})")
                    subtitle = f"{data_source_label} · Ghi nhận {rec_at} · {f_label_vi}"

                    candidates.append(
                        EvidenceCandidate(
                            evidence_id=f"EV_PRIOR_{len(candidates) + 1}",
                            candidate_index=len(candidates) + 1,
                            source_type=CitationSourceType.IOT_TELEMETRY,
                            group_key="iot",
                            group_label=SOURCE_GROUP_LABELS["iot"],
                            tool_name="database.query_sensors",
                            title=title,
                            subtitle=subtitle,
                            snippet=snippet,
                            execution_id=exec_id,
                            provenance_source_ids=prov_source_ids,
                            data_source=data_source_label,
                            station_name=st_name,
                            device_id=dev_id,
                            location=scope["active_farm_name"] or resolved_farm_id,
                            metric_key=m_key,
                            metric_label=m_label,
                            value=val,
                            unit=unit,
                            formatted_value=fmt_val,
                            recorded_at=rec_at,
                            query_window=query_window_str,
                            query_timestamp=query_ts_fmt,
                            freshness_status=f_code,
                            freshness_label_vi=f_label_vi,
                            is_online=is_online,
                            aggregation_method="LATEST",
                            sample_count=1,
                            parameters_summary={
                                "origin": "prior_turn_trace",
                                "farm_id": resolved_farm_id,
                                "farm_name": scope["active_farm_name"],
                                "station_name": st_name,
                                "device_id": dev_id,
                                "metric_key": m_key,
                                "is_stale": is_stale,
                                "age_seconds_at_synthesis": round(age_now_s, 1) if age_now_s is not None else None,
                            },
                        )
                    )

        # Do not reach past the latest sensor-attempting turn if that turn failed/mismatched
        if saw_sensor_step_in_turn:
            return candidates

    return []


def _metric_label_vi(metric_key: str) -> str:
    spec = SENSOR_REGISTRY.get(metric_key)
    return spec.label_vi if spec else metric_key


def _doc_candidate_metrics(candidate: EvidenceCandidate) -> Set[str]:
    blob = " ".join(filter(None, (candidate.title, candidate.section, candidate.snippet)))
    return detect_explicit_metrics(blob)


def _has_scale_conflict(iot_cand: EvidenceCandidate, doc_cand: EvidenceCandidate) -> bool:
    if iot_cand.metric_key == "soil_moisture":
        doc_norm = strip_accents(f"{doc_cand.section or ''} {doc_cand.snippet}")
        if _FIELD_CAPACITY_SCALE_RE.search(doc_norm):
            return True
    return False


def evaluate_cross_source_compatibility(
    query: str,
    candidates: Sequence[EvidenceCandidate],
) -> Dict[str, Any]:
    """
    Evaluate whether IOT_TELEMETRY and RAG/WEB candidates share a compatible metric,
    unit, and physical meaning for the user's comparison query.
    """
    iot_cands = [c for c in candidates if c.source_type == CitationSourceType.IOT_TELEMETRY]
    doc_cands = [c for c in candidates if c.source_type in {CitationSourceType.RAG_DOCUMENT, CitationSourceType.WEB_SEARCH}]
    if not iot_cands or not doc_cands:
        return {"active": False, "compatible": True, "compatible_metrics": [], "reason": None, "notice_vi": None}

    iot_metrics = {
        m.strip()
        for c in iot_cands
        for m in (c.metric_key or "").split(",")
        if m.strip() and m.strip() != "pump"
    }
    doc_metrics_by_idx: Dict[int, Set[str]] = {}
    all_doc_metrics: Set[str] = set()
    for idx, c in enumerate(candidates, 1):
        if c.source_type in {CitationSourceType.RAG_DOCUMENT, CitationSourceType.WEB_SEARCH}:
            dm = _doc_candidate_metrics(c)
            doc_metrics_by_idx[idx] = dm
            all_doc_metrics |= dm

    query_explicit = detect_explicit_metrics(query)
    query_families = detect_metric_families(query)

    target_domain: Set[str] = set()
    if query_explicit:
        target_domain = set(query_explicit)
    else:
        if "moisture" in query_families:
            target_domain |= {"soil_moisture", "humidity"}
        if "temperature" in query_families:
            target_domain |= {"soil_temperature", "temperature"}
        for fam in query_families:
            if fam not in {"moisture", "temperature"}:
                target_domain.add(fam)

    rel_iot = (iot_metrics & target_domain) if target_domain else set(iot_metrics)
    rel_doc = (all_doc_metrics & target_domain) if target_domain else set(all_doc_metrics)
    overlap = rel_iot & rel_doc

    # Filter overlap by unit & physical scale compatibility (e.g. % VWC vs % field capacity)
    valid_overlap: Set[str] = set()
    scale_conflict = False
    for mk in overlap:
        matching_iots = [c for c in iot_cands if mk in (c.metric_key or "").split(",")]
        matching_docs = [c for c in doc_cands if mk in _doc_candidate_metrics(c)]
        for ic in matching_iots:
            for dc in matching_docs:
                if _has_scale_conflict(ic, dc):
                    scale_conflict = True
                    continue
                if ic.unit == "%" and "%" not in dc.snippet:
                    continue
                if ic.unit == "°C" and "°" not in dc.snippet and "do c" not in strip_accents(dc.snippet):
                    continue
                valid_overlap.add(mk)

    if valid_overlap:
        return {
            "active": True,
            "compatible": True,
            "compatible_metrics": sorted(valid_overlap),
            "iot_metrics": sorted(iot_metrics),
            "doc_metrics": sorted(all_doc_metrics),
            "reason": None,
            "notice_vi": None,
        }

    # Build deterministic zero-number Vietnamese mismatch / missing-metric explanation
    iot_labels = ", ".join(_metric_label_vi(m) for m in sorted(rel_iot or iot_metrics))
    doc_labels = ", ".join(_metric_label_vi(m) for m in sorted(rel_doc or all_doc_metrics))

    if scale_conflict:
        reason = "METRIC_SCALE_MISMATCH"
        notice_vi = (
            "- Không thể so sánh trực tiếp và chưa đủ bằng chứng để kết luận do khác thang đo: "
            "cảm biến đo phần trăm độ ẩm đất thực tế, trong khi tài liệu nêu phần trăm theo sức chứa ẩm đồng ruộng. "
            "Cần bổ sung thông số hiệu chuẩn độ ẩm đồng ruộng của đất hoặc tài liệu cùng thang đo cảm biến."
        )
    elif rel_iot and rel_doc and rel_iot != rel_doc:
        reason = "METRIC_MISMATCH"
        need_doc_label = ", ".join(_metric_label_vi(m) for m in sorted(rel_iot))
        need_iot_label = ", ".join(_metric_label_vi(m) for m in sorted(rel_doc))
        notice_vi = (
            f"- Không thể so sánh trực tiếp và chưa đủ bằng chứng để kết luận do khác loại chỉ số: "
            f"số đo lượt trước ghi nhận {iot_labels}, trong khi tài liệu truy xuất đề cập {doc_labels} "
            f"(hai đại lượng vật lý khác nhau). Cần bổ sung tài liệu quy định ngưỡng {need_doc_label} "
            f"hoặc đo bổ sung cảm biến {need_iot_label} tại trạm."
        )
    elif query_explicit and not rel_iot:
        need_iot_label = ", ".join(_metric_label_vi(m) for m in sorted(query_explicit))
        reason = "MISSING_TELEMETRY_METRIC"
        notice_vi = (
            f"- Không thể so sánh trực tiếp và chưa đủ bằng chứng để kết luận do lượt trước chỉ đo {iot_labels}, "
            f"chưa có số đo thực tế của chỉ số {need_iot_label}. Cần đọc bổ sung dữ liệu cảm biến {need_iot_label} tại trạm."
        )
    else:
        need_doc_label = iot_labels or "chỉ số tương ứng"
        reason = "MISSING_COMPARABLE_DOCUMENT_METRIC"
        notice_vi = (
            f"- Không thể so sánh trực tiếp và chưa đủ bằng chứng để kết luận do tài liệu truy xuất chưa nêu rõ ngưỡng cùng loại chỉ số với {need_doc_label} đã đo ở lượt trước. "
            f"Cần bổ sung tài liệu kỹ thuật quy định rõ ngưỡng chuẩn của {need_doc_label}."
        )

    return {
        "active": True,
        "compatible": False,
        "compatible_metrics": [],
        "iot_metrics": sorted(iot_metrics),
        "doc_metrics": sorted(all_doc_metrics),
        "reason": reason,
        "notice_vi": notice_vi,
    }


def telemetry_claim_error(text: str, candidate: EvidenceCandidate) -> Optional[str]:
    """
    Deterministic single-source guardrails enforcing:
      1. Explicit metric fidelity (`độ ẩm đất` != `độ ẩm không khí`, `nhiệt độ đất` != `nhiệt độ không khí`).
      2. Freshness honesty (stale prior telemetry is historical, never current state).
      3. No promoting descriptive/annual average values into 'ngưỡng tối ưu'.
      4. No agronomic intervention advice unsupported by the cited source.
    """
    norm_claim = strip_accents(text)
    claim_explicit = detect_explicit_metrics(text)

    if candidate.source_type == CitationSourceType.IOT_TELEMETRY:
        cand_metrics = {m.strip() for m in (candidate.metric_key or "").split(",") if m.strip()}
        if claim_explicit and cand_metrics and not (claim_explicit <= cand_metrics):
            return "SYNTHESIS_METRIC_CONFUSION"
        is_stale = (
            bool((candidate.parameters_summary or {}).get("is_stale"))
            or candidate.freshness_status in {"STALE_OUT_OF_WINDOW"}
            or "da cu" in strip_accents(candidate.freshness_label_vi or "")
        )
        if is_stale and _CURRENT_STATE_CLAIM_RE.search(norm_claim) and not _NEGATED_CURRENT_STATE_RE.search(norm_claim):
            return "SYNTHESIS_STALE_AS_CURRENT_STATE"
        if _OPTIMAL_CLAIM_RE.search(norm_claim) and not _NEGATED_OPTIMAL_RE.search(norm_claim):
            return "SYNTHESIS_UNSUPPORTED_OPTIMAL_CLAIM"
    else:
        src_blob = " ".join(filter(None, (candidate.title, candidate.section, candidate.snippet)))
        norm_src = strip_accents(src_blob)
        src_explicit = detect_explicit_metrics(src_blob)
        # Disallow confusing soil vs air moisture/temperature against an explicit or unlabelled passage
        for restricted_pair in ({"soil_moisture", "humidity"}, {"soil_temperature", "temperature"}):
            claimed_in_pair = claim_explicit & restricted_pair
            if claimed_in_pair and not (claimed_in_pair <= src_explicit):
                return "SYNTHESIS_METRIC_CONFUSION"

        if _OPTIMAL_CLAIM_RE.search(norm_claim) and not _NEGATED_OPTIMAL_RE.search(norm_claim):
            if not _NORMATIVE_SOURCE_RE.search(norm_src):
                return "SYNTHESIS_UNSUPPORTED_OPTIMAL_CLAIM"

    # Intervention check across any single source
    if not _NEGATED_INTERVENTION_RE.search(norm_claim):
        src_norm_full = strip_accents(" ".join(filter(None, (candidate.title, candidate.section, candidate.snippet))))
        for pat, required_roots in _INTERVENTION_PATTERNS:
            if pat.search(norm_claim):
                if not any(root in src_norm_full for root in required_roots):
                    return "SYNTHESIS_UNSUPPORTED_INTERVENTION"

    return None


def incompatible_comparison_verdict_error(text: str, compatibility: Dict[str, Any]) -> Optional[str]:
    """Reject any worry/safety/threshold verdict when telemetry & document metrics are incompatible."""
    if not compatibility.get("active") or compatibility.get("compatible"):
        return None
    norm = strip_accents(text)
    if _NEGATED_VERDICT_RE.search(norm):
        return None
    if _COMPARISON_VERDICT_RE.search(norm):
        return "SYNTHESIS_INCOMPATIBLE_METRIC_COMPARISON"
    # Also reject sentences mentioning both distinct moisture/temp metrics without saying they cannot be compared
    claim_explicit = detect_explicit_metrics(text)
    if ({"soil_moisture", "humidity"} <= claim_explicit or {"soil_temperature", "temperature"} <= claim_explicit):
        if not re.search(r"\b(?:khac\s*nhau|khac\s*loai|khong\s*the\s*so\s*sanh|khong\s*cung)\b", norm):
            return "SYNTHESIS_INCOMPATIBLE_METRIC_COMPARISON"
    return None


def dual_source_claim_error(
    text: str,
    cand1: EvidenceCandidate,
    cand2: EvidenceCandidate,
    min_support: float = 0.15,
) -> Optional[str]:
    """
    Strictly validate a cross-source comparison statement citing ONE `IOT_TELEMETRY`
    candidate and ONE compatible `RAG_DOCUMENT`/`WEB_SEARCH` candidate.
    """
    from app.agents.knowledge_grounding import _number, cultivars, quantities

    types = {cand1.source_type, cand2.source_type}
    if CitationSourceType.IOT_TELEMETRY not in types or not (
        types & {CitationSourceType.RAG_DOCUMENT, CitationSourceType.WEB_SEARCH}
    ):
        return "SYNTHESIS_CROSS_DOCUMENT_PROTOCOL"

    iot_cand = cand1 if cand1.source_type == CitationSourceType.IOT_TELEMETRY else cand2
    doc_cand = cand2 if iot_cand is cand1 else cand1

    iot_metrics = {m.strip() for m in (iot_cand.metric_key or "").split(",") if m.strip() and m.strip() != "pump"}
    doc_metrics = _doc_candidate_metrics(doc_cand)
    shared_metrics = iot_metrics & doc_metrics
    if not shared_metrics:
        return "SYNTHESIS_INCOMPATIBLE_METRIC_COMPARISON"
    if _has_scale_conflict(iot_cand, doc_cand):
        return "SYNTHESIS_INCOMPATIBLE_METRIC_UNIT"

    norm_claim = strip_accents(text)
    claim_explicit = detect_explicit_metrics(text)
    allowed_explicit = iot_metrics | doc_metrics
    if claim_explicit and not (claim_explicit <= allowed_explicit):
        return "SYNTHESIS_METRIC_CONFUSION"

    # Freshness rule on the IoT source
    is_stale = (
        bool((iot_cand.parameters_summary or {}).get("is_stale"))
        or iot_cand.freshness_status in {"STALE_OUT_OF_WINDOW"}
        or "da cu" in strip_accents(iot_cand.freshness_label_vi or "")
    )
    if is_stale and _CURRENT_STATE_CLAIM_RE.search(norm_claim) and not _NEGATED_CURRENT_STATE_RE.search(norm_claim):
        return "SYNTHESIS_STALE_AS_CURRENT_STATE"

    # Optimal threshold qualifier rule on the Document source
    doc_blob = " ".join(filter(None, (doc_cand.title, doc_cand.section, doc_cand.snippet)))
    if _OPTIMAL_CLAIM_RE.search(norm_claim) and not _NEGATED_OPTIMAL_RE.search(norm_claim):
        if not _NORMATIVE_SOURCE_RE.search(strip_accents(doc_blob)):
            return "SYNTHESIS_UNSUPPORTED_OPTIMAL_CLAIM"

    # Agronomic intervention rule across combined sources
    if not _NEGATED_INTERVENTION_RE.search(norm_claim):
        combined_norm = strip_accents(f"{iot_cand.snippet} {doc_blob}")
        for pat, required_roots in _INTERVENTION_PATTERNS:
            if pat.search(norm_claim):
                if not any(root in combined_norm for root in required_roots):
                    return "SYNTHESIS_UNSUPPORTED_INTERVENTION"

    # Cultivar scope rule against Document source
    doc_scope = cultivars(doc_blob)
    claim_scope = cultivars(text)
    if claim_scope and doc_scope and not (claim_scope <= doc_scope):
        return "SYNTHESIS_UNSUPPORTED_SCOPE"

    # Unit & quantity fidelity across the two cited sources
    combined_snippet = f"{iot_cand.snippet}\n{doc_cand.snippet}"
    if ("%" in text and "%" not in combined_snippet) or ("°" in text and "°" not in combined_snippet):
        return "SYNTHESIS_UNSUPPORTED_UNIT"
    if not (quantities(text) <= (quantities(iot_cand.snippet) | quantities(doc_cand.snippet))):
        return "SYNTHESIS_UNSUPPORTED_UNIT"

    # Number support check (ignoring MD2 cultivar code)
    claim_nums = _extract_numbers(re.sub(r"\bmd\s*-?\s*2\b", "", text, flags=re.I))
    if claim_nums:
        src_nums = {_number(n) for n in (_extract_numbers(iot_cand.snippet) | _extract_numbers(doc_cand.snippet))}
        if not all(_number(n) in src_nums for n in claim_nums):
            return "SYNTHESIS_UNSUPPORTED_NUMBER"

    # Both cited sources must independently have genuine lexical/numeric support for the comparison sentence
    if Citations._compute_claim_support_score(text, iot_cand) < min_support:
        return "SYNTHESIS_UNSUPPORTED_CLAIM"
    if Citations._compute_claim_support_score(text, doc_cand) < min_support:
        return "SYNTHESIS_UNSUPPORTED_CLAIM"

    return None
