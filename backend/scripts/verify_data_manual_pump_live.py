"""Explicitly authorized DATA smoke test; normal service, approval and fresh interlock.

Default is read-only. --execute issues ON, waits five seconds after service response,
then issues a separate OFF. This is not a device-side auto-stop guarantee.
Never derives observed state from command/shared attributes.
"""
import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4
import httpx
from sqlalchemy import select
from app.core.database import get_session_context, engine
from app.core.config import get_settings
from app.core.tb_auth import get_tb_token
from app.models.device import Device
from app.models.farm import Farm
from app.models.user import User
from app.schemas.device import PumpControlRequest
from app.services.device_command_service import DeviceCommandService
from app.services.pump_control_mapping import control_binding
from app.services.telemetry_service import SENSOR_ALIASES
from scripts.benchmark_qwen_chat_latency import find_subject

FARM=UUID('11497658-c7a1-43a8-a1f2-a973af70537a')
DEVICE=UUID('fec0288c-d709-4eaf-a3b1-5d268db1a8de')
TB='acf22440-d448-11f1-bab1-0dcd09e3d48b'


async def snapshot():
    settings=get_settings()
    token=await get_tb_token()
    if not token:return {'error':'TB_AUTH_UNAVAILABLE'}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response=await client.get(f'{settings.thingsboard_url.rstrip("/")}/api/plugins/telemetry/DEVICE/{TB}/values/timeseries',
                params={'keys':','.join(SENSOR_ALIASES['pump'])},headers={'X-Authorization':f'Bearer {token}'})
            response.raise_for_status()
            return {'checked_at':datetime.now(timezone.utc).isoformat(),'timeseries':response.json()}
    except Exception as exc:return {'error':type(exc).__name__}


async def main(execute):
    engine.echo=False
    uid,role,_,subject=await find_subject()
    report={'scope':'real DATA; no simulator; normal DeviceCommandService', 'subject_resolution':subject,
        'user_id':str(uid),'farm_id':str(FARM),'device_id':str(DEVICE),'channel_id':'pump',
        'device_auto_stop_supported':False,'execute_authorized':execute,'requested_hold_seconds':5}
    session='authorized-DATA-'+str(uuid4())
    attempted=False
    started=None
    async with get_session_context() as db:
        user=(await db.execute(select(User).where(User.id==uid))).scalars().one()
        farm=(await db.execute(select(Farm).where(Farm.id==FARM))).scalars().one()
        device=(await db.execute(select(Device).where(Device.id==DEVICE,Device.farm_id==FARM))).scalars().one()
        assert farm.name=='Nông trại Dứa HCM' and device.name=='DATA'
        binding=control_binding(device,'pump')
        assert binding['tb_device_id']==TB and binding['rpc_method']=='setValue' and not binding['supports_timed_control']
        report['binding']=binding
        report['before']=await snapshot()
        service=DeviceCommandService(db)
        if execute:
            points=report['before'].get('timeseries',{}).get('pump',[])
            assert points and str(points[0]['value'])=='0' and 0 <= time.time()-points[0]['ts']/1000 < 600, 'Need recent observed OFF before ON test'
            try:
                command=PumpControlRequest(enabled=True,device_id=str(DEVICE),channel_id='pump',session_id=session)
                preview=await asyncio.wait_for(service.execute_pump_command(command,current_user=user),45)
                report['preview']=preview.model_dump(mode='json',exclude={'action_id'})
                assert preview.status=='pending_confirmation' and preview.action_id
                command.action_id=preview.action_id
                attempted=True
                started=time.monotonic()
                report['on_requested_at']=datetime.now(timezone.utc).isoformat()
                result=await asyncio.wait_for(service.execute_pump_command(command,current_user=user),45)
                report['on']=result.model_dump(mode='json',exclude={'action_id'})
                report['during']=await snapshot()
                await asyncio.sleep(5)
            except Exception as exc:
                report['on_error']={'type':type(exc).__name__,'detail':str(getattr(exc,'detail',''))}
            finally:
                if attempted:
                    report['off_requested_at']=datetime.now(timezone.utc).isoformat()
                    report['elapsed_before_off_seconds']=round(time.monotonic()-started,3)
                    try:
                        result=await asyncio.wait_for(service.execute_pump_command(
                            PumpControlRequest(enabled=False,device_id=str(DEVICE),channel_id='pump',session_id=session),current_user=user),20)
                        report['off']=result.model_dump(mode='json',exclude={'action_id'})
                    except Exception as exc:
                        report['off_error']={'type':type(exc).__name__,'detail':str(getattr(exc,'detail',''))}
        report['after']=await snapshot()
    path=Path('reports/data_manual_pump_live.json' if execute else 'reports/data_manual_pump_readonly.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
    if report.get('off_error'):raise RuntimeError('OFF not confirmed by transport; inspect report immediately')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--execute',action='store_true')
    asyncio.run(main(parser.parse_args().execute))
