// Local verification transport: runs current ASGI code without restarting backend.
import http from 'node:http';
import {spawn} from 'node:child_process';
const server=http.createServer(async(req,res)=>{
 res.setHeader('Access-Control-Allow-Origin','*');res.setHeader('Access-Control-Allow-Headers','authorization,content-type');
 if(req.method==='OPTIONS'){res.writeHead(204);res.end();return;}
 if(req.method!=='POST'||req.url!=='/api/v1/chat/stream'){res.writeHead(404);res.end();return;}
 let raw='';for await(const part of req)raw+=part;
 let body;try{body=JSON.parse(raw);}catch{res.writeHead(400);res.end();return;}
 const provider=process.env.VERIFY_PROVIDER==='azure'?'azure':'ollama';
 const allowed=provider==='azure'?['farm.get','database.get_devices']:['knowledge.search','web.search'];
 if(!body.selected_tools?.length||body.selected_tools.some(n=>!allowed.includes(n))){res.writeHead(403);res.end();return;}
 const worker=spawn('docker',['exec','-i','-e','VERIFY_PROVIDER='+provider,'smartfarm-backend','python','-m','scripts.synthesis_asgi_worker'],{stdio:['pipe','pipe','ignore']});
 res.writeHead(200,{'Content-Type':'text/event-stream; charset=utf-8','Cache-Control':'no-cache','X-Verification-Worker':'workspace-asgi'});
 res.flushHeaders();
 worker.stdin.end(JSON.stringify({body,authorization:req.headers.authorization||''}).replace(/[^\x00-\x7F]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0')));
 worker.stdout.on('data',chunk=>res.write(chunk));
 worker.on('close',code=>{if(code)res.write('data: {"error":"VERIFICATION_WORKER_FAILED"}\n\n');res.end();});
 res.on('close',()=>{if(worker.exitCode===null)worker.kill('SIGTERM');});
});
server.listen(3003,'127.0.0.1',()=>console.log('Current workspace ASGI gateway http://127.0.0.1:3003; real '+(process.env.VERIFY_PROVIDER||'ollama')+'/auth/DB; selected read tools only'));
