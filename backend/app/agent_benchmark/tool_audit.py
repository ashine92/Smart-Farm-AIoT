"""Read-only registry/schema audit. Does not execute handlers or contact a judge."""
import inspect
import hashlib
from pathlib import Path
from .dataset import write_json


def inventory(registry):
    rows=[]
    for tool in registry.list_tools():
        if tool.source_type != 'INTERNAL':continue
        handler=registry._handlers.get(tool.name)
        schema=tool.inputSchema.model_dump()
        findings=[]
        if handler is None:
            findings.append('MISSING_HANDLER'); signature=None
        else:
            signature=inspect.signature(handler)
            params=signature.parameters
            variadic=any(p.kind==p.VAR_KEYWORD for p in params.values())
            for key in schema['required']:
                if key not in schema['properties']:findings.append('REQUIRED_WITHOUT_PROPERTY:'+key)
            for key in schema['properties']:
                if key not in params and not variadic:findings.append('SCHEMA_WITHOUT_HANDLER_ARGUMENT:'+key)
            for key,p in params.items():
                if p.kind in (p.VAR_POSITIONAL,p.VAR_KEYWORD) or key=='context':continue
                if p.default==p.empty and key not in schema['required']:findings.append('HANDLER_REQUIRED_NOT_SCHEMA_REQUIRED:'+key)
        file=inspect.getsourcefile(handler) if handler else None
        rows.append({'name':tool.name,'schema':schema,'handler':str(signature),
            'handler_module':getattr(handler,'__module__',None),'source_file':file,
            'source_sha256':hashlib.sha256(Path(file).read_bytes()).hexdigest() if file else None,
            'permission':tool.required_permission,'confirmation':tool.requires_confirmation,
            'side_effect':tool.side_effect,'risk':tool.risk_level.value,
            'availability':tool.availability_status,'aliases':tool.aliases,
            'operation_kind':tool.operation_kind,'findings':findings,
            'scope_review':'PENDING_HANDLER_REVIEW','live_execution':'NOT_EXECUTED'})
    return rows


if __name__=='__main__':
    from app.mcp.tools import register_all_tools
    from app.mcp.core.tool_registry import tool_registry
    register_all_tools()
    rows=inventory(tool_registry)
    write_json('reports/internal-tools-20261213/tool-inventory.json',rows)
    print({'internal_tools':len(rows),'schema_findings':[(r['name'],r['findings']) for r in rows if r['findings']]})
