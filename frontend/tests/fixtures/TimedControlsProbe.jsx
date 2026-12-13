import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import {RoleToolsInspector} from '../../src/components/ExecutionContextPanel.jsx';
import {internalToolNames} from '../../src/lib/toolCatalog.js';
import Card from '../../src/components/ChatInteractionCard.jsx';
import PumpCycleStatus from '../../src/components/PumpCycleStatus.jsx';
import '../../src/index.css';
const farm='00000000-0000-4000-8000-000000000001';
const tools=[{name:'farm.get',source_type:'INTERNAL'},{name:'device.control',source_type:'INTERNAL'},
 {name:'external.lookup',source_type:'EXTERNAL'},{name:'legacy.remote',source_type:'INTERNAL',server_id:'external-server'}];
function Probe(){
 const [selected,setSelected]=useState(['external.lookup']),[busy,setBusy]=useState(false);
 const [interaction,setInteraction]=useState({kind:'approval',action_id:'simulator-initial',status:'PENDING',title:'Xác nhận chu kỳ bơm simulator',
   tool_name:'device.control',pump_action:'on',farm_id:farm,farm_name:'SIMULATOR, không bơm thật',device_name:'Trạm giả lập',channel_id:'pump',duration_minutes:5/60,backend_timed_control:true});
 return <main className="mx-auto max-w-4xl p-4">
  <RoleToolsInspector availableTools={tools} selectedTools={selected} onSelectInternalTools={()=>setSelected(internalToolNames(tools))}/>
  <output aria-label="Công cụ đã chọn">{JSON.stringify(selected)}</output>
  <Card key={interaction.action_id} interaction={interaction} busy={busy} onSubmit={async (item,action,payload)=>{
    if(busy)return;setBusy(true);
    try {
      if(action==='preview')setInteraction({...item,action_id:'simulator-revised-'+Date.now(),pump_action:payload.pump_action,duration_minutes:payload.duration_seconds/60});
      else if(action==='confirm'){
        const response=await fetch('/fixture/cycle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:item.pump_action==='on',seconds:item.duration_minutes*60})});
        const data=await response.json();setInteraction({...item,status:'EXECUTED',cycle:data.cycle,rpc_accepted_at:data.cycle.rpc_accepted_at});
      }
    } finally {setBusy(false);}
  }}/>
  <PumpCycleStatus farmId={farm}/>
 </main>;
}
createRoot(document.getElementById('root')).render(<Probe/>);
