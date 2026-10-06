"""
Application configuration using Pydantic Settings.
Loads from environment variables and .env file.
"""

from functools import lru_cache
from typing import List, Optional, Union, Dict, Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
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
    ollama_model: str = "qwen2.5:1.5b"
    ollama_timeout: int = 120
    ollama_num_ctx: int = 8192

    # Azure OpenAI (Microsoft Foundry)
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_model: str = "gpt-5"
    azure_openai_api_version: str = "2024-12-01-preview"
    default_llm_provider: str = "ollama"  # "azure" or "ollama"

    # Qdrant Vector Database
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "smart_farm_knowledge"

    # Embedding Model (BGE-M3)
    embedding_model: str = "BAAI/bge-m3"
    embedding_device: str = "cpu"  # "cpu" or "cuda"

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
    max_context_tokens: int = 4096

    # Agent Memory
    memory_min_confidence: float = 0.7
    memory_retrieval_limit: int = 5
    memory_summary_message_threshold: int = 20
    memory_max_context_tokens: int = 300
    memory_extraction_enabled: bool = True



    # Knowledge Base Storage
    # Project-relative paths; resolved against CWD at runtime.
    # KNOWLEDGE_REVIEW_DIR: staging area for uploaded / unreviewed documents.
    # KNOWLEDGE_BASE_DIR: canonical shared knowledge after Expert approval.
    knowledge_review_dir: str = "storage/knowledge/review"
    knowledge_base_dir: str = "../knowledge_base"  # relative to backend CWD

    # MQTT
    mqtt_broker_host: str = "localhost"
    mqtt_broker_port: int = 1883
    mqtt_websocket_port: int = 9001
    mqtt_username: str = "smartfarm"
    mqtt_password: str = "smartfarm_mqtt"

    # Weather
    weather_api_key: str = "your_openweathermap_api_key"
    weather_api_url: str = "https://api.openweathermap.org/data/2.5"
    weather_latitude: float = 10.8231
    weather_longitude: float = 106.6297

    # JWT
    jwt_secret_key: Optional[str] = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440  # 24 giờ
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


@lru_cache()
def get_settings() -> Settings:
    """Create cached settings instance."""
    return Settings()


settings = get_settings()
