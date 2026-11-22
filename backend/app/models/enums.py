"""
Shared enumerations for all database models.

Centralised in one module to prevent circular imports
and guarantee consistent values across the codebase.
"""

import enum


class UserRole(str, enum.Enum):
    """Roles that govern access-control throughout the platform."""

    ADMIN = "ADMIN"
    FARM_MANAGER = "FARM_MANAGER"
    FARMER = "FARMER"
    AGRICULTURAL_EXPERT = "AGRICULTURAL_EXPERT"
    VIEWER = "VIEWER"


class DeviceType(str, enum.Enum):
    """Physical device categories managed by the system."""

    SENSOR_NODE = "sensor_node"
    ACTUATOR = "actuator"
    CAMERA = "camera"
    GATEWAY = "gateway"


class DeviceStatus(str, enum.Enum):
    """Operational state of a device."""

    ONLINE = "online"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"
    ERROR = "error"


class AlarmSeverity(str, enum.Enum):
    """Severity levels for alarms raised by the Rule Engine."""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlarmStatus(str, enum.Enum):
    """Lifecycle state of an alarm."""

    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class RecommendationCategory(str, enum.Enum):
    """Domain categories for AI-generated recommendations."""

    IRRIGATION = "irrigation"
    FERTILIZER = "fertilizer"
    PEST_CONTROL = "pest_control"
    HARVEST = "harvest"
    ENVIRONMENT = "environment"
    GENERAL = "general"


class RecommendationSource(str, enum.Enum):
    """Origin of a recommendation."""

    AI_AGENT = "ai_agent"
    RULE_ENGINE = "rule_engine"
    MANUAL = "manual"


class RecommendationStatus(str, enum.Enum):
    """Action state of a recommendation."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COMPLETED = "completed"


class RecommendationPriority(str, enum.Enum):
    """Urgency level of a recommendation."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class FarmActivityType(str, enum.Enum):
    """Types of on-field activities logged by operators."""

    PLANTING = "planting"
    WATERING = "watering"
    FERTILIZING = "fertilizing"
    HARVESTING = "harvesting"
    PEST_TREATMENT = "pest_treatment"
    OBSERVATION = "observation"
    MAINTENANCE = "maintenance"


class ChatRole(str, enum.Enum):
    """Roles in an AI chat conversation."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class KnowledgeSourceType(str, enum.Enum):
    """Types of knowledge documents ingested for RAG."""

    PDF = "pdf"
    MARKDOWN = "markdown"
    RESEARCH_PAPER = "research_paper"
    MANUAL = "manual"
    WEB_PAGE = "web_page"
    FILE = "file"



class EmbeddingStatus(str, enum.Enum):
    """Processing state for RAG document embedding."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ApprovalStatus(str, enum.Enum):
    """Content approval lifecycle for knowledge documents.

    Separate from EmbeddingStatus which tracks technical processing.
    A document is only available for production RAG when both:
        embedding_status == COMPLETED  AND  approval_status == APPROVED
    """

    DRAFT = "DRAFT"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class PublicationStatus(str, enum.Enum):
    """Publication state for Shared Knowledge Base."""

    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    UNPUBLISHED = "UNPUBLISHED"
    SUPERSEDED = "SUPERSEDED"
    ARCHIVED = "ARCHIVED"


class TrustTier(str, enum.Enum):
    """Trust and verification tier for Knowledge Base documents.

    - GOLD_VERIFIED: Expert-audited / official standards. Safe for AI Agent autonomous decision support & device control.
    - SILVER_UNVERIFIED: Draft / community / unverified uploads. Reference-only; blocked from autonomous actuator control.
    """

    GOLD_VERIFIED = "GOLD_VERIFIED"
    SILVER_UNVERIFIED = "SILVER_UNVERIFIED"


class MemoryType(str, enum.Enum):
    """Categories of facts extracted into the agent's memory."""

    USER_PREFERENCE = "user_preference"
    USER_PROFILE = "user_profile"
    FARM_FACT = "farm_fact"
    FARM_CONFIGURATION = "farm_configuration"
    CROP_CONTEXT = "crop_context"
    IMPORTANT_EVENT = "important_event"


class MemoryStatus(str, enum.Enum):
    """Lifecycle state of an extracted memory."""

    CANDIDATE = "candidate"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"
    ARCHIVED = "archived"


class DocumentType(str, enum.Enum):
    """Categories of knowledge documents."""

    TECHNICAL_GUIDELINE = "TECHNICAL_GUIDELINE"
    STANDARD = "STANDARD"
    FARMING_GUIDE = "FARMING_GUIDE"
    RESEARCH_PAPER = "RESEARCH_PAPER"
    SCIENTIFIC_ARTICLE = "SCIENTIFIC_ARTICLE"
    BOOK = "BOOK"
    LEGAL_DOCUMENT = "LEGAL_DOCUMENT"
    REPORT = "REPORT"
    ENTERPRISE_DOCUMENT = "ENTERPRISE_DOCUMENT"
    OTHER = "OTHER"


class NotificationChannel(str, enum.Enum):
    """Delivery transport channels for notifications."""

    IN_APP = "IN_APP"
    WEBSOCKET = "WEBSOCKET"
    EMAIL = "EMAIL"


class NotificationDeliveryStatus(str, enum.Enum):
    """Granular delivery state for multi-channel dispatches."""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
