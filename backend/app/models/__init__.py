""" 
Database models package.

All models are imported here so that ``Base.metadata`` knows about every
table when Alembic generates migrations.
"""

from app.models.base import BaseModel  # noqa: F401
from app.models.enums import (  # noqa: F401
    AlarmSeverity,
    AlarmStatus,
    ApprovalStatus,
    ChatRole,
    DeviceStatus,
    DeviceType,
    EmbeddingStatus,
    FarmActivityType,
    KnowledgeSourceType,
    RecommendationCategory,
    RecommendationPriority,
    RecommendationSource,
    RecommendationStatus,
    UserRole,
    MemoryType,
    MemoryStatus,
)

# ── Entity models (import order respects FK dependencies) ────────────
from app.models.farm import Farm  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.user_farm_assignment import UserFarmAssignment  # noqa: F401
from app.models.device import Device  # noqa: F401
from app.models.telemetry import Telemetry  # noqa: F401
from app.models.disease import DiseaseDetection  # noqa: F401
from app.models.alarm import Alarm  # noqa: F401
from app.models.recommendation import Recommendation  # noqa: F401
from app.models.farm_log import FarmLog  # noqa: F401
from app.models.weather_cache import WeatherCache  # noqa: F401
from app.models.chat_history import ChatSession, ChatMessage  # noqa: F401
from app.models.knowledge import KnowledgeProject, KnowledgeDocument  # noqa: F401
from app.models.knowledge_chunk import KnowledgeChunk  # noqa: F401
from app.models.batch import FarmBatch, BatchTimelineEvent  # noqa: F401
from app.models.notification import Notification, NotificationDelivery  # noqa: F401
from app.models.notification_settings import UserNotificationSettings  # noqa: F401
from app.memory.models import AgentMemory, SessionSummary  # noqa: F401
from app.models.mcp_tool import McpTool, ToolExecution  # noqa: F401
from app.models.mcp_server import McpServer  # noqa: F401
from app.models.user_notion_connection import UserNotionConnection  # noqa: F401
from app.models.user_google_connection import UserGoogleConnection  # noqa: F401
from app.models.notification_rule import NotificationRule  # noqa: F401
from app.models.pricing import (  # noqa: F401
    MarketPriceObservation,
    PriceRecommendation,
    PriceApprovalAudit,
)
from app.models.report_schedule import ReportSchedule, ReportScheduleExecution  # noqa: F401
from app.models.governance import GovernanceEvent  # noqa: F401
from app.models.vietgap import (  # noqa: F401
    VietGAPC1Assessment,
    VietGAPC2InputMaterial,
    VietGAPC3ProductionSales,
    VietGAPC4Contamination,
)



