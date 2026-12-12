"""
RAG Tool - Vector database search through MCP.
Enriches retrieved chunks with authoritative PostgreSQL KnowledgeDocument metadata
and exact PDF physical/printed page provenance without fabricating missing fields.
"""

import logging
from typing import Any, Dict, Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.rag.pipeline import RAGPipeline
<<<<<<< HEAD
from app.rag.timing import phase
from app.citations.pdf_page_resolver import locate_document_pdf_path, resolve_chunk_pdf_pages_async
=======
from app.citations.pdf_page_resolver import locate_document_pdf_path, resolve_chunk_pdf_pages
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

logger = logging.getLogger(__name__)

# Initialize pipeline lazily to avoid loading heavy models during import
_rag_pipeline = None


def get_rag_pipeline() -> RAGPipeline:
    global _rag_pipeline
    if _rag_pipeline is None:
        _rag_pipeline = RAGPipeline()
    return _rag_pipeline


async def search_knowledge(
    query: str,
    limit: int = 3,
    doc_ids: Optional[list] = None,
    project_ids: Optional[list] = None,
    farm_id: Optional[str] = None,
    top_k: Optional[int] = None,
    **_extra_kwargs: Any,
) -> MCPToolResult:
    """Search the knowledge base for farming techniques and manuals with selective documents filter."""
    if top_k is not None and isinstance(top_k, int) and top_k > 0:
        limit = top_k
    try:
        from app.core.database import get_session_context
        from sqlalchemy import select
        from app.models.knowledge import KnowledgeDocument
        from app.models.enums import EmbeddingStatus, ApprovalStatus, PublicationStatus
<<<<<<< HEAD

        doc_catalog: Dict[str, Dict[str, Any]] = {}

        with phase("published_catalog"):
            async with get_session_context() as db:
                stmt = select(KnowledgeDocument).filter(
                    KnowledgeDocument.is_active == True,
                    KnowledgeDocument.embedding_status == EmbeddingStatus.COMPLETED,
                    KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
                    KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED,
                )
                if project_ids:
                    from uuid import UUID
                    stmt = stmt.filter(KnowledgeDocument.project_id.in_([UUID(str(value)) for value in project_ids]))

                if doc_ids:
                    from uuid import UUID
                    stmt = stmt.filter(KnowledgeDocument.id.in_([UUID(str(value)) for value in doc_ids]))

                res = await db.execute(stmt)
                eligible_docs = res.scalars().all()
                from app.mcp.core.context import current_tool_context
                from app.agents.action_contract import words
                source_request=words(getattr(current_tool_context.get(),'_original_request',''))
                from app.mcp.tools.document_scope import publisher_reference
                issuer=publisher_reference(getattr(current_tool_context.get(),'_original_request',''))
                if issuer:
                    scoped=[d for d in eligible_docs if any(v and words(issuer) in words(v) for v in (d.publisher,d.author_or_organization,d.title))]
                    if not scoped:
                        return MCPToolResult.json_result({'status':'no_results','has_sufficient_evidence':False,'documents':[],'evidence':[],
                            'error_code':'SOURCE_DOCUMENT_UNRESOLVED','message':'Chưa xác định được tài liệu thuộc nguồn bạn chỉ định: '+issuer+'. Hãy chọn tài liệu thật; chưa thay bằng nguồn khác.'})
                    eligible_docs=scoped
                matched_titles=[d for d in eligible_docs if d.title and words(d.title) in source_request]
                matched_publishers=[d for d in eligible_docs if any(v and len(words(v))>7 and words(v) in source_request for v in (d.publisher,d.author_or_organization))]
                if matched_titles:eligible_docs=matched_titles
                elif matched_publishers:eligible_docs=matched_publishers

                if not eligible_docs:
                    logger.info("No published knowledge_documents in DB")
                    return MCPToolResult.json_result({
                        "status": "no_results",
                        "query": query,
                        "message": "Hiện chưa có tài liệu tri thức nào được duyệt và phát hành trong cơ sở dữ liệu.",
                        "has_sufficient_evidence": False,
                        "documents": [],
                        "evidence": [],
                    })

                for d in eligible_docs:
                    d_id_str = str(d.id)
                    d_meta = dict(d.metadata_ or {})
                    pub_date_str = d.publication_date.isoformat() if d.publication_date else d_meta.get("publication_date")
                    pub_year = None
                    if pub_date_str and len(str(pub_date_str)) >= 4 and str(pub_date_str)[:4].isdigit():
                        pub_year = int(str(pub_date_str)[:4])
                    elif d_meta.get("source_year"):
                        try:
                            pub_year = int(d_meta["source_year"])
                        except (TypeError, ValueError):
                            pub_year = None

                    pdf_path = locate_document_pdf_path(
                        doc_id=d_id_str,
                        original_file_path=d.original_file_path,
                        file_path=d.file_path,
                    )

                    doc_catalog[d_id_str] = {
                        "id": d_id_str,
                        "document_code": d_meta.get("document_id"),
                        "title": d.title,
                        "author": d.author_or_organization or None,
                        "publisher": d.publisher or None,
                        "publication_date": pub_date_str or None,
                        "publication_year": pub_year,
                        "document_number": d.document_number or None,
                        "version": d.version or None,
                        "source_url": d.source_url or None,
                        "trust_tier": d.trust_tier or None,
                        "pdf_path": pdf_path,
                        "has_original_pdf": pdf_path is not None,
                    }

                doc_ids = list(doc_catalog.keys())
