"""Replay the stored bad generation through validation; optionally run local Qwen.
No retrieval, DB writes, Azure, or hardware. Sources come from the matching trace.
"""
import asyncio,json
from pathlib import Path
from types import SimpleNamespace as NS
from app.agents.knowledge_synthesis import collect_candidates,_render_summary_details,synthesize_knowledge
from app.core.config import get_settings

QUESTION='Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?'

async def main():
    root=Path('reports/question-echo');before=json.loads((root/'before.json').read_text(encoding='utf-8'))[0]
    data=next(t['output_data'] for t in before['trace'] if t.get('phase')=='execution' and t.get('tool')=='knowledge.search')
    trace=[]
    turn=NS(state=NS(original=QUESTION,observations=[{'id':'e1','tool':'knowledge.search','is_error':False}],
        remaining=75,model_calls=0,reason='ANSWER',trace=trace),evidence_store={'e1':data},results=[],requested_parts={'r1':QUESTION},
        cfg=lambda k,d:getattr(get_settings(),k,d),goal_status=lambda:{'all_parts_satisfied':True},
        trace=lambda phase,**kw:trace.append({'phase':phase,**kw}),charge_elapsed=lambda s:None,
        active_duration_ms=0,stop=asyncio.Event(),events=asyncio.Queue())
    candidates=collect_candidates(turn);details={}
    bad=json.dumps({'r1':{'statements':[{'text':QUESTION,'source_index':1}]}})
    text,citations,_,missing=_render_summary_details(bad,candidates,turn.requested_parts,details)
    replay={'query':QUESTION,'before':before['content'],'after':text,'citations':citations,'missing_parts':list(missing),
        'validation':details,'stop_reason':'SYNTHESIS_PARTIAL'}
    assert QUESTION not in text and citations==[] and missing
    (root/'replay.json').write_text(json.dumps(replay,ensure_ascii=False,indent=2),encoding='utf-8')
    from semantic_kernel import Kernel
    from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
    settings=get_settings();kernel=Kernel();service=OllamaChatCompletion(ai_model_id=settings.ollama_model,host=settings.ollama_host,service_id='ollama');kernel.add_service(service)
    async def complete(history,options,**kw):
        turn.state.model_calls+=1
        return await service.get_chat_message_content(chat_history=history,settings=options,kernel=kernel)
    turn.complete_model_decision=complete
    await synthesize_knowledge(turn)
    (root/'local-qwen.json').write_text(json.dumps({'query':QUESTION,'response':turn.knowledge_summary,
        'citations':turn.knowledge_summary_citations,'stop_reason':turn.state.reason,'trace':trace,
        'scope':'Local Qwen synthesis from saved source snapshots; no fresh retrieval or DB writes'},ensure_ascii=False,indent=2),encoding='utf-8')
    assert QUESTION not in turn.knowledge_summary
    print(json.dumps({'echo_rejected':True,'model_calls':turn.state.model_calls,'stop_reason':turn.state.reason},ensure_ascii=False))

if __name__=='__main__':asyncio.run(main())
