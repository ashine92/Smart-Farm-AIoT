"""
FastAPI application factory and entry point.
"""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import asyncio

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
from app.websocket.handlers import ws_router
from app.websocket.manager import ws_manager
from app.workers.recommendation_worker import recommendation_worker
from app.services.thingsboard_snapshot import thingsboard_snapshot_service
from app.workers.sensor_workers import fetch_and_broadcast_live_data

settings = get_settings()
sensor_worker_task = None
pump_worker_task = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    setup_logging()
    
    # Register all MCP tools for the agent
    from app.mcp.tools import register_all_tools
    register_all_tools()
    
    await init_db()
    
    # Sync tools to DB
    from app.core.database import get_session_context
    from app.services.mcp_tool_service import McpToolService
    from app.mcp.core.tool_registry import tool_registry
    import logging
    log = logging.getLogger("app.mcp_sync")
    
    try:
        async with get_session_context() as db:
            service = McpToolService(db)
            tools_data = []
            for t in tool_registry.list_tools():
                tools_data.append({
                    "name": t.name,
                    "description": t.description,
                    "inputSchema": t.inputSchema.model_dump()
                })
            await service.sync_tools(tools_data)
            await db.commit()
            log.info(f"Synced {len(tools_data)} MCP tools to database.")
    except Exception as e:
        log.error(f"Failed to sync MCP tools: {e}")

    await ws_manager.start()
    await recommendation_worker.start()
    
    # Warm up BGE-M3 model in the background to avoid 40s cold-start on the first user query
    import asyncio
    import logging
    from app.rag.embeddings.bge_m3 import EmbeddingService
    
    async def warmup_embedding():
        log = logging.getLogger("app.warmup")
        log.info("Starting background warm-up for BGE-M3 model... This may take ~40 seconds on CPU.")
        try:
            emb_service = EmbeddingService.get_instance()
            await emb_service.encode_single_query("Xin chào, đây là câu lệnh warm-up hệ thống.")
            log.info("BGE-M3 model warm-up complete. Model is now in RAM.")
        except Exception as e:
            log.error(f"Warm-up failed: {e}")
            
    asyncio.create_task(warmup_embedding())
    
    global sensor_worker_task, pump_worker_task
    await thingsboard_snapshot_service.start()
    from app.workers.sensor_workers import monitor_pump_state_rapidly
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
    await ws_manager.stop()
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
    app.include_router(ws_router)

    # Health check
    @app.get("/health", response_model=HealthResponse, tags=["System"])
    async def health_check() -> HealthResponse:
        """System health check endpoint."""
        return HealthResponse(
            status="healthy",
            version="1.0.0",
            timestamp=datetime.now(timezone.utc),
            services={
                "api": "running",
                "database": "connected",
            },
        )

    return app


app = create_app()
