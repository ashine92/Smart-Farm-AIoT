"""Bounded data projections for the existing Qwen turn, never execution authority."""
import re
from app.agents.mcp_plugin import FORBIDDEN_IDENTITY_OVERRIDE_KEYS


def private_key(key):
    name=str(key).lower()
    return (name in (FORBIDDEN_IDENTITY_OVERRIDE_KEYS - {'user_id','role'}) or
            any(word in name for word in ('token','password','secret','authorization','base64','api_key')) or
            name in {'image_data','image_url','image_id','action_id','arguments_hash'})


def evidence_projection(value, rows=3, depth=0, key=''):
    """Keep nested scope/time/units/warnings/page metadata; omit whole sample rows.

    Full values remain in the backend evidence store. All omissions are explicit;
    reducing rows never deletes nested metadata objects as the old budget loop did.
    """
    if depth>12:return {'omitted':True,'reason':'depth_limit'}
    if isinstance(value,dict):
        if isinstance(value.get('documents'),list) and isinstance(value.get('evidence'),list):
            texts={str(d.get('content') or d.get('text')):i for i,d in enumerate(value['documents']) if isinstance(d,dict) and (d.get('content') or d.get('text'))}
            value=dict(value)
            value['evidence']=[{**{k:v for k,v in e.items() if k not in {'content','text'}},'document_projection_ref':texts[str(e.get('content') or e.get('text'))]}
                if isinstance(e,dict) and str(e.get('content') or e.get('text')) in texts else e for e in value['evidence']]
        return {k:evidence_projection(v,rows,depth+1,k) for k,v in value.items() if not private_key(k)}
    if isinstance(value,list):
        metadata=key.lower() in {'warnings','gaps','sources','citations','units','errors'}
        limit=len(value) if key.lower() in {'warnings','errors'} else 32 if metadata else rows
        items=[evidence_projection(v,rows,depth+1,key) for v in value[:limit]]
        return items if len(value)<=limit else {'items':items,'returned_count':len(value),
                                               'omitted_count':len(value)-len(items),'omission_reason':'context_budget'}
    if isinstance(value,str) and len(value)>400 and not (key.endswith('_id') or key in {
            'id','unit','error_code','warnings','errors','source','source_uri','url','status','timestamp'}):
        return {'text_preview':value[:400],'original_chars':len(value),'omitted':True,'omission_reason':'context_budget'}
    return value


def retrieval_facts(data, limit=6):
    """Select bounded scalar facts, not free prose/results, for tool discovery."""
    result=[]
    def visit(value,path=()):
        if len(result)>=limit:return
        if isinstance(value,dict):
            for key,item in value.items():
                if private_key(key):continue
                if isinstance(item,(dict,list)):visit(item,(*path,str(key)))
                elif (key in {'predicted_class','label','name','unit','status','latitude','longitude','channel_id'}
                      or str(key).endswith('_id')) and isinstance(item,(str,int,float,bool)):
                    text=re.sub(r'[^\w .:+/\-]', ' ', str(item)).strip()[:80]
                    if text:result.append({'field':'.'.join((*path,str(key))),'value':text})
                    if len(result)>=limit:return
        elif isinstance(value,list):
            for item in value[:2]:visit(item,path)
    visit(data)
    return result
