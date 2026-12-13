"""
Edge Impulse Docker Inference Client Adapter.
Integrates with the official Edge Impulse Linux runner HTTP inference server (port 1337).
Provides model metadata retrieval, image validation, latency tracking, and 4-class normalization:
- Fusarium
- Healthy
- Leaf Blight
- Mealybug Wilt
"""

import io
import logging
import time
from typing import Any, Dict, List, Optional
import httpx
from pydantic import BaseModel, Field

from app.core.config import settings

logger = logging.getLogger(__name__)

# The 4 official classes trained for MD2 Pineapple disease detection
EXPECTED_CLASSES = ["Fusarium", "Healthy", "Leaf Blight", "Mealybug Wilt"]
UNCERTAINTY_CONFIDENCE_THRESHOLD = 0.60
UNCERTAINTY_MARGIN_THRESHOLD = 0.15


class EdgeImpulseInferenceError(Exception):
    """Base exception for Edge Impulse inference failures."""
    pass


class ModelUnavailableError(EdgeImpulseInferenceError):
    """Raised when the Edge Impulse container is unreachable or unhealthy."""
    pass


class InvalidImageInputError(EdgeImpulseInferenceError):
    """Raised when the uploaded image is invalid, corrupt, or exceeds limits."""
    pass


class InferenceTimeoutError(EdgeImpulseInferenceError):
    """Raised when inference times out."""
    pass


class ModelParameters(BaseModel):
    """Metadata parameters of the deployed Edge Impulse model."""
    model_type: str = "classification"
    input_features_count: Optional[int] = None
    image_input_width: Optional[int] = 160
    image_input_height: Optional[int] = 160
    image_channel_count: Optional[int] = 3
    image_resize_mode: Optional[str] = "squash"
    labels: List[str] = Field(default_factory=list)
    has_visual_anomaly_detection: bool = False
    sensorType: Optional[str] = "camera"


class ModelInfo(BaseModel):
    """Response from GET /api/info."""
    project: Dict[str, Any] = Field(default_factory=dict)
    modelParameters: ModelParameters = Field(default_factory=ModelParameters)


class DiseaseClassificationResult(BaseModel):
    """Normalized disease classification output from Edge Impulse model."""
    predicted_class: str
    confidence: float
    scores: Dict[str, float]
    is_uncertain: bool = False
    uncertainty_reason: Optional[str] = None
    timing: Dict[str, Any]
    model_info: Dict[str, Any]
    warnings: List[str] = Field(default_factory=list)


