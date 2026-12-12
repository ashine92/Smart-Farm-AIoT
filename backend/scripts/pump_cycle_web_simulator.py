"""Private stdin/stdout Web-test adapter. Real timer/ledger, simulated RPC ONLY."""
import asyncio,json,sys,tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from app.services.pump_cycles import PumpCycleWorker

async def main():
    with tempfile.TemporaryDirectory(prefix='pump-cycle-web-') as folder:
        worker=PumpCycleWorker(Path(folder)/'cycles.db')
        farm='00000000-0000-4000-8000-000000000001'
        device=NS(id='00000000-0000-4000-8000-000000000002',farm_id=farm)
        binding={'channel_id':'pump','fingerprint':'simulator-only-no-live-target'}
        events=[]
        async def reverse(row):
            enabled=not json.loads(row['payload'])['enabled']
            events.append({'method':'setValue','params':enabled,'leg':'reversal'})
            return {'acknowledged':True,'observed':None}
        async def publish(*args):pass
        worker.execute_reversal=reverse;worker.publish=publish
        await worker.start()
        try:
            while True:
                line=await asyncio.to_thread(sys.stdin.readline)
                if not line:break
                request=json.loads(line)
                try:
                    if request['op']=='create':
                        enabled=request['enabled']
                        async def send():
                            events.append({'method':'setValue','params':enabled,'leg':'initial'})
                            return {'status':'transport_accepted','is_simulated':True}
                        result=await worker.dispatch(send,device=device,binding=binding,enabled=enabled,
                            duration_minutes=request['seconds']/60,user_id='simulator-user',approval_id='explicit-simulator-confirmation')
                    else:result={'cycles':worker.store.list_scope(farm),'events':events}
                    print(json.dumps({'id':request['id'],'result':result}),flush=True)
                except Exception as exc:print(json.dumps({'id':request['id'],'error':type(exc).__name__}),flush=True)
        finally:await worker.stop()

if __name__=='__main__':asyncio.run(main())
