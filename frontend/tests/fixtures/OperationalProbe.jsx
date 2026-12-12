import React,{useState,useEffect} from 'react';
import {createRoot} from 'react-dom/client';
import Form from '../../src/components/ui/DeviceFormModal.jsx';
import '../../src/index.css';
function Probe(){
  const [data,setData]=useState(null),[open,setOpen]=useState(true);
  useEffect(()=>{fetch('/fixture/device').then(response=>response.json()).then(setData);},[]);
  return <><button onClick={()=>setOpen(true)}>Mở lại thiết bị</button>{data&&<Form isOpen={open} onClose={()=>setOpen(false)} initialData={data} farms={[{id:'fixture-farm',name:'Farm simulator'}]} onSave={async value=>{
    const response=await fetch('/fixture/device',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});
    if(!response.ok)throw Error('SIMULATED_SAVE_FAILURE');setData(await response.json());
  }}/>}</>;
}
createRoot(document.getElementById('root')).render(<Probe/>);
