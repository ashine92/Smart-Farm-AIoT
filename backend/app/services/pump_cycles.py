"""Durable, approved two-leg pump commands. Never infer telemetry from an RPC.

SQLite transactions arbitrate workers/processes; command IDs and target leases
prevent replay. A timed OFF explicitly authorizes a later ON, which still passes
fresh identity, farm, mapping and agronomic checks through DeviceCommandService.
"""
import asyncio
import contextvars
import json
import logging
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

log=logging.getLogger(__name__)
reversal_context=contextvars.ContextVar('approved_pump_reversal',default=None)


class CycleStore:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.tx() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS cycles(
                id TEXT PRIMARY KEY,target TEXT NOT NULL,user_id TEXT NOT NULL,
                payload TEXT NOT NULL,status TEXT NOT NULL,due REAL NOT NULL,
                accepted REAL,completed REAL,error TEXT,lease_token TEXT);
                CREATE INDEX IF NOT EXISTS cycle_due ON cycles(status,due);
                CREATE TABLE IF NOT EXISTS leases(target TEXT PRIMARY KEY,token TEXT,expires REAL);
            ''')

    @contextmanager
    def tx(self):
        db=sqlite3.connect(self.path,timeout=5,isolation_level=None)
        db.row_factory=sqlite3.Row
        try:
            db.execute('BEGIN IMMEDIATE');yield db;db.commit()
        except BaseException:db.rollback();raise
        finally:db.close()

    def acquire(self,target):
        token=str(uuid4())
        with self.tx() as db:
            row=db.execute('SELECT * FROM leases WHERE target=?',(target,)).fetchone()
            if row and row['expires']>time.time():raise ValueError('CONTROL_IN_PROGRESS')
            db.execute('INSERT OR REPLACE INTO leases VALUES(?,?,?)',(target,token,time.time()+120))
        return token

    def release(self,target,token):
        with self.tx() as db:db.execute('DELETE FROM leases WHERE target=? AND token=?',(target,token))

    def prepare(self,target,user_id,payload,token):
        identifier=str(uuid4())
        with self.tx() as db:
            db.execute("UPDATE cycles SET status='SUPERSEDED',completed=? WHERE target=? AND status IN ('SCHEDULED','RECOVERY_OFF','STARTING')",(time.time(),target))
            if payload.get('seconds') is not None:
                # If the process dies during ON dispatch, a recovery OFF is safe.
                # An uncertain OFF must never cause an unconfirmed recovery ON.
                state='RECOVERY_OFF' if payload['enabled'] else 'STARTING'
                db.execute('INSERT INTO cycles(id,target,user_id,payload,status,due,lease_token) VALUES(?,?,?,?,?,?,?)',
                    (identifier,target,str(user_id),json.dumps(payload),state,time.time()+payload['seconds'],token))
        return identifier

    def accepted(self,identifier,seconds):
        now=time.time()
        with self.tx() as db:db.execute("UPDATE cycles SET status='SCHEDULED',accepted=?,due=? WHERE id=?",(now,now+seconds,identifier))
        return {'cycle_id':identifier,'status':'SCHEDULED','rpc_accepted_at':iso(now),'due_at':iso(now+seconds),
                'duration_seconds':seconds,'execution_mode':'backend_timer'}

    def get(self,identifier):
        with self.tx() as db:
            row=db.execute('SELECT * FROM cycles WHERE id=?',(identifier,)).fetchone()
            return dict(row) if row else None

    def list_scope(self,farm_id,device_id=None):
        with self.tx() as db:
            rows=db.execute('SELECT * FROM cycles WHERE target LIKE ? ORDER BY rowid DESC LIMIT 100',(str(farm_id)+'/%',)).fetchall()
            result=[]
            for row in rows:
                p=json.loads(row['payload'])
                if device_id and p['device_id']!=str(device_id):continue
                result.append({'cycle_id':row['id'],'status':row['status'],'device_id':p['device_id'],'farm_id':p['farm_id'],
                    'channel_id':p['channel_id'],'due_at':iso(row['due']),'duration_seconds':p['seconds'],
                    'rpc_accepted_at':iso(row['accepted']) if row['accepted'] else None,
                    'initial_action':'on' if p['enabled'] else 'off','reversal_action':'off' if p['enabled'] else 'on',
                    'completed_at':iso(row['completed']) if row['completed'] else None,
                    'message':'Chưa xác minh được lệnh đảo; kiểm tra telemetry và nhật ký.' if row['error'] else None})
            return result[:20]

    def due(self):
        with self.tx() as db:
            # Never replay an ambiguous already-dispatched reversal after crash.
            db.execute("UPDATE cycles SET status='UNKNOWN',error='Interrupted reversal; inspect telemetry; no automatic replay' WHERE status IN ('EXECUTING','STARTING') AND due<?",(time.time()-120,))
            return [dict(r) for r in db.execute("SELECT * FROM cycles WHERE status IN ('SCHEDULED','RECOVERY_OFF') AND due<=? ORDER BY due LIMIT 20",(time.time(),))]

    def claim(self,identifier,token):
        with self.tx() as db:
            return db.execute("UPDATE cycles SET status='EXECUTING',lease_token=? WHERE id=? AND status IN ('SCHEDULED','RECOVERY_OFF') AND due<=?",(token,identifier,time.time())).rowcount==1

    def finish(self,identifier,status,error=None):
        with self.tx() as db:db.execute('UPDATE cycles SET status=?,completed=?,error=? WHERE id=?',(status,time.time(),error,identifier))


def iso(value):return datetime.fromtimestamp(value,timezone.utc).isoformat()


class PumpCycleWorker:
    def __init__(self,path=None):
        self.path=path
        self._store=None
        self._task=None
        self._target_locks: dict[str, asyncio.Lock] = {}
        self._target_seqs: dict[str, int] = {}

    def lock_for(self, target: str) -> asyncio.Lock:
        lock = self._target_locks.get(target)
        if lock is None:
            lock = asyncio.Lock()
            self._target_locks[target] = lock
        return lock

    def next_seq(self, target: str) -> int:
        seq = self._target_seqs.get(target, 0) + 1
        self._target_seqs[target] = seq
        return seq

    @property
    def store(self):
        if self._store is None:
            from app.core.config import get_settings
            self._store=CycleStore(self.path or get_settings().pump_cycle_ledger_path)
        return self._store

    @property
    def running(self):return self._task is not None and not self._task.done()

    async def start(self):
        if not self.running:
            def _init_and_clean():
                store = self.store
                with store.tx() as db:
                    db.execute('DELETE FROM leases WHERE expires <= ?', (time.time() + 120,))
                return store
            await asyncio.to_thread(_init_and_clean)
            self._task=asyncio.create_task(self._loop(),name='approved-pump-cycles')

    async def stop(self):
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task,return_exceptions=True)
            self._task=None

    async def dispatch(self,send,*,device,binding,enabled,duration_minutes,user_id,approval_id,session_id=None):
        seconds=None if duration_minutes is None else float(duration_minutes)*60
        if seconds is not None and (not 1<=seconds<=3600 or not approval_id):raise ValueError('APPROVAL_REQUIRED_FOR_TIMED_CYCLE')
        if seconds is not None and not self.running:raise ValueError('BACKEND_TIMER_UNAVAILABLE')
        target=f'{device.farm_id}/{device.id}/{binding["channel_id"]}'
        inherited=reversal_context.get()
        if inherited:
            row=await asyncio.to_thread(self.store.get,inherited['id'])
            if not row or row['target']!=target or row['status']!='EXECUTING' or row['lease_token']!=inherited['token']:
                raise ValueError('INVALID_CYCLE_GRANT')
            authorized=json.loads(row['payload'])
            if (str(user_id)!=row['user_id'] or enabled!=(not authorized['enabled']) or seconds is not None
                    or binding['fingerprint']!=authorized['binding_hash']):
                raise ValueError('INVALID_CYCLE_GRANT')
            return await send()
        # Untimed operation still supersedes a previously scheduled reversal.
        # Queue strictly FIFO per physical target so consecutive ON -> OFF -> ON commands
        # never overtake or fail with CONTROL_IN_PROGRESS.
        async with self.lock_for(target):
            seq=self.next_seq(target)
            token=await asyncio.to_thread(self.store.acquire,target)
            try:
                payload={'farm_id':str(device.farm_id),'device_id':str(device.id),'channel_id':binding['channel_id'],
                    'binding_hash':binding['fingerprint'],'enabled':enabled,'seconds':seconds,
                    'approval_id':approval_id,'session_id':session_id,'command_seq':seq}
                identifier=await asyncio.to_thread(self.store.prepare,target,user_id,payload,token)
                result=await send()
                result={**result,'command_seq':seq,'acknowledged_at':datetime.now(timezone.utc).isoformat()}
                if seconds is not None:
                    cycle=await asyncio.to_thread(self.store.accepted,identifier,seconds)
                    cycle.update(initial_action='on' if enabled else 'off',reversal_action='off' if enabled else 'on')
                    result={**result,'cycle':cycle}
                return result
            finally:await asyncio.to_thread(self.store.release,target,token)

    async def _loop(self):
        while True:
            try:await self.tick()
            except asyncio.CancelledError:raise
            except Exception:log.exception('Pump cycle worker failed; durable jobs retained')
            await asyncio.sleep(.25)

    async def tick(self):
        rows=await asyncio.to_thread(self.store.due)
        for row in rows:
            try:token=await asyncio.to_thread(self.store.acquire,row['target'])
            except ValueError:continue
            try:
                if not await asyncio.to_thread(self.store.claim,row['id'],token):continue
                if not json.loads(row['payload'])['enabled'] and time.time()-row['due']>30:
                    await asyncio.to_thread(self.store.finish,row['id'],'EXPIRED','Too late to automatically turn ON; new approval required')
                    await self.publish(row,'EXPIRED',None)
                    continue
                context=reversal_context.set({'id':row['id'],'token':token})
                try:
                    result=await asyncio.wait_for(self.execute_reversal(row),60)
                    await asyncio.to_thread(self.store.finish,row['id'],'COMPLETED')
                    await self.publish(row,'COMPLETED',result)
                except asyncio.CancelledError:
                    await asyncio.to_thread(self.store.finish,row['id'],'UNKNOWN','Worker stopped during reversal; inspect telemetry')
                    raise
                except Exception as exc:
                    status='UNKNOWN' if isinstance(exc,TimeoutError) else 'FAILED'
                    await asyncio.to_thread(self.store.finish,row['id'],status,str(getattr(exc,'detail',type(exc).__name__)))
                    await self.publish(row,status,None)
                finally:reversal_context.reset(context)
            finally:await asyncio.to_thread(self.store.release,row['target'],token)

    async def execute_reversal(self,row):
        from sqlalchemy import select
        from app.core.database import get_session_context
        from app.models.user import User
        from app.models.device import Device
        from app.services.device_command_service import DeviceCommandService
        from app.services.pump_control_mapping import control_binding
        from app.schemas.device import PumpControlRequest
        payload=json.loads(row['payload'])
        if not payload.get('approval_id'):raise ValueError('MISSING_CYCLE_APPROVAL')
        async with get_session_context() as db:
            user=(await db.execute(select(User).where(User.id==UUID(row['user_id'])))).scalars().one()
            device=(await db.execute(select(Device).where(Device.id==UUID(payload['device_id'])))).scalars().one()
            binding=control_binding(device,payload['channel_id'])
            if str(device.farm_id)!=payload['farm_id'] or not binding or binding['fingerprint']!=payload['binding_hash']:
                raise ValueError('CONTROL_MAPPING_CHANGED')
            service=DeviceCommandService(db)
            command=PumpControlRequest(enabled=not payload['enabled'],device_id=payload['device_id'],
                channel_id=payload['channel_id'],session_id='cycle-'+row['id'])
            # This second leg is explicitly authorized by the approved timed
            # payload. Fresh service validation may still refuse a later ON.
            response=await service.execute_pump_command(command,current_user=user)
            if response.status=='pending_confirmation':
                command.action_id=response.action_id;command.session_id=response.session_id
                response=await service.execute_pump_command(command,current_user=user)
            if not response.acknowledged:raise ValueError('REVERSAL_NOT_ACKNOWLEDGED')
            return response.model_dump(mode='json',exclude={'action_id'})

    async def publish(self,row,status,result):
        from app.websocket.manager import ws_manager
        payload=json.loads(row['payload'])
        event={'type':'PUMP_CYCLE_STATUS','cycle_id':row['id'],'status':status,'device_id':payload['device_id'],
               'farm_id':payload['farm_id'],'channel_id':payload['channel_id'],
               'requested_pump':int(not payload['enabled']),'observed':False,'result':result,'timestamp':int(time.time()*1000)}
        try:await ws_manager.send_personal(row['user_id'],event)
        except Exception:log.exception('Could not broadcast pump cycle status')


pump_cycle_worker=PumpCycleWorker()
