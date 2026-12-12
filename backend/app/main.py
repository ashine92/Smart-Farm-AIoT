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
from app.workers.recommendation_worker import recommendation_worker
from app.workers.sensor_workers import fetch_and_broadcast_live_data, monitor_pump_state_rapidly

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
    from app.services.pump_cycles import pump_cycle_worker
    await pump_cycle_worker.start()
    
    # Sync tools to DB
    from app.core.database import get_session_context
    from app.services.mcp_tool_service import McpToolService
    from app.mcp.core.tool_registry import tool_registry
    import logging
    log = logging.getLogger("app.mcp_sync")
    
    try:
        async with get_session_context() as db:
            from app.services.legacy_configuration_cleanup import retire_legacy_configuration
            await retire_legacy_configuration(db)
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

<<<<<<< HEAD
    # Optional AI/knowledge work must not block API startup or authentication.
=======
    # Run knowledge base document auto-sync in background so Uvicorn binds port 8000 immediately (<2s, preventing Nginx 502 on startup)
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
    async def background_kb_auto_sync():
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

<<<<<<< HEAD
    if not settings.evaluation_budget_enabled:
        asyncio.create_task(background_kb_auto_sync())
    else:
        log.info("Evaluation: automatic document ingestion disabled; use explicitly prepared fixtures")
