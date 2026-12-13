"""Read-only AG01 prerequisites. Does not invoke any agent, judge or tool."""
import asyncio
import importlib.metadata
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx


async def main():
    from app.core.config import get_settings
    from app.core.evaluation_clients import load_pricing
    settings = get_settings()
    paths = {
        'guide': Path('/docs/ragas-agent65-guide.md'),
        'pipeline': Path('/app/app/agent_benchmark'),
        'scenario_dataset': Path('/app/data/agent_benchmark/scenarios65.json'),
        'scenario_description': Path('/docs/ragas-agent65-scenarios.md'),
    }
    report = {
        'case_ids': ['AG01'], 'status': 'BLOCKED_BEFORE_CAPTURE',
        'checked_at': datetime.now(timezone.utc).isoformat(),
        'paths': {k: {'path': str(p), 'exists': p.exists()} for k, p in paths.items()},
        'backend_config': {'default_llm_provider': settings.default_llm_provider,
                           'ollama_model': settings.ollama_model},
        'ragas_version': importlib.metadata.version('ragas'),
        'judge_config': {'provider': settings.ragas_judge_provider,
                         'model': settings.ragas_judge_model,
                         'deployment': settings.ragas_azure_deployment,
                         'endpoint_configured': bool(settings.ragas_azure_endpoint),
                         'credential_configured': bool(settings.ragas_azure_api_key or settings.azure_openai_api_key),
                         'application_judge_enabled': settings.ragas_judge_enabled},
        'live_rpc': False, 'capture_attempted': False, 'judge_attempted': False,
        'inference_requests_this_check': 0,
        'query_bound': None, 'response': None, 'actual_tool_calls': None,
        'reference_tool_calls': None, 'reference_topics': None, 'reference_goal': None,
        'metrics': {m: {'status': 'BLOCKED', 'score': None, 'reason': 'Missing AG65 pipeline/guide/dataset; capture not started'}
                    for m in ('Topic Adherence', 'Tool Call Accuracy', 'Tool Call F1', 'Agent Goal Accuracy')},
        'errors': [], 'blockers': [],
        'agent_error': None, 'data_or_tool_error': None, 'judge_error': None,
        'error_classification': 'benchmark_prerequisites_missing',
        'model_response_identity': 'Not verified by inference: no agent capture performed',
        'judge_response_identity': 'Not verified by inference: no judge called',
        'accounting': {'api_cost_usd_this_check': 0, 'usage': None,
                       'reason': 'No agent, tool or judge inference requests made; only Ollama tag inventory read'},
    }
    for name in ('guide', 'pipeline', 'scenario_dataset'):
        if not paths[name].exists():
            report['blockers'].append({'category': 'missing_file_or_module', 'item': str(paths[name])})
    if report['blockers']:
        report['blockers'].append({'category': 'profile_and_reference_not_prepared',
            'item': 'No AG01 binding/review/freeze performed because canonical guide, schema, allowlist and dataset are absent'})
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(settings.ollama_host.rstrip('/') + '/api/tags')
            response.raise_for_status()
        model = next((m for m in response.json()['models'] if m.get('name') == 'qwen2.5:7b'), None)
        report['installed_model'] = {k: model.get(k) for k in ('name', 'digest', 'details')} if model else None
    except Exception as exc:
        report['errors'].append({'stage': 'ollama_inventory', 'type': type(exc).__name__})
    try:
        pricing = load_pricing(settings, 'judge', settings.ragas_azure_deployment)
        report['pricing'] = {k: pricing.get(k) for k in ('verification', 'model', 'version', 'input_per_million', 'output_per_million', 'cached_discount_applied')}
    except Exception as exc:
        report['errors'].append({'stage': 'pricing', 'type': type(exc).__name__})
    target = Path(__file__).with_name('preflight.json')
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    asyncio.run(main())
