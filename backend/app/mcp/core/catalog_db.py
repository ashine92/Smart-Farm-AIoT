"""Lean read-only catalog projections; OAuth readiness never projects tokens."""
from datetime import datetime,timezone
from types import SimpleNamespace
from sqlalchemy import select,case,literal,exists,and_,or_,func,cast,String
from app.models.mcp_tool import McpTool
from app.models.mcp_server import McpServer
from app.models.user_notion_connection import UserNotionConnection as N
from app.models.user_google_connection import UserGoogleConnection as G

async def load(db,context,include_schemas=True,runtime_names=None):
    names=['id','name','description','enabled','source_type','server_id','remote_tool_name','category']
    cols=[getattr(McpTool,k) for k in names]
    if include_schemas:
        schema=McpTool.input_schema
        if runtime_names:schema=case((McpTool.name.in_(runtime_names),None),else_=schema)
        cols.append(schema.label('input_schema'))
    cols += [McpServer.name.label('connected_name'),McpServer.id.label('connected_id'),McpServer.enabled.label('server_enabled'),McpServer.connection_status.label('server_status')]
    match=or_(McpTool.server_id==McpServer.name,func.replace(McpTool.server_id,'-','')==func.replace(cast(McpServer.id,String),'-',''))
    result=await db.execute(select(*cols).outerjoin(McpServer,match))
    rows=[];connected=set()
    for row in result.mappings():
        item=dict(row)
        if item.pop('server_enabled') and str(item.get('server_status','')).upper() in {'CONNECTED','READY','ACTIVE'}:
            connected.update({str(item['connected_id']),str(item['connected_name']).lower()})
        for key in ('connected_name','connected_id','server_status'):item.pop(key,None)
        rows.append(SimpleNamespace(**item))
    uid=getattr(context,'user_id',None)
    now=datetime.now(timezone.utc)
    def ready(model,status,extra=True):
        return exists(select(model.id).where(model.user_id==uid,func.upper(status)=='CONNECTED',extra,
            or_(model.token_expires_at==None,model.token_expires_at>now,
                and_(model.encrypted_refresh_token!=None,model.encrypted_refresh_token!='')))) if uid else literal(False)
    oauth=(await db.execute(select(ready(N,N.connection_status).label('notion'),ready(G,G.drive_status,G.has_drive_access==True).label('google_drive')))).mappings().one()
    return rows,connected,{k:bool(v) for k,v in oauth.items()}