=======
    asyncio.create_task(background_kb_auto_sync())
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

    await recommendation_worker.start()
    
    # Warm up BGE-M3 model in the background to avoid 40s cold-start on the first user query
    from app.rag.embeddings.bge_m3 import EmbeddingService
    
    async def warmup_embedding():
        wlog = logging.getLogger("app.warmup")
        wlog.info("Starting background warm-up for BGE-M3 model... This may take ~40 seconds on CPU.")
        try:
            emb_service = EmbeddingService.get_instance()
            await emb_service.encode_single_query("Xin chào, đây là câu lệnh warm-up hệ thống.")
            wlog.info("BGE-M3 model warm-up complete. Model is now in RAM.")
            from app.mcp.search import tool_search_service
            await tool_search_service.warmup(tool_registry.list_tools())
            wlog.info("Tool search embedding cache warm-up complete.")
        except Exception as e:
            wlog.error(f"Warm-up failed: {e}")

    async def warmup_ollama():
        wlog = logging.getLogger("app.warmup")
        # Preload independently: cold embeddings must not delay model warm-up.
        try:
            from app.core.http_client import background_http_client
            ollama_model = (getattr(settings, "ollama_model", "") or "").strip() or "qwen2.5:1.5b"
            ollama_url = f"{settings.ollama_host.rstrip('/')}/api/chat"
            wlog.info("Warming up Ollama model '%s' at %s...", ollama_model, ollama_url)
            async with background_http_client(timeout=90.0) as client:
                resp = await client.post(
                    ollama_url,
                    json={
                        "model": ollama_model,
                        "messages": [{"role": "user", "content": "ok"}],
                        "stream": False,
                        "keep_alive": -1,
                        "options": {"num_predict": 1, "num_ctx": 4096, "temperature": 0.0},
                    },
                )
                if resp.status_code == 200:
                    wlog.info("Ollama model '%s' warm-up complete and pinned in RAM.", ollama_model)
                else:
                    wlog.warning("Ollama warm-up returned HTTP %s", resp.status_code)
        except Exception as ollama_err:
            wlog.debug("Ollama warm-up skipped: %s", ollama_err)
            
    asyncio.create_task(warmup_embedding())
    asyncio.create_task(warmup_ollama())

    async def warmup_approved_knowledge():
        from app.rag.retrieval.approved_scope import load_scope, async_lexical_evidence
        try:
            docs, chunks = await load_scope()
            if docs:
                await async_lexical_evidence("warmup", docs, chunks, 1)
        except Exception as error:
            logging.getLogger("app.warmup").warning("Approved knowledge warm-up: %s", type(error).__name__)
    asyncio.create_task(warmup_approved_knowledge())

    async def refresh_tool_embeddings():
        # Refresh fingerprints outside chat requests, including catalog changes.
        from app.mcp.search import tool_search_service
        while True:
            await asyncio.sleep(30)
            try:
                await tool_search_service.warmup(tool_registry.list_tools())
            except Exception as exc:
                logging.getLogger("app.warmup").debug("Tool index refresh: %s", type(exc).__name__)

    asyncio.create_task(refresh_tool_embeddings())

    # Automatically resume any uploaded documents interrupted in PENDING / PROCESSING state on container restart
    async def resume_interrupted_document_extractions():
        rlog = logging.getLogger("app.doc_recovery")
        try:
            from sqlalchemy import select
            from app.models.knowledge import KnowledgeDocument
            from app.models.enums import EmbeddingStatus, ApprovalStatus
            from app.services.knowledge_pipeline import KnowledgePipelineService
            from app.api.v1.knowledge import get_rag_pipeline

            async with get_session_context() as db:
                stmt = select(KnowledgeDocument.id, KnowledgeDocument.title).where(
                    KnowledgeDocument.is_active == True,
                    KnowledgeDocument.approval_status == ApprovalStatus.DRAFT,
                    KnowledgeDocument.embedding_status.in_([EmbeddingStatus.PENDING, EmbeddingStatus.PROCESSING]),
                )
                rows = (await db.execute(stmt)).all()

            if rows:
                rlog.info("Resuming %d interrupted document extraction(s): %s", len(rows), [r[1] for r in rows])
                pipeline_svc = await asyncio.to_thread(
                    lambda: KnowledgePipelineService(rag_pipeline=get_rag_pipeline())
                )
                for doc_id, doc_title in rows:
                    try:
                        async with get_session_context() as db:
                            await pipeline_svc.process_uploaded_document(db, doc_id)
                        rlog.info("Recovered document extraction for '%s' (%s)", doc_title, doc_id)
                    except Exception as doc_err:
                        rlog.error("Failed to recover document '%s' (%s): %s", doc_title, doc_id, doc_err)

            # Only index APPROVED documents that have NOT yet been indexed into Qdrant (prevents 200%+ CPU BGE-M3 re-embedding on every startup)
            from sqlalchemy import func
            from app.models.knowledge_chunk import KnowledgeChunk
            async with get_session_context() as db:
                app_stmt = select(KnowledgeDocument.id, KnowledgeDocument.title).where(
                    KnowledgeDocument.is_active == True,
                    KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
                    KnowledgeDocument.indexed_at.is_(None),
                )
                unindexed_approved = (await db.execute(app_stmt)).all()

            if unindexed_approved:
                pipeline_svc = await asyncio.to_thread(
                    lambda: KnowledgePipelineService(rag_pipeline=get_rag_pipeline())
                )
                for doc_id, doc_title in unindexed_approved:
                    try:
                        async with get_session_context() as db:
                            cnt = (await db.execute(select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == doc_id))).scalar() or 0
                            if cnt == 0:
                                await pipeline_svc.publish_approved_document(db, doc_id)
                                rlog.info("Indexed newly approved document '%s' (%s) into Qdrant", doc_title, doc_id)
                    except Exception as pub_err:
                        rlog.warning("Could not sync approved document '%s' (%s): %s", doc_title, doc_id, pub_err)
        except Exception as e:
            rlog.warning("Interrupted document recovery check failed: %s", e)

    if not settings.evaluation_budget_enabled:
        asyncio.create_task(resume_interrupted_document_extractions())
    
    global sensor_worker_task, pump_worker_task
    sensor_worker_task = asyncio.create_task(
        fetch_and_broadcast_live_data(),
        name="thingsboard-live-telemetry",
    )
    pump_worker_task = asyncio.create_task(
        monitor_pump_state_rapidly(),
        name="thingsboard-rapid-pump-monitor",
    )
    yield
    if sensor_worker_task:
        sensor_worker_task.cancel()
        await asyncio.gather(sensor_worker_task, return_exceptions=True)
    if pump_worker_task:
        pump_worker_task.cancel()
        await asyncio.gather(pump_worker_task, return_exceptions=True)
    await recommendation_worker.stop()
    await pump_cycle_worker.stop()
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
                "api": "running",
                "database": "connected",
            },
        )

    return app


app = create_app()
