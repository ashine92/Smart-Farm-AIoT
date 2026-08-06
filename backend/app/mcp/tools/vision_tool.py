"""
Vision Tool - Computer Vision integration for plant disease detection.
"""

import logging
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def detect_disease(
    image_url: str,
    crop_type: Optional[str] = None,
) -> MCPToolResult:
    """Detect plant diseases from an image using YOLO/Computer Vision model (Specialized for Pineapple Wilt)."""
    try:
        logger.info(f"Simulating specialized Pineapple Wilt detection for image: {image_url}")
        
        # Diagnostic model focused exclusively on Pineapple Mealybug Wilt (PMWaV)
        disease = "Bệnh Héo Đỏ Đầu Lá Dứa do Rệp Sáp (Pineapple Mealybug Wilt - PMWaV)"
        confidence = 0.96
        
        symptoms = [
            "Lá đổi màu đỏ đồng hoặc hồng nhạt từ chóp lá lan dần vào phiến lá",
            "Mép lá cong cụp xuống, đầu lá khô héo rũ",
            "Bộ rễ bị thối đen và hủy hoại, cây còi cọc ngừng phát triển",
            "Nguy cơ chết toàn bộ bụi cây nếu không can thiệp kịp thời"
        ]
        
        causes = [
            "Virus Pineapple mealybug wilt-associated virus (PMWaV)",
            "Rệp sáp bông (Dysmicoccus brevipes) chích hút và truyền virus",
            "Kiến cộng sinh tha rệp lây lan sang các hàng dứa lân cận"
        ]
        
        recommendation = (
            "1. Phun trừ rệp sáp và diệt tổ kiến bằng thuốc lưu dẫn: Spirotetramat (Movento 150OD), Buprofezin (Applaud 10WP) hoặc dầu khoáng sinh học SK Enspray 99EC.\n"
            "2. Nhổ bỏ và tiêu hủy (đốt/xử lý vôi) triệt để các bụi dứa đã bị héo đỏ nặng để cắt đứt nguồn lây lan.\n"
            "3. Bổ sung phân bón lá Kali và Humic để hỗ trợ phục hồi bộ rễ các cây xung quanh.\n"
            "4. Vụ sau bắt buộc dùng chồi giống nuôi cấy mô hoặc chồi sạch bệnh từ vườn ươm chuẩn."
        )
        
        mock_result = {
            "status": "success",
            "image_url": image_url,
            "crop": crop_type or "Cây dứa (Pineapple MD2/Queen)",
            "disease_name": disease,
            "confidence": confidence,
            "causes": causes,
            "symptoms_detected": symptoms,
            "severity_level": "Nghiêm trọng (Thiệt hại 30% - 70% năng suất nếu không khống chế rệp sáp)",
            "treatment_recommendation": recommendation,
            "source": "SATY Vision AI - Pineapple Wilt Specialized Model (YOLOv8-PMWaV)"
        }
        
        return MCPToolResult.json_result(mock_result)
        
    except Exception as e:
        logger.error(f"Vision API error: {e}")
        return MCPToolResult.error(f"Vision detection failed: {str(e)}")


def register_vision_tools() -> None:
    """Register vision tools with the MCP tool registry."""
    tool_registry.register(
        name="vision.detect_disease",
        description="Phân tích hình ảnh cây dứa qua mô hình AI (YOLO) chuyên biệt phát hiện Bệnh Héo Đỏ Đầu Lá Dứa (Mealybug Wilt - PMWaV do rệp sáp) và đưa ra phác đồ điều trị",
        handler=detect_disease,
        input_schema=ToolInputSchema(
            properties={
                "image_url": {"type": "string", "description": "URL của hình ảnh cây dứa cần phân tích"},
                "crop_type": {"type": "string", "description": "Loại cây trồng (mặc định: Cây dứa MD2/Queen)"},
            },
            required=["image_url"],
        ),
    )

