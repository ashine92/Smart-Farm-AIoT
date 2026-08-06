"""
Forecast Tool - Machine Learning forecasting (LSTM/XGBoost) for yield and environment.
"""

import logging
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def predict_yield(
    farm_id: str,
    crop_type: str,
    days_ahead: int = 30,
) -> MCPToolResult:
    """Predict future crop yield using ML models."""
    try:
        # TODO: Connect to actual ML prediction microservice
        logger.info(f"Simulating yield prediction for {farm_id}, crop: {crop_type}, days: {days_ahead}")
        
        # MOCK IMPLEMENTATION
        base_yield = 2500  # kg per ha/plot for pineapple
        if "md2" in crop_type.lower():
            base_yield = 3200
        elif "queen" in crop_type.lower():
            base_yield = 2800
        elif "cayenne" in crop_type.lower():
            base_yield = 3500
            
        mock_result = {
            "farm_id": farm_id,
            "crop": crop_type or "Dứa MD2 (Pineapple)",
            "prediction_days": days_ahead,
            "predicted_yield_kg": base_yield + (days_ahead * 5.0),
            "confidence_interval_lower": base_yield - 150,
            "confidence_interval_upper": base_yield + 250,
            "key_factors": ["Nhiệt độ tối ưu 25-30°C", "Độ ẩm đất thoát nước tốt", "Độ ngọt Brix dự kiến: 14-16°"],
            "model_used": "XGBoost Pineapple Yield Predictor",
            "status": "success"
        }
        return MCPToolResult.json_result(mock_result)
        
    except Exception as e:
        logger.error(f"Forecast API error: {e}")
        return MCPToolResult.error(f"Yield prediction failed: {str(e)}")


async def predict_environment(
    farm_id: str,
    hours_ahead: int = 24,
) -> MCPToolResult:
    """Predict micro-climate environment conditions inside the greenhouse."""
    try:
        # MOCK IMPLEMENTATION (LSTM simulation for time-series)
        logger.info(f"Simulating env prediction for {farm_id}, hours: {hours_ahead}")
        
        predictions = []
        base_temp = 28.0
        base_hum = 70.0
        
        for i in range(1, min(hours_ahead + 1, 12)): # Cap at 12 records for brevity
            predictions.append({
                "hour_offset": i,
                "predicted_temperature": round(base_temp + (i * 0.2) % 3, 1),
                "predicted_humidity": round(base_hum - (i * 0.5) % 5, 1),
                "anomaly_risk": "Cao" if i > 8 else "Thấp"
            })
            
        mock_result = {
            "farm_id": farm_id,
            "model_used": "LSTM Time-series (Mock)",
            "predictions": predictions,
            "warning": "Cảnh báo nhiệt độ tăng cao vào cuối ngày." if hours_ahead > 8 else None
        }
        return MCPToolResult.json_result(mock_result)

    except Exception as e:
        logger.error(f"Forecast API error: {e}")
        return MCPToolResult.error(f"Environment prediction failed: {str(e)}")


def register_forecast_tools() -> None:
    """Register forecast tools with the MCP tool registry."""
    tool_registry.register(
        name="forecast.predict_yield",
        description="Dự báo sản lượng thu hoạch sử dụng AI/ML (XGBoost)",
        handler=predict_yield,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID"},
                "crop_type": {"type": "string", "description": "Loại cây trồng (ví dụ: Dứa MD2, Dứa Queen, Dứa Cayenne)"},
                "days_ahead": {"type": "integer", "description": "Số ngày dự báo tới tương lai", "default": 30},
            },
            required=["farm_id", "crop_type"],
        ),
    )
    tool_registry.register(
        name="forecast.predict_environment",
        description="Dự báo biến động môi trường vi khí hậu trong nhà màng (nhiệt độ, độ ẩm) bằng mô hình Time-series (LSTM)",
        handler=predict_environment,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID"},
                "hours_ahead": {"type": "integer", "description": "Số giờ dự báo", "default": 24},
            },
            required=["farm_id"],
        ),
    )
