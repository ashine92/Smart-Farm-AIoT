from scripts.benchmark_qwen_chat_latency import stats,summarize,timing_trace


def test_timing_report_excludes_business_data_and_unexpected_provider_fields():
    event = {'phase':'execution', 'tool':'farm.list', 'duration_ms':13,
             'output_data':{'private':'farm record'}, 'arguments':{'token':'secret'},
             'provider_metrics':{'eval_count':19, 'debug':'private'}}
    assert timing_trace([event]) == [{'phase':'execution', 'tool':'farm.list',
        'duration_ms':13, 'provider_metrics':{'eval_count':19}}]


def test_latency_percentiles_use_nearest_rank_and_keep_maximum():
    result=stats(list(range(1,11)))
    assert result=={'n':10,'min':1,'p50':5.5,'p90':9,'p95':10,'max':10,'mean':5.5}
    assert stats([None,0,2])['n']==2
    assert stats([]) is None


def test_decision_total_includes_model_when_trace_separates_postprocessing():
    result=summarize([{'iteration':1,'correct_result':True,'total_s':3,'trace':[
        {'phase':'decision','latency_ms':2,'total_decision_ms':2002}]}])
    assert result['decision_s']['p50']==2.002


def test_unmeasured_renderer_completion_is_not_a_zero_duration_model_decision():
    result = summarize([{"iteration": 1, "correct_result": True, "total_s": 2,
                         "model_calls": [], "trace": [
                             {"phase": "decision", "latency_ms": 1200},
                             {"phase": "decision", "reason": "GOAL_SATISFIED_STRUCTURED_RENDERER"},
                         ]}])
    assert result["decision_s"]["n"] == 1
    assert result["decision_s"]["min"] == 1.2


def test_failed_requests_and_unknown_ttft_are_not_reported_as_fast_successes():
    records=[{'iteration':1,'correct_result':False,'stop_reason':'TIMEOUT','total_s':4,'model_calls':[],'trace':[]},
             {'iteration':2,'correct_result':True,'stop_reason':'ANSWER','total_s':20,'first_answer_s':19,
              'model_calls':[{'completed':True,'latency_ms':15000,'ttft_ms':None}],
              'trace':[{'phase':'decision','latency_ms':15010}]}]
    result=summarize(records)
    assert result['correct_results']==1 and result['pre_model_timeouts']==1
    assert result['successful_total_s']['min']==20 and result['warm_successful_total_s']['n']==1
    assert result['model_ttft_s'] is None
    assert result['decision_s']['max']==15.01


def test_incomplete_model_calls_are_explicit_and_excluded_from_completion_percentiles():
    result=summarize([{'iteration':1,'correct_result':False,'stop_reason':'TIMEOUT','total_s':150,
                      'model_calls':[{'completed':False,'latency_ms':150000,'ttft_ms':2000}],'trace':[]}])
    assert result['incomplete_model_calls']==1 and result['model_call_s'] is None
    assert result['model_ttft_s']['max']==2
