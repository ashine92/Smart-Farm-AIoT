"""
Forecast Tool - Machine Learning forecasting (LSTM/XGBoost) for yield and environment.

ML Model Integration Points:
  - predict_yield: XGBoost model for crop yield prediction
  - predict_environment: LSTM model for micro-climate time-series forecasting

To deploy a real model:
  1. Train model and save to `models/` directory
  2. Set environment variable (e.g., YIELD_MODEL_PATH, ENV_MODEL_PATH)
  3. Uncomment model loading code below
  4. The handler functions will automatically use the real model
"""

import logging
import os
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# ML Model Loading Scaffold
# ---------------------------------------------------------------------------
# Uncomment and configure when models are trained and deployed:
#
# YIELD_MODEL_PATH = os.getenv("YIELD_MODEL_PATH", "models/xgboost_yield.joblib")
# ENV_MODEL_PATH = os.getenv("ENV_MODEL_PATH", "models/lstm_environment.pt")
#
# _yield_model = None
# _env_model = None
#
# def _load_yield_model():
#     global _yield_model
#     if _yield_model is None:
#         import joblib
#         _yield_model = joblib.load(YIELD_MODEL_PATH)
#         logger.info(f"Loaded yield prediction model from {YIELD_MODEL_PATH}")
#     return _yield_model
#
# def _load_env_model():
#     global _env_model
#     if _env_model is None:
#         import torch
#         _env_model = torch.load(ENV_MODEL_PATH, map_location="cpu")
#         _env_model.eval()
#         logger.info(f"Loaded environment prediction model from {ENV_MODEL_PATH}")
#     return _env_model


def _is_real_model_available(model_type: str) -> bool:
    """Check if a real ML model is available for the given type."""
    if model_type == "yield":
        path = os.getenv("YIELD_MODEL_PATH", "")
        return bool(path) and os.path.exists(path)
    elif model_type == "environment":
        path = os.getenv("ENV_MODEL_PATH", "")
        return bool(path) and os.path.exists(path)
    return False


async def predict_yield(
    farm_id: str,
    crop_type: str,
    days_ahead: int = 30,
) -> MCPToolResult:
    """Predict future crop yield using ML models."""
    try:
        # Check if real model is available
        if _is_real_model_available("yield"):
            # TODO: Replace with real model inference
            # model = _load_yield_model()
            # features = _prepare_yield_features(farm_id, crop_type, days_ahead)
            # prediction = model.predict(features)
            logger.info(f"Real yield model available but not yet integrated for {farm_id}")

        # MOCK IMPLEMENTATION — clearly marked for Source-of-Truth compliance
        logger.info(f"[MOCK] Yield prediction for {farm_id}, crop: {crop_type}, days: {days_ahead}")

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
            "model_used": "XGBoost Pineapple Yield Predictor (Mock)",
            "source": "dữ liệu_mô_phỏng",
            "status": "mock",
            "note": "Mô hình ML đang được phát triển. Dữ liệu hiện tại là mô phỏng.",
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
        # Check if real model is available
        if _is_real_model_available("environment"):
            # TODO: Replace with real model inference
            # model = _load_env_model()
            # features = _prepare_env_features(farm_id, hours_ahead)
            # prediction = model(features)
            logger.info(f"Real env model available but not yet integrated for {farm_id}")

        # MOCK IMPLEMENTATION — clearly marked for Source-of-Truth compliance
        logger.info(f"[MOCK] Env prediction for {farm_id}, hours: {hours_ahead}")

        predictions = []
        base_temp = 28.0
        base_hum = 70.0

        for i in range(1, min(hours_ahead + 1, 12)):  # Cap at 12 records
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
            "source": "dữ liệu_mô_phỏng",
            "status": "mock",
            "note": "Mô hình LSTM đang được phát triển. Dữ liệu hiện tại là mô phỏng.",
            "warning": "Cảnh báo nhiệt độ tăng cao vào cuối ngày." if hours_ahead > 8 else None,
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
        description="Dự báo biến động môi trường vi khí hậu TRONG NHÀ MÀNG/NHÀ KÍNH (nhiệt độ, độ ẩm) bằng mô hình Time-series (LSTM). (KHÔNG sử dụng để dự báo thời tiết ngoài trời)",
        handler=predict_environment,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID"},
                "hours_ahead": {"type": "integer", "description": "Số giờ dự báo", "default": 24},
            },
            required=["farm_id"],
        ),
    )
