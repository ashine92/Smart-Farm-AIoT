"""Read-only replay of a stored RAG result through the real local synthesizer.

Does not create messages, retrieve documents, call tools, or use a paid provider.
Run with --run-model to request local Ollama generation; otherwise inspect only.
"""
import argparse
import asyncio
import json
import logging
import re
from types import SimpleNamespace as NS

import httpx
from sqlalchemy import select


async def main(run_model):
    from app.core.config import get_settings
    from app.core.database import get_session_context
    from app.models.chat_history import ChatMessage
    from app.agents.knowledge_synthesis import collect_candidates, synthesize_knowledge
    logging.getLogger('sqlalchemy.engine').setLevel(logging.WARNING)
    settings = get_settings()
    async with get_session_context() as db:
        messages = (await db.execute(select(ChatMessage).where(ChatMessage.role == 'assistant')
                    .order_by(ChatMessage.created_at.desc()).limit(100))).scalars().all()
        selected = None
        for message in messages:
            steps = message.trace_data if isinstance(message.trace_data,list) else []
            rag = [step for step in steps if step.get('phase') == 'execution'
                   and step.get('tool') == 'knowledge.search'
                   and isinstance(step.get('output_data'),dict)
                   and step['output_data'].get('documents')]
            if rag:
                selected = message, steps, rag
                break
        if selected is None:
            raise RuntimeError('NO_STORED_RAG_RESULT')
        message, steps, rag = selected
        query = (await db.execute(select(ChatMessage.content).where(
            ChatMessage.session_id == message.session_id, ChatMessage.role == 'user',
            ChatMessage.created_at <= message.created_at).order_by(ChatMessage.created_at.desc()).limit(1))).scalar_one()
    evidence = {f'e{i}':step['output_data'] for i,step in enumerate(rag,1)}
    observations = [{'id':key,'tool':'knowledge.search','is_error':False} for key in evidence]
    clauses = [part.strip(' .') for part in re.split(r'\n+|;|\s+(?:gồm|và|rồi|sau đó|and|then)\s+', query, flags=re.I)
               if part.strip(' .')]
    parts = next((step['requested_parts'] for step in steps
                  if isinstance(step.get('requested_parts'),dict)),
                 {f'r{i}':part for i,part in enumerate(clauses,1)})
    trace = []
    prior_model_calls = sum(step.get('phase') == 'model' for step in steps)
    turn = NS(state=NS(original=query, observations=observations, remaining=240,
                        model_calls=prior_model_calls, reason='SYNTHESIS_PENDING', trace=trace),
              evidence_store=evidence, results=[], requested_parts=parts,
              cfg=lambda key,default:getattr(settings,key,default),
              goal_status=lambda:{'all_parts_satisfied':False},
              trace=lambda phase,**fields:trace.append({'phase':phase,**fields}),
              charge_elapsed=lambda seconds:None, active_duration_ms=0,
              stop=asyncio.Event(),events=asyncio.Queue())
    candidates = collect_candidates(turn)
    result = {'query':query,'source_count':len(candidates),'requested_parts':parts,
              'prior_model_calls':prior_model_calls,
              'sources':[{'title':c.title,'content':c.snippet} for c in candidates],
              'previous_answer':message.content,
              'previous_synthesis':[step for step in steps if step.get('phase') in
                  {'synthesis','synthesis_repair','synthesis_coverage','synthesis_fallback'}]}
    if run_model:
        generated = []
        async def complete(history, config, purpose):
            turn.state.model_calls += 1
            async with httpx.AsyncClient(timeout=180) as client:
                response = await client.post(settings.ollama_host.rstrip('/')+'/api/chat',json={
                    'model':settings.ollama_model, 'stream':False,'format':config.format,
                    'messages':[{'role':str(getattr(m.role,'value',m.role)), 'content':m.content} for m in history.messages],
                    'options':config.options})
                response.raise_for_status()
                content = response.json()['message']['content']
                generated.append({'purpose':purpose,'content':content})
                return NS(content=content)
        turn.complete_model_decision = complete
        await synthesize_knowledge(turn)
        result.update(answer=turn.knowledge_summary, outcome=turn.knowledge_synthesis_outcome,
                      citations=turn.knowledge_summary_citations, trace=trace,
                      model_calls=turn.state.model_calls,generated=generated)
    print(json.dumps(result,ensure_ascii=False,default=str))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-model', action='store_true')
    asyncio.run(main(parser.parse_args().run_model))
