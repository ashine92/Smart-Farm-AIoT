from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.disease import (
    DiseaseDetectionResponse,
    DiseaseClassificationRequest,
    DiseaseClassificationResponse,
)
from app.repositories.disease_repository import DiseaseRepository
from app.services.edge_impulse_client import (
    EdgeImpulseInferenceClient,
    EdgeImpulseInferenceError,
    InvalidImageInputError,
    ModelUnavailableError,
    InferenceTimeoutError,
)
from app.mcp.tools.vision_tool import classify_pineapple_disease, CLASS_VIETNAMESE_NAMES

router = APIRouter(prefix="/diseases", tags=["Disease Detection"])


@router.post(
    "/classify",
    response_model=ApiResponse[DiseaseClassificationResponse],
    summary="Phân loại bệnh dứa MD2 qua mô hình Edge Impulse",
)
@router.post(
    "/diagnose",
    response_model=ApiResponse[DiseaseClassificationResponse],
    summary="Chẩn đoán bệnh dứa (Alias)",
    include_in_schema=False,
)
async def classify_disease_endpoint(
    request: DiseaseClassificationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[DiseaseClassificationResponse]:
    """
    Phân loại bệnh hại trên cây dứa MD2 sử dụng Edge Impulse Inference Service:
    - Fusarium: Thối nõn / thối quả
    - Healthy: Cây khỏe mạnh
    - Leaf Blight: Bệnh cháy lá / đốm lá
    - Mealybug Wilt: Bệnh héo đỏ do rệp sáp (PMWaV)
    """
    farm_id_str = str(request.farm_id) if request.farm_id else None
    if request.farm_id:
        await require_farm_access(request.farm_id, current_user, db)

    mcp_res = await classify_pineapple_disease(
        image_url=request.image_url,
        image_data=request.image_data,
        farm_id=farm_id_str,
        zone_id=request.zone_id,
        crop_type=request.crop_type,
    )

    raw_text = mcp_res.content[0].get("text", "{}") if mcp_res.content else "{}"
    try:
        import json
        data = json.loads(raw_text)
    except Exception:
        data = {}

    if mcp_res.isError or not isinstance(data, dict) or data.get("status") != "success":
        err_msg = data.get("message") or data.get("error") or raw_text or "Lỗi phân loại hình ảnh"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(err_msg))

    return ApiResponse(
        data=DiseaseClassificationResponse(**data),
        message=f"Chẩn đoán thành công: {data.get('predicted_class_vietnamese', data.get('predicted_class'))}",
    )


@router.post(
    "/upload-and-classify",
    response_model=ApiResponse[DiseaseClassificationResponse],
    summary="Tải ảnh trực tiếp lên và phân loại bệnh dứa (Multipart/form-data)",
)
async def upload_and_classify_disease_endpoint(
    file: UploadFile = File(...),
    farm_id: Optional[UUID] = None,
    zone_id: Optional[str] = None,
    crop_type: Optional[str] = "Ananas comosus cv. MD2",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[DiseaseClassificationResponse]:
    """Upload ảnh cây dứa trực tiếp từ thiết bị để phân loại nhanh qua Edge Impulse."""
    if farm_id:
        await require_farm_access(farm_id, current_user, db)

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Định dạng tệp không được hỗ trợ ({file.content_type}). Vui lòng tải lên ảnh (JPG, PNG, WebP).",
        )

    try:
        image_bytes = await file.read()
        if len(image_bytes) == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tệp ảnh tải lên rỗng.")

        client = EdgeImpulseInferenceClient()
        classification = await client.classify_image(
            image_bytes=image_bytes,
            filename=file.filename or "uploaded_leaf.jpg",
        )

        predicted_vi = CLASS_VIETNAMESE_NAMES.get(classification.predicted_class, classification.predicted_class)
        payload = {
            "status": "success",
            "crop": crop_type or "Ananas comosus cv. MD2",
            "farm_id": str(farm_id) if farm_id else None,
            "zone_id": zone_id,
            "filename": file.filename or "uploaded_leaf.jpg",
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

        return ApiResponse(
            data=DiseaseClassificationResponse(**payload),
            message=f"Chẩn đoán thành công: {predicted_vi}",
        )
    except ModelUnavailableError as e:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"Dịch vụ mô hình AI chưa sẵn sàng: {e}")
    except InferenceTimeoutError as e:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=f"Xử lý ảnh quá thời gian: {e}")
    except (InvalidImageInputError, EdgeImpulseInferenceError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi hệ thống khi phân tích ảnh: {e}")


@router.get("/farm/{farm_id}", response_model=ApiResponse[List[DiseaseDetectionResponse]])
async def get_farm_diseases(
    farm_id: UUID,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[List[DiseaseDetectionResponse]]:
    """Get disease detections for a farm."""
    await require_farm_access(farm_id, current_user, db)
    repo = DiseaseRepository(db)
    records = await repo.get_recent_by_farm(farm_id, limit=limit)
    return ApiResponse(data=records)


@router.get("/{detection_id}", response_model=ApiResponse[DiseaseDetectionResponse])
async def get_disease_detection(
    detection_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[DiseaseDetectionResponse]:
    """Get a specific disease detection."""
    repo = DiseaseRepository(db)
    detection = await repo.get_by_id(detection_id)
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
        
    await require_farm_access(detection.farm_id, current_user, db)
    return ApiResponse(data=detection)

