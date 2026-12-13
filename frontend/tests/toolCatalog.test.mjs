import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createToolCatalogLoader} from '../src/lib/toolCatalog.js';
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {promise,resolve};};
const response=data=>({ok:true,json:async()=>({data})});

test('focus/visibility/poll share one pending request; next refresh reads fresh data',async()=>{
 const pending=deferred();let calls=0;
 const loader=createToolCatalogLoader({getSession:()=>({accessToken:'SIMULATED'}),fetchFn:()=>{calls++;return pending.promise;}});
 const a=loader.load(),b=loader.load(),c=loader.load();assert.equal(a,b);assert.equal(b,c);
 await Promise.resolve();assert.equal(calls,1);
 pending.resolve(response([{name:'fixture.read'}]));assert.deepEqual(await a,[{name:'fixture.read'}]);
 await loader.load();assert.equal(calls,2,'Completed responses are not an authorization cache');
});

test('account change aborts old request and late response cannot update new identity',async()=>{
 let token='A';const requests=[];
 const loader=createToolCatalogLoader({getSession:()=>({accessToken:token}),fetchFn:(url,options)=>{const d=deferred();requests.push({...d,options});return d.promise;}});
 const a=loader.load();await Promise.resolve();token='B';const b=loader.load();await Promise.resolve();
 assert.equal(requests[0].options.signal.aborted,true);
 requests[0].resolve(response([{name:'private-A'}]));assert.equal(await a,null);
 requests[1].resolve(response([{name:'private-B'}]));assert.deepEqual(await b,[{name:'private-B'}]);
 assert.equal(requests[1].options.headers.Authorization,'Bearer B');
});

test('unmount cancellation and logout discard late response; 503 never becomes empty success or auto-retry',async()=>{
 const d=deferred();let session={accessToken:'SIMULATED'};
 const loader=createToolCatalogLoader({getSession:()=>session,fetchFn:()=>d.promise});
 const pending=loader.load();await Promise.resolve();loader.cancel();d.resolve(response([{name:'late'}]));assert.equal(await pending,null);
 session=null;assert.equal(await loader.load(),null);
 let calls=0;
 const failing=createToolCatalogLoader({getSession:()=>({accessToken:'SIMULATED'}),fetchFn:async()=>{calls++;return {ok:false,status:503};}});
 await assert.rejects(failing.load(),error=>error.status===503);assert.equal(calls,1);
 await assert.rejects(failing.load());assert.equal(calls,2,'A later explicit refresh is allowed');
});
