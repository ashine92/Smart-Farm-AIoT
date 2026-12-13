import sys,json
for line in sys.stdin:
 if 'qwen_turn {' not in line:continue
 try:e,_=json.JSONDecoder().raw_decode(line[line.index('{'):])
 except ValueError:continue
 if e.get('request_id')!='f7c65d44-cbac-43f1-ade6-d30d8f8abc2a':continue
 if e.get('phase')=='execution':
  d=e.get('output_data') or {}
  print(json.dumps({'status':e.get('status'),'duration_ms':e.get('duration_ms'),'documents':d.get('documents')},ensure_ascii=False))
 if e.get('phase')=='decision_context':
  print(json.dumps({k:e.get(k) for k in ('phase','completed_parts','missing_parts')},ensure_ascii=False))
