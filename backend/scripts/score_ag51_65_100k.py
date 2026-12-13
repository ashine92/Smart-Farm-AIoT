"""Score only TA/AGA on immutable saved captures. Never invoke the agent."""
import asyncio
from pathlib import Path
from app.agent_benchmark.dataset import read, checked_manifest, write_json, digest
from app.agent_benchmark.scoring import score, checked_capture
from app.core.config import get_settings
from app.core.evaluation_budget import BudgetLedger

ROOT=Path('storage/agent65/ag41-65-qwen25-7b-20261213/run-40k-backoff-01')
TAG='ta-aga-100k'
IDS=['AG51','AG65']

async def main():
    folder=ROOT/'scores'/TAG
    if folder.exists():
        raise ValueError('Refuse duplicate scoring attempt')
    manifest=checked_manifest(ROOT/'frozen.json')
    before={c:digest(checked_capture(ROOT/c/'capture.json',manifest)) for c in IDS}
    settings=get_settings().model_copy(update={'ragas_judge_enabled':True,
        'ragas_judge_input_token_cap':100000,'ragas_judge_429_retries':3})
    ledger=BudgetLedger(settings.ragas_ledger_path)
    snapshot=ledger.snapshot()
    write_json(ROOT/(TAG+'-selection.json'),{'case_ids':IDS,'metrics':['TA','AGA'],
        'new_agent_requests':0,'input_token_cap':100000,'capture_hashes':before,
        'budget_before':snapshot})
    await score(manifest,ROOT,settings,IDS,TAG,metric_names=['TA','AGA'])
    assert before=={c:digest(checked_capture(ROOT/c/'capture.json',manifest)) for c in IDS}
    write_json(folder/'verification.json',{'new_agent_requests':0,'captures_unchanged':True,
        'budget_after':ledger.snapshot()})
    print({c:read(folder/(c+'.json'))['metrics'] for c in IDS},flush=True)

asyncio.run(main())