=======

        doc_catalog: Dict[str, Dict[str, Any]] = {}

        async with get_session_context() as db:
            stmt = select(KnowledgeDocument).filter(
                KnowledgeDocument.is_active == True,
                KnowledgeDocument.embedding_status == EmbeddingStatus.COMPLETED,
                KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
                KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED,
            )
            if project_ids:
                stmt = stmt.filter(KnowledgeDocument.project_id.in_(project_ids))

            if doc_ids:
                stmt = stmt.filter(KnowledgeDocument.id.in_(doc_ids))

            res = await db.execute(stmt)
            eligible_docs = res.scalars().all()

            if not eligible_docs:
                logger.info("No published knowledge_documents in DB")
                return MCPToolResult.json_result({
                    "status": "no_results",
                    "query": query,
                    "message": "Hiện chưa có tài liệu tri thức nào được duyệt và phát hành trong cơ sở dữ liệu.",
                    "has_sufficient_evidence": False,
                    "documents": [],
                    "evidence": [],
                })

            for d in eligible_docs:
                d_id_str = str(d.id)
                d_meta = dict(d.metadata_ or {})
                pub_date_str = d.publication_date.isoformat() if d.publication_date else d_meta.get("publication_date")
                pub_year = None
                if pub_date_str and len(str(pub_date_str)) >= 4 and str(pub_date_str)[:4].isdigit():
                    pub_year = int(str(pub_date_str)[:4])
                elif d_meta.get("source_year"):
                    try:
                        pub_year = int(d_meta["source_year"])
                    except (TypeError, ValueError):
                        pub_year = None

                pdf_path = locate_document_pdf_path(
                    doc_id=d_id_str,
                    original_file_path=d.original_file_path,
                    file_path=d.file_path,
                )

                doc_catalog[d_id_str] = {
                    "id": d_id_str,
                    "document_code": d_meta.get("document_id"),
                    "title": d.title,
                    "author": d.author_or_organization or None,
                    "publisher": d.publisher or None,
                    "publication_date": pub_date_str or None,
                    "publication_year": pub_year,
                    "document_number": d.document_number or None,
                    "version": d.version or None,
                    "source_url": d.source_url or None,
                    "trust_tier": d.trust_tier or None,
                    "pdf_path": pdf_path,
                    "has_original_pdf": pdf_path is not None,
                }

            doc_ids = list(doc_catalog.keys())
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

        MAX_QUERY_LEN = 250
        original_query = query
        if len(query) > MAX_QUERY_LEN:
            cut_pos = query[:MAX_QUERY_LEN].rfind(" ")
            if cut_pos > 30:
                query = query[:cut_pos]
            else:
                query = query[:MAX_QUERY_LEN]
            logger.info(f"RAG query truncated: '{original_query[:100]}...' -> '{query}'")

        limit = min(limit, 5)

        pipeline = get_rag_pipeline()
        results = await pipeline.search(query=query, limit=limit, doc_ids=doc_ids)
