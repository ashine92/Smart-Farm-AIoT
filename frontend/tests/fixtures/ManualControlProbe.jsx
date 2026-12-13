import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import Card from '../../src/components/ChatInteractionCard.jsx';
import '../../src/index.css';
window.submissions=[];
function Probe(){
 const [busy,setBusy]=useState(false);
 return <Card busy={busy} interaction={{tool_name:'device.control',kind:'approval',title:'Xác nhận bật DATA',status:'PENDING',action_id:'simulator-action',farm_name:'Nông trại Dứa HCM',device_name:'DATA',channel_id:'pump',pump_action:'on',timed_control_configured:false,warnings:['Chưa có số đo độ ẩm đất tin cậy; cần kiểm tra thực địa.']}}
 onSubmit={(interaction,action,payload)=>{window.submissions.push({action,payload});setBusy(true);}}/>;
}
createRoot(document.getElementById('root')).render(<Probe/>);
