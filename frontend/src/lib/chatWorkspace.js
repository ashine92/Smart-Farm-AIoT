// Per-tab drafts only. Server history remains authoritative; no executable
// pending action, credential, tool result or stream request is persisted here.
const PREFIX='smartfarm.chat.v1:';
const DB='smartfarm-chat-drafts';
export function workspaceKey(claims){
  return typeof claims?.sub==='string'&&Number.isFinite(claims.session_exp)
    ? `${PREFIX}${claims.sub}:${claims.session_exp}` : null;
}
export function tabWorkspaceKey(claims,storage=globalThis.sessionStorage){
  const owner=workspaceKey(claims);if(!owner)return null;
  try{
    let tab=storage.getItem('smartfarm.chat-tab');
    if(!tab){tab=crypto.randomUUID();storage.setItem('smartfarm.chat-tab',tab);}
    return owner+':'+tab;
  }catch{return null;}
}
export function readWorkspace(key,storage=globalThis.sessionStorage){
  if(!key)return null;
  try{
    const value=JSON.parse(storage.getItem(key));if(value?.version!==1)return null;
    const safeList=list=>Array.isArray(list)?list.filter(v=>typeof v==='string').slice(0,200):[];
    const drafts=Object.fromEntries(Object.entries(value.drafts||{}).slice(-10).map(([id,draft])=>[id,{
      input:typeof draft?.input==='string'?draft.input:'',selectedTools:safeList(draft?.selectedTools),selectedDocIds:safeList(draft?.selectedDocIds),
    }]));
    return {version:1,sessionId:typeof value.sessionId==='string'?value.sessionId:null,drafts,inFlight:value.inFlight===true};
  }catch{return null;}
}
export function saveWorkspace(key,value,storage=globalThis.sessionStorage){
  if(!key)return;
  const previous=readWorkspace(key,storage)||{};
  const draftId=value.sessionId||'new';
  const drafts={...(previous.drafts||{}),[draftId]:{
    input:String(value.input||''),selectedTools:value.selectedTools||[],selectedDocIds:value.selectedDocIds||[],
  }};
  const entries=Object.entries(drafts);while(entries.length>10)entries.shift();
  storage.setItem(key,JSON.stringify({version:1,sessionId:value.sessionId||null,drafts:Object.fromEntries(entries),
    inFlight:!!value.inFlight,updatedAt:Date.now()}));
}
export function draftFor(key,sessionId,storage=globalThis.sessionStorage){
  return readWorkspace(key,storage)?.drafts?.[sessionId||'new']||{};
}
export function clearChatWorkspaces(storage=globalThis.sessionStorage){
  if(!storage)return;
  for(let i=storage.length-1;i>=0;i--){const key=storage.key(i);if(key?.startsWith(PREFIX)){
    storage.removeItem(key);void attachmentTransaction('readwrite',store=>{
      const cursor=store.openCursor();cursor.onsuccess=()=>{const row=cursor.result;if(row){if(String(row.key).startsWith(key+'/'))row.delete();row.continue();}};
    }).catch(()=>{});
  }}
}
async function attachmentTransaction(mode,run){
  if(typeof indexedDB==='undefined')return null;
  const db=await new Promise((resolve,reject)=>{
    const request=indexedDB.open(DB,1);
    request.onupgradeneeded=()=>request.result.createObjectStore('attachments');
    request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error);
  });
  try{return await new Promise((resolve,reject)=>{
    const transaction=db.transaction('attachments',mode);let result;
    const store=transaction.objectStore('attachments');
    if(mode==='readwrite'){
      const cursor=store.openCursor();cursor.onsuccess=()=>{const row=cursor.result;if(row){if(Date.now()-row.value.savedAt>=3*60*60*1000)row.delete();row.continue();}};
    }
    const request=run(store);
    if(request&&'result'in request)request.onsuccess=()=>{result=request.result;};
    transaction.oncomplete=()=>resolve(result);transaction.onerror=()=>reject(transaction.error);transaction.onabort=()=>reject(transaction.error);
  });}finally{db.close();}
}
export function attachmentKey(workspace,sessionId){return workspace?workspace+'/'+(sessionId||'new'):null;}
export async function loadDraftImage(key){
  if(!key)return null;
  const row=await attachmentTransaction('readonly',store=>store.get(key));
  return row&&Date.now()-row.savedAt<3*60*60*1000?row.file:null;
}
export async function saveDraftImage(key,file){
  if(!key)return;
  if(file?.size>20*1024*1024)throw new Error('Ảnh quá lớn để lưu khôi phục trong trình duyệt.');
  return attachmentTransaction('readwrite',store=>file?store.put({file,savedAt:Date.now()},key):store.delete(key));
}
export const imageDataUrl=file=>new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=()=>reject(reader.error);reader.readAsDataURL(file);});

export function installPageLifecycle(target=window,doc=document,storage=sessionStorage){
  const record=event=>{
    try{const key='smartfarm.page-lifecycle';const events=JSON.parse(storage.getItem(key)||'[]');
      events.push({event,at:Date.now(),visibility:doc.visibilityState,discarded:!!doc.wasDiscarded,
        navigation:target.performance?.getEntriesByType('navigation')?.[0]?.type||'unknown'});
      storage.setItem(key,JSON.stringify(events.slice(-12)));
    }catch{/* Storage diagnostics must never break navigation. */}
  };
  const listeners=[[target,'pageshow'],[target,'pagehide'],[doc,'visibilitychange'],[doc,'freeze'],[doc,'resume']];
  const bindings=listeners.map(([node,event])=>{const fn=()=>record(event);node.addEventListener(event,fn);return()=>node.removeEventListener(event,fn);});
  record('document-start');return {record,dispose:()=>bindings.forEach(remove=>remove())};
}
