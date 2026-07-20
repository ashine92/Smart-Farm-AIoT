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
    """Detect plant diseases from an image using YOLO/Computer Vision model."""
    try:
        # TODO: Implement actual HTTP request to YOLO inference server
        # Example:
        # async with httpx.AsyncClient() as client:
        #     res = await client.post("http://yolo-server:5000/predict", json={"image_url": image_url})
        #     data = res.json()
        
        # MOCK IMPLEMENTATION FOR NOW
        logger.info(f"Simulating disease detection for image: {image_url}")
        
        # Determine disease based on crop_type hint, or randomize
        disease = "Đốm lá (Leaf Spot)"
        confidence = 0.89
        recommendation = "Cắt tỉa lá bệnh, phun thuốc diệt nấm gốc đồng (Copper-based fungicides)."
        
        if crop_type and "cà chua" in crop_type.lower():
            disease = "Sương mai (Late Blight)"
            confidence = 0.92
            recommendation = "Giảm độ ẩm, tăng thông gió. Phun Mancozeb hoặc Metalaxyl."
            
        mock_result = {
            "status": "success",
            "image_url": image_url,
            "crop": crop_type or "Unknown",
            "detections": [
                {
                    "class_name": disease,
                    "confidence": confidence,
                    "bounding_box": [120, 150, 320, 380]
                }
            ],
            "analysis": f"Phát hiện bệnh {disease} với độ tin cậy {confidence * 100}%.",
            "treatment_recommendation": recommendation,
            "source": "Mock YOLO AI"
        }
        
        return MCPToolResult.json_result(mock_result)
        
    except Exception as e:
        logger.error(f"Vision API error: {e}")
        return MCPToolResult.error(f"Vision detection failed: {str(e)}")


def register_vision_tools() -> None:
    """Register vision tools with the MCP tool registry."""
    tool_registry.register(
        name="vision.detect_disease",
        description="Phân tích hình ảnh cây trồng qua mô hình AI (YOLO) để phát hiện bệnh và đưa ra cách điều trị",
        handler=detect_disease,
        input_schema=ToolInputSchema(
            properties={
                "image_url": {"type": "string", "description": "URL của hình ảnh cần phân tích"},
                "crop_type": {"type": "string", "description": "Loại cây trồng (tùy chọn, vd: cà chua, xà lách, dưa lưới)"},
            },
            required=["image_url"],
        ),
    )
