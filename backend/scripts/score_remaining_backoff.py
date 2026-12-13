"""Score only saved remaining-case captures skipped by the legacy circuit."""
import asyncio
from pathlib import Path
from app.agent_benchmark.dataset import read,checked_manifest,write_json
from app.agent_benchmark.scoring import score
from app.core.config import get_settings

ROOT=Path('storage/agent65/ag41-65-qwen25-7b-20261213/run-40k-backoff-01')

async def main():
    data=read(ROOT/'results.json')
    if any(r['status'] in ('NOT_RUN','CAPTURING','SCORING') for r in data['cases']):raise ValueError('Capture batch still running')
    ids=[r['case_id'] for r in data['cases'] if r.get('capture_status')=='CAPTURED' and
         any('circuit open' in v.get('reason','') for v in r['metrics'].values())]
    if (ROOT/'scores/judge-backoff').exists():raise ValueError('Refuse repeated score attempt')
    write_json(ROOT/'judge-backoff-selection.json',{'case_ids':ids,'new_agent_requests':0})
    if ids:
        s=get_settings().model_copy(update={'ragas_judge_enabled':True,'ragas_judge_input_token_cap':40000,'ragas_judge_429_retries':3})
        await score(checked_manifest(ROOT/'frozen.json'),ROOT,s,ids,'judge-backoff')
    print({'scored_saved_captures':ids},flush=True)

asyncio.run(main())
