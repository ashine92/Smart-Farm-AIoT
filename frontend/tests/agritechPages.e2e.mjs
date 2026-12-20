import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||'playwright');
const report=process.env.UI_REPORT_DIR ? new URL(process.env.UI_REPORT_DIR) : new URL('../../backend/reports/agritech-ui/',import.meta.url);
await mkdir(report,{recursive:true});
const farm={id:'a1111111-1111-4111-8111-111111111111',name:'SIMULATED · Nông trại kiểm thử giao diện',area:1200,location:'Dữ liệu mô phỏng',latitude:10.8,longitude:106.7,timezone:'Asia/Ho_Chi_Minh'};
const project={id:'b1111111-1111-4111-8111-111111111111',name:'SIMULATED · Tri thức canh tác',description:'Fixture giao diện, không phải dữ liệu sản xuất',domain:'agriculture',documents:[],document_count:0};
const user={id:'c1111111-1111-4111-8111-111111111111',username:'simulated_farmer',full_name:'SIMULATED · Người dùng kiểm thử',role:'FARMER',is_active:true};
const cases=[
 ['landing','/','public'],['login','/login','public'],['reset','/reset-password?token=SIMULATED','public'],['traceability','/traceability?batch=SIMULATED','public'],
 ['dashboard','/app/dashboard'],['devices','/app/dashboard?tab=devices'],['chat','/app/chat'],
 ['vietgap','/app/cultivation-records'],['reports','/app/cultivation-records?tab=reports'],
 ['users','/app/resources?tab=users'],['staff','/app/resources?tab=staff'],['farms','/app/resources?tab=farms'],
 ['knowledge','/app/knowledge'],['project',`/app/knowledge/${project.id}`],['review','/app/review-queue','AGRICULTURAL_EXPERT'],
 ['notifications','/app/notifications'],['email','/app/notifications?tab=email'],
 ['docs','/app/docs'],['evaluation','/app/docs?tab=evaluation'],['observability','/app/docs?tab=observability'],
 ['mcp','/app/mcp-workspace'],['google-drive','/app/mcp-connect/google-drive'],['notion','/app/mcp-connect/notion'],
];
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_PATH});
const results=[];
const theme=process.env.UI_THEME||'light';
const selected=process.env.UI_CASES ? process.env.UI_CASES.split(',').filter(Boolean) : null;
try{
 for(const width of (process.env.UI_WIDTHS||'1440,390').split(',').map(Number)){
  for(const [name,path,role='ADMIN'] of cases.filter(item=>!selected||selected.includes(item[0]))){
   const context=await browser.newContext({viewport:{width,height:1000},reducedMotion:'reduce',colorScheme:theme});
   const page=await context.newPage();const errors=[];let blockedWrites=0;
   await page.routeWebSocket('**/*',socket=>socket.close());
   page.on('pageerror',e=>errors.push(e.message));
   await page.addInitScript(({role,farm,theme})=>{
    localStorage.setItem('theme',theme);localStorage.setItem('chat_sidebar_open','false');
    if(role!=='public'){
     const exp=Math.floor(Date.now()/1000)+10800;
     localStorage.setItem('accessToken',`test.${btoa(JSON.stringify({type:'access',exp,session_exp:exp}))}.test`);
     localStorage.setItem('userRole',role);localStorage.setItem('username','SIMULATED');localStorage.setItem('farmId',farm.id);
    }
   },{role,farm,theme});
   await page.route('https://**/*',route=>route.abort());
   await page.route('**/api/**',async route=>{
    const req=route.request();const p=new URL(req.url()).pathname.replace(/\/$/,'');let data={};
    if(!['GET','HEAD'].includes(req.method())){blockedWrites++;await route.fulfill({status:403,json:{detail:'SIMULATED: tác vụ ghi bị cách ly trong kiểm thử UI'}});return;}
    if(p.endsWith('/farms'))data={data:[farm],total:1};
    else if(p.endsWith('/available-farmers')||p.endsWith('/users'))data={data:[user],total:1};
    else if(p.endsWith('/devices'))data={data:[],total:0};
    else if(p.endsWith('/knowledge/projects'))data=[project];
    else if(p.endsWith(`/knowledge/projects/${project.id}`))data=project;
    else if(p.endsWith('/knowledge/review-queue'))data=[];
    else if(p.endsWith('/notifications'))data=[];
    else if(p.endsWith('/unread-count'))data={unread_count:0};
    else if(p.includes('/chat/sessions'))data={data:[]};
    else if(p.endsWith('/chat/actions'))data={interactions:[]};
    else if(p.endsWith('/chat/tools'))data={data:[]};
    else if(p.endsWith('/llm/status'))data={provider:'ollama',model:'SIMULATED UI',available_providers:[]};
    else if(p.endsWith('/auth/google-config'))data={enabled:false};
    else if(p.endsWith('/reports/catalog')||p.endsWith('/reports/schedules'))data=[];
    else if(p.includes('/vietgap/'))data={rows:[],forms:[],overall_compliance:null};
    else if(p.endsWith('/mcp/servers')||p.endsWith('/mcp/tools')||p.endsWith('/mcp/executions'))data={items:[],total:0};
    else if(p.endsWith('/mcp/google-drive/tools'))data=[];
    else if(p.includes('/mcp/'))data={data:{connected:false}};
    else if(p.includes('/batches/'))data={batch_code:'SIMULATED',product_name:'SIMULATED · Dứa MD2',variety:'MD2',simulated:true,timeline:[],disclaimer:'Dữ liệu kiểm thử giao diện, không phải hồ sơ sản xuất.',published_at:'2026-12-09T10:00:00Z'};
    await route.fulfill({json:data});
   });
   await page.goto((process.env.TEST_BASE_URL||'http://localhost:3001')+path,{waitUntil:'networkidle'});
   await page.waitForTimeout(450);
   assert.equal(await page.locator('.agri-public,.agri-workspace').count(),1,`${name}: shared theme`);
   if(name==='login'){
    await page.getByRole('button',{name:'Forgot password?',exact:true}).click();
    const dialog=page.getByRole('dialog',{name:'Khôi phục mật khẩu'});
    await dialog.waitFor();
    await page.waitForTimeout(350);
    const contrast=await dialog.evaluate(el=>({background:getComputedStyle(el).backgroundColor,text:getComputedStyle(el).color}));
    assert.notEqual(contrast.background,contrast.text);
    await page.screenshot({path:fileURLToPath(new URL(`login-recovery-${width}-${theme}.png`,report))});
    await page.getByRole('button',{name:'Đóng khôi phục mật khẩu'}).click();
    await dialog.waitFor({state:'hidden'});
    await page.getByRole('button',{name:'Sign up',exact:true}).click();
    await page.getByPlaceholder('Họ và tên').waitFor();
    await page.waitForTimeout(350);
    await page.screenshot({path:fileURLToPath(new URL(`login-register-${width}-${theme}.png`,report))});
    await page.getByRole('button',{name:'Sign in',exact:true}).click();
   }
   const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);
   const contentOverflow=await page.locator('.agri-content').evaluateAll(nodes=>nodes.some(el=>el.scrollWidth>el.clientWidth+1));
   if(role!=='public'){
    assert.equal(await page.locator('.agri-sidebar').getAttribute('aria-hidden'),width<1024?'true':'false');
    if(name==='dashboard'){
     const menu=page.getByRole('button',{name:width<1024?'Mở hoặc đóng menu':'Mở rộng hoặc thu gọn menu'});
     await menu.focus();await page.keyboard.press('Enter');
     await page.waitForTimeout(350);
     assert.equal(await page.locator('.agri-sidebar').getAttribute('data-expanded'),'true');
     if(width<1024){
      await page.getByRole('button',{name:'Đóng menu',exact:true}).click();
      await page.waitForFunction(()=>document.querySelector('.agri-sidebar').getBoundingClientRect().right<=1);
     }
     else await menu.click();
    }
    if(name==='chat'){
     await page.locator('textarea').fill('SIMULATED · Giữ bản nháp khi đổi menu');
     await page.getByRole('button',{name:width<1024?'Mở hoặc đóng menu':'Mở rộng hoặc thu gọn menu'}).click();
     assert.equal(await page.locator('textarea').inputValue(),'SIMULATED · Giữ bản nháp khi đổi menu');
     if(width<1024){
      await page.locator('.agri-sidebar a').first().click();
      await page.waitForFunction(()=>document.querySelector('.agri-sidebar').getBoundingClientRect().right<=1);
     }
    }
   }
   await page.screenshot({path:fileURLToPath(new URL(`${name}-${width}${theme==='dark'?'-dark':''}.png`,report)),fullPage:role==='public'&&name!=='landing'});
   results.push({name,width,theme,overflow,contentOverflow,errors,blockedWrites,fixture:'SIMULATED'});
   await context.close();
  }
 }
}finally{await browser.close();await writeFile(new URL(`pages-${theme}${selected?'-subset':''}.json`,report),JSON.stringify(results,null,2));}
console.log(JSON.stringify(results));
assert.ok(results.length>0,'Phải thực sự mở ít nhất một trang để kiểm chứng');
assert.deepEqual(results.filter(r=>r.errors.length||r.overflow||r.contentOverflow),[]);
