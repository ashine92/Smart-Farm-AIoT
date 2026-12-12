import test from 'node:test';
import assert from 'node:assert/strict';
import {isRecoveredEvidenceAnswer,isErrorStatus} from '../src/lib/chatTrace.js';
test('final recovered answer removes the global failure banner but keeps the original tool failure',()=>{
 const failure={phase:'execution',tool:'web.search',status:'error'};
 for(const [reason,status] of [['ANSWER','success'],['ANSWER_PARTIAL','partial']]){
  const message={trace:[failure,{phase:'response',stop_reason:reason,status,acquisition_stop:'REPEATED_FAILED_CALL'}]};
  assert.equal(isRecoveredEvidenceAnswer(message),true);
  assert.equal(isErrorStatus(failure),true);
  assert.equal(isRecoveredEvidenceAnswer({...message,isProcessing:true}),false);
 }
 assert.equal(isRecoveredEvidenceAnswer({trace:[failure]}),false);
 assert.equal(isRecoveredEvidenceAnswer({trace:[failure,{phase:'response',stop_reason:'ANSWER_PARTIAL',status:'partial',acquisition_stop:'DUPLICATE_CALL'}]}),true);
 assert.equal(isRecoveredEvidenceAnswer({trace:[failure,{phase:'response',stop_reason:'ANSWER_PARTIAL',status:'partial',acquisition_stop:'SERVICE_ERROR',answer_from_evidence:true}]}),true);
 assert.equal(isRecoveredEvidenceAnswer({trace:[{phase:'timeout'},{phase:'response',stop_reason:'ANSWER',status:'success',acquisition_stop:'TIMEOUT',answer_from_evidence:true}]}),true);
 assert.equal(isRecoveredEvidenceAnswer({trace:[{phase:'response',stop_reason:'TIMEOUT',status:'error',acquisition_stop:'TIMEOUT'}]}),false);
 assert.equal(isRecoveredEvidenceAnswer({trace:[{phase:'response',stop_reason:'POLICY_BLOCKED',status:'error',acquisition_stop:'REPEATED_FAILED_CALL'}]}),false);
 assert.equal(isRecoveredEvidenceAnswer({requestId:'current',trace:[{phase:'response',request_id:'other',stop_reason:'ANSWER',status:'success',acquisition_stop:'REPEATED_FAILED_CALL'}]}),false);
});
