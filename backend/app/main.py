"""
FastAPI Application Entry Point.
Sets up middleware, routers, exception handlers, and lifespan events.
"""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import close_db, init_db
from app.core.exceptions import (
    AppException,
    app_exception_handler,
    generic_exception_handler,
    http_exception_handler,
)
from app.core.logging import setup_logging
from app.schemas.common import HealthResponse
from app.workers.recommendation_worker import recommendation_worker
from app.services.thingsboard_snapshot import thingsboard_snapshot_service
from app.workers.sensor_workers import fetch_and_broadcast_live_data, monitor_pump_state_rapidly

settings = get_settings()
sensor_worker_task = None
pump_worker_task = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    setup_logging()
    await init_db()
    
    # Auto-seed mock database only in local development / testing
    if settings.debug:
        from app.core.database import get_session_context
        from app.core.seed import seed_test_data
        async with get_session_context() as db:
            await seed_test_data(db)

    # Automatically scan, synchronize and index knowledge base documents on startup
    import logging
    log = logging.getLogger("app.startup")
    try:
        from app.rag.knowledge_base.registry import get_knowledge_base_registry
        kb_registry = get_knowledge_base_registry()
        sync_result = await kb_registry.sync_documents(auto_index=True)
        log.info(
            f"Knowledge base document auto-sync completed: "
            f"discovered={sync_result.get('discovered_files')}, "
            f"new_registered={sync_result.get('newly_registered')}, "
            f"indexed={sync_result.get('indexed_count')}"
        )
    except Exception as e:
        log.warning(f"Could not auto-sync knowledge base documents on startup: {e}")

    # Synchronize and index FAO-56 irrigation tables for Table-Aware RAG
    try:
        from app.services.irrigation.fao56_table_indexer import fao56_indexer
        fao56_count = await fao56_indexer.index_fao56_tables()
        log.info(f"FAO-56 Table Indexer: {fao56_count} standard reference tables synchronized and cached.")
    except Exception as e:
        log.warning(f"Could not initialize FAO-56 Table Indexer on startup: {e}")

    # Initialize edge impulse model
    try:
        from app.services.disease_inference_service import disease_inference_service
        await disease_inference_service.initialize()
    except Exception as e:
        log.warning(f"Could not initialize Edge Impulse model on startup: {e}")

    # Warm up BGE-M3 embedding model to avoid request-time latency spikes
    from app.rag.embeddings.bge_m3 import EmbeddingService
    
    async def warmup_embedding():
        w_log = logging.getLogger("app.warmup")
        w_log.info("Starting background warm-up for BGE-M3 model... This may take ~40 seconds on CPU.")
        try:
            emb_service = EmbeddingService.get_instance()
            await emb_service.encode_single_query("Xin chào, đây là câu lệnh warm-up hệ thống.")
            w_log.info("BGE-M3 model warm-up complete. Model is now in RAM.")
        except Exception as ex:
            w_log.error(f"Warm-up failed: {ex}")
            
    asyncio.create_task(warmup_embedding())
    
    global sensor_worker_task, pump_worker_task
    await thingsboard_snapshot_service.start()
    sensor_worker_task = asyncio.create_task(
        fetch_and_broadcast_live_data(),
        name="thingsboard-live-telemetry",
    )
    pump_worker_task = asyncio.create_task(
        monitor_pump_state_rapidly(),
        name="thingsboard-rapid-pump",
    )
    yield
    tasks_to_cancel = [t for t in [sensor_worker_task, pump_worker_task] if t]
    for t in tasks_to_cancel:
        t.cancel()
    if tasks_to_cancel:
        await asyncio.gather(*tasks_to_cancel, return_exceptions=True)
    await thingsboard_snapshot_service.stop()
    await recommendation_worker.stop()
    await close_db()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.project_name,
        description=(
            "Smart Farm AIoT Multi-Agent System API - "
            "Decision support for pineapple cultivation management"
        ),
        version="1.0.0",
        docs_url="/docs" if settings.debug else None,
        redoc_url="/redoc" if settings.debug else None,
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Exception handlers
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(Exception, generic_exception_handler)

    # Include routers
    app.include_router(api_router, prefix="/api/v1")

    # Health check
    @app.get("/health", response_model=HealthResponse, tags=["System"])
    async def health_check() -> HealthResponse:
        """System health check endpoint."""
        return HealthResponse(
            status="healthy",
            version="1.0.0",
            timestamp=datetime.now(timezone.utc),
            services={
                "api": "healthy",
                "database": "unknown",
            },
        )

    return app


app = create_app()
