"""
LlamaParse Cloud Document Parser for Smart Farm AIoT.
Free Tier: 10,000 free credits / month (Resets monthly on day 22).
Mode: cost_effective (3 credits per page) -> ~3,333 free pages / month.
Uses modern v2 Parse API with fallback for older v1 accounts.
SOTA parsing for complex agricultural tables, multi-column layouts, and standard protocols.
Directly syncs live credits from LlamaCloud API (e.g. 9,976 credits left / 24 used).
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any

from app.core.config import settings

logger = logging.getLogger(__name__)

AGRICULTURAL_PARSING_INSTRUCTIONS = """
Bạn là chuyên gia bóc tách tài liệu quy chuẩn kỹ thuật nông nghiệp cho hệ thống Smart Farm AIoT RAG.
1. Giữ nguyên 100% cấu trúc các bảng biểu dưới dạng Markdown table chuẩn (| Cột 1 | Cột 2 |).
2. Tuyệt đối không làm đứt gãy bảng dữ liệu nồng độ phân bón, độ pH, độ dẫn điện EC, liều lượng thuốc BVTV.
3. Bảo toàn chính xác các cấp bậc tiêu đề (# H1, ## H2, ### H3, #### H4) và số hiệu văn bản (TCVN, QCVN).
4. Không tóm tắt nội dung, giữ nguyên đầy đủ số liệu và đơn vị đo lường (kg/ha, ppm, ml/bình).
"""

USAGE_FILE_PATH = Path("storage/knowledge/llama_usage.json")
CREDITS_PER_PAGE_COST_EFFECTIVE = 3
MONTHLY_CREDITS_LIMIT = 10000


class LlamaParseUsageTracker:
    """Tracks LlamaCloud monthly credit usage (10,000 free credits/month, resets day 22)
    and syncs live balance directly with LlamaCloud API."""

    def __init__(self, storage_path: Path = USAGE_FILE_PATH):
        self.storage_path = storage_path
        self._cached_live_quota: Optional[Dict[str, Any]] = None
        self._last_fetch_ts: float = 0

    def _fetch_live_quota_from_api(self) -> Optional[Dict[str, Any]]:
        """Fetch exact live credit balance from LlamaCloud organization usage API."""
        api_key = getattr(settings, "llama_cloud_api_key", None)
        if not api_key:
            return None

        # Cache live balance for 30 seconds to prevent unnecessary API hammering
        now_ts = datetime.now(timezone.utc).timestamp()
        if self._cached_live_quota and (now_ts - self._last_fetch_ts) < 30:
            return self._cached_live_quota

        try:
            from llama_cloud import LlamaCloud

            client = LlamaCloud(api_key=api_key)
            orgs = client.get("/api/v1/organizations", cast_to=object)
            if not orgs or not isinstance(orgs, list) or len(orgs) == 0:
                return None

            org_id = orgs[0].get("id")
            if not org_id:
                return None

            usage_data = client.get(f"/api/v1/organizations/{org_id}/usage", cast_to=object)
            if not usage_data or not isinstance(usage_data, dict):
                return None

            usage_sec = usage_data.get("usage", {})
            credits_list = usage_sec.get("active_free_credits_usage", [])
            if credits_list and len(credits_list) > 0:
                c = credits_list[0]
                starting = int(c.get("starting_balance", 10000))
                remaining = int(c.get("remaining_balance", 10000))
                used = starting - remaining
                expires = c.get("expires_at", "")

                expires_str = "22/12"
                if expires:
                    try:
                        exp_dt = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                        expires_str = f"{exp_dt.day:02d}/{exp_dt.month:02d}"
                    except Exception:
                        pass

                result = {
                    "starting_balance": starting,
                    "remaining_balance": remaining,
                    "used_credits": used,
                    "expires_str": expires_str,
                }
                self._cached_live_quota = result
                self._last_fetch_ts = now_ts
                return result

        except Exception as e:
            logger.debug("Could not fetch live LlamaCloud usage API: %s", e)
            return None

    def _load_data(self) -> Dict[str, Any]:
        if not self.storage_path.exists():
            return {
                "monthly_credits_limit": MONTHLY_CREDITS_LIMIT,
                "used_credits": 0,
                "remaining_credits": MONTHLY_CREDITS_LIMIT,
                "usage": {},
            }
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning("Failed to load LlamaParse usage data: %s", e)
            return {
                "monthly_credits_limit": MONTHLY_CREDITS_LIMIT,
                "used_credits": 0,
                "remaining_credits": MONTHLY_CREDITS_LIMIT,
                "usage": {},
            }

    def _save_data(self, data: Dict[str, Any]) -> None:
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            logger.warning("Failed to save LlamaParse usage data: %s", e)

    def get_daily_usage(self, date_str: Optional[str] = None) -> Dict[str, Any]:
        """Returns credit quota info and remaining pages, prioritized with LIVE LlamaCloud API data."""
        now = datetime.now(timezone.utc)
        today = date_str or now.strftime("%Y-%m-%d")

        live_data = self._fetch_live_quota_from_api()
        file_data = self._load_data()

        if live_data:
            limit_credits = live_data["starting_balance"]
            remaining_credits = live_data["remaining_balance"]
            used_credits = live_data["used_credits"]
            reset_date_str = live_data["expires_str"]

            # Sync to local JSON file so the user sees updated numbers immediately in VSCode
            file_data["monthly_credits_limit"] = limit_credits
            file_data["used_credits"] = used_credits
            file_data["remaining_credits"] = remaining_credits
            file_data["last_synced_at"] = now.isoformat()
            self._save_data(file_data)
        else:
            limit_credits = file_data.get("monthly_credits_limit", MONTHLY_CREDITS_LIMIT)
            used_credits = file_data.get("used_credits", 0)
            remaining_credits = file_data.get("remaining_credits", limit_credits - used_credits)
            reset_date_str = "22/12"

        # 3 credits per page in cost_effective mode
        used_pages = used_credits // CREDITS_PER_PAGE_COST_EFFECTIVE
        estimated_pages_remaining = remaining_credits // CREDITS_PER_PAGE_COST_EFFECTIVE
        percent_used = round((used_credits / limit_credits) * 100, 2) if limit_credits > 0 else 0.0

        has_key = bool(settings.llama_cloud_api_key)
        enabled = bool(has_key and settings.use_llama_parse)

        reset_info = f"Làm mới vào ngày 22 hàng tháng (Tiếp theo: {reset_date_str})"

        return {
            "provider": "LlamaParse Cloud (v2 API)",
            "has_api_key": has_key,
            "enabled": enabled,
            "billing_cycle": f"Chu kỳ 22 hàng tháng",
            "monthly_credits_limit": limit_credits,
            "used_credits": used_credits,
            "remaining_credits": remaining_credits,
            "estimated_pages_remaining": estimated_pages_remaining,
            "used_pages": used_pages,
            "date": today,
            "daily_limit": limit_credits,
            "used_today": used_credits,
            "remaining_today": remaining_credits,
            "percent_used": percent_used,
            "is_exhausted": used_credits >= limit_credits,
            "tier": "cost_effective (3 credits/trang)",
            "reset_time_utc": reset_info,
            "fallback_engine": "PDFDocumentIntelligence (Cục bộ)",
            "tier_description": "10.000 credits/tháng (~3.333 trang)",
        }

    def can_parse(self, page_count: int = 1) -> bool:
        required_credits = page_count * CREDITS_PER_PAGE_COST_EFFECTIVE
        status = self.get_daily_usage()
        return status["remaining_credits"] >= required_credits

    def record_usage(self, page_count: int, doc_name: str = "") -> Dict[str, Any]:
        """Invalidate cache and fetch fresh balance after parsing."""
        self._cached_live_quota = None
        self._last_fetch_ts = 0

        now = datetime.now(timezone.utc)
        today = now.strftime("%Y-%m-%d")
        data = self._load_data()

        credits_consumed = page_count * CREDITS_PER_PAGE_COST_EFFECTIVE
        data["used_credits"] = int(data.get("used_credits", 0)) + credits_consumed
        data["remaining_credits"] = max(0, int(data.get("monthly_credits_limit", MONTHLY_CREDITS_LIMIT)) - data["used_credits"])

        usage_history = data.setdefault("usage", {})
        day_record = usage_history.setdefault(today, {"used_pages": 0, "used_credits": 0, "files": []})
        day_record["used_pages"] = int(day_record.get("used_pages", 0)) + page_count
        day_record["used_credits"] = int(day_record.get("used_credits", 0)) + credits_consumed
        if doc_name:
            day_record.setdefault("files", []).append({
                "file": doc_name,
                "pages": page_count,
                "credits": credits_consumed,
                "timestamp": now.isoformat(),
            })

        self._save_data(data)
        logger.info(
            "LlamaCloud quota updated: +%d pages (%d credits) for %s. Total used: %d credits.",
            page_count,
            credits_consumed,
            doc_name,
            data["used_credits"],
        )
        return self.get_daily_usage(today)


llama_usage_tracker = LlamaParseUsageTracker()


class LlamaParseAdapter:
    """Wrapper around LlamaParse Cloud API for high-fidelity document parsing with quota monitoring."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.llama_cloud_api_key

    def parse_pdf_to_markdown(self, file_path: Path) -> Optional[str]:
        """Uploads PDF to LlamaParse Cloud and returns clean, structure-preserved Markdown."""
        if not self.api_key:
            logger.info("LLAMA_CLOUD_API_KEY not configured. Skipping LlamaParse.")
            return None

        # Check quota status
        usage_status = llama_usage_tracker.get_daily_usage()
        if usage_status["is_exhausted"]:
            logger.warning(
                "LlamaParse monthly quota (%d credits) reached. Automatically falling back to Tier 2 local parser.",
                usage_status["monthly_credits_limit"],
            )
            return None

        # 1. Primary: Modern v2 Parse API (llama-cloud SDK)
        try:
            from llama_cloud import LlamaCloud

            logger.info("Uploading %s to LlamaCloud (v2 Parse API)...", file_path.name)
            client = LlamaCloud(api_key=self.api_key)

            with open(file_path, "rb") as f:
                file_obj = client.files.create(file=f, purpose="parse")

            result = client.parsing.parse(
                file_id=file_obj.id,
                tier="cost_effective",
                version="latest",
                expand=["markdown"],
            )

            pages = result.markdown.pages if result.markdown else []
            if pages and len(pages) > 0:
                page_count = len(pages)
                llama_usage_tracker.record_usage(page_count, file_path.name)

                full_markdown = "\n\n".join([p.markdown for p in pages if p.markdown])
                logger.info(
                    "LlamaCloud v2 successfully parsed %s: %d pages, %d characters.",
                    file_path.name,
                    page_count,
                    len(full_markdown),
                )
                return full_markdown.strip()

        except Exception as v2_err:
            logger.warning(
                "LlamaCloud v2 parse failed for %s: %s. Attempting v1 parser fallback...",
                file_path.name,
                v2_err,
            )

        # 2. Secondary: Direct httpx REST API fallback (zero SDK dependency, works even if llama-cloud/llama-parse pip package is absent)
        try:
            import time
            import httpx

            logger.info("Using direct LlamaCloud REST API via httpx for %s...", file_path.name)
            base_url = "https://api.cloud.llamaindex.ai/api/v1/parsing"
            headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}

            with httpx.Client(timeout=120.0) as http_client:
                with open(file_path, "rb") as f:
                    files = {"file": (file_path.name, f, "application/pdf")}
                    data = {
                        "language": "vi",
                        "parsing_instruction": AGRICULTURAL_PARSING_INSTRUCTIONS,
                    }
                    up_resp = http_client.post(f"{base_url}/upload", headers=headers, files=files, data=data)
                if up_resp.status_code in (200, 201, 202):
                    job_id = up_resp.json().get("id")
                    if job_id:
                        for _ in range(90):
                            time.sleep(2.0)
                            st_resp = http_client.get(f"{base_url}/job/{job_id}", headers=headers)
                            if st_resp.status_code == 200:
                                status_str = str(st_resp.json().get("status", "")).upper()
                                if status_str == "SUCCESS":
                                    md_resp = http_client.get(
                                        f"{base_url}/job/{job_id}/result/markdown",
                                        headers=headers,
                                    )
                                    if md_resp.status_code == 200:
                                        full_markdown = (md_resp.json().get("markdown") or "").strip()
                                        if full_markdown:
                                            page_cnt = 1
                                            try:
                                                import fitz
                                                with fitz.open(file_path) as d:
                                                    page_cnt = len(d)
                                            except Exception:
                                                pass
                                            llama_usage_tracker.record_usage(page_cnt, file_path.name)
                                            logger.info(
                                                "LlamaCloud REST API parsed %s: %d pages, %d chars.",
                                                file_path.name,
                                                page_cnt,
                                                len(full_markdown),
                                            )
                                            return full_markdown
                                    break
                                if status_str in ("ERROR", "FAILED", "CANCELLED"):
                                    logger.warning("LlamaCloud job %s ended with status %s", job_id, status_str)
                                    break
                else:
                    logger.warning("LlamaCloud REST upload returned HTTP %s: %s", up_resp.status_code, up_resp.text[:300])
        except Exception as rest_err:
            logger.warning("LlamaCloud direct REST fallback failed for %s: %s", file_path.name, rest_err)

        return None
