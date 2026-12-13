"""Dataset integrity checks. Standard library only; never initializes services."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATASET = ROOT / 'backend/data/rag_benchmark/kb35.json'
GROUPS = {'cultivation_conditions': 6, 'varieties_planting': 6, 'care_nutrition': 6,
          'pests_diseases': 6, 'procedures_standards': 6, 'tables_synthesis': 5}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    allow_nan=False).encode('utf-8')).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_dataset(path=DEFAULT_DATASET, *, source_root=ROOT, verify_sources=True):
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    cases = data['cases']
    if data.get('schema_version') != 1 or len(cases) != 35:
        raise ValueError('Expected schema_version=1 and exactly 35 cases')
    if Counter(c['group'] for c in cases) != Counter(GROUPS):
        raise ValueError('Group counts must be 6/6/6/6/6/5')
    if {c['case_id'] for c in cases} != {f'KB{i:02d}' for i in range(1, 36)}:
        raise ValueError('Case IDs must be exactly KB01 through KB35')
    corpus = {d['document_id']: d for d in data['corpus']}
    if len(corpus) != len(data['corpus']):
        raise ValueError('Duplicate corpus identity')
    texts = {}
    if verify_sources:
        root = Path(source_root).resolve()
        for doc_id, doc in corpus.items():
            path = (root / doc['normalized_markdown']).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError(f'Missing/out-of-scope source: {doc_id}')
            if file_hash(path) != doc['markdown_sha256']:
                raise ValueError(f'Source changed: {doc_id}; rebuild/review references')
            original = (root / doc['source_file']).resolve()
            if not original.is_relative_to(root) or not original.is_file() or file_hash(original) != doc['source_sha256']:
                raise ValueError(f'Missing/changed original: {doc_id}')
            texts[doc_id] = path.read_text(encoding='utf-8').splitlines()
    for case in cases:
        for field in ('case_id', 'query', 'reference_answer', 'difficulty', 'reference_status'):
            if not isinstance(case.get(field), str) or not case[field].strip():
                raise ValueError(f'Missing {field}: {case.get("case_id")}')
        if not case.get('reference_sources'):
            raise ValueError(f'Missing reference evidence: {case["case_id"]}')
        for ref in case['reference_sources']:
            if ref['document_id'] not in corpus:
                raise ValueError('Reference outside frozen corpus')
            if not isinstance(ref.get('quote'), str) or not ref['quote'].strip():
                raise ValueError('Empty reference quote')
            if verify_sources:
                a, b = ref['line_start'], ref['line_end']
                lines = texts[ref['document_id']]
                if not (1 <= a <= b <= len(lines)) or '\n'.join(lines[a-1:b]) != ref['quote']:
                    raise ValueError(f'Reference quote mismatch: {case["case_id"]}')
    return data


def write_json(path, value):
    """Replace only a complete JSON document, including after interruption."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    temporary.replace(path)
