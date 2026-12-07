"""Build an evidence report and remove approval tokens from simulator artifacts."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def redact(value):
    if isinstance(value, dict):
        return {k: '[REDACTED]' if k in {'action_id','approval_token','access_token','refresh_token','arguments_hash'} else redact(v)
                for k,v in value.items()}
    if isinstance(value,list):
        return [redact(v) for v in value]
    if isinstance(value,str) and value.startswith('[CHAT_INTERACTION]') and value.endswith('[/CHAT_INTERACTION]'):
        body=json.loads(value[len('[CHAT_INTERACTION]'):-len('[/CHAT_INTERACTION]')])
        return '[CHAT_INTERACTION]'+json.dumps(redact(body),ensure_ascii=False)+'[/CHAT_INTERACTION]'
    return value


def trace_from(scenario):
    for chunk in reversed(scenario.get('chunks',[])):
        if chunk.startswith('[AGENT_TRACE]') and chunk.endswith('[/AGENT_TRACE]'):
            return json.loads(chunk[len('[AGENT_TRACE]'):-len('[/AGENT_TRACE]')])
    return []


def main():
    attempts={}
    names=['cold','initial_warm','structured_v1','compact_v1','typed_v1','live','live_selected']
    for name in names:
        path=REPORTS/f'qwen_multistep_{name}.json'
        if not path.exists():
            continue
        data=redact(json.loads(path.read_text(encoding='utf-8')))
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
        attempts[name]={
            'ollama_warmup':data.get('ollama_warmup'), 'catalog_warmup':data.get('catalog_warmup'),
            'scenarios':[{
                'scenario':s['scenario'],'seconds':s['seconds'],'handler_calls':s.get('executed',[]),
                'stop_reason':next((t.get('stop_reason') for t in reversed(trace_from(s)) if t['phase']=='response'),None),
                'decisions':[t for t in trace_from(s) if t['phase']=='decision'],
                'validation':[t for t in trace_from(s) if t['phase']=='validation'],
                'error':s.get('error'),
            } for s in data.get('scenarios',[])]}
    root=ET.parse(REPORTS/'qwen_multistep_regression.xml').getroot()
    suites=root.findall('testsuite') or [root]
    tests={key:sum(int(s.get(key,'0')) for s in suites) for key in ('tests','failures','errors','skipped')}
    tests['seconds']=round(sum(float(s.get('time','0')) for s in suites),3)
    report={
        'ngay_ban_giao':'2026-12-07',
        'kien_truc':{
            'truoc':'Ollama đi qua shared_pre_llm_router/plan_operation và các nhánh intent/workflow; nhiều tác vụ chọn tool bằng quy tắc trước Qwen.',
            'sau':'Execution context → catalog READY + RBAC + selected_tools → hybrid shortlist → Qwen JSON → schema/context/policy → registry → normalized evidence → shortlist mới/answer hoặc pending có cấu trúc.',
            'nhanh_khong_con_reachable_trong_chat_ollama':['shared_pre_llm_router.route','plan_operation','SkillRouter chọn tool','IntentRouter chọn tool','_choose_ollama_tool','_resolve_deterministic_tool_decision','forced vision fallback','knowledge.search timeout fallback','diagnose_with_evidence gọi RAG ẩn'],
            'azure':'Giữ nhánh shared router/native function calling. Các thay đổi metadata index, parser số ngày, renderer diagnosis và envelope SSE là dùng chung và đã có hồi quy; chưa gọi Azure thật.',
            'evidence_policy':'Chỉ xuất quan sát thật qua renderer xác định; không xuất khẳng định tự do của model. Coverage phải có đủ mã yêu cầu và evidence không lỗi; listing cần dữ liệu collection. Vision/RAG lọc theo nhãn thật và kiểm tra citation.',
        },
        'file_chinh':{
            'backend/app/agents/qwen_loop.py':'Vòng lặp, wire schema, coverage, budget, duplicate protection, repair arguments, pending continuation và progress.',
            'backend/app/agents/farm_agent.py':'Ollama tách khỏi các router chọn tool theo quy tắc; Azure giữ đường hiện tại.',
            'backend/app/api/v1/chat.py':'Tái sử dụng select/confirm endpoint, claim continuation một lần, revalidation và thời gian/stop khi resume.',
            'backend/app/mcp/search/semantic_index.py':'Metadata thực + schema/version fingerprint; query subset dùng catalog đã warm-up, single worker và cache cũ được tái sử dụng.',
            'backend/app/mcp/search/search_service.py':'Hybrid thuần retrieval, RRF, BM25 fallback có lý do, lọc availability; không pin RAG vào mọi câu hỏi.',
            'backend/app/main.py':'Warm-up embedding và Ollama độc lập; refresh index ngoài request mỗi 30 giây.',
            'backend/app/agents/operational_results.py':'Tách renderer vision/RAG khỏi lời gọi tool ẩn.',
            'backend/app/agents/unified_router.py':'Số ngày/phút cạnh chữ bơm không bị đọc thành mã thiết bị.',
            'backend/app/agents/operational_requests.py':'Qwen yêu cầu lựa chọn nếu chưa có bơm chỉ định/selection tin cậy, kể cả inventory chỉ có một bơm; mặc định cũ của Azure giữ nguyên.',
            'backend/app/mcp/tools/farm_tool.py':'Bổ sung default limit/offset đúng handler vào schema để chuẩn hóa lời gọi.',
            'backend/app/citations/manager.py':'Envelope tiến độ có cấu trúc, không trộn với văn bản trả lời.',
            'frontend/src/pages/Chat.jsx':'Nhận progress và kết quả resume/citations, giữ thẻ hiện có; không đổi CSS/chế độ tập trung.',
        },
        'cau_hinh':{
            'shortlist_default':3,'tool_attempts_max':5,'model_decisions_max':9,'discovery_max':1,
            'invalid_decisions_allowed':2,'automatic_tool_retries':0,'decision_output_tokens':512,
            'retrieval_seconds':4,'embedding_seconds':3,'qwen_decision_seconds':45,'tool_seconds':30,
            'active_turn_seconds':120,'pending_ttl_minutes':5,'index_refresh_seconds':30,
            'budget_accounting':'Mỗi model proposal kể cả sai/discovery/argument repair dùng một decision. Registry attempt kể cả lỗi hoặc pending approval giữ một slot tool; confirm dùng slot đã giữ. Selection chưa thực thi không tốn tool; sau lựa chọn, reserve slot trước registry. Chờ người dùng không tốn active-time, vẫn chịu TTL. Không retry thao tác ghi.',
        },
        'kiem_thu_backend':tests,
        'kiem_thu_frontend':{'node_tests':'5/5 passed: interaction routing + actual React server rendering','build':'vite build passed; cảnh báo deprecation/chunk size còn tồn tại','browser_focus_e2e':'Chưa chạy: môi trường không có Playwright; không thêm dependency.'},
        'kiem_chung_model_that':{
            'pham_vi':'FarmAgent.chat thật + Ollama qwen2.5:1.5b thật; DB/persistence và handler nghiệp vụ là simulator. Không phải HTTP end-to-end trên dữ liệu production.',
            'hardware_actuated':False,'attempts':attempts,
            'luu_y':'Các snapshot đầu được giữ để thấy lỗi thực tế. live là đợt 5 kịch bản BM25; live_selected là lần nhiều bước sau cùng. Không suy ra chất lượng model từ unit test mocked decisions.',
        },
        'trace_a_b_answer':{'path':'backend/reports/qwen_multistep_simulator_trace.json','source':'Quyết định model được scripted; registry/handler simulator thực thi thật và tạo trace, không mock sẵn phản hồi cuối.'},
        'trace_approval':{'path':'backend/reports/qwen_multistep_live.json','scenario':'approval','source':'Qwen thật → device.control → backend pending approval; handler điều khiển không được chạy; action token đã che.'},
        'gioi_han':[
            'Độ ổn định Qwen 1.5B còn phụ thuộc prompt/schema: có lần gọi thừa, sai arguments hoặc đề xuất kết thúc thiếu bằng chứng. Backend chặn và trả phần đã xác minh; xem stop_reason thực tế.',
            'Cold embedding warm-up trong phép đo đầu vượt 90 giây. Hybrid fusion/cache/timeout kiểm chứng bằng test; các lần đo model sau tách sang BM25 để không đánh đồng CPU warm-up với độ trễ quyết định Qwen. Chưa có số đo warm BGE đầy đủ.',
            'Coverage giữ nguyên các clause gốc và kiểm tra nguồn/trạng thái/shape, nhưng không chứng minh toàn bộ ngữ nghĩa của mọi câu hỏi. Output bảo thủ dùng dữ liệu thật; không nhận prose tự do của model làm sự thật.',
            'Pending continuation là in-memory và hết hiệu lực cùng pending action sau restart; frontend yêu cầu tạo lại nếu không còn interaction.',
            'Azure thật, HTTP với DB sản xuất, browser focus/attachment end-to-end và phần cứng thật chưa được xác minh trong đợt này.',
        ],
    }
    target=REPORTS/'qwen_multistep_handoff.json'
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(target))
    print(json.dumps(report['kiem_thu_backend']))


if __name__=='__main__':
    main()
