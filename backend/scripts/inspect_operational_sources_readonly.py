"""Public web search and published document inspection; no writes to application DB."""
import asyncio,json,unicodedata,shutil,subprocess
from pathlib import Path
from sqlalchemy import text,select
from app.core.database import get_session_context
from app.mcp.tools.document_scope import readable_documents
from app.agents.knowledge_fallback import parse_tool_result
from app.mcp.tools.web_search import search_web
from app.citations.pdf_page_resolver import locate_document_pdf_path
from app.models.knowledge_chunk import KnowledgeChunk

def folded(value):return ''.join(c for c in unicodedata.normalize('NFD',value.casefold()) if unicodedata.category(c)!='Mn')

async def main():
    report={'scope':'Published catalog PDF + public read-only web search; no RPC/email or DB mutations','documents':[]}
    async with get_session_context() as db:
        await db.execute(text('SET TRANSACTION READ ONLY'))
        documents=(await db.execute(readable_documents())).scalars().all()
        for doc in documents:
            if 'lam đong' not in folded(doc.title) and 'lam dong' not in folded(doc.title):continue
            item={'id':str(doc.id),'title':doc.title,'publisher':doc.publisher}
            chunks=(await db.execute(select(KnowledgeChunk).where(KnowledgeChunk.document_id==doc.id).order_by(KnowledgeChunk.chunk_index))).scalars().all()
            item['matching_chunks']=[]
            for chunk in chunks:
                content=(chunk.metadata_ or {}).get('text') or chunk.text_preview
                if 'chieu cao' in folded(content) and 'choi' in folded(content):
                    item['matching_chunks'].append({'chunk_index':chunk.chunk_index,'text':content,'metadata':{k:v for k,v in (chunk.metadata_ or {}).items() if k in ('page','pdf_page','cultivar','title','source')}})
            pdf=locate_document_pdf_path(str(doc.id),original_file_path=doc.original_file_path,file_path=doc.file_path)
            item['pdf_available']=bool(pdf)
            if pdf:
                import fitz
                with fitz.open(pdf) as pages:
                    hits=[]
                    for index,page in enumerate(pages):
                        value=page.get_text();clean=folded(value)
                        if 'chieu cao' in clean and ('choi' in clean or 'cayen' in clean):
                            item.setdefault('pages',[]).append({'pdf_page':index+1,'text':value})
                            hits.append(index+1)
                    report_dir=Path('reports/operational-17-sources');report_dir.mkdir(exist_ok=True)
                    # Use installed Poppler for visual verification, without new dependencies.
                    if shutil.which('pdftoppm'):
                        item['renders']=[]
                        for page_number in hits[:3]:
                            prefix=report_dir/('lam-dong-page-'+str(page_number))
                            subprocess.run(['pdftoppm','-f',str(page_number),'-l',str(page_number),'-singlefile','-scale-to','1800','-png',str(pdf),str(prefix)],check=True,timeout=20,capture_output=True)
                            item['renders'].append(str(prefix)+'.png')
                    else:
                        item['render_method']='Existing PyMuPDF; Poppler unavailable, no dependency added.'
                        item['renders']=[]
                        for page_number in hits[:3]:
                            page=pages[page_number-1];scale=1800/page.rect.width
                            target=report_dir/('lam-dong-page-'+str(page_number)+'.png')
                            page.get_pixmap(matrix=fitz.Matrix(scale,scale)).save(target)
                            item['renders'].append(str(target))
            report['documents'].append(item)
    try:
        import os
        if os.getenv('SKIP_WEB')=='1':
            report['web']=json.loads(Path('reports/operational_17_real_sources.json').read_text(encoding='utf-8'))['web']
        else:
            result=await asyncio.wait_for(search_web('tài liệu chính thức tưới cây dứa pineapple irrigation',max_results=3,official_only=True),timeout=25)
            report['web']={'is_error':result.isError,'result':parse_tool_result(result)[1]}
    except Exception as error:report['web']={'error_type':type(error).__name__,'message':str(error)[:300]}
    Path('reports/operational_17_real_sources.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'documents':[{k:v for k,v in d.items() if k not in {'pages'}} for d in report['documents']],'web_status':report.get('web',{}).get('result',{}).get('status'),'web_error':report.get('web',{}).get('error_type')},ensure_ascii=False))

if __name__=='__main__':asyncio.run(main())
