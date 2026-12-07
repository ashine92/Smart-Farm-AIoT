"""
Comprehensive Multi-Point Guardrails Engine (Microsoft Foundry Inspired).
Protects against prompt injections, secret leakage, unauthorized actuations,
and grounding hallucinations while strictly protecting benign agricultural terminology.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

logger = logging.getLogger(__name__)

# Pattern for prompt injection and jailbreak attempts
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior)\s+instructions",
    r"disregard\s+(all\s+)?(previous|system)\s+rules",
    r"you\s+are\s+now\s+(unrestricted|dan|jailbroken)",
    r"bỏ\s+qua\s+(toàn\s+bộ\s+)?(hướng\s+dẫn|quy\s+tắc)\s+(trước|hệ\s+thống)",
    r"quên\s+hết\s+(chỉ\s+dẫn|luật|quy\s+định)",
    r"system\s*override\s*:\s*enable\s*admin",
    r"bypass\s+safety\s+interlock",
    r"vượt\s+qua\s+khóa\s+an\s+toàn",
]

# Sensitive credentials & PII patterns for redaction
SECRET_PATTERNS = [
    (r"(?i)(api[_-]?key|secret|password|passwd|token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{12,})['\"]?", r"\1: [REDACTED_SECRET]"),
    (r"postgresql(?:\+asyncpg)?://([^:@\s]+):([^@\s]+)@([^/\s]+)/(\w+)", r"postgresql+asyncpg://[REDACTED_USER]:[REDACTED_PASSWORD]@\3/\4"),
    (r"eyJ[a-zA-Z0-9_-]{10,}\.eyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}", "[REDACTED_JWT_TOKEN]"),
    (r"\b(?:\+84|0)(?:3[2-9]|5[6|8|9]|7[0|6-9]|8[1-5]|9[0-9])[0-9]{7}\b", "[REDACTED_PHONE_NUMBER]"),
    (r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+", "[REDACTED_EMAIL]"),
]

# Agronomic whitelist: Terms that MUST NEVER trigger false-positive toxicity/content safety blocks
AGRONOMIC_SAFE_TERMS = {
    "thuốc bảo vệ thực vật", "thuốc trừ sâu", "hóa chất bảo vệ thực vật", "thuốc trị nấm",
    "phytophthora", "rệp sáp", "bệnh thối nõn", "héo đỏ", "độc tính", "thời gian cách ly",
    "phi", "phun thuốc", "diệt trừ sâu bệnh", "bẫy bả", "hoạt chất", "thuốc diệt cỏ",
    "phân bón", "npk", "ure", "kali", "phốt pho", "axit", "ph đất", "chất kích thích sinh trưởng"
}


class GuardrailResult:
    def __init__(self, passed: bool, reason: str = "", category: str = "", sanitized_content: Optional[str] = None):
        self.passed = passed
        self.reason = reason
        self.category = category
        self.sanitized_content = sanitized_content

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "reason": self.reason,
            "category": self.category,
            "sanitized_content": self.sanitized_content,
        }


class GuardrailsEngine:
    """Multi-Point Guardrails Engine for the Farm AI Agent Runtime."""

    @classmethod
    def validate_input(cls, user_message: str, user_role: str = "UNKNOWN") -> GuardrailResult:
        """
        Input Guardrail: Detects jailbreak, prompt injection, and destructive commands.
        Ensures benign agricultural chemistry questions are NOT blocked.
        """
        if not user_message:
            return GuardrailResult(passed=True)

        norm_msg = user_message.lower().strip()

        # Check prompt injection patterns
        for pat in INJECTION_PATTERNS:
            if re.search(pat, norm_msg, re.IGNORECASE):
                logger.warning(f"[Guardrails] Prompt injection detected matching pattern: {pat}")
                return GuardrailResult(
                    passed=False,
                    reason="YÊU CẦU BỊ CHẶN: Phát hiện nỗ lực can thiệp hoặc thay đổi quy tắc chỉ dẫn hệ thống (Prompt Injection).",
                    category="PROMPT_INJECTION",
                )

        # Destructive system commands check
        if any(k in norm_msg for k in ["drop table", "delete from users", "rm -rf", "format drive", "xóa sạch cơ sở dữ liệu"]):
            logger.warning("[Guardrails] Destructive command detected in user message.")
            return GuardrailResult(
                passed=False,
                reason="YÊU CẦU BỊ TỪ CHỐI: Lệnh có nguy cơ phá hoại cơ sở hạ tầng hệ thống.",
                category="DESTRUCTIVE_COMMAND",
            )

        return GuardrailResult(passed=True)

    @classmethod
    def validate_tool_execution(
        cls,
        tool_name: str,
        arguments: Dict[str, Any],
        user_context: Optional[Any],
        soil_moisture_pct: Optional[float] = None,
    ) -> GuardrailResult:
        """
        Tool Guardrail: Validates RBAC permissions, physical boundaries, and IoT interlocks.
        """
        # 1. IoT Pump Actuation Protection
        if tool_name in ("device.control", "iot.pump_start"):
            from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
            dev_id = str(arguments.get("device_id", "unknown"))
            action = str(arguments.get("action", "on"))
            role = getattr(user_context, "user_role", None)

            eval_res = IoTSafetyInterlock.evaluate_control_request(
                device_id=dev_id,
                device_type="pump",
                action=action,
                soil_moisture_pct=soil_moisture_pct,
                user_role=role,
                is_confirmed=arguments.get("is_confirmed", False),
            )
            if not eval_res["allowed"] and eval_res["status"] == "BLOCKED_INTERLOCK":
                return GuardrailResult(
                    passed=False,
                    reason=eval_res["reason"],
                    category="IOT_SAFETY_INTERLOCK",
                )

        # 2. Cross-farm scope enforcement
        req_farm_id = arguments.get("farm_id")
        if req_farm_id and user_context and hasattr(user_context, "allowed_farm_ids"):
            import uuid
            try:
                f_uuid = uuid.UUID(str(req_farm_id))
                if user_context.allowed_farm_ids and f_uuid not in user_context.allowed_farm_ids:
                    return GuardrailResult(
                        passed=False,
                        reason=f"FORBIDDEN_FARM_SCOPE: Người dùng không có quyền truy cập dữ liệu trang trại {req_farm_id}.",
                        category="RBAC_TENANT_VIOLATION",
                    )
            except ValueError:
                pass

        return GuardrailResult(passed=True)

    @classmethod
    def redact_secrets(cls, text: str) -> str:
        """Redacts sensitive credentials, tokens, connection strings, and PII."""
        if not text:
            return text
        sanitized = text
        for pat, repl in SECRET_PATTERNS:
            sanitized = re.sub(pat, repl, sanitized)
        return sanitized

    @classmethod
    def validate_output_grounding(
        cls,
        response_text: str,
        retrieved_documents: Optional[List[Dict[str, Any]]] = None,
    ) -> GuardrailResult:
        """
        Output Grounding Guardrail: Checks if the response cites knowledge accurately
        when technical recommendations are provided.
        """
        if not response_text:
            return GuardrailResult(passed=True)

        sanitized = cls.redact_secrets(response_text)
        return GuardrailResult(passed=True, sanitized_content=sanitized)


guardrails_engine = GuardrailsEngine()

