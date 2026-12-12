import React,{useEffect,useState} from 'react';
import api from '../lib/api';

export default function PumpCycleStatus({farmId,deviceId,cycleId,initialCycle}) {
 const [rows,setRows]=useState(initialCycle?[initialCycle]:[]),[failed,setFailed]=useState(false),[now,setNow]=useState(Date.now());
 useEffect(()=>{
  if(!farmId)return;
  let alive=true,controller=null;
  const load=async()=>{
   controller=new AbortController();
   try {
    const response=await api.get('/devices/pump/cycles',{params:{farm_id:farmId,...(deviceId?{device_id:deviceId}:{})},signal:controller.signal});
    if(alive){setRows(response?.data?.data||[]);setFailed(false);}
   } catch(error){if(alive&&error.code!=='ERR_CANCELED')setFailed(true);}
  };
  load();const poll=setInterval(load,2000),clock=setInterval(()=>setNow(Date.now()),250);
  return ()=>{alive=false;controller?.abort();clearInterval(poll);clearInterval(clock);};
 },[farmId,deviceId]);
 const selected=cycleId?rows.filter(row=>row.cycle_id===cycleId):rows.slice(0,5);
 if(!selected.length&&!failed)return null;
 return <section aria-label="Lịch đảo lệnh bơm" className="my-3 space-y-2 text-sm">
  {failed&&<p>Chưa tải được trạng thái lịch đảo lệnh; chưa xác minh kết quả.</p>}
  {selected.map(row=>{
   const pending=['SCHEDULED','RECOVERY_OFF','STARTING','EXECUTING'].includes(row.status);
   const seconds=Math.max(0,Math.ceil((Date.parse(row.due_at)-now)/1000));
   return <p key={row.cycle_id} data-cycle-status={row.status}>
    {row.initial_action==='on'?'Bật':'Tắt'} → {row.reversal_action==='on'?'Bật':'Tắt'} · Kênh {row.channel_id} · {' '}
    {pending?<span role="timer">{seconds>0?`${seconds} giây`:'Đến hạn, đang chờ kết quả gửi lệnh đảo'}</span>:
      row.status==='COMPLETED'?'Đã gửi lệnh đảo, transport tiếp nhận; xem telemetry để xác minh ON/OFF.':
      row.status==='SUPERSEDED'?'Lịch cũ đã được thay bằng lệnh mới.':'Chưa hoàn tất lệnh đảo; kiểm tra telemetry và nhật ký.'}
   </p>;
  })}
 </section>;
}