<<<<<<< HEAD
        if isinstance(results,dict):
            def in_scope(entry):
                if not isinstance(entry,dict):return False
                meta=entry.get('metadata') or {}
                identity=entry.get('document_id') or meta.get('doc_id') or meta.get('document_id') or entry.get('id')
                return str(identity) in doc_catalog
            documents=results.get('documents') or []
            scoped=[d for d in documents if in_scope(d)]
            chunks={str(d.get('chunk_id')) for d in scoped if d.get('chunk_id')}
            results={**results,'documents':scoped,'evidence':[e for e in (results.get('evidence') or []) if in_scope(e) or str((e.get('metadata') or {}).get('chunk_id')) in chunks]}
            if len(scoped)!=len(documents):results['warnings']=[*(results.get('warnings') or []),'OUT_OF_SCOPE_EVIDENCE_OMITTED']
            if not scoped:results.update(status='no_results',has_sufficient_evidence=False)
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

        status = results.get("status", "no_results") if isinstance(results, dict) else "retrieval_error"
        evidence_list = results.get("evidence", []) if isinstance(results, dict) else []

        if status == "success" and evidence_list:
<<<<<<< HEAD
            with phase("source_enrichment"):
                # Enrich both `documents` and `evidence` with authoritative DB metadata & PDF page numbers
                for doc_entry in results.get("documents", []):
                    if not isinstance(doc_entry, dict):
                        continue
                    d_id = str(doc_entry.get("id") or (doc_entry.get("metadata") or {}).get("doc_id") or "")
                    cat = doc_catalog.get(d_id, {})
                    meta = dict(doc_entry.get("metadata") or {})

                    if cat.get("title"):
                        doc_entry["source"] = cat["title"]
                        meta["title"] = cat["title"]
                    if cat.get("document_code"):
                        meta["document_code"] = cat["document_code"]

                    # Never invent author/year if absent in both DB and chunk metadata
                    author_val = cat.get("author") or cat.get("publisher") or meta.get("source_organization") or None
                    meta["author"] = author_val
                    meta["organization"] = cat.get("publisher") or cat.get("author") or meta.get("source_organization") or None
                    meta["publication_date"] = cat.get("publication_date") or meta.get("publication_date") or None
                    meta["publication_year"] = cat.get("publication_year") or meta.get("source_year") or None
                    meta["document_number"] = cat.get("document_number") or meta.get("document_number") or None
                    meta["source_url"] = cat.get("source_url") or meta.get("source_url") or None

                    page_info = await resolve_chunk_pdf_pages_async(
                        chunk_text=doc_entry.get("content") or "",
                        pdf_path=cat.get("pdf_path"),
                        existing_physical_page=meta.get("physical_page") if meta.get("physical_page") is not None else meta.get("page"),
                        existing_printed_page=meta.get("printed_page"),
                    )
                    if page_info.get("resolution_status"):
                        meta["page_resolution_status"] = page_info["resolution_status"]
                    phys_page = page_info["physical_page"]
                    prt_page = page_info["printed_page"]
                    meta["page"] = phys_page
                    meta["physical_page"] = phys_page
                    meta["printed_page"] = prt_page
                    meta["has_original_pdf"] = bool(cat.get("has_original_pdf", False))

                    if cat.get("has_original_pdf") and d_id:
                        base_pdf_url = f"/api/v1/knowledge/documents/{d_id}/pdf"
                        meta["pdf_url"] = base_pdf_url
                        meta["view_url"] = f"{base_pdf_url}#page={phys_page}" if phys_page else base_pdf_url
                    elif meta.get("source_url"):
                        meta["view_url"] = meta["source_url"]
                    else:
                        meta["view_url"] = None

                    doc_entry["metadata"] = meta

                # Mirror enriched metadata onto `evidence` list for consumers reading `evidence`
                docs_by_chunk = {
                    str(d.get("chunk_id")): d.get("metadata", {})
                    for d in results.get("documents", [])
                    if isinstance(d, dict) and d.get("chunk_id")
                }
                for ev_entry in evidence_list:
                    if isinstance(ev_entry, dict):
                        c_id = str((ev_entry.get("metadata") or {}).get("chunk_id") or "")
                        if c_id in docs_by_chunk:
                            ev_entry["metadata"] = dict(docs_by_chunk[c_id])
                            if docs_by_chunk[c_id].get("title"):
                                ev_entry["source_title"] = docs_by_chunk[c_id]["title"]
