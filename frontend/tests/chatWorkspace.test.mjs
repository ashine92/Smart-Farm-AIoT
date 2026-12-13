import {test} from 'node:test';
import assert from 'node:assert/strict';
import {workspaceKey,tabWorkspaceKey,saveWorkspace,readWorkspace,draftFor,clearChatWorkspaces,installPageLifecycle} from '../src/lib/chatWorkspace.js';
class Storage {
 values=new Map();get length(){return this.values.size;}key(i){return [...this.values.keys()][i];}
 getItem(k){return this.values.get(k)||null;}setItem(k,v){this.values.set(k,String(v));}removeItem(k){this.values.delete(k);}
}
test('workspace is scoped to user/login, per tab, and only keeps drafts/pointer, never executable state',()=>{
 const storage=new Storage(),a=workspaceKey({sub:'A',session_exp:123}),b=workspaceKey({sub:'B',session_exp:123});
 saveWorkspace(a,{sessionId:'session-a',input:'Bản nháp A',selectedTools:['fixture.read'],inFlight:true,approval_token:'SECRET',messages:['PRIVATE TOOL RESULT']},storage);
 assert.equal(readWorkspace(a,storage).sessionId,'session-a');assert.equal(draftFor(a,'session-a',storage).input,'Bản nháp A');
 assert.equal(readWorkspace(b,storage),null);assert.equal(readWorkspace(workspaceKey({sub:'A',session_exp:124}),storage),null);
 assert.equal(readWorkspace(a,new Storage()),null);
 assert.doesNotMatch(storage.getItem(a),/SECRET|PRIVATE TOOL RESULT|approval_token/);
 assert.equal(readWorkspace(a,storage).inFlight,true);
});
test('changing sessions preserves each composer without mixing selection',()=>{
 const s=new Storage(),key=workspaceKey({sub:'A',session_exp:123});
 saveWorkspace(key,{sessionId:'A',input:'draft A',selectedTools:['tool.A']},s);
 saveWorkspace(key,{sessionId:'B',input:'draft B',selectedTools:['tool.B']},s);
 assert.equal(draftFor(key,'A',s).input,'draft A');assert.deepEqual(draftFor(key,'B',s).selectedTools,['tool.B']);
 s.setItem('other-preference','keep');clearChatWorkspaces(s);assert.equal(readWorkspace(key,s),null);assert.equal(s.getItem('other-preference'),'keep');
});
test('ordinary tabs have separate attachment/workspace namespaces that survive reload',()=>{
 const a=new Storage(),b=new Storage(),claims={sub:'A',session_exp:123};
 const key=tabWorkspaceKey(claims,a);assert.equal(tabWorkspaceKey(claims,a),key);assert.notEqual(tabWorkspaceKey(claims,b),key);
});
test('corrupt storage is safe, fields are validated, and quota failure is disclosed to caller',()=>{
 const s=new Storage(),key=workspaceKey({sub:'A',session_exp:123});s.setItem(key,'broken');assert.equal(readWorkspace(key,s),null);
 s.setItem(key,JSON.stringify({version:1,sessionId:7,drafts:{new:{input:{fake:'text'},selectedTools:[7,'real']}},inFlight:'true'}));
 const restored=readWorkspace(key,s);assert.equal(restored.sessionId,null);assert.equal(restored.drafts.new.input,'');assert.deepEqual(restored.drafts.new.selectedTools,['real']);assert.equal(restored.inFlight,false);
 assert.throws(()=>saveWorkspace(key,{input:'kept in React'}, {getItem:()=>null,setItem:()=>{throw new Error('quota');}}),/quota/);
});
test('visibility/freeze diagnostics record lifecycle without navigation or replay',()=>{
 const s=new Storage(),target=new EventTarget(),doc=new EventTarget();
 target.performance={getEntriesByType:()=>[{type:'reload'}]};doc.visibilityState='hidden';doc.wasDiscarded=true;
 const lifecycle=installPageLifecycle(target,doc,s);
 doc.dispatchEvent(new Event('visibilitychange'));doc.dispatchEvent(new Event('freeze'));target.dispatchEvent(new Event('pagehide'));
 let rows=JSON.parse(s.getItem('smartfarm.page-lifecycle'));assert.equal(rows[0].navigation,'reload');assert.equal(rows[0].discarded,true);assert.equal(rows.at(-1).event,'pagehide');
 lifecycle.record('vite-full-reload');lifecycle.dispose();doc.dispatchEvent(new Event('freeze'));
 rows=JSON.parse(s.getItem('smartfarm.page-lifecycle'));assert.equal(rows.at(-1).event,'vite-full-reload');
});
