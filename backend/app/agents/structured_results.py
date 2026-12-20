"""User-facing renderers for registered structured results; no raw JSON fallback."""
import re
from urllib.parse import urlparse
from app.agents.turn_context import private_key

def cell(value):
    if value is None:return '—'
    if isinstance(value,bool):return 'Có' if value else 'Không'
    if isinstance(value,(dict,list)):return 'Chi tiết trong bằng chứng'
    return str(value).replace('|','\\|').replace('\n','<br>')

def table(columns, rows):
    return '\n'.join(['| '+' | '.join(cell(c) for c in columns)+' |',
        '| '+' | '.join('---' for _ in columns)+' |',
        *['| '+' | '.join(cell(v) for v in row)+' |' for row in rows]])

def link(url,label='Nguồn'):
    return f'[{cell(label)}]({url})' if isinstance(url,str) and (url.startswith('/api/') or urlparse(url).scheme in {'https','http'}) else ''

def render_public_fields(name,data):
    if not isinstance(data,(dict,list)):return 'Kết quả: '+cell(data)
    entries=[]
    def visit(value,path='',depth=0):
        if depth>5:return
        if isinstance(value,dict):
            for k,v in value.items():
                if not private_key(k) and k not in {'score','embedding','vector','debug','instructions'}:visit(v,(path+' / ' if path else '')+str(k),depth+1)
        elif isinstance(value,list):
            for i,v in enumerate(value[:10]):visit(v,path+f' [{i+1}]',depth+1)
            if len(value)>10:entries.append([path,'Chỉ hiển thị 10 phần tử; xem bằng chứng cho phần còn lại.'])
        else:entries.append([path,value])
    visit(data)
    return '### Kết quả '+cell(name)+'\n\n'+table(['Trường','Giá trị'],entries)

