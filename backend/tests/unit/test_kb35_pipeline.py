"""No model/API calls: verify pilot boundaries and reference-free generation."""
import json
from types import SimpleNamespace as NS

import pytest

from scripts.ragas_kb35 import check_model, eligible, generation_payload, load_case, manifest, parser, save


def test_model_parameter_is_explicit_and_out_of_dataset_cases_are_rejected():
    args = parser().parse_args(['--model','qwen2.5:7b','--run-dir','reports/new-7b'])
    assert args.model=='qwen2.5:7b' and args.case_id=='KB01'
    with pytest.raises(SystemExit):
        parser().parse_args(['--run-dir','reports/no-model'])
    with pytest.raises(SystemExit):
        parser().parse_args(['--model','qwen2.5:7b','--run-dir','reports/new','--case-id','KB36'])


def test_generation_uses_selected_model_and_only_query_and_actual_contexts():
    payload = generation_payload('qwen2.5:7b','User question',
        [{'source':'Internal source','content':'Actual retrieved chunk'}],num_ctx=8192,num_predict=512)
    assert payload['model']=='qwen2.5:7b'
    user = json.loads(payload['messages'][1]['content'])
    assert user=={'query':'User question','sources':[{'source_index':1,'title':'Internal source','content':'Actual retrieved chunk'}]}
    assert 'reference_answer' not in json.dumps(payload)
    with pytest.raises(ValueError,match='MODEL_MISMATCH'):
        check_model('qwen2.5:7b','qwen2.5:1.5b')
    check_model('qwen2.5:7b','qwen2.5:7b')


def test_preflight_model_cannot_be_silently_changed_in_capture(tmp_path):
    save(tmp_path/'preflight.json',{'model_requested':'qwen2.5:1.5b','case_ids':['KB01']})
    with pytest.raises(ValueError,match='Run/model/case mismatch'):
        manifest(NS(run_dir=tmp_path,model='qwen2.5:7b',case_id='KB01'))


def test_only_one_dataset_case_is_selected(tmp_path):
    path = tmp_path/'dataset.json'
    save(path,{'cases':[{'case_id':'KB01','query':'Selected'}, {'case_id':'KB02','query':'Not selected'}]})
    _,selected = load_case(path,'KB01')
    assert selected['query']=='Selected'
    assert load_case(path,'KB02')[1]['query']=='Not selected'
    with pytest.raises(ValueError,match='KB01-KB35'):
        load_case(path,'KB36')


def test_continuation_batch_is_exactly_kb02_to_kb35():
    from scripts.ragas_kb35_batch import CASES
    assert CASES==tuple(f'KB{i:02}' for i in range(2,36))
    assert 'KB01' not in CASES and len(CASES)==34


def test_batch_summary_preserves_real_zero_and_excludes_missing_scores(tmp_path):
    from scripts.ragas_kb35_batch import CASES, aggregate
    save(tmp_path/'run.json',{'model':'qwen2.5:7b'})
    for cid in CASES:
        (tmp_path/cid).mkdir()
    save(tmp_path/'KB02'/'state.json',{'status':'SCORED'})
    save(tmp_path/'KB02'/'scores.json',{'metrics':{
        m:{'status':'SCORED','score':0.0} for m in ('CP','CR','F','RR')},
        'accounting':{'cost_from_actual_usage_usd':0.001,'unreconciled_reserved_usd':0}})
    save(tmp_path/'KB03'/'state.json',{'status':'PARTIAL_OR_ERROR'})
    save(tmp_path/'KB03'/'scores.json',{'metrics':{
        m:{'status':'ERROR','score':None,'reason':'timeout'} for m in ('CP','CR','F','RR')}})
    result=aggregate(tmp_path)
    assert len(result['cases'])==34
    assert result['summary']['finished']==2 and result['summary']['fully_scored']==1
    assert result['summary']['CP']=={'scored_count':1,'mean':0.0}
    assert result['summary']['cost_from_actual_usage_usd']==0.001
    assert result['cases'][1]['metrics']['CP']['score'] is None


def test_database_completed_enum_value_and_visibility_are_enforced():
    row=NS(is_active=True,is_superseded=False,approval_status='APPROVED',
           publication_status='PUBLISHED',embedding_status='completed')
    assert eligible(row)
    row.publication_status='DRAFT'
    assert not eligible(row)
