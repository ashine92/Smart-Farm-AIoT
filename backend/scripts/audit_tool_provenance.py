"""Read-only registry/catalog inventory; never invokes a business tool or MCP server."""
import asyncio,inspect,json
from pathlib import Path
from app.mcp.tools import register_all_tools
from app.mcp.core.tool_registry import tool_registry

ROOT=Path(__file__).resolve().parents[1]

def describe_module(path):
    if not path:return ('Plugin/server bên ngoài','Không có mã handler trong repository; cần metadata do plugin cung cấp.')
    source=Path(path).read_text(encoding='utf-8')
    indicators=[]
    for needle,label in [('get_session_context','Database/service (kiểm tra receipt truy vấn thực)'),('httpx','HTTP provider (request thực/cache phải được phân biệt)'),
                         ('read_text','Artifact/tệp nội bộ'),('read_bytes','Ảnh/tệp đầu vào'),('rag','Kho tri thức đã duyệt'),('Inference','Inference ảnh'),
                         ('create_pending_action','Đề xuất chờ xác nhận; không phải execution phần cứng')]:
        if needle in source:indicators.append(label)
    return ('; '.join(indicators) or 'Kết quả handler; thiếu khai báo nguồn bên trong',
            'Nguồn trên được khảo sát từ mã module; chỉ receipt execution mới chứng minh đường nào thực sự chạy.')

async def main():
    register_all_tools()
    snapshot=await tool_registry.get_catalog_snapshot()
    entries=dict(snapshot.entries)
    # Include registry entries even if availability/permissions filter them out.
    tools={t.name:t for t in tool_registry.list_tools()}
    tools.update({name:entry.tool for name,entry in entries.items()})
    target=ROOT/'reports/tool-provenance';target.mkdir(parents=True,exist_ok=True)
    runtime={}
    for filename,key,level in [('ui-fixtures.json','cases','SIMULATED integration'),('live-readonly.json','checks','LIVE read-only; not Qwen')]:
        report=target/filename
        if not report.exists():continue
        for check in json.loads(report.read_text(encoding='utf-8')).get(key,[]):
            receipt=check.get('provenance') or {}
            runtime.setdefault(check['tool'],[]).append({'level':level,'evidence_file':filename,
                'execution_id':receipt.get('execution_id'),'request_id':receipt.get('request_id'),
                'status':receipt.get('status'),'source_types':sorted({s['source_type'] for s in receipt.get('data_sources',[])}),
                'providers':sorted({s['provider'] for s in receipt.get('data_sources',[]) if s.get('provider')}),
                'reference_verification':sorted({r.get('verification','not_verified') for r in receipt.get('references',[])}),
                'source_links':sum(bool(s.get('url')) for s in receipt.get('data_sources',[])),
                'reference_links':sum(bool(s.get('url')) for s in receipt.get('references',[]))})
    rows=[]
    for name,tool in sorted(tools.items()):
        entry=entries.get(name);handler=tool_registry._handlers.get(name)
        path=inspect.getsourcefile(handler) if handler else None
        sources,note=describe_module(path)
        rows.append({'tool':name,'aliases':tool.aliases,'category':tool.category,'operation_kind':tool.operation_kind,
            'source_type':tool.source_type,'availability':str(getattr(entry,'state',tool.availability_status)),
            'handler':str(Path(path).resolve().relative_to(ROOT)).replace('\\','/') if path and Path(path).resolve().is_relative_to(ROOT) else None,
            'data_sources_in_code':sources,'runtime_contract':'registry.execute -> MCPToolResult.provenance (all outcomes)',
            'existing_metadata':['producer provenance/input_provenance/model_info/documents/evidence when supplied'],
            'references':'Chỉ từ document/chunk đang có trong execution hoặc khai báo phương pháp có nhãn declared; không tự gọi RAG.',
            'open_source':'Chỉ URL đã cung cấp và qua kiểm tra; nội bộ vẫn cần auth/RBAC. Plugin có thể không cung cấp link.',
            'runtime_evidence':runtime.get(name,[]),
            'remaining':note if path else 'Chưa xác minh provenance nội bộ, schema/provider/khả năng mở nguồn của plugin.'})
    (target/'catalog-matrix.json').write_text(json.dumps({'tool_count':len(rows),'matrix':rows},ensure_ascii=False,indent=2),encoding='utf-8')
    md=['# Kiểm kê registry/catalog và provenance','',f'{len(rows)} tool; không thực thi tool nghiệp vụ để kiểm kê. Nguồn static dưới đây là đường có thể chạy, không phải chứng minh provider đã được gọi.','',
        '| Tool | Handler | Nguồn trong mã | Kiểm chứng runtime | Phần còn thiếu |','|---|---|---|---|---|']
    md.extend('| '+r['tool']+' | '+str(r['handler'] or 'External MCP/plugin')+' | '+r['data_sources_in_code']+' | '+('; '.join(e['level']+': '+', '.join(e['source_types'])+'; tham chiếu: '+', '.join(e['reference_verification']) for e in r['runtime_evidence']) or 'Chưa chạy; chỉ kiểm kê static')+' | '+r['remaining']+' |' for r in rows)
    (target/'catalog-matrix.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
    print(json.dumps({'tool_count':len(rows),'internal_handlers':sum(bool(r['handler']) for r in rows),'external_or_dynamic':sum(not r['handler'] for r in rows)}))

if __name__=='__main__':asyncio.run(main())
