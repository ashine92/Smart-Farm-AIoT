"""
Disease Detection MCP Tool for Smart Farm AIoT.
"""
import uuid
import random
import os
import logging
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.core.database import get_session_context
from app.models.disease import DiseaseDetection

logger = logging.getLogger(__name__)

async def analyze_plant_disease(image_path: str, farm_id: str) -> MCPToolResult:
    """
    Mock disease detection tool.
    In the future, this will load a trained model (e.g., from ai_training/wilt_disease_detection)
    and run inference on image_path.
    """
    if not image_path:
        return MCPToolResult.error("Image path is required")
        
    # Mock AI logic for Wilt Disease
    diseases = [
        {"name": "Pineapple Mealybug Wilt", "confidence": round(random.uniform(0.75, 0.98), 2), "severity": random.choice(["High", "Medium", "Low"])},
        {"name": "Healthy", "confidence": round(random.uniform(0.90, 0.99), 2), "severity": "None"}
    ]
    
    # 70% chance to detect Wilt disease, 30% healthy
    if random.random() < 0.7:
        result = diseases[0]
    else:
        result = diseases[1]
        
    detected_disease = result["name"]
    confidence = result["confidence"]
    severity = result["severity"]
    
    # Save to database
    try:
        async with get_session_context() as db:
            detection = DiseaseDetection(
                farm_id=uuid.UUID(farm_id) if farm_id else None,
                crop_type="Pineapple MD2",
                disease_name=detected_disease,
                confidence=confidence,
                bbox={},
                image_url=image_path,  # Use local path for now
                notes=f"Detected via AI tool. Severity: {severity}"
            )
            db.add(detection)
            await db.commit()
    except Exception as e:
        logger.error(f"Failed to save disease detection: {e}")
        return MCPToolResult.error(f"Detection succeeded but failed to save: {e}")
        
    return MCPToolResult.json_result({
        "status": "success",
        "detected_disease": detected_disease,
        "confidence": confidence,
        "severity": severity,
        "message": "The record has been saved. Please provide recommendations based on this result."
    })

def register_disease_tools() -> None:
    tool_registry.register(
        name="disease.analyze_plant_disease",
        description="Analyze a plant image to detect diseases (e.g. Pineapple Mealybug Wilt). Call this when user uploads an image.",
        handler=analyze_plant_disease,
        input_schema=ToolInputSchema(
            properties={
                "image_path": {"type": "string", "description": "Path or Base64 string of the plant image"},
                "farm_id": {"type": "string", "description": "UUID of the farm where the image was taken"}
            },
            required=["image_path", "farm_id"]
        )
    )
