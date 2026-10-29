"""
Main API router configuration.
"""
from fastapi import APIRouter

from app.api.v1 import (
    alarm,
    analytics,
    auth,
    batch,
    chat,
    device,
    disease,
    farm,
    farm_log,
    irrigation,
    knowledge,
    llm,
    mcp,
    notifications,
    pricing,
    recommendation,
    reports,
    telemetry,
    users,
    google_drive_mcp,
    gmail_notifications,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(chat.router)
api_router.include_router(farm.router)
api_router.include_router(device.router)
api_router.include_router(telemetry.router)
api_router.include_router(telemetry.hardware_router)
api_router.include_router(disease.router)
api_router.include_router(alarm.router)
api_router.include_router(recommendation.router)
api_router.include_router(irrigation.router)
api_router.include_router(analytics.router)
api_router.include_router(farm_log.router)
api_router.include_router(llm.router)
api_router.include_router(batch.router)
api_router.include_router(knowledge.router)
api_router.include_router(users.router)
api_router.include_router(reports.router)
api_router.include_router(notifications.router)
api_router.include_router(pricing.router)
api_router.include_router(mcp.router)
api_router.include_router(google_drive_mcp.router)
api_router.include_router(gmail_notifications.router)


