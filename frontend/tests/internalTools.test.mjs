import test from 'node:test';
import assert from 'node:assert/strict';
import {internalToolNames} from '../src/lib/toolCatalog.js';
test('bulk Internal selection uses the full authorized catalog, excludes all external providers and replaces previous choices',()=>{
 const tools=[{name:'farm.get',source_type:'INTERNAL'},{name:'device.control',source_type:'INTERNAL'},
 {name:'third.party',source_type:'EXTERNAL'},{name:'legacy.remote',source_type:'INTERNAL',server_id:'third-party'},
 {name:'gdrive-list_files',source_type:'INTERNAL'},{name:'notion-search',source_type:'EXTERNAL'},
 {name:'farm.get',source_type:'INTERNAL'}];
 assert.deepEqual(internalToolNames(tools),['farm.get','device.control']);
 assert.deepEqual(internalToolNames([]),[]);
});
