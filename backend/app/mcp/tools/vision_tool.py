"""
Vision Tool - Edge Impulse Docker Inference Integration.
Specialized for MD2 Pineapple disease classification:
- Fusarium
- Healthy
- Leaf Blight
- Mealybug Wilt
"""

import base64
import logging
import os
from typing import Any, Dict, Optional
import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.services.edge_impulse_client import (
    EdgeImpulseInferenceClient,
    EdgeImpulseInferenceError,
    InvalidImageInputError,
    ModelUnavailableError,
    InferenceTimeoutError,
    EXPECTED_CLASSES,
)

logger = logging.getLogger(__name__)

# Map English class names to Vietnamese display names & agronomic context
CLASS_VIETNAMESE_NAMES = {
    "Fusarium": "Bệnh thối nõn / thối quả do nấm Fusarium (Fusarium guttiforme)",
    "Healthy": "Cây dứa khỏe mạnh (Không phát hiện bệnh hại nguy hiểm)",
    "Leaf Blight": "Bệnh cháy lá / đốm lá (Leaf Blight / Curvularia eragrostidis)",
    "Mealybug Wilt": "Bệnh héo đỏ đầu lá dứa do rệp sáp (Pineapple Mealybug Wilt - PMWaV)",
}


async def _resolve_image_bytes(
    image_id: Optional[str] = None,
    image_url: Optional[str] = None,
    image_data: Optional[str] = None,
) -> tuple[bytes, str]:
    """Resolve raw image bytes from id, URL, base64 data URI, or local file path."""
    target = image_id or image_url or image_data
    if not target:
        raise InvalidImageInputError("Vui lòng cung cấp image_id, image_url hoặc dữ liệu ảnh.")

    target = target.strip()

    # 1. Base64 Data URI
    if target.startswith("data:image"):
        try:
            header, encoded = target.split(",", 1)
            mime_part = header.split(";")[0].replace("data:", "")
            ext = mime_part.split("/")[-1]
            return base64.b64decode(encoded), f"upload.{ext}"
        except Exception as e:
            raise InvalidImageInputError(f"Dữ liệu base64 không hợp lệ: {e}")

    # 2. Raw base64 string without data prefix (Note: JPEG base64 starts with /9j/)
    if len(target) > 100 and not os.path.exists(target) and not target.startswith("http://") and not target.startswith("https://"):
        try:
            decoded = base64.b64decode(target)
            if len(decoded) > 10:
                return decoded, "upload.jpg"
        except Exception:
            pass

    # 3. HTTP / HTTPS URL
    if target.startswith("http://") or target.startswith("https://"):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(target)
                if resp.status_code != 200:
                    raise InvalidImageInputError(f"Không thể tải ảnh từ URL ({resp.status_code})")
                filename = target.split("/")[-1].split("?")[0] or "leaf.jpg"
                return resp.content, filename
        except Exception as e:
            raise InvalidImageInputError(f"Lỗi tải ảnh từ URL: {str(e)}")

    # 4. Local filesystem path
    if os.path.exists(target):
        try:
            with open(target, "rb") as f:
                filename = os.path.basename(target)
                return f.read(), filename
        except Exception as e:
            raise InvalidImageInputError(f"Không thể đọc file ảnh cục bộ: {str(e)}")

    # 5. Check if target is UUID referencing a stored detection or review item
    # e.g., in storage/knowledge/review or storage/disease_images
    staging_paths = [
        os.path.join("storage", "disease_images", f"{target}.jpg"),
        os.path.join("storage", "disease_images", f"{target}.png"),
        os.path.join("storage", "knowledge", "review", target, "image.jpg"),
    ]
    for p in staging_paths:
        if os.path.exists(p):
            with open(p, "rb") as f:
                return f.read(), os.path.basename(p)

    raise InvalidImageInputError(f"Không tìm thấy ảnh với định danh hoặc đường dẫn: {target}")


