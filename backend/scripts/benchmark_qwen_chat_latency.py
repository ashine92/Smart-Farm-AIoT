"""Ten sequential authenticated HTTP chat requests, real DB/catalog/Qwen.

Run inside the existing backend container. No credentials or farm records are
written to artifacts. Only sessions created by this script are cleaned up.
"""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import statistics
import time
import xml.etree.ElementTree as ET
from uuid import uuid4

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_context, engine
from app.core.security import create_access_token
import app.models
from app.models.user import User
from app.models.chat_history import ChatMessage, ChatSession

QUERY=os.getenv("BENCHMARK_QUERY","Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.")
EXPECTED_TOOL=os.getenv("BENCHMARK_TOOL","farm.list")
REPORTS=Path(__file__).resolve().parents[1]/"reports"

def timing_trace(events):
    """Persist timing/counters, never business records, arbitrary arguments or credentials."""
    allowed = {
        'phase', 'request_id', 'event_id', 'model_call_id', 'tool_call_id', 'tool',
        'rag_phase', 'remaining_ms', 'error_type',
        'status', 'step', 'duration_ms', 'latency_ms', 'offset_ms', 'ttft_ms',
        'tool_attempts', 'discoveries', 'query_count', 'prompt_tokens',
        'user_payload_bytes', 'system_bytes', 'completed', 'stop_reason',
        'section_bytes', 'grammar_bytes', 'purpose', 'reason_code', 'source_indices_by_part', 'generated_chars',
        'retrieval_method', 'semantic_fallback', 'catalog_latency_ms', 'search_latency_ms',
        'started_offset_ms', 'total_decision_ms', 'first_token_monotonic_ns',
    }
    metrics = {'load_duration','prompt_eval_duration','eval_duration','total_duration',
               'prompt_eval_count','eval_count'}
    output = []
    for event in events:
        row = {key: value for key, value in event.items() if key in allowed}
        if 'provider_metrics' in event:
            row['provider_metrics'] = {key: value for key,value in event['provider_metrics'].items()
                                       if key in metrics and type(value) in (int, float)}
        if 'http_offsets_ms' in event:
            row['http_offsets_ms'] = {key:value for key,value in event['http_offsets_ms'].items()
                                      if key in ('connect_start_ms','connect_end_ms','sent_ms','headers_ms')
                                      and type(value) in (int,float)}
        output.append(row)
    return output


def stats(values):
    values=sorted(v for v in values if v is not None)
    if not values:
        return None
    return {"n":len(values),"min":round(values[0],3),"p50":round(statistics.median(values),3),
            "p90":round(values[max(0,math.ceil(.90*len(values))-1)],3),
            "p95":round(values[max(0,math.ceil(.95*len(values))-1)],3),
            "max":round(values[-1],3),"mean":round(statistics.mean(values),3)}


def summarize(records):
    model=[m for r in records for m in r.get("model_calls",[])]
    successful=[r for r in records if r.get("correct_result")]
    return {"attempts":len(records),"correct_results":len(successful),
            "pre_model_timeouts":sum(r.get('stop_reason')=='TIMEOUT' and not r.get('model_calls') for r in records),
            "incomplete_model_calls":sum(not m.get('completed') for m in model),
            "request_total_s":stats([r.get("total_s") for r in records]),
            "successful_total_s":stats([r["total_s"] for r in successful]),
            "warm_successful_total_s":stats([r["total_s"] for r in successful if r["iteration"]>1]),
            "model_call_s":stats([m["latency_ms"]/1000 for m in model if m.get("completed")]),
            "decision_s":stats([t.get("total_decision_ms", t["latency_ms"])/1000 for r in records for t in r.get("trace",[])
                                if t.get("phase")=="decision" and isinstance(t.get("latency_ms"),(int,float))
                                and not isinstance(t["latency_ms"],bool)]),
            "model_ttft_s":stats([m["ttft_ms"]/1000 for m in model if m.get("ttft_ms") is not None]),
            "warm_model_ttft_s":stats([m['ttft_ms']/1000 for r in records if r['iteration']>1 for m in r.get('model_calls',[]) if m.get('ttft_ms') is not None]),
            "request_first_model_token_s":stats([r.get("first_model_token_s") for r in records]),
            "user_visible_answer_s":stats([r.get("first_answer_s") for r in records])}


