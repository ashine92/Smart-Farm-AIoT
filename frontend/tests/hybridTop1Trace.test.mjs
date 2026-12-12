import test from 'node:test';
import assert from 'node:assert/strict';
import {buildPhaseDisplayTitle,classifyPhaseCategory} from '../src/lib/chatTrace.js';
test('hybrid top1 trace identifies the backend as selector and model as argument extractor',()=>{
 const selected={phase:'decision',action:'call_tool',tool:'farm.get',reason:'HYBRID_RRF_TOP1'};
 assert.match(buildPhaseDisplayTitle(selected),/Backend chọn top-1 HYBRID_RRF: farm.get/);
 assert.equal(classifyPhaseCategory(selected),'lifecycle');
 assert.match(buildPhaseDisplayTitle({phase:'model_request',purpose:'arguments'}),/Điền tham số/);
 assert.match(buildPhaseDisplayTitle({phase:'decision',action:'call_tool',tool:'farm.get'}),/Quyết định mô hình/);
});