def render_structured(name,data):
    if not isinstance(data,dict):return None
    if data.get('status')=='clarification_required' and not data.get('documents'):return data.get('message','Cần chọn đối tượng để tiếp tục.')
    if name=='knowledge.search':
        docs=data.get('documents') or data.get('evidence') or []
        out=[];seen=set();warnings=[]
        def add_warnings(value):
            for warning in value if isinstance(value,list) else [value]:
                if isinstance(warning,str) and warning and warning not in warnings:warnings.append(warning)
        add_warnings(data.get('warnings'))
        for doc in docs:
            if not isinstance(doc,dict):continue
            content=doc.get('content') or doc.get('text') or ''
            meta=doc.get('metadata') or {}
            add_warnings(doc.get('warnings'));add_warnings(meta.get('warnings'))
            source_id=doc.get('document_id') or meta.get('document_id') or doc.get('source')
            key=(source_id,doc.get('chunk_id') or doc.get('id'),content)
            if not content or key in seen:continue
            seen.add(key)
            title=doc.get('title') or meta.get('title') or doc.get('source') or 'Tài liệu truy xuất'
            page=doc.get('pdf_page') or doc.get('page') or meta.get('page')
            url=meta.get('view_url') or doc.get('source_url') or meta.get('source_url') or doc.get('url')
            out.append(f'### {cell(title)}'+(f' — trang {cell(page)}' if page else '')+'\n\n'+content+'\n\n'+link(url))
        text='\n\n'.join(out) if out else (data.get('message') or 'Chưa có đoạn tài liệu phù hợp có nguồn để trả lời. Không suy đoán nội dung hoặc hướng xử lý.')
        return text+('\n\nLưu ý nguồn: '+ '; '.join(warnings) if warnings else '')
    if name=='document.find' or (name=='document.get' and 'documents' in data):
        docs=data.get('documents') or []
        return 'Tài liệu trong catalog được phép đọc (chưa đọc nội dung):\n\n'+table(['Tên','ID','Cơ quan'],[[d.get('title'),d.get('id'),d.get('publisher')] for d in docs]) if docs else data.get('message','Không tìm thấy tài liệu.')
    if name=='document.get':
        chunks=data.get('chunks') or []
        text='### '+cell(data.get('title','Tài liệu'))+'\n\n'+link(data.get('view_url') or data.get('source_url'),'Tài liệu nguồn')+'\n\n'
        if 'chunks' not in data:return text+'Mới lấy metadata, chưa đọc các đoạn nội dung.'
        text+=f'Phạm vi: {len(chunks)} đoạn từ vị trí {data.get("offset",0)} theo thứ tự tài liệu; chưa khẳng định đã đọc toàn bộ.\n\n'
        text+='**Tóm lược trích xuất theo các đoạn đã đọc:**\n\n'+'\n'.join('- '+cell(c.get('heading') or ('Đoạn '+str(c.get('chunk_index'))))+': '+(c.get('text') or c.get('text_preview') or '').split('\n\n')[0] for c in chunks)+'\n\n**Các đoạn nguồn:**\n\n'
        text+='\n\n'.join('**Đoạn '+cell(c.get('chunk_index'))+' — '+cell(c.get('heading'))+'**\n\n'+(c.get('text') or c.get('text_preview') or '') for c in chunks)
        if data.get('warnings'):text+='\n\nLưu ý: Có đoạn chỉ lưu preview; chưa đủ bản gốc để tóm tắt toàn bộ nội dung đoạn.'
        return text
    if name=='toc.query':
        rows=data.get('matches') or []
        return 'Mục lục — '+cell(data.get('source'))+'\n\n'+(table(['Mục','Tên mục','Đường dẫn','Trang in','Trang PDF'],[[r.get('number'),r.get('title'),' / '.join(r.get('section_path') or []),r.get('target_printed_page'),r.get('target_pdf_page')] for r in rows]) if rows else 'Không tìm thấy đề mục phù hợp trong mục lục; chưa tìm toàn văn thay thế.')
    if name=='user.list':
        users=data.get('users') or []
        return 'Tài khoản theo bộ lọc đã áp dụng:\n\n'+(table(['ID','Username','Họ tên','Vai trò','Hoạt động'],[[u.get('id'),u.get('username'),u.get('full_name'),u.get('role'),u.get('is_active')] for u in users]) if users else 'Không có tài khoản phù hợp.')+f'\n\nSố trả về: {len(users)}; tổng theo truy vấn: {cell(data.get("total"))}.'
    if name=='user.get':return 'Thông tin tài khoản:\n\n'+table(['Trường','Giá trị'],[[k,data[k]] for k in ('id','username','full_name','role','is_active','farm_id') if k in data])
    if name=='notification.list':
        rows=data.get('notifications') or []
        return (table(['ID','Tiêu đề','Nội dung','Mức độ','Tạo lúc','Đã đọc'],[[r.get('id'),r.get('title'),r.get('message'),r.get('severity'),r.get('created_at'),bool(r.get('read_at'))] for r in rows]) if rows else 'Bạn không có thông báo '+('chưa đọc ' if data.get('unread_only') else '')+'trong phạm vi người dùng/trang trại đã truy vấn.')+f'\n\nSố trả về trang này: {len(rows)}; chưa suy ra tổng số.'
    if name=='notification.mark_read':return 'Đã đánh dấu đã đọc: '+cell(data.get('title') or data.get('notification_id'))+'.'
    if name=='notification.send':return 'Trạng thái gửi: '+cell(data.get('status'))+'. '+('Đã được máy chủ gửi tiếp nhận; chưa xác minh đã giao.' if data.get('status')=='sent' else cell(data.get('reason')))
    if name=='web.search':
        rows=data.get('results') or []
        out=['Kết quả tìm kiếm — trích đoạn, chưa xác minh đã đọc toàn văn.']
        for row in rows:
            out.append(link(row.get('url'),row.get('title') or 'Nguồn')+'\n\nCơ quan phát hành: '+cell(row.get('publisher') or 'Chưa xác minh')+'\n\n'+str(row.get('snippet') or '')+'\n\nNgày xuất bản: '+cell(row.get('published_date'))+'; truy xuất: '+cell(row.get('retrieved_at_iso') or row.get('retrieved_at')))
        out+=data.get('warnings') or []
        if not rows:out.append(data.get('message') or 'Chưa có nguồn đáp ứng yêu cầu.')
        return '\n\n'.join(out)
    if name in {'report.generate', 'filesystem.write_report'}:
        fmt_badge = str(data.get('format') or 'markdown').upper()
        dl = link(data.get('download_url'), f'Xem/tải báo cáo ({fmt_badge})')
        vis = data.get('visual_markdown') or ''
        return '\n\n'.join(part for part in ('### ' + cell(data.get('title')), dl, vis) if part)
    if name=='vietgap.get_form':
        fields={'C1':['evaluation_date','indicator','result_pass','result_fail','cause_and_corrective_action','notes'],
          'C2':['purchase_or_production_date','material_name','quantity','supplier_name_address','expiry_date','is_self_produced','production_ingredients','processing_method','processing_chemicals'],
          'C3':['activity_date','fertilizer_name','fertilizer_quantity','pesticide_name_and_active_ingredient','pesticide_concentration_quantity','pre_harvest_interval','application_reason','harvest_quantity','processing_location_method','product_dispatch_date','buyer_name_address','sold_quantity'],
          'C4':['product_name','plot_reference','sale_date','sold_quantity_kg','contamination_detected_date','buyer_notification_date','recall_date','recalled_quantity_kg','investigation_results','preventive_actions']}
        # 2026-12-20: the runtime projection carries no form_code (only its title "BẢNG C.3 — …"); the code is
        # read from the title so the rows are projected onto the form's columns instead of an empty row.
        code=data.get('form_code') or (lambda m: f'C{m[1]}' if m else None)(re.search(r'\bC\.?\s*([1-4])\b',str(data.get('title') or '')))
        rows=data.get('rows') or [];columns=data.get('columns') or []
        header=data.get('header_info') or {};intro='### '+cell(data.get('title') or code)+'\n\n'+cell(data.get('standard_code'))+'\n\n'
        if data.get('farm_id'):intro+='Trang trại (ID): '+cell(data['farm_id'])+'\n\n'
        labels={'area_m2':'Diện tích (m²)','area_ha':'Diện tích (ha)','planting_date':'Ngày trồng','product_name_variety':'Sản phẩm/giống','plot_reference':'Lô/thửa'}
        intro+=table(['Thông tin','Giá trị'],[[labels.get(k,k), v] for k,v in header.items() if not private_key(k)])+'\n\n' if header else ''
        intro+=table(columns,[[r.get(k) for k in fields.get(code,[])] for r in rows])
        if not rows:intro+='\n\n**Biểu mẫu trống — chưa có hàng dữ liệu trong phạm vi truy vấn.**'
        return intro+'\n\n'+'\n'.join(data.get('footnotes') or [])
    if name=='vietgap.create_draft':
        return 'Bản nháp '+cell(data.get('form_code'))+' — chưa ghi chính thức.\n\n'+table(['Trường','Giá trị'],[[k,v] for k,v in (data.get('preview') or {}).items() if not private_key(k)])+'\n\n'+('Cần bổ sung: '+', '.join(data['missing_fields']) if data.get('missing_fields') else 'Hãy xem lại trước khi yêu cầu ghi chính thức.')
    if name=='vietgap.check_completeness':
        return table(['Mẫu','Số bản ghi','Thiếu trường','Điểm trường đã có','Trạng thái','Khuyến nghị'],[[r.get('form_code'),r.get('total_records'),r.get('missing_fields_count'),r.get('completeness_score'),r.get('status'),'; '.join(r.get('recommendations') or [])] for r in data.get('forms',[])])+'\n\nĐây là kiểm tra trường dữ liệu của hồ sơ hiện có, không phải chứng nhận VietGAP hay kết luận tuân thủ pháp lý. Mẫu trống cần xác định có áp dụng/sự kiện cần ghi hay không.'
    return None