def build_recommendation():
    baseline=json.loads((REPORTS/'qwen_latency_10_runs.json').read_text(encoding='utf-8'))
    validation=json.loads((REPORTS/'qwen_latency_validation_3_runs.json').read_text(encoding='utf-8'))
    for data,name in ((baseline,'qwen_latency_10_runs.json'),(validation,'qwen_latency_validation_3_runs.json')):
        data['summary']=summarize(data['runs'])
        (REPORTS/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    selected_s=math.ceil(baseline['summary']['decision_s']['max']*1.25/10)*10
    turn_s=math.ceil(baseline['summary']['successful_total_s']['max']*1.25/30)*30
    settings=get_settings()
    recommendation={
        'query':QUERY,'date':'2026-12-07','scope':baseline['scope'],
        'subject_resolution':baseline['subject_resolution'],'role':baseline['subject_role'],
        'configuration_before_test':{'selection_s':45,'turn_s':120,'retrieval_s':4},
        'diagnostic_limits':baseline['effective_limits'],
        'baseline_summary':baseline['summary'],'validation_summary':validation['summary'],
        'recommendation':{'QWEN_TOOL_SELECTION_TIMEOUT':selected_s,'QWEN_TURN_TIMEOUT':turn_s,
                          'QWEN_RETRIEVAL_TIMEOUT':10,'TOOL_SEARCH_EMBEDDING_TIMEOUT':3,'QWEN_DECISION_STREAMING':True},
        'formula':{'selection':'ceil(max completed decision * 1.25 / 10) * 10',
                   'turn':'ceil(max successful whole request * 1.25 / 30) * 30',
                   'retrieval':'10 seconds, separately bounded and revalidated; baseline had one pre-model timeout with a 4-second bound'},
        'effective_after_validation':{'selection_s':settings.qwen_tool_selection_timeout,'turn_s':settings.qwen_turn_timeout,
                                     'retrieval_s':settings.qwen_retrieval_timeout,'streaming_decisions':settings.qwen_decision_streaming},
        'baseline_rows':[{'iteration':r['iteration'],'ttft_model_s':[round(m['ttft_ms']/1000,3) if m.get('ttft_ms') is not None else None for m in r['model_calls']],
                          'decision_s':[round(t['latency_ms']/1000,3) for t in r['trace'] if t.get('phase')=='decision'],
                          'request_first_model_token_s':r.get('first_model_token_s'),'total_s':r['total_s'],
                          'stop_reason':r.get('stop_reason'),'correct_result':r['correct_result'],
                          'displayed_unique_farms':r.get('unique_displayed_farm_count')} for r in baseline['runs']],
        'validation_rows':[{'iteration':r['iteration'],'total_s':r['total_s'],'correct_result':r['correct_result'],
                            'ttft_model_s':[round(m['ttft_ms']/1000,3) for m in r['model_calls'] if m.get('ttft_ms') is not None]}
                           for r in validation['runs']],
        'first_request_provider_timings':[{'load_s':round(m['provider_metrics'].get('load_duration',0)/1e9,3),
                                          'prefill_s':round(m['provider_metrics'].get('prompt_eval_duration',0)/1e9,3),
                                          'prompt_tokens':m['provider_metrics'].get('prompt_eval_count')}
                                         for m in baseline['runs'][0]['model_calls']],
        'observed_retrieval_methods':sorted({t.get('retrieval_method','unknown') for r in baseline['runs']+validation['runs'] for t in r['trace'] if t.get('phase')=='retrieval'}),
        'observed_embedding_fallbacks':sorted({t.get('semantic_fallback_reason','none') for r in baseline['runs']+validation['runs'] for t in r['trace'] if t.get('phase')=='retrieval'}),
        'safety':{'hardware_actuated':False,'approval_submitted':False,
                  'all_created_sessions_cleaned':all(r.get('diagnostic_session_cleaned') for r in baseline['runs']+validation['runs'])},
        'limits':[
            '13 sequential requests are a local empirical sample, not a guaranteed production maximum or a reliable tail-latency SLA.',
            'The first request was after backend restart with the model already resident on CPU; no forced model unload was performed.',
            'First-token metrics describe internal model JSON; the user sees a complete validated answer later. SSE progress is not TTFT.',
            'The failed baseline request had no model call; its trace predates stage-specific timeout telemetry, so catalog versus hybrid retrieval cannot be distinguished retroactively.',
            'Retrieval methods and BM25 fallback reasons are preserved in raw trace files; embedding waiting remains at 3 seconds.',
        ],
    }
    test_report=REPORTS/'qwen_latency_tests.xml'
    if test_report.exists():
        root=ET.parse(test_report).getroot()
        suites=root.findall('testsuite') or [root]
        recommendation['regression_tests']={key:sum(int(s.get(key,'0')) for s in suites) for key in ('tests','failures','errors','skipped')}
    target=REPORTS/'qwen_latency_recommendation.json'
    target.write_text(json.dumps(recommendation,ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(target),flush=True)
    print(json.dumps({'baseline':baseline['summary'],'validation':validation['summary'],'recommended':recommendation['recommendation']}),flush=True)


async def find_subject():
    async with get_session_context() as db:
        user=(await db.execute(select(User).join(ChatSession,ChatSession.user_id==User.id)
            .join(ChatMessage,ChatMessage.session_id==ChatSession.id)
            .where(ChatMessage.role=="user",ChatMessage.content==QUERY,User.is_active.is_(True))
            .order_by(ChatMessage.created_at.desc()).limit(1))).scalars().first()
        source="most_recent_owner_of_exact_query"
        if user is None:
            user=(await db.execute(select(User).where(User.role=="ADMIN",User.is_active.is_(True)).limit(1))).scalars().first()
            source="diagnostic_admin_fallback_not_asserted_current_ui_user"
        if user is None:
            raise RuntimeError("No active diagnostic subject")
        return user.id,str(user.role),user.farm_id,source


async def one_request(client,headers,index,farm_id):
    # A fresh, explicitly named diagnostic session keeps history constant.
    created=await client.post('/api/v1/chat/sessions',headers=headers,json={"title":f"[Qwen latency benchmark] {index:02d}"})
    created.raise_for_status()
    sid=created.json()['data']['id']
    record={"iteration":index,"model_calls":[],"trace":[],"citations":[],"correct_result":False}
    started_ns=time.monotonic_ns()
    started=started_ns/1_000_000_000
    chunks=[]
    try:
        body={"session_id":sid,"request_id":str(uuid4()),"content":QUERY}
        if farm_id:
            body['farm_id']=str(farm_id)
        async with client.stream('POST','/api/v1/chat/stream',headers=headers,json=body) as response:
            record['http_status']=response.status_code
            response.raise_for_status()
            event_data=[]
            async for line in response.aiter_lines():
                if line.startswith('data:'):
                    event_data.append(line[5:].lstrip())
                elif not line and event_data:
                    encoded='\n'.join(event_data)
                    event_data=[]
                    if encoded=='[DONE]':
                        record['done_event']=True
                        continue
                    data=json.loads(encoded)
                    elapsed=time.monotonic()-started
                    record.setdefault('first_sse_s',round(elapsed,6))
                    if data.get('interaction'):
                        record['unexpected_interaction']=data['interaction'].get('kind')
                        # Never approve any action during a read-only benchmark.
                    if data.get('error'):
                        record['server_error']=True
                    if isinstance(data.get('citations'), list):
                        record['citations']=data['citations']
                    if isinstance(data.get('trace_event'),dict):
                        record['trace'].append(data['trace_event'])
                    content=data.get('content')
                    if not isinstance(content,str) or not content:
                        continue
                    marker_content=content.strip()
                    if marker_content.startswith('[AGENT_TRACE]') and marker_content.endswith('[/AGENT_TRACE]'):
                        record['trace']=json.loads(marker_content[len('[AGENT_TRACE]'):-len('[/AGENT_TRACE]')])
                    elif marker_content.startswith('[AGENT_CITATIONS]') and marker_content.endswith('[/AGENT_CITATIONS]'):
                        record['citations']=json.loads(marker_content[len('[AGENT_CITATIONS]'):-len('[/AGENT_CITATIONS]')])
                    elif not marker_content.startswith('[AGENT_') and not marker_content.startswith('[CHAT_'):
                        record.setdefault('first_answer_s',round(elapsed,6))
                        chunks.append(content)
        record['total_s']=round(time.monotonic()-started,6)
        record['model_calls']=[t for t in record['trace'] if t.get('phase')=='model']
        response_trace=next((t for t in reversed(record['trace']) if t.get('phase')=='response'),{})
        record['stop_reason']=response_trace.get('stop_reason')
        validations=[t for t in record['trace'] if t.get('phase')=='validation' and t.get('status')=='accepted']
        record['tool_calls']=[{"tool":t.get('tool'),"arguments":t.get('arguments')} for t in validations]
        answer=''.join(chunks)
        record['answer_sha256']=hashlib.sha256(answer.encode()).hexdigest()
        record['displayed_farm_count']=answer.count('ID:')
        ids=[line.strip()[3:].strip() for line in answer.splitlines() if line.strip().startswith('ID:')]
        record['unique_displayed_farm_count']=len(set(ids))
        record['duplicate_farm_rows']=len(ids)!=len(set(ids))
        record['correct_result']=(EXPECTED_TOOL=='farm.list' and record['stop_reason']=='ANSWER' and record.get('done_event') is True
            and any(t.get('tool')=='farm.list' and t.get('arguments',{}).get('limit')==10 for t in validations)
            and record['displayed_farm_count']<=10 and not record['duplicate_farm_rows'] and not record.get('unexpected_interaction'))
        if EXPECTED_TOOL!='farm.list':
            record['correct_result']=None  # Coverage/citation correctness requires evidence review.
            # Knowledge receipts contain approved source excerpts only. Keep
            # the fields required to compare citations after session cleanup.
            record['knowledge_results']=[
                {'tool_call_id':t.get('tool_call_id'),
                 'data':{key:(t.get('output_data') or {}).get(key)
                         for key in ('status','documents','evidence','retrieval_metadata')},
                 'references':(t.get('provenance') or {}).get('references',[])}
                for t in record['trace'] if t.get('phase')=='execution'
                and t.get('tool')=='knowledge.search' and isinstance(t.get('output_data'),dict)]
            record['completion_decisions']=[
                {key:t.get(key) for key in ('action','coverage','reason','stop_reason')}
                for t in record['trace'] if t.get('phase')=='decision' and t.get('action')=='answer']
            record['expected_tool_executed']=any(t.get('tool')==EXPECTED_TOOL for t in validations)
            record['completed_with_evidence']=record['stop_reason']=='ANSWER' and bool(record.get('done_event')) and any(
                t.get('phase')=='evidence' and t.get('tool')==EXPECTED_TOOL and t.get('status')=='success'
                for t in record['trace'])
            record['answer_for_evidence_review']=answer
        # Both client and server run in the same Linux container and share
        # CLOCK_MONOTONIC; include context/prompt preparation in request TTFT.
        if record['model_calls']:
            first=record['model_calls'][0]
            if first.get('first_token_monotonic_ns') is not None:
                record['first_model_token_s']=round((first['first_token_monotonic_ns']-started_ns)/1_000_000_000,6)
                record['first_model_token_origin']='shared_container_CLOCK_MONOTONIC; actual first generated token'
    except Exception as exc:
        record['error_type']=type(exc).__name__
        record['total_s']=round(time.monotonic()-started,6)
    finally:
        if EXPECTED_TOOL == 'knowledge.search' and record.get('done_event'):
            try:
                restored = await client.get(f'/api/v1/chat/sessions/{sid}', headers=headers)
                messages = (restored.json().get('data') or {}).get('messages', []) if restored.status_code == 200 else []
                saved = next((m for m in reversed(messages) if m.get('role') == 'assistant'), {})
                record['history_citations_match'] = bool(saved) and saved.get('citations') == record.get('citations')
            except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                record['history_citations_match'] = False
        # Delete only the session whose ID this function just created.
        try:
            cleanup=await client.delete(f'/api/v1/chat/sessions/{sid}',headers=headers)
            record['diagnostic_session_cleaned']=cleanup.status_code==204
        except httpx.HTTPError as error:
            record['diagnostic_session_cleaned']=False
            record['cleanup_error_type']=type(error).__name__
    # No farm names/content/credentials are necessary for a timing report.
    record['trace']=timing_trace(record['trace'])
    record['model_calls']=timing_trace(record['model_calls'])
    for call in record.get('tool_calls', []):
        args=call.get('arguments') or {}
        call['arguments']={key:args[key] for key in ('limit', 'offset') if type(args.get(key)) is int}
    return record


async def main(count,output):
    settings=get_settings()
    uid,role,farm_id,source=await find_subject()
    report={"query":QUERY,"started_at":datetime.now(timezone.utc).isoformat(),
            "scope":"authenticated HTTP/SSE + real backend + PostgreSQL + full catalog + real Qwen; no fixture handlers",
            "subject_role":role,"subject_resolution":source,
            "effective_limits":{"selection_s":settings.qwen_tool_selection_timeout,"turn_s":settings.qwen_turn_timeout,
                "streaming_decisions":settings.qwen_decision_streaming,"retrieval_s":settings.qwen_retrieval_timeout},
            "runs":[],"ttft_definition":"Server monotonic time from model request to first nonempty generated content. SSE progress is not TTFT."}
    target=REPORTS/output
    timeout=httpx.Timeout(connect=10,read=settings.qwen_turn_timeout+60,write=30,pool=10)
    async with httpx.AsyncClient(base_url='http://127.0.0.1:8000',timeout=timeout) as client:
        for attempt in range(120):
            try:
                if (await client.get('/health',timeout=2)).status_code==200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(.5)
        else:
            raise RuntimeError('Backend did not become healthy within 60 seconds')
        # Readiness is measured outside the three user requests. It never
        # changes query deadlines or counts an unavailable catalog as a fast RAG result.
        ready_started=time.monotonic()
        auth={"Authorization":"Bearer "+create_access_token({"sub":str(uid),"role":role})}
        for attempt in range(12):
            try:
                ready=await client.get('/api/v1/chat/tools',headers=auth,timeout=15)
                if ready.status_code==200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(2)
        else:
            raise RuntimeError("Tool catalog not ready; no benchmark query submitted")
        report["catalog_readiness_s"]=round(time.monotonic()-ready_started,6)
        async with httpx.AsyncClient(timeout=5) as ollama:
            ps=(await ollama.get(settings.ollama_host.rstrip('/')+'/api/ps')).json()
            report['model_residency_before_run']=[{k:m.get(k) for k in ('name','size','size_vram','context_length')} for m in ps.get('models',[])]
        for index in range(1,count+1):
            token=create_access_token({"sub":str(uid),"role":role})
            run=await one_request(client,{"Authorization":"Bearer "+token},index,farm_id)
            report['runs'].append(run)
            report['summary']=summarize(report['runs'])
            target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print(json.dumps({"run":index,"total_s":run.get('total_s'),"answer_s":run.get('first_answer_s'),
                "ttft_s":[round(m['ttft_ms']/1000,3) if m.get('ttft_ms') is not None else None for m in run['model_calls']],
                "model_s":[round(m['latency_ms']/1000,3) for m in run['model_calls']],
                "stop":run.get('stop_reason'),"correct":run['correct_result'],"error":run.get('error_type')}),flush=True)
    await engine.dispose()
    print(str(target),flush=True)


if __name__=='__main__':
    logging.disable(logging.WARNING)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count',type=int,default=10)
    parser.add_argument('--output',default='qwen_latency_10_runs.json')
    parser.add_argument('--summarize',action='store_true',help='Recompute statistics and recommendation without sending requests')
    args=parser.parse_args()
    if not 1<=args.count<=20 or Path(args.output).name!=args.output:
        raise SystemExit('count must be 1..20; output must be a filename')
    if args.summarize:
        build_recommendation()
    else:
        asyncio.run(main(args.count,args.output))