=======
            # Enrich both `documents` and `evidence` with authoritative DB metadata & PDF page numbers
            for doc_entry in results.get("documents", []):
                if not isinstance(doc_entry, dict):
                    continue
                d_id = str(doc_entry.get("id") or (doc_entry.get("metadata") or {}).get("doc_id") or "")
                cat = doc_catalog.get(d_id, {})
                meta = dict(doc_entry.get("metadata") or {})

                if cat.get("title"):
                    doc_entry["source"] = cat["title"]
                    meta["title"] = cat["title"]
                if cat.get("document_code"):
                    meta["document_code"] = cat["document_code"]

                # Never invent author/year if absent in both DB and chunk metadata
                author_val = cat.get("author") or cat.get("publisher") or meta.get("source_organization") or None
                meta["author"] = author_val
                meta["organization"] = cat.get("publisher") or cat.get("author") or meta.get("source_organization") or None
                meta["publication_date"] = cat.get("publication_date") or meta.get("publication_date") or None
                meta["publication_year"] = cat.get("publication_year") or meta.get("source_year") or None
                meta["document_number"] = cat.get("document_number") or meta.get("document_number") or None
                meta["source_url"] = cat.get("source_url") or meta.get("source_url") or None

                page_info = resolve_chunk_pdf_pages(
                    chunk_text=doc_entry.get("content") or "",
                    pdf_path=cat.get("pdf_path"),
                    existing_physical_page=meta.get("physical_page") if meta.get("physical_page") is not None else meta.get("page"),
                    existing_printed_page=meta.get("printed_page"),
                )
                phys_page = page_info["physical_page"]
                prt_page = page_info["printed_page"]
                meta["page"] = phys_page
                meta["physical_page"] = phys_page
                meta["printed_page"] = prt_page
                meta["has_original_pdf"] = bool(cat.get("has_original_pdf", False))

                if cat.get("has_original_pdf") and d_id:
                    base_pdf_url = f"/api/v1/knowledge/documents/{d_id}/pdf"
                    meta["pdf_url"] = base_pdf_url
                    meta["view_url"] = f"{base_pdf_url}#page={phys_page}" if phys_page else base_pdf_url
                elif meta.get("source_url"):
                    meta["view_url"] = meta["source_url"]
                else:
                    meta["view_url"] = None

                doc_entry["metadata"] = meta

            # Mirror enriched metadata onto `evidence` list for consumers reading `evidence`
            docs_by_chunk = {
                str(d.get("chunk_id")): d.get("metadata", {})
                for d in results.get("documents", [])
                if isinstance(d, dict) and d.get("chunk_id")
            }
            for ev_entry in evidence_list:
                if isinstance(ev_entry, dict):
                    c_id = str((ev_entry.get("metadata") or {}).get("chunk_id") or "")
                    if c_id in docs_by_chunk:
                        ev_entry["metadata"] = dict(docs_by_chunk[c_id])
                        if docs_by_chunk[c_id].get("title"):
                            ev_entry["source_title"] = docs_by_chunk[c_id]["title"]
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

            results["has_sufficient_evidence"] = True
            results["message"] = f"Tìm thấy {len(evidence_list)} đoạn trích phù hợp có độ tin cậy cao từ cơ sở tri thức."
            return MCPToolResult.json_result(results)
        elif status == "below_threshold":
            return MCPToolResult.json_result({
                "status": "below_threshold",
                "query": query,
                "message": "Tìm thấy một số tài liệu liên quan nhưng độ tin cậy dưới ngưỡng threshold quy định.",
                "has_sufficient_evidence": False,
                "documents": [],
                "evidence": [],
                "retrieval_metadata": results.get("retrieval_metadata", {}),
            })
        elif status == "retrieval_error":
            return MCPToolResult.json_result({
                "status": "retrieval_error",
                "query": query,
                "message": f"Lỗi hệ thống khi truy xuất cơ sở tri thức: {results.get('error', 'Unknown error')}",
                "has_sufficient_evidence": False,
                "documents": [],
                "evidence": [],
                "retrieval_metadata": results.get("retrieval_metadata", {}),
            })
        else:
            return MCPToolResult.json_result({
                "status": "no_results",
                "query": query,
                "message": "Không tìm thấy tài liệu phù hợp trong cơ sở tri thức.",
                "has_sufficient_evidence": False,
                "documents": [],
                "evidence": [],
                "retrieval_metadata": results.get("retrieval_metadata", {}) if isinstance(results, dict) else {},
            })
    except Exception as e:
        logger.error(f"RAG search error: {e}", exc_info=True)
        return MCPToolResult.error(f"Knowledge search failed: {str(e)}")


