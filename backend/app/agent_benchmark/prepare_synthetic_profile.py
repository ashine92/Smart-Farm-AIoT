"""Bind the exploratory read-only suite without copying credentials or scores."""
from __future__ import annotations

import json
from pathlib import Path

from .dataset import read, validate, write_json


def prepare(dataset_path: Path, reviewed_profile_paths: list[Path], output: Path):
    if output.exists():
        raise FileExistsError(output)
    dataset=validate(read(dataset_path))
    bindings={}
    for path in reviewed_profile_paths:
        profile=read(path)
        bindings.update({k:v for k,v in profile.get('bindings',{}).items() if v is not None})
    bindings.update(area_m2=1000,flow_m3_h=2.0,plot_a='MD2_ZONE_01',zone_a='MD2_ZONE_01',
                    analysis_date='2026-12-13')
    for stem in ('farm_missing_area','farm_missing_flow','farm_missing_both'):
        bindings[stem]=bindings['farm_a']
        bindings[stem+'_name']=bindings['farm_a_name']
    cases={c['case_id']:{'available':True,
        'condition_evidence':'Exploratory synthetic input; read-only tool output stays real. Runtime target/data validity evaluated from capture.',
        'token_env':'AGENT_BENCH_TOKEN','before_probes':[],'outcome_probes':[]} for c in dataset['cases']}
    profile={'api_base':'http://127.0.0.1:8000/api/v1','ollama_base':'http://ollama:11434',
        'model':'qwen2.5:7b','bindings':bindings,'cases':cases,
        'user_authorization_record':'User chat instruction 2026-12-13: replace live control with read-only and use fixed simulated area/flow; user will review results after run',
        'reference_review_status':'EXPLORATORY_SYNTHETIC_UNREVIEWED'}
    write_json(output,profile)
    return profile


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--dataset',type=Path,required=True);p.add_argument('--profile',type=Path,action='append',required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();prepare(a.dataset,a.profile,a.out)
