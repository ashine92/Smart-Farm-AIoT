"""DS65 sequential review helper: init copy, apply one approved case, verify. Never touches the source."""
import copy, hashlib, json, os, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

SRC = Path('data/decision_support65_v2_4.json')
OUT = Path('data/decision_support65.reviewed.v1.json')
PROG = Path('data/decision_support65.review-progress.json')
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
now = lambda: datetime.now(timezone.utc).isoformat()


def atomic_write(path: Path, content):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + '.', suffix='.tmp')
    data = content if isinstance(content, bytes) else content.encode('utf-8')
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    os.replace(tmp, path)


def verify(src, out, reviewed_changed):
    assert len(out['cases']) == 65 and len({c['case_id'] for c in out['cases']}) == 65
    assert [c['case_id'] for c in out['cases']] == [c['case_id'] for c in src['cases']]
    assert {k: v for k, v in out.items() if k != 'cases'} == {k: v for k, v in src.items() if k != 'cases'}
    for a, b in zip(src['cases'], out['cases']):
        if a['case_id'] not in reviewed_changed:
            assert a == b, f"unapproved change in {a['case_id']}"


def init():
    if OUT.exists() or PROG.exists():
        sys.exit(f'refusing to overwrite {OUT} / {PROG}')
    atomic_write(OUT, SRC.read_bytes())
    assert sha(OUT) == sha(SRC)
    ids = [c['case_id'] for c in json.loads(SRC.read_text(encoding='utf-8'))['cases']]
    prog = {'source': str(SRC).replace('\\', '/'), 'source_sha256': sha(SRC), 'result': str(OUT).replace('\\', '/'),
            'result_sha256': sha(OUT), 'order': ids, 'approved_changed': [], 'kept_unchanged': [], 'next_case': ids[0],
            'log': [{'at': now(), 'event': 'init', 'note': 'result = byte copy of source'}]}
    atomic_write(PROG, json.dumps(prog, ensure_ascii=False, indent=1) + '\n')
    print('init', prog['source_sha256'], prog['result_sha256'])


def check():
    prog = json.loads(PROG.read_text(encoding='utf-8'))
    if sha(SRC) != prog['source_sha256']:
        sys.exit('SOURCE CHANGED since review started; stop')
    if sha(OUT) != prog['result_sha256']:
        sys.exit('RESULT CHANGED outside the review tool; stop')
    return prog


def decide(case_id, decision, patch_file=None, note=''):
    """decision: 'approved' (apply patch: JSON {field: new_value} for top-level case fields) or 'kept'."""
    prog = check()
    assert case_id == prog['next_case'], f"next case is {prog['next_case']}"
    src = json.loads(SRC.read_text(encoding='utf-8'))
    out = json.loads(OUT.read_text(encoding='utf-8'))
    entry = {'at': now(), 'case_id': case_id, 'decision': decision, 'note': note}
    if decision == 'approved':
        patch = json.loads(Path(patch_file).read_text(encoding='utf-8'))
        case = next(c for c in out['cases'] if c['case_id'] == case_id)
        assert set(patch) <= set(case), 'patch adds unknown fields'
        entry['changes'] = {k: {'old': copy.deepcopy(case[k]), 'new': v} for k, v in patch.items()}
        case.update(patch)
        prog['approved_changed'].append(case_id)
    else:
        prog['kept_unchanged'].append(case_id)
    verify(src, out, set(prog['approved_changed']) | set(prog.get('bulk_changed', [])))
    atomic_write(OUT, json.dumps(out, ensure_ascii=False, indent=2) + '\n' if prog['approved_changed'] else OUT.read_bytes())
    json.loads(OUT.read_text(encoding='utf-8'))
    order = prog['order']
    i = order.index(case_id)
    prog['next_case'] = order[i + 1] if i + 1 < len(order) else None
    prog['result_sha256'] = sha(OUT)
    prog['log'].append(entry)
    atomic_write(PROG, json.dumps(prog, ensure_ascii=False, indent=1) + '\n')
    print('saved', case_id, decision, 'next', prog['next_case'], 'result', prog['result_sha256'])


def bulk_drop_arg(tool, arg, reason):
    """Approved bulk change: drop one argument from every reference call of one tool."""
    prog = check()
    src = json.loads(SRC.read_text(encoding='utf-8'))
    out = json.loads(OUT.read_text(encoding='utf-8'))
    changed = []
    for case in out['cases']:
        old = copy.deepcopy(case['reference_tool_calls'])
        for call in case['reference_tool_calls']:
            if call['name'] == tool:
                call['args'].pop(arg, None)
        if case['reference_tool_calls'] != old:
            changed.append(case['case_id'])
            prog['log'].append({'at': now(), 'case_id': case['case_id'], 'decision': 'bulk_approved', 'note': reason,
                                'changes': {'reference_tool_calls': {'old': old, 'new': copy.deepcopy(case['reference_tool_calls'])}}})
    prog['bulk_changed'] = sorted(set(prog.get('bulk_changed', [])) | set(changed))
    verify(src, out, set(prog['approved_changed']) | set(prog['bulk_changed']))
    atomic_write(OUT, json.dumps(out, ensure_ascii=False, indent=2) + '\n')
    json.loads(OUT.read_text(encoding='utf-8'))
    prog['result_sha256'] = sha(OUT)
    atomic_write(PROG, json.dumps(prog, ensure_ascii=False, indent=1) + '\n')
    print('bulk', len(changed), changed, 'result', prog['result_sha256'])


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'init': init()
    elif cmd == 'check': print(check()['next_case'])
    elif cmd == 'bulk-drop-arg': bulk_drop_arg(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'decide': decide(sys.argv[2], sys.argv[3], *(sys.argv[4:6] if len(sys.argv) > 4 else []))
