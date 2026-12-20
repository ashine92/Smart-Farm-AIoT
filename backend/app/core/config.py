"""
Application configuration using Pydantic Settings.
Loads from environment variables and .env file.
"""

from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Union, Dict, Any

from pydantic import field_validator, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(
            PROJECT_ROOT / ".env",
            Path(__file__).resolve().parents[2] / ".env",
            Path("/app/.env"),
            ".env",
        ),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # General
    project_name: str = "SmartFarmAIoT"
    environment: str = "development"
    debug: bool = True
    secret_key: str = "change-me-to-a-random-secret-key-in-production"
    log_level: str = "INFO"

    # Backend
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    backend_workers: int = 4
    allowed_origins: Union[List[str], str] = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]

    @field_validator("allowed_origins", mode="after")
    @classmethod
    def parse_origins(cls, v: Union[List[str], str]) -> List[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return list(v)

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "smartfarm"
    postgres_user: str = "smartfarm"
    postgres_password: str = "smartfarm_secret_password"
    database_url: Optional[str] = None

    @property
    def async_database_url(self) -> str:
        if self.database_url:
            return self.database_url.replace(
                "postgresql://", "postgresql+asyncpg://"
            )
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sync_database_url(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_url: Optional[str] = None
    celery_broker_url: Optional[str] = None
    celery_result_backend: Optional[str] = None

    @property
    def effective_redis_url(self) -> str:
        if self.redis_url:
            return self.redis_url
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/0"
        return f"redis://{self.redis_host}:{self.redis_port}/0"

    @property
    def effective_celery_broker_url(self) -> str:
        if self.celery_broker_url:
            return self.celery_broker_url
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/1"
        return f"redis://{self.redis_host}:{self.redis_port}/1"

    @property
    def effective_celery_result_backend(self) -> str:
        if self.celery_result_backend:
            return self.celery_result_backend
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/2"
        return f"redis://{self.redis_host}:{self.redis_port}/2"

    # Ollama
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    @field_validator("ollama_model", mode="before")
    @classmethod
    def validate_ollama_model(cls, v: Any) -> str:
        if not v or not str(v).strip():
            return "qwen2.5:7b"
        return str(v).strip()
    ollama_timeout: int = 120
    ollama_num_ctx: int = 32768

    # Azure OpenAI (Microsoft Foundry)
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_model: str = "gpt-5"
    azure_openai_api_version: str = "2024-12-01-preview"
    default_llm_provider: str = "ollama"  # "azure" or "ollama"

    # Evaluation only. Judge never participates in business chat or tool routing.
    evaluation_budget_enabled: bool = False
    pump_cycle_ledger_path: str = 'storage/pump_cycles.sqlite3'
    ragas_judge_provider: str = "azure"
    ragas_judge_enabled: bool = False
    ragas_judge_model: str = "gpt-5-mini"
    ragas_azure_deployment: str = ""
    ragas_azure_endpoint: str = ""
    ragas_azure_api_key: str = ""
    ragas_azure_api_version: str = "2024-12-01-preview"
    ragas_judge_concurrency: int = Field(default=2, ge=1, le=2)
    ragas_judge_input_token_cap: int = Field(default=10_000, ge=1, le=100_000)
    ragas_judge_429_retries: int = Field(default=0, ge=0, le=3)
    ragas_embedding_provider: str = "local"
    ragas_embedding_model: str = "BAAI/bge-m3"
    ragas_ledger_path: str = "storage/evaluation/budget.sqlite3"
    ragas_pricing_snapshot: str = ""
    email_test_mode: bool = False
    email_test_allowed_recipients: str = ""
    email_test_max_messages: int = Field(default=3, ge=0, le=10)
    email_test_ledger_path: str = "storage/evaluation/email.sqlite3"

    # Qdrant Vector Database
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "smart_farm_knowledge"

    # Embedding Model (BGE-M3)
    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"  # "cpu" or "cuda"
    embedding_cpu_batch_size: int = Field(default=1,ge=1,le=4)

    # RAG Retrieval
    top_k: int = 10
    retrieval_candidates: int = 30
    hybrid_search_enabled: bool = True
    # Initial default weights (subject to experimental benchmark validation)
    dense_weight: float = 0.5
    sparse_weight: float = 0.5

    # Chunking Strategy
    chunking_strategy: str = "structure_aware"  # "natural", "structure_aware", "parent_child"
    child_chunk_size: int = 256
    parent_chunk_size: int = 1024

    # Parent-Child Retrieval
    parent_child_enabled: bool = True

    # Filtering & Relevance
    relevance_threshold: float = 0.25

    # Reranker (Modular & toggleable)
    reranker_enabled: bool = False
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    reranker_top_k: int = 5

    # Query Processing & Decomposition (Modular & toggleable)
    query_decomposition_enabled: bool = False
    query_decomposition_model: str = ""  # empty = default LLM
    max_sub_queries: int = 3
    query_decomposition_timeout: int = 10  # seconds

    # Attentive / Metadata-Aware Retrieval
    attentive_retrieval_enabled: bool = False

    # Evidence Aggregation & Budgeting
    aggregation_enabled: bool = True
    max_context_tokens: int = 24576

    # Agent Memory
    memory_min_confidence: float = 0.7
    memory_retrieval_limit: int = 5
    memory_summary_message_threshold: int = 20
    memory_max_context_tokens: int = 1024
    memory_extraction_enabled: bool = True


    # ThingsBoard is the sole telemetry transport and history source.
    thingsboard_url: str = "https://eu.thingsboard.cloud"
    thingsboard_username: str = ""
    thingsboard_password: str = ""
    thingsboard_device_token: str = ""
    thingsboard_device_id: str = "ac358130-c3c4-11f1-890c-f73439e59bea"
    thingsboard_request_timeout_seconds: float = 10.0
    thingsboard_snapshot_interval_seconds: int = 300
    telemetry_reporting_interval_seconds: int = 300  # Field cycle: 5 minutes (300s)
    pump_history_page_size: int = 1000
    pump_history_max_pages: int = 20
    pump_history_timeout_seconds: float = 20
    telemetry_fresh_interval_multiplier: float = 2.0  # 2x cycle = 600s (10 min) max fresh age (tolerates 1 missed packet)
    telemetry_online_timeout_seconds: int = 360  # 1.2x cycle = 360s (6 min) device online heartbeat timeout
    thingsboard_snapshot_hours: int = 24
    thingsboard_snapshot_limit: int = 1000
    telemetry_snapshot_dir: str = "knowledge_base/telemetry"

    # Knowledge Base Storage
    # KNOWLEDGE_REVIEW_DIR: staging area for uploaded / unreviewed documents.
    # KNOWLEDGE_BASE_DIR: canonical shared knowledge after Expert approval.
    knowledge_review_dir: str = "storage/knowledge/review"
    knowledge_base_dir: str = (
        "/knowledge_base"
        if Path("/knowledge_base").is_dir()
        else (
            str(PROJECT_ROOT / "knowledge_base")
            if (PROJECT_ROOT / "knowledge_base").is_dir()
            else "knowledge_base"
        )
    )

    # Weather
    weather_api_key: str = "your_openweathermap_api_key"
    weather_api_url: str = "https://api.openweathermap.org/data/2.5"
    weather_latitude: float = 10.8231
    weather_longitude: float = 106.6297

    # FAO-56 Irrigation Decision Support
    irrigation_elevation_m: float = 10.0
    irrigation_default_efficiency: float = 0.85

    # LlamaParse Cloud Document Parser (1,000 free pages/day)
    llama_cloud_api_key: Optional[str] = None
    use_llama_parse: bool = True
    llama_parse_daily_limit: int = 1000
    irrigation_default_fw: float = 1.0
    irrigation_default_flow_rate_m3_h: float = 5.0
    irrigation_default_area_m2: float = 1000.0

    # JWT
    jwt_secret_key: Optional[str] = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 180
    jwt_session_expire_minutes: int = 180  # Absolute login lifetime; refresh cannot extend it
    jwt_refresh_token_expire_days: int = 30  # 30 ngày

    @property
    def effective_jwt_secret(self) -> str:
        return self.jwt_secret_key or self.secret_key

    # Notification
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "smartfarm@example.com"
    webhook_url: str = ""

    # Edge Impulse Disease Inference
    edge_impulse_api_key: Optional[str] = None
    edge_impulse_inference_url: str = "http://pineapple-disease-inference:1337"
    edge_impulse_timeout_seconds: float = 15.0

    # Notion MCP & OAuth 2.0 PKCE
    notion_oauth_client_id: Optional[str] = None
    notion_oauth_client_secret: Optional[str] = None
    notion_api_token: Optional[str] = None

    # Google Workspace (Drive MCP & Gmail REST API)
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None

    # AI Platform Upgrade Settings (NextFarm & Microsoft Foundry Inspired)
    dynamic_tool_search_enabled: bool = True
    tool_search_mode: str = "pre_routed"  # 'pre_routed', 'model_initiated', 'full_catalog'
    tool_search_top_k: int = 5
    qwen_tool_search_mode: str = "pre_routed"  # backend hybrid shortlist; model_initiated retained for comparison
    tool_search_embedding_enabled: bool = True
    tool_search_embedding_timeout: float = 3.0
    tool_search_semantic_min_score: float = 0.3
    tool_search_embedding_cache: str = "storage/mcp/tool_embeddings.json"
    qwen_tool_selection_num_ctx: int = 32768
    qwen_tool_selection_timeout: float = 150.0
    qwen_decision_streaming: bool = True  # Measure real first generated token; never expose partial decision JSON.
    qwen_shortlist_top_k: int = 5
    qwen_max_decisions: int = 9
    qwen_max_discoveries: int = 1
    qwen_max_invalid_decisions: int = 2
    qwen_max_capability_redecisions: int = 1
    qwen_decision_max_tokens: int = 1024
    qwen_retrieval_timeout: float = 10.0
    qwen_tool_timeout: float = 30.0
    # Operators may turn model-proposed web search off (the DS65 replay does: it has no web fixtures).
    qwen_web_search_enabled: bool = True
    # Rewrite a multi-turn question into one self-contained KB query (validated; falls back to the full question).
    qwen_kb_query_rewrite: bool = True
    qwen_finalization_reserve: float = Field(default=30.0, ge=0)
    qwen_finalization_timeout: float = Field(default=25.0, gt=0)
    safety_soil_moisture_limit_pct: float = Field(default=38.0,gt=0,le=100)
    safety_rain_limit_mm: float = Field(default=15.0,gt=0)
    safety_sensor_max_age_seconds: int = Field(default=600,gt=0,le=1800)
    safety_weather_max_age_seconds: int = Field(default=10800,gt=0,le=10800)
    public_traceability_base_url: str = "http://localhost"
    qwen_turn_timeout: float = Field(default=300.0, ge=0, description="Total active seconds per query; 0 disables the overall deadline.")
    llm_tool_selection_max_tokens: int = 256
    llm_synthesis_max_tokens: int = 1536

    ai_speech_enabled: bool = True
    ai_speech_provider: str = "browser"  # 'browser', 'local', 'azure'
    azure_speech_key: Optional[str] = None
    azure_speech_region: str = "southeastasia"

    azure_document_layout_enabled: bool = False
    document_parser_provider: str = "local"  # 'local', 'azure'
    azure_document_intelligence_endpoint: Optional[str] = None
    azure_document_intelligence_key: Optional[str] = None

    chat_summary_enabled: bool = True
    user_profile_memory_enabled: bool = True
    procedural_memory_enabled: bool = True

    ai_guardrails_enabled: bool = True
    ai_observability_enabled: bool = True
    ai_evaluation_enabled: bool = True


@lru_cache()
def get_settings() -> Settings:
    """Create cached settings instance."""
    return Settings()


settings = get_settings()
