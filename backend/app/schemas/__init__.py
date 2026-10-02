"""
Pydantic schemas package for request / response validation.
"""

from app.schemas.common import (  # noqa: F401
    ApiResponse,
    ErrorResponse,
    HealthResponse,
    PaginatedResponse,
    PaginationParams,
)
from app.schemas.user import (  # noqa: F401
    LoginRequest,
    RefreshTokenRequest,
    TokenResponse,
    UserCreate,
    UserResponse,
    UserRoleUpdate,
    UserStatusUpdate,
    UserUpdate,
)
from app.schemas.farm import (  # noqa: F401
    FarmCreate,
    FarmResponse,
    FarmUpdate,
)
from app.schemas.device import (  # noqa: F401
    DeviceCreate,
    DeviceResponse,
    DeviceUpdate,
)
from app.schemas.telemetry import (  # noqa: F401
    TelemetryCreate,
    TelemetryResponse,
)
from app.schemas.disease import (  # noqa: F401
    DiseaseDetectionCreate,
    DiseaseDetectionResponse,
)
from app.schemas.alarm import (  # noqa: F401
    AlarmCreate,
    AlarmResponse,
    AlarmUpdate,
)
from app.schemas.recommendation import (  # noqa: F401
    RecommendationCreate,
    RecommendationResponse,
    RecommendationUpdate,
)
from app.schemas.farm_log import (  # noqa: F401
    FarmLogCreate,
    FarmLogResponse,
)
from app.schemas.chat import (  # noqa: F401
    ChatMessageRequest,
    ChatMessageResponse,
    ChatSessionCreate,
    ChatSessionDetailResponse,
    ChatSessionResponse,
)
