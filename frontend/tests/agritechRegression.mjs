// Run browsers serially so the UI audit does not compete for machine memory.
import {spawnSync} from 'node:child_process';
import {mkdirSync,writeFileSync,readFileSync,existsSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
const report=fileURLToPath(new URL('../../backend/reports/agritech-ui/',import.meta.url));
mkdirSync(report,{recursive:true});
const checks=[
 ['pages','agritechPages.e2e.mjs',{}],
 ['dark','agritechPages.e2e.mjs',{UI_THEME:'dark',UI_CASES:'login,dashboard,chat,notifications,mcp'}],
 ['reading','chatReading.e2e.mjs',{}],
 ['irrigation','irrigationAnalysis.e2e.mjs',{}],
 ['focus','chatFocus.e2e.mjs',{}],
 ['lifecycle','chatLifecycle.e2e.mjs',{}],
];
const selected=process.env.UI_CHECKS?.split(',');
const results=selected&&existsSync(`${report}/regression.json`)?JSON.parse(readFileSync(`${report}/regression.json`,'utf8')):[];
for(const [name,file,env] of checks.filter(check=>!selected||selected.includes(check[0]))){
 const start=Date.now();
 const result=spawnSync(process.execPath,[fileURLToPath(new URL(file,import.meta.url))],{
  env:{...process.env,TEST_BASE_URL:process.env.TEST_BASE_URL||'http://127.0.0.1:3001',UI_THEME:'light',UI_CASES:'',UI_WIDTHS:'1440,390',...env},
  encoding:'utf8',maxBuffer:8*1024*1024,timeout:480000,
 });
 writeFileSync(`${report}/${name}.log`,(result.stdout||'')+(result.stderr||'')+(result.error?.message||''));
 const entry={name,exit_code:result.status,duration_ms:Date.now()-start,passed:result.status===0};
 const index=results.findIndex(item=>item.name===name);
 if(index<0)results.push(entry);else results[index]=entry;
 writeFileSync(`${report}/regression.json`,JSON.stringify(results,null,2));
 console.log(`${result.status===0?'PASS':'FAIL'} ${name} (${Math.round((Date.now()-start)/1000)}s)`);
}
if(results.some(item=>!item.passed))process.exitCode=1;
