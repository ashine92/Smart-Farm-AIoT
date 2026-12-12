"""Read-only verification of approved DB chunks and protected PDF citation links."""
import argparse, asyncio, json, logging
from pathlib import Path
from uuid import UUID
import httpx
from sqlalchemy import select
from app.core.database import get_session_context, engine
from app.core.security import create_access_token
from app.models.knowledge import KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from app.citations.pdf_page_resolver import locate_document_pdf_path, _normalize_for_match
from scripts.benchmark_qwen_chat_latency import find_subject

async def main(filename):
    path=Path("reports")/filename
    data=json.loads(path.read_text(encoding="utf8"))
    uid,role,_,_=await find_subject()
    headers={"Authorization":"Bearer "+create_access_token({"sub":str(uid),"role":role})}
    checks=[]
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000",timeout=15) as client:
        for run in data["runs"]:
            for result in run.get("knowledge_results",[]):
                for item in (result.get("data") or {}).get("documents") or []:
                    if not isinstance(item,dict):continue
                    metadata=item.get("metadata") or {}
                    did=item.get("id");cid=item.get("chunk_id")
                    entry={"iteration":run["iteration"],"document_id":did,"chunk_id":cid}
                    async with get_session_context() as db:
                        doc=(await db.execute(select(KnowledgeDocument).where(KnowledgeDocument.id==UUID(did)))).scalars().first()
                        chunk=(await db.execute(select(KnowledgeChunk).where(KnowledgeChunk.document_id==UUID(did),
                            KnowledgeChunk.qdrant_point_id==cid))).scalars().first()
                    entry["approved_published_active"]=bool(doc and doc.is_active and not doc.is_superseded
                        and doc.approval_status=="APPROVED" and doc.publication_status=="PUBLISHED")
                    text=(chunk.metadata_ or {}).get("text") or chunk.text_preview if chunk else ""
                    entry["chunk_text_matches_db"]=bool(chunk and " ".join(text.split())==" ".join(str(item.get("content") or "").split()))
                    entry["document_hash_matches"]=bool(doc and doc.content_hash==metadata.get("content_hash"))
                    page=metadata.get("physical_page")
                    entry["physical_page"]=page
                    pdf=locate_document_pdf_path(doc_id=did,original_file_path=doc.original_file_path,file_path=doc.file_path) if doc else None
                    entry["pdf_page_checked"]=False
                    if pdf and isinstance(page,int) and page>0:
                        import fitz
                        with fitz.open(pdf) as document:
                            if page<=len(document):
                                actual=_normalize_for_match(document[page-1].get_text("text"))
                                body="\n".join(line for line in str(item.get("content") or "").splitlines() if not line.startswith("###"))
                                normalized=_normalize_for_match(body)
                                probes=[normalized[i:i+48] for i in (0,len(normalized)//3,len(normalized)*2//3)]
                                entry["pdf_page_checked"]=True
                                entry["page_contains_retrieved_excerpt"]=any(len(p)>24 and p in actual for p in probes)
                    url=metadata.get("pdf_url")
                    if url==f"/api/v1/knowledge/documents/{did}/pdf":
                        async with client.stream("GET",url,headers=headers) as response:
                            entry["protected_pdf_http_status"]=response.status_code
                    checks.append(entry)
    target=path.with_name(path.stem+"_sources.json")
    target.write_text(json.dumps({"scope":"actual DB + actual PDF page + authenticated API, read-only","checks":checks},indent=2),encoding="utf8")
    await engine.dispose()
    print(str(target),flush=True)
    print(json.dumps(checks),flush=True)

if __name__=="__main__":
    logging.disable(logging.WARNING)
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",required=True)
    name=parser.parse_args().input
    if Path(name).name!=name:raise SystemExit("filename only")
    asyncio.run(main(name))