class EdgeImpulseInferenceClient:
    """
    HTTP Client Adapter for Edge Impulse Docker deployment.
    Communicates via internal Docker network with http://pineapple-disease-inference:1337.
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: float = 15.0,
    ) -> None:
        self.base_url = (
            base_url
            or getattr(settings, "edge_impulse_inference_url", "http://pineapple-disease-inference:1337")
        ).rstrip("/")
        self.timeout = timeout
        self._cached_model_info: Optional[ModelInfo] = None

    def validate_image(self, image_bytes: bytes, filename: str = "leaf.jpg") -> str:
        """
        Validate image byte payload for size and magic bytes header.
        Returns detected MIME type.
        """
        if not image_bytes or len(image_bytes) < 64:
            raise InvalidImageInputError("Tệp ảnh không hợp lệ hoặc kích thước quá nhỏ (< 64 bytes).")

        max_size = 20 * 1024 * 1024  # 20MB
        if len(image_bytes) > max_size:
            raise InvalidImageInputError(f"Dung lượng ảnh vượt quá giới hạn cho phép (tối đa 20MB, nhận {len(image_bytes)/(1024*1024):.2f}MB).")

        # Magic bytes sniffing
        if image_bytes.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        elif image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        elif image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
            return "image/webp"
        else:
            # Check by filename extension fallback if header signature is non-standard
            ext = filename.lower().split(".")[-1] if "." in filename else ""
            if ext in ("jpg", "jpeg"):
                return "image/jpeg"
            elif ext == "png":
                return "image/png"
            elif ext == "webp":
                return "image/webp"
            raise InvalidImageInputError("Định dạng ảnh không được hỗ trợ. Vui lòng tải ảnh định dạng JPEG, PNG hoặc WebP.")

    async def get_model_info(self, force_refresh: bool = False) -> ModelInfo:
        """Query GET /api/info to retrieve model metadata and architecture details."""
        if self._cached_model_info and not force_refresh:
            return self._cached_model_info

        url = f"{self.base_url}/api/info"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.get(url)
                if resp.status_code != 200:
                    raise ModelUnavailableError(
                        f"Inference server returned status {resp.status_code}: {resp.text[:200]}"
                    )
                payload = resp.json()
                model_info = ModelInfo.model_validate(payload)
                self._cached_model_info = model_info
                return model_info
        except httpx.TimeoutException as exc:
            logger.error(f"Timeout connecting to Edge Impulse inference container at {url}: {exc}")
            raise InferenceTimeoutError(f"Hết thời gian chờ kết nối đến mô hình inference ({self.timeout}s).") from exc
        except httpx.ConnectError as exc:
            logger.error(f"Cannot connect to Edge Impulse inference container at {url}: {exc}")
            raise ModelUnavailableError(
                f"Không thể kết nối đến máy chủ mô hình Edge Impulse ({self.base_url}). Vui lòng kiểm tra Docker container."
            ) from exc
        except Exception as exc:
            logger.error(f"Unexpected error querying /api/info: {exc}", exc_info=True)
            raise ModelUnavailableError(f"Lỗi kiểm tra thông tin mô hình: {str(exc)}") from exc

    async def check_health(self) -> bool:
        """Check if inference container is reachable and responds to /api/info."""
        try:
            info = await self.get_model_info(force_refresh=True)
            return len(info.modelParameters.labels) > 0
        except Exception:
            return False

    async def classify_image(
        self,
        image_bytes: bytes,
        filename: str = "leaf.jpg",
        mime_type: Optional[str] = None,
    ) -> DiseaseClassificationResult:
        """
        Send image to POST /api/image using multipart/form-data.
        Parses and validates 4 classes, computes uncertainty, and records latency.
        """
        detected_mime = self.validate_image(image_bytes, filename)
        mime_type = mime_type or detected_mime

        url = f"{self.base_url}/api/image"
        t0 = time.time()

        try:
            # Edge Impulse Linux runner requires field name 'file'
            files = {
                "file": (filename, image_bytes, mime_type)
            }
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(url, files=files)
                network_latency_ms = round((time.time() - t0) * 1000, 2)

                if resp.status_code != 200:
                    raise EdgeImpulseInferenceError(
                        f"Inference server returned error {resp.status_code}: {resp.text[:300]}"
                    )

                data = resp.json()
                if data.get("success") is False or "error" in data:
                    err_detail = data.get("error") or data
                    raise EdgeImpulseInferenceError(f"Mô hình trả về trạng thái thất bại: {err_detail}")

                # Edge Impulse returns {'result': {'classification': ...}, 'timing': ...}
                result = data.get("result", {})
                raw_classification = result.get("classification") if isinstance(result, dict) else None
                if not raw_classification and isinstance(data.get("classification"), dict):
                    raw_classification = data.get("classification")
                if not raw_classification:
                    raise EdgeImpulseInferenceError("Kết quả phân loại trống từ Edge Impulse.")

                # Normalize and ensure all 4 expected classes are present
                scores: Dict[str, float] = {}
                for cls_name in EXPECTED_CLASSES:
                    # Case-insensitive / whitespace-tolerant lookup
                    matched_val = raw_classification.get(cls_name)
                    if matched_val is None:
                        for k, v in raw_classification.items():
                            if k.lower().replace(" ", "_") == cls_name.lower().replace(" ", "_"):
                                matched_val = v
                                break
                    import math
                    if matched_val is None or isinstance(matched_val,bool) or not math.isfinite(float(matched_val)) or not 0<=float(matched_val)<=1:
                        raise EdgeImpulseInferenceError('MODEL_OUTPUT_INVALID: Thiếu nhãn hoặc confidence ngoài miền [0,1].')
                    scores[cls_name] = float(matched_val)

                # Determine top prediction
                sorted_scores = sorted(scores.items(), key=lambda x: x[1], reverse=True)
                top_class, top_conf = sorted_scores[0]
                second_conf = sorted_scores[1][1] if len(sorted_scores) > 1 else 0.0

                # Uncertainty calculation
                warnings: List[str] = []
                is_uncertain = False
                uncertainty_reason: Optional[str] = None

                if top_conf < UNCERTAINTY_CONFIDENCE_THRESHOLD:
                    is_uncertain = True
                    uncertainty_reason = f"Độ tin cậy thấp ({top_conf*100:.1f}% < {UNCERTAINTY_CONFIDENCE_THRESHOLD*100:.0f}%)"
                    warnings.append(
                        "Mô hình không hoàn toàn chắc chắn về chẩn đoán này. Khuyến nghị chụp lại ảnh ở điều kiện ánh sáng tốt hơn và quan sát mẫu lá thực địa."
                    )
                elif (top_conf - second_conf) < UNCERTAINTY_MARGIN_THRESHOLD:
                    is_uncertain = True
                    uncertainty_reason = f"Khoảng cách giữa 2 khả năng hàng đầu quá hẹp (Δ = {(top_conf - second_conf)*100:.1f}%)"
                    warnings.append(
                        f"Tỷ lệ giữa '{top_class}' ({top_conf*100:.1f}%) và '{sorted_scores[1][0]}' ({second_conf*100:.1f}%) quá gần nhau. Cần kiểm tra triệu chứng bổ sung."
                    )

                timing_info = dict(data.get("timing") or result.get("timing") or {})
                timing_info["network_latency_ms"] = network_latency_ms
                timing_info["total_latency_ms"] = round(timing_info.get("classification", 0) + timing_info.get("dsp", 0) + network_latency_ms, 2)

                model_metadata = {
                    'model_version':(self._cached_model_info.project.get('deployVersion') or self._cached_model_info.project.get('version')) if self._cached_model_info else None,
                    'version_status':'reported_by_runtime' if self._cached_model_info else 'unverified',
                    'labels':list(raw_classification),
                    "resize_mode": result.get("resizeMode", "squash"),
                    "input_dimensions": result.get("resized", {}),
                    "engine": "Edge Impulse HTTP runtime; không phải inference được xác minh trên STM32",
                }

                return DiseaseClassificationResult(
                    predicted_class=top_class,
                    confidence=top_conf,
                    scores=scores,
                    is_uncertain=is_uncertain,
                    uncertainty_reason=uncertainty_reason,
                    timing=timing_info,
                    model_info=model_metadata,
                    warnings=warnings,
                )

        except httpx.TimeoutException as exc:
            logger.error(f"Inference request timed out at {url}: {exc}")
            raise InferenceTimeoutError(f"Hết thời gian xử lý ảnh từ mô hình Edge Impulse ({self.timeout}s).") from exc
        except httpx.ConnectError as exc:
            logger.error(f"Cannot connect to inference container: {exc}")
            raise ModelUnavailableError(f"Mô hình Edge Impulse hiện không khả dụng tại {self.base_url}.") from exc
        except EdgeImpulseInferenceError:
            raise
        except Exception as exc:
            logger.error(f"Unexpected error in classify_image: {exc}", exc_info=True)
            raise EdgeImpulseInferenceError(f"Lỗi phân loại bệnh: {str(exc)}") from exc
