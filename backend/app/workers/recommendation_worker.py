"""
Background worker for generating recommendations based on telemetry data.
"""
import asyncio
import logging
from datetime import datetime, timezone
import uuid

from sqlalchemy import select, desc
from app.core.database import get_session_context
from app.models.telemetry import Telemetry
from app.models.recommendation import Recommendation
from app.models.farm import Farm

logger = logging.getLogger(__name__)

class RecommendationWorker:
    def __init__(self, interval_seconds: int = 60):
        self.interval = interval_seconds
        self._task = None
        self._running = False

    async def start(self):
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._loop())
            logger.info("Recommendation worker started.")

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            logger.info("Recommendation worker stopped.")

    async def _loop(self):
        while self._running:
            try:
                await self._process_recommendations()
            except Exception as e:
                logger.error(f"Error in recommendation worker: {e}")
            
            await asyncio.sleep(self.interval)

    async def _process_recommendations(self):
        async with get_session_context() as db:
            # Get all farms
            farms_result = await db.execute(select(Farm))
            farms = farms_result.scalars().all()
            
            for farm in farms:
                # Get latest telemetry
                telemetry_result = await db.execute(
                    select(Telemetry)
                    .where(Telemetry.farm_id == farm.id)
                    .order_by(desc(Telemetry.recorded_at))
                    .limit(1)
                )
                latest = telemetry_result.scalars().first()
                
                if not latest:
                    continue
                    
                soil_moisture = latest.soil_moisture or 100
                humidity = latest.humidity or 50
                
                # Check for recommendations
                recommendation = None
                
                if soil_moisture < 40:
                    recommendation = {
                        "category": "irrigation",
                        "title": "Cảnh báo độ ẩm đất thấp",
                        "description": f"Độ ẩm đất hiện tại ({soil_moisture}%) quá thấp. Cần tưới nước ngay cho lô dứa MD2 để tránh suy kiệt.",
                        "priority": "High"
                    }
                elif humidity > 85:
                    recommendation = {
                        "category": "disease",
                        "title": "Cảnh báo nguy cơ nấm bệnh",
                        "description": f"Độ ẩm không khí cao ({humidity}%). Nguy cơ lây lan bệnh thối nõn (Heart Rot). Khuyến nghị tăng cường thoát nước.",
                        "priority": "Medium"
                    }
                
                if recommendation:
                    # Check if a similar recent recommendation exists to avoid spamming
                    recent_rec = await db.execute(
                        select(Recommendation)
                        .where(
                            Recommendation.farm_id == farm.id,
                            Recommendation.title == recommendation["title"]
                        )
                        .order_by(desc(Recommendation.created_at))
                        .limit(1)
                    )
                    recent = recent_rec.scalars().first()
                    
                    # If no recent recommendation in the last hour
                    if not recent or (datetime.now(timezone.utc) - recent.created_at.replace(tzinfo=timezone.utc)).total_seconds() > 3600:
                        new_rec = Recommendation(
                            farm_id=farm.id,
                            title=recommendation["title"],
                            description=recommendation["description"],
                            category=recommendation["category"],
                            priority=recommendation["priority"]
                        )
                        db.add(new_rec)
                        await db.commit()
                        logger.info(f"Generated recommendation for farm {farm.name}: {recommendation['title']}")

recommendation_worker = RecommendationWorker(interval_seconds=60)