def register_rag_tools() -> None:
    """Register RAG tools with the MCP tool registry."""
    tool_registry.register(
        name="knowledge.search",
        description=(
            "Search verified agricultural guidelines in Vietnamese or English: pineapple cultivation, "
            "seasonal irrigation schedules/intervals/duration in dry season, shoot/sucker selection before planting, "
            "soil/bed preparation, fertilizer furrow depth, basal dressing before planting, fertilization, and disease management. "
            "Tra cứu tài liệu kỹ thuật canh tác dứa, chu kỳ tưới mùa khô, bao nhiêu ngày tưới một lần, làm đất lên luống và sâu bệnh."
        ),
        handler=search_knowledge,
        input_schema=ToolInputSchema(
            properties={
                "query": {"type": "string", "description": "Câu hỏi hoặc từ khóa kỹ thuật cần tra cứu (LƯU Ý: Phải viết CỰC KỲ NGẮN GỌN, dùng từ khóa cốt lõi, không đưa cả một đoạn văn dài hoặc liệt kê quá nhiều vào đây để tránh quá tải)."},
                "limit": {"type": "integer", "description": "Số lượng đoạn trích tối đa", "default": 3},
                "doc_ids": {"type": "array", "description": "Danh sách ID tài liệu được chọn để lọc (tùy chọn)"},
                "project_ids": {"type": "array", "description": "Danh sách ID của knowledge project (tùy chọn)"},
            },
            required=["query"],
        ),
        required_permission="kb.view",
        risk_level="L0",
        category="research",
        aliases=["kb.search", "rag_tool.search_knowledge", "knowledge_base.search"],
        additional_search_text=(
            "cơ sở tri thức tài liệu kỹ thuật dứa md2 bệnh thối nõn phytophthora héo đỏ quy trình vietgap sinh lý cam sâu bệnh "
            "chu kỳ tưới tần suất tưới mùa khô nắng hạn bao nhiêu ngày tưới một lần tưới bao lâu định mức nước tưới lên luống cày đất trồng dặm "
            "pineapple shoots suckers slips crowns planting material classification weighing weight selection cultivation soil requirements irrigation interval schedule drought fertilizer furrow depth dig basal dressing before planting"
        ),
        tags=["knowledge", "rag", "disease", "documents"],
        pin=True,
    )