async def classify_pineapple_disease(
    image_id: Optional[str] = None,
    image_url: Optional[str] = None,
    image_data: Optional[str] = None,
    farm_id: Optional[str] = None,
    zone_id: Optional[str] = None,
    crop_type: Optional[str] = "Ananas comosus cv. MD2",
) -> MCPToolResult:
    """
    Classify pineapple leaf/plant disease using Edge Impulse Docker Inference container.
    Detects: Fusarium | Healthy | Leaf Blight | Mealybug Wilt.
    Returns 4-class scores, predicted class, uncertainty status, and inference timing.
    """
    client = EdgeImpulseInferenceClient()

    try:
        image_bytes, filename = await _resolve_image_bytes(image_id, image_url, image_data)
        classification = await client.classify_image(image_bytes=image_bytes, filename=filename)

        predicted_vi = CLASS_VIETNAMESE_NAMES.get(classification.predicted_class, classification.predicted_class)

        output_payload = {
            "status": "success",
            "crop": crop_type,
            "farm_id": farm_id,
            "zone_id": zone_id,
            "filename": filename,
            "predicted_class": classification.predicted_class,
            "predicted_class_vietnamese": predicted_vi,
            "confidence": classification.confidence,
            "scores": classification.scores,
            "is_uncertain": classification.is_uncertain,
            "uncertainty_reason": classification.uncertainty_reason,
            "warnings": classification.warnings,
            "timing": classification.timing,
            "model_info": classification.model_info,
            "disclaimer": (
                "Phân tích được thực hiện tự động bởi mô hình Edge Impulse Docker Inference. "
                "Kết quả mang tính hỗ trợ chẩn đoán sơ bộ, không thay thế kiểm tra xác nhận mẫu thực vật tại thực địa."
            ),
        }

        return MCPToolResult.json_result(output_payload)

    except InvalidImageInputError as e:
        logger.warning(f"Invalid image input in classify_pineapple_disease: {e}")
        return MCPToolResult.error(f"Lỗi dữ liệu ảnh: {str(e)}")
    except ModelUnavailableError as e:
        logger.error(f"Edge Impulse model unavailable: {e}")
        return MCPToolResult.error(f"Máy chủ mô hình Edge Impulse không phản hồi: {str(e)}")
    except InferenceTimeoutError as e:
        logger.error(f"Edge Impulse inference timeout: {e}")
        return MCPToolResult.error(f"Quá thời gian xử lý ảnh mô hình: {str(e)}")
    except EdgeImpulseInferenceError as e:
        logger.error(f"Edge Impulse error: {e}")
        return MCPToolResult.error(f"Lỗi nhận dạng bệnh dứa: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error in classify_pineapple_disease: {e}", exc_info=True)
        return MCPToolResult.error(f"Lỗi hệ thống khi phân loại bệnh: {str(e)}")


async def detect_disease(
    image_url: str,
    crop_type: Optional[str] = None,
    **kwargs: Any,
) -> MCPToolResult:
    """Backwards-compatible wrapper delegating to classify_pineapple_disease."""
    return await classify_pineapple_disease(
        image_url=image_url,
        crop_type=crop_type or "Ananas comosus cv. MD2",
    )


def register_vision_tools() -> None:
    """Register Edge Impulse pineapple disease classification tools with MCP registry."""
    tool_registry.register(
        name="classify_pineapple_disease",
        description=(
            "Phân loại bệnh hại trên cây dứa MD2 qua mô hình AI Edge Impulse chính thức. "
            "Phân tích 4 lớp: Fusarium (Thối nõn), Healthy (Khỏe mạnh), Leaf Blight (Cháy lá), Mealybug Wilt (Héo đỏ do rệp sáp). "
            "Trả về điểm số xác suất 4 lớp, độ tin cậy, thời gian suy luận (timing) và chỉ số bất định (uncertainty)."
        ),
        handler=classify_pineapple_disease,
        input_schema=ToolInputSchema(
            properties={
                "image_id": {
                    "type": "string",
                    "description": "ID hoặc đường dẫn tệp ảnh lá/cây dứa cần chẩn đoán",
                },
                "image_url": {
                    "type": "string",
                    "description": "URL hoặc Base64 Data URI của ảnh cây dứa cần phân tích",
                },
                "farm_id": {
                    "type": "string",
                    "description": "UUID của nông trại (tùy chọn)",
                },
                "zone_id": {
                    "type": "string",
                    "description": "Mã lô/khu vực trồng dứa (tùy chọn)",
                },
                "crop_type": {
                    "type": "string",
                    "description": "Giống dứa (mặc định: Ananas comosus cv. MD2)",
                },
            },
            required=[],
        ),
    )

    # Legacy / alias registration
    tool_registry.register(
        name="vision.detect_disease",
        description="Phân tích hình ảnh cây dứa MD2 qua mô hình Edge Impulse phát hiện bệnh héo rệp sáp, thối nõn, cháy lá",
        handler=detect_disease,
        input_schema=ToolInputSchema(
            properties={
                "image_url": {"type": "string", "description": "URL hoặc Base64 của ảnh cây dứa cần phân tích"},
                "crop_type": {"type": "string", "description": "Loại cây trồng (mặc định: Ananas comosus cv. MD2)"},
            },
            required=["image_url"],
        ),
    )
