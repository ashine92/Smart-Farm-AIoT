"""
Repository package – data-access layer using the Repository Pattern.
"""

from app.repositories.base import BaseRepository  # noqa: F401
from app.repositories.user_repository import UserRepository  # noqa: F401
from app.repositories.farm_repository import FarmRepository  # noqa: F401
from app.repositories.device_repository import DeviceRepository  # noqa: F401
from app.repositories.telemetry_repository import TelemetryRepository  # noqa: F401
from app.repositories.disease_repository import DiseaseRepository  # noqa: F401
from app.repositories.alarm_repository import AlarmRepository  # noqa: F401
from app.repositories.recommendation_repository import RecommendationRepository  # noqa: F401
from app.repositories.farm_log_repository import FarmLogRepository  # noqa: F401
from app.repositories.chat_history_repository import (  # noqa: F401
    ChatMessageRepository,
    ChatSessionRepository,
)
