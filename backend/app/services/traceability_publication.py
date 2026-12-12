"""Explicit, revocable public snapshots. Batch codes are identifiers, not ACLs."""
import hashlib,json
from urllib.parse import quote
from sqlalchemy import select
from fastapi import HTTPException
from app.core.config import settings
from app.models.governance import GovernanceEvent
from app.models.vietgap import VietGAPC3ProductionSales
from app.services.governance import audit

def public_url(code):
    return settings.public_traceability_base_url.rstrip('/')+'/traceability?batch='+quote(code,safe='')

def record_signature(records):
    return hashlib.sha256(json.dumps([r.to_dict() for r in sorted(records,key=lambda r:str(r.id))],sort_keys=True,default=str).encode()).hexdigest()

async def confirmed_records(db,batch,ids):
    records=(await db.execute(select(VietGAPC3ProductionSales).where(VietGAPC3ProductionSales.id.in_(ids),VietGAPC3ProductionSales.batch_id==batch.id,VietGAPC3ProductionSales.farm_id==batch.farm_id))).scalars().all()
    if len(records)!=len(set(map(str,ids))) or not records or any(r.verification_status not in {'VERIFIED','FINALIZED'} or not r.created_by_user_id for r in records):
        raise HTTPException(409,'Chỉ công khai bản ghi C3 đã xác nhận thuộc đúng farm và lô; draft chưa được công khai.')
    return records

async def publish(db,batch,farm,actor,ids,enabled=True,simulated=False):
    if not enabled:
        audit(db,'traceability',batch.id,'REVOKE',actor,{},farm_id=batch.farm_id)
    else:
        records=await confirmed_records(db,batch,ids)
        payload={'record_ids':[str(r.id) for r in records],'record_digest':record_signature(records),
            'batch_code':batch.batch_code,'product_name':batch.name,'producer_name':farm.name,'farm_location':farm.location,
            'cultivation_area_m2':farm.area_m2,'status':batch.status,
            'seed_date':batch.seed_date.isoformat() if batch.seed_date else None,'harvest_date':batch.harvest_date.isoformat() if batch.harvest_date else None,
            'simulated':bool(simulated or any(r.source_entity=='simulator' for r in records)),
            'timeline':[{'id':str(r.id),'step_name':'Ghi nhận sản xuất được người dùng xác nhận','event_date':r.activity_date.isoformat(),
                'is_completed':True,'icon_type':'Leaf'} for r in records]}
        audit(db,'traceability',batch.id,'PUBLISH',actor,payload,farm_id=batch.farm_id)
    await db.commit()

async def read_public(db,batch):
    event=(await db.execute(select(GovernanceEvent).where(GovernanceEvent.entity_type=='traceability',GovernanceEvent.entity_id==str(batch.id),GovernanceEvent.farm_id==str(batch.farm_id)).order_by(GovernanceEvent.created_at.desc(),GovernanceEvent.id.desc()).limit(1))).scalars().first()
    if not event or event.action!='PUBLISH':raise HTTPException(404,'Lô chưa được công khai hoặc đã thu hồi.')
    payload=event.payload
    from uuid import UUID
    records=await confirmed_records(db,batch,[UUID(v) for v in payload['record_ids']])
    if record_signature(records)!=payload['record_digest']:raise HTTPException(409,'Bản ghi đã thay đổi; cần xem lại và công khai phiên bản mới.')
    return {k:payload[k] for k in ('batch_code','product_name','producer_name','farm_location','cultivation_area_m2','status','seed_date','harvest_date','timeline','simulated')} | {
        'certifications':[],'variety':None,'packaging_facility':None,'verification_url':public_url(batch.batch_code),
        'provenance_seal':'','published_at':event.created_at.isoformat(),'disclaimer':'Dữ liệu do người dùng xác nhận và chủ farm công khai; không phải chứng nhận VietGAP/GlobalGAP.'}
