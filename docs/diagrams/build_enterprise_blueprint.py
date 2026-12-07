"""Build editable SVG + draw.io from one scene; no external assets required."""
from pathlib import Path
import html
import json
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parent
W, H = 2400, 3040
C = {'canvas':'#F5F6F8','layer':'#ECEEF2','service':'#FFFFFF','external':'#F3F4F6','pipeline':'#E8F5E9','store':'#E6EFFA','gateway':'#F0EAFB','event':'#FFF4DB','decision':'#FFFFFF'}
B = {'layer':'#D0D5DD','service':'#A0A8B8','external':'#9CA3AF','pipeline':'#81B784','store':'#8EA6C5','gateway':'#A799CC','event':'#D9BC73','decision':'#8793A3'}
F = {'request':'#E67E22','event':'#2980B9','data':'#45A049','deploy':'#B65ACB','audit':'#95643A','agent':'#913D70'}
parts, boxes, edges, labels = [], {}, [], []
root = ET.Element('mxfile',host='app.diagrams.net',version='24.7.17')
dia = ET.SubElement(root,'diagram',name='Smart Farm AIoT — Existing Architecture',id='smartfarm-enterprise')
model = ET.SubElement(dia,'mxGraphModel',dx=str(W),dy=str(H),grid='1',gridSize='10',page='1',pageScale='1',pageWidth=str(W),pageHeight=str(H),background=C['canvas'])
cells=ET.SubElement(model,'root')
ET.SubElement(cells,'mxCell',id='0'); ET.SubElement(cells,'mxCell',id='1',parent='0')
counter=0
def cell(x,y,w,h,value,style):
    global counter
    counter+=1
    e=ET.SubElement(cells,'mxCell',id=f'n{counter}',value=value,style=style,vertex='1',parent='1')
    ET.SubElement(e,'mxGeometry',x=str(x),y=str(y),width=str(w),height=str(h),**{'as':'geometry'})
    return e
def txt(x,y,s,size=16,bold=False,color='#252B39'):
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" fill="{color}">{html.escape(s)}</text>')
    cell(x,y-size, max(50,len(s)*size*.63),size+7,s,f'text;html=0;align=left;verticalAlign=middle;fontFamily=Arial;fontSize={size};fontColor={color};fontStyle={1 if bold else 0};spacing=0;')
def rect(x,y,w,h,kind='service',dash=False):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{C[kind]}" stroke="{B[kind]}" stroke-width="1.5"'+(' stroke-dasharray="7 5"' if dash else '')+'/>')
    cell(x,y,w,h,'',f'rounded=1;arcSize=4;fillColor={C[kind]};strokeColor={B[kind]};strokeWidth=1.5;dashed={int(dash)};')
def group(x,y,w,h,title,desc,pipe=False):
    rect(x,y,w,h,'pipeline' if pipe else 'layer',pipe)
    txt(x+18,y+29,title,20,True)
    txt(x+18,y+53,desc,14,False,'#667085')
def card(id,x,y,w,h,title,tech,bullets,kind='service',icon='svc'):
    rect(x,y,w,h,kind)
    # Small neutral vector glyphs denote component type; technology is named in text.
    gx,gy=x+17,y+17
    if icon=='db':
        parts.append(f'<path d="M{gx} {gy+5}v18c0 7 25 7 25 0V{gy+5} M{gx} {gy+13}c0 7 25 7 25 0" fill="none" stroke="{B[kind]}" stroke-width="2"/><ellipse cx="{gx+12.5}" cy="{gy+5}" rx="12.5" ry="5" fill="none" stroke="{B[kind]}" stroke-width="2"/>')
    elif icon=='actor':
        parts.append(f'<circle cx="{gx+12}" cy="{gy+6}" r="6" fill="none" stroke="#667085" stroke-width="2"/><path d="M{gx} {gy+29}v-5c0-13 25-13 25 0v5" fill="none" stroke="#667085" stroke-width="2"/>')
    else:
        parts.append(f'<rect x="{gx}" y="{gy}" width="25" height="25" rx="3" fill="none" stroke="{B[kind]}" stroke-width="2"/><path d="M{gx+5} {gy+8}h15m-15 8h10" stroke="{B[kind]}" stroke-width="2"/>')
    txt(x+54,y+29,title,18,True)
    txt(x+16,y+56,tech,14,False,'#667085')
    for i,s in enumerate(bullets): txt(x+16,y+83+i*23,'• '+s,15)
    assert 83+(len(bullets)-1)*23<h, (id,'text exceeds card')
    boxes[id]=(x,y,w,h)
def decision(id,x,y,w,h,title,subtitle):
    points=[(x+22,y),(x+w-22,y),(x+w,y+h/2),(x+w-22,y+h),(x+22,y+h),(x,y+h/2)]
    parts.append('<polygon points="'+' '.join(f'{a},{b}' for a,b in points)+'" fill="#FFFFFF" stroke="#8793A3" stroke-width="1.5"/>')
    cell(x,y,w,h,'','shape=hexagon;fillColor=#FFFFFF;strokeColor=#8793A3;')
    txt(x+30,y+29,title,17,True);txt(x+30,y+53,subtitle,14,False,'#667085')
    boxes[id]=(x,y,w,h)
def edge(id,pts,kind,label='',lp=None,dash=False):
    color=F[kind]
    parts.append('<polyline points="'+' '.join(f'{x},{y}' for x,y in pts)+f'" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round" marker-end="url(#{kind})"'+(' stroke-dasharray="7 5"' if dash else '')+'/>')
    e=ET.SubElement(cells,'mxCell',id=id,value='',style=f'edgeStyle=none;rounded=0;html=0;endArrow=block;endFill=1;strokeWidth=2;strokeColor={color};dashed={int(dash)};',edge='1',parent='1')
    g=ET.SubElement(e,'mxGeometry',relative='1',**{'as':'geometry'})
    ET.SubElement(g,'mxPoint',x=str(pts[0][0]),y=str(pts[0][1]),**{'as':'sourcePoint'})
    ET.SubElement(g,'mxPoint',x=str(pts[-1][0]),y=str(pts[-1][1]),**{'as':'targetPoint'})
    a=ET.SubElement(g,'Array',**{'as':'points'})
    for x,y in pts[1:-1]: ET.SubElement(a,'mxPoint',x=str(x),y=str(y))
    if label:
        x,y=lp
        parts.append(f'<rect x="{x-4}" y="{y-15}" width="{len(label)*7.8+8}" height="20" fill="{C["canvas"]}"/>')
        txt(x,y,label,13,False,color)
    edges.append({'id':id,'points':pts,'kind':kind,'label':label})

txt(50,65,'SMART FARM AIoT — KIẾN TRÚC TỔNG THỂ',32,True)
txt(50,103,'AI Agent hỗ trợ giám sát, quản lý và ra quyết định trong canh tác dứa MD2.',19)
txt(50,134,'EXISTING ARCHITECTURE · Theo working tree ngày 05/12/2026 · Ngôn ngữ: Tiếng Việt',14,False,'#667085')
rect(1640,30,710,157,'service',True)
txt(1660,60,'SYSTEM CAPABILITIES',18,True)
for i,s in enumerate(['Giám sát đa trạm · Phân tích tưới FAO-56 · Chẩn đoán bệnh','Tư vấn có nguồn · Quản lý tri thức có chuyên gia phê duyệt','Điều khiển bơm có xác nhận · VietGAP · QR truy xuất']):txt(1660,89+i*28,s,16)
for i,(k,t) in enumerate([('external','Ngoại vi'),('service','Dịch vụ'),('pipeline','Pipeline / Job'),('store','Lưu trữ'),('gateway','Gateway / Agent'),('decision','Kiểm tra')]):
    rect(50+i*245,170,22,17,k);txt(82+i*245,184,t,14)

group(50,225,2300,350,'01 · THIẾT BỊ HIỆN TRƯỜNG & IoT CLOUD','Ranh giới vật lý: trạm STM32 tại ruộng. ThingsBoard Cloud là dịch vụ bên ngoài môi trường Docker Compose.')
card('sensors',80,320,330,137,'Cảm biến hiện trường','RS485 / Modbus RTU · I2C',['Đất 9-in-1 · SHT30','Nhiệt ẩm đất / không khí'])
card('mcu',500,320,370,137,'STM32F103C8T6','STM32 HAL C · Cortex-M3',['Đọc cảm biến · JSON telemetry','Nút PA0 · Relay PA1 / PA2'])
card('modem',960,320,310,137,'SIM7670C','UART3 · AT commands',['Kết nối 4G LTE','MQTT tới ThingsBoard'])
card('tb',1360,320,390,137,'ThingsBoard Cloud','MQTT :1883 · HTTPS REST',['Telemetry · Shared attributes','RPC điều khiển thiết bị'],'external')
card('relay',1850,320,460,137,'Chấp hành & thao tác tại chỗ','Relay → Máy bơm · Nút nhấn PA0',['Nút nhấn được xử lý tại firmware','Telemetry phản ánh trạng thái relay'])
edge('sensor-read',[(410,365),(500,365)],'event','RS485 / I2C',(411,306))
edge('uart',[(870,365),(960,365)],'event','UART',(887,350))
edge('mqtt',[(1270,365),(1360,365)],'event','MQTT / 4G',(1269,306))
edge('rpc-down',[(1360,420),(1315,420),(1315,490),(920,490),(920,420),(870,420)],'request','RPC / attributes → firmware',(960,484))
edge('relay-out',[(685,457),(685,535),(2050,535),(2050,457)],'request','GPIO → relay',(1700,529))
edge('local-button',[(1850,395),(1795,395),(1795,285),(685,285),(685,320)],'audit','PA0 tại chỗ → MCU; đường này không đi qua backend',(900,278))

group(50,610,2300,280,'02 · TRUY CẬP & APPLICATION RUNTIME','Khung triển khai ứng dụng: Docker Compose · Các module nghiệp vụ, workers và agent chạy trong cùng backend FastAPI.')
card('users',80,710,330,140,'Người dùng','JWT · RBAC 4 vai trò',['ADMIN · FARM_MANAGER','FARMER · AGRICULTURAL_EXPERT'],icon='actor')
card('web',500,710,370,140,'React Web App','React 18 · Vite 8 · Tailwind CSS',['Dashboard · Chat · Live Voice','Knowledge · VietGAP · QR'])
card('nginx',960,710,310,140,'Nginx Gateway','Reverse proxy :80',['/ → frontend :3000','/api · /health → backend'],'gateway')
card('api',1360,710,390,140,'FastAPI Application','Python · ASGI / Uvicorn :8000',['REST · SSE · WebSocket','Xác thực · Quyền · Farm scope'])
card('workers',1850,710,460,140,'Telemetry Workers','Asyncio tasks trong FastAPI',['Poll telemetry 30s · Bơm 6s','Lưu bản sao · Broadcast WebSocket'],'pipeline')
edge('user-web',[(410,765),(500,765)],'request')
edge('web-proxy',[(870,765),(960,765)],'request','HTTP',(885,749))
edge('proxy-api',[(1270,765),(1360,765)],'request','/api/v1',(1276,749))
edge('tb-poll',[(1680,457),(1680,592),(2075,592),(2075,710)],'event','HTTPS REST: poll từ ThingsBoard',(1770,585))
edge('broadcast',[(1850,815),(1790,815),(1790,870),(685,870),(685,850)],'event','WebSocket: telemetry / trạng thái quan sát',(1000,865))

group(50,930,1120,1040,'03A · AI AGENT & ĐIỀU PHỐI CÔNG CỤ','Module trong backend · Chọn provider thay thế nhau theo cấu hình; không chạy nối tiếp hai LLM.')
card('agent',80,1030,470,140,'FarmAgent','Microsoft Semantic Kernel',['Lịch sử hội thoại · Skill context','SSE · Hội thoại giọng nói'],'gateway')
card('llm',670,1030,470,140,'LLM Provider','Ollama :11434 / Azure OpenAI',['Local: qwen2.5:1.5b','Cloud: model theo cấu hình'],'external')
edge('invoke-llm',[(550,1070),(670,1070)],'agent','Prompt',(570,1055))
edge('llm-output',[(670,1130),(550,1130)],'agent','Kết quả',(570,1150))
card('router',80,1220,470,140,'Shared Pre-LLM Router','Unified router · Entity / Scope verifier',['Intent rõ → tool / workflow trực tiếp','Thiếu dữ kiện → clarify · Vi phạm → deny'])
card('memory',670,1220,470,140,'Bộ nhớ AI','Token budget · Reflection · Semantic memory',['PostgreSQL: hội thoại / kinh nghiệm','Qdrant: farm_memories'],'store',icon='db')
edge('route',[(310,1170),(310,1220)],'agent')
edge('memory-read',[(910,1220),(910,1190),(535,1190),(535,1170)],'agent','Context',(680,1187))
group(80,1410,470,330,'LLM_REQUIRED · TOOL DISCOVERY','Chỉ dùng khi cần diễn giải / chọn công cụ.',True)
card('hybridtools',100,1490,430,100,'BM25 + BGE-M3 → RRF','Lọc quyền trước shortlist',['Cache vector công cụ · Không Qdrant'],'pipeline')
card('selection',100,1620,430,100,'Chọn công cụ / tham số','Ollama JSON / Azure native tools',['Shortlist dùng chung · Registry xác thực'],'pipeline')
edge('needs-llm',[(310,1360),(310,1390),(565,1390),(565,1540),(530,1540)],'agent','llm_required',(318,1382))
edge('shortlist',[(310,1590),(310,1620)],'data')
card('registry',670,1450,470,140,'MCP Tool Registry','Internal registry · Unified tool catalog',['Xác thực schema · Quyền · Risk','External tools chỉ khi kết nối sẵn sàng'],'gateway')
edge('direct-tools',[(550,1300),(610,1300),(610,1510),(670,1510)],'agent','direct / workflow',(560,1380))
edge('selected-tools',[(530,1670),(610,1670),(610,1550),(670,1550)],'agent')
card('answer',670,1660,470,140,'Tổng hợp & trích dẫn','Citation manager · Guardrails',['Kết quả tool + bằng chứng có nguồn','SSE → Chat · Transcript / TTS → Voice'],'gateway')
edge('tool-result',[(905,1590),(905,1660)],'agent','Tool result',(915,1630))
txt(80,1800,'Phản hồi trực tiếp, clarify và deny có thể bỏ qua LLM.',15)
txt(80,1830,'Tool discovery dùng cache cục bộ; RAG tài liệu dùng Qdrant.',15)
txt(80,1860,'Lệnh vật lý đi qua DeviceCommandService ở tầng 04.',15)
txt(80,1890,'Không xem kết quả gửi RPC là bằng chứng bơm đã hoạt động.',15)
edge('api-agent',[(1450,850),(1450,910),(35,910),(35,1090),(80,1090)],'agent','Chat / Voice request',(400,905))
edge('answer-web',[(1140,1730),(1185,1730),(1185,900),(685,900),(685,850)],'agent','SSE / Voice trả về Web',(770,896))

group(1220,930,1130,1040,'03B · KNOWLEDGE PLATFORM & HYBRID RAG','Tách luồng xây dựng tri thức khỏi truy vấn runtime; chỉ phát hành nội dung đã được phê duyệt.')
group(1250,1010,520,920,'INGESTION / PUBLICATION','Trigger: upload / review / publish.',True)
card('docs',1270,1090,480,100,'Tài liệu nguồn','PDF · DOCX · Markdown',['Upload → metadata / tệp gốc'],'external')
card('extract',1270,1230,480,123,'Trích xuất & chuẩn hóa','PyMuPDF · pdfplumber · LlamaParse tùy chọn',['Văn bản · Bảng · Hình','Chuẩn hóa Markdown / tiếng Việt'],'pipeline')
decision('approve',1300,1400,420,80,'Chuyên gia phê duyệt?','AGRICULTURAL_EXPERT')
card('embed',1270,1530,480,123,'Phân đoạn & embedding','BGE-M3 · Dense + Sparse',['Chia đoạn theo cấu trúc tài liệu','Index sau khi phê duyệt'],'pipeline')
card('qdrant',1270,1720,480,123,'Qdrant Vector Store','HTTP :6333 · gRPC :6334',['smart_farm_knowledge','farm_memories (bộ nhớ AI)'],'store',icon='db')
edge('doc-extract',[(1510,1190),(1510,1230)],'data')
edge('extract-review',[(1510,1353),(1510,1400)],'data')
edge('approved',[(1510,1480),(1510,1530)],'data','Pass',(1520,1512))
edge('reject',[(1300,1440),(1260,1440),(1260,1290),(1270,1290)],'data','Fail: sửa / từ chối',(1275,1382),True)
edge('index',[(1510,1653),(1510,1720)],'data','Upsert',(1520,1693))
group(1810,1010,510,920,'RETRIEVAL · RUNTIME','Trigger: knowledge.search.',True)
card('retrieve',1830,1090,470,123,'Hybrid retrieval','Dense + Sparse · RRF',['Lọc tài liệu đã duyệt / phát hành','Truy vấn Qdrant · Giữ nguồn / trang'],'pipeline')
decision('evidence',1860,1280,410,80,'Đủ bằng chứng?','Kiểm tra trạng thái / ngưỡng kết quả')
card('websearch',1830,1420,470,123,'Web Search Fallback','web.search · Theo policy / quyền',['Thiếu bằng chứng → tìm nguồn URL','Không đủ nguồn → báo giới hạn'],'external')
card('citations',1830,1630,470,123,'Bằng chứng & nguồn','CitationGuardrail · URL normalization',['Nguồn nội bộ: tài liệu / trang','Nguồn web: URL · Tách loại nguồn'],'gateway')
edge('query-rag',[(1140,1490),(1198,1490),(1198,995),(1780,995),(1780,1120),(1830,1120)],'agent','knowledge.search',(1570,987))
edge('qdrant-retrieval',[(1750,1770),(1790,1770),(1790,1150),(1830,1150)],'data')
edge('check-evidence',[(2065,1213),(2065,1280)],'data')
edge('insufficient',[(2065,1360),(2065,1420)],'data','No',(2075,1392))
edge('sufficient',[(2270,1320),(2310,1320),(2310,1590),(2065,1590),(2065,1630)],'data','Yes',(2265,1578))
edge('web-evidence',[(2065,1543),(2065,1630)],'data','URL evidence',(1870,1584))
edge('rag-answer',[(2065,1753),(2065,1945),(905,1945),(905,1800)],'agent','Bằng chứng → Tổng hợp & trích dẫn',(1450,1937))

group(50,2010,2300,470,'04 · NGHIỆP VỤ & ĐIỀU KHIỂN THIẾT BỊ','Domain services trong FastAPI. Inference bệnh cây là container riêng; không thực thi mô hình trên STM32.')
card('agronomy',80,2110,470,145,'Dữ liệu & nông học','FAO56IrrigationService · pyfao56',['Telemetry · Open-Meteo HTTPS','ET₀ / ETc · Phân tích nhu cầu tưới'])
card('cultivation',670,2110,470,145,'Quản lý canh tác','VietGAP · Reports · Notifications',['Nhật ký C1–C4 · PDF / Excel','QR công khai · Cảnh báo / email'])
card('vision',80,2300,470,140,'Chẩn đoán bệnh dứa','Edge Impulse inference :1337',['Ảnh → 4 lớp bệnh / trạng thái','Container .eim · Độ bất định'])
card('extensions',670,2300,470,140,'Tích hợp bên ngoài','MCP client manager · OAuth',['Google Drive / Notion khi cấu hình','TTS ngoài Compose / browser speech'],'external')
group(1220,2090,1100,350,'DEVICE COMMAND · SAFETY PIPELINE','Trigger: REST / agent device.control → cùng DeviceCommandService.',True)
card('command',1240,2170,320,123,'Quyền & mục tiêu','RBAC · Farm / Device scope',['ON: tạo action_id TTL 5 phút','Xác nhận gắn user + tham số'],'pipeline')
decision('confirm',1600,2180,290,95,'Xác nhận hợp lệ?','ON: kiểm tra / consume token')
card('safety',1940,2170,360,123,'Safety Interlock','Dữ liệu mới · Fail-closed',['Độ ẩm đất · Mưa dự báo','An toàn → ThingsBoard RPC'],'pipeline')
edge('confirm-request',[(1560,2225),(1600,2225)],'request')
edge('confirm-pass',[(1890,2225),(1940,2225)],'request','Pass',(1896,2205))
edge('confirm-fail',[(1745,2275),(1745,2390),(1560,2390)],'request','Fail → từ chối + lý do',(1570,2378))
txt(1240,2340,'ON bị khóa nếu thiếu / sai dữ liệu, ẩm ≥ 38% hoặc mưa ≥ 15 mm.',14)
txt(1240,2420,'OFF có nhánh xử lý riêng; xác nhận token hiện lưu trong bộ nhớ tiến trình.',14,False,'#667085')
edge('physical-command',[(2300,2230),(2380,2230),(2380,480),(1555,480),(1555,457)],'request','RPC → ThingsBoard Cloud',(1900,474))
edge('registry-domain',[(905,1590),(1160,1590),(1160,2075),(315,2075),(315,2110)],'agent','Gọi domain tool',(620,2065))
edge('domain-cultivation',[(905,2075),(905,2110)],'agent')
edge('domain-vision',[(600,2075),(600,2370),(550,2370)],'agent')
edge('domain-extensions',[(600,2370),(670,2370)],'agent')
edge('registry-device',[(1160,2075),(1208,2075),(1208,2225),(1240,2225)],'request','device.control',(1225,2066))

group(50,2520,2300,210,'05 · DATA STORES & PERSISTENCE','Backend truy cập kho dữ liệu; telemetry là bản sao lịch sử từ ThingsBoard, không phải lệnh điều khiển.')
card('pg',80,2600,520,110,'PostgreSQL 16','SQLAlchemy async · asyncpg :5432',['Nghiệp vụ · Telemetry · Chat · Audit'],'store',icon='db')
card('redis',650,2600,490,110,'Redis 7','Redis protocol :6379',['Cache · OTP theo dịch vụ'],'store',icon='db')
card('files',1220,2600,530,110,'Kho tệp & metadata','knowledge_base · backend storage',['Tệp gốc · Markdown · Bảng · Hình'],'store',icon='db')
card('vectors-note',1810,2600,510,110,'Persistent Volumes','Docker named volumes / bind mounts',['Postgres · Redis · Qdrant · Ollama'],'store',icon='db')
edge('backend-persist',[(80,800),(60,800),(60,2650),(80,2650)],'data','Backend / Workers → SQL',(360,2494))

group(50,2770,2300,180,'SHARED SERVICES · SECURITY · OBSERVABILITY · CI/CD','Hạ tầng được khai báo trong repository; sơ đồ không xác nhận các dịch vụ đang chạy ở môi trường thực tế.')
for x,title,tech,line in [(80,'Triển khai','Docker Compose · 8 services','Bridge network · Volumes'),(650,'Security & Governance','JWT · RBAC 4 vai trò','Farm scope · Expert approval'),(1220,'Quan sát & kiểm toán','Structured logs · Tool traces','Token · Độ trễ · Lịch sử lệnh'),(1810,'CI/CD khai báo','GitHub Actions · Docker Hub','Pytest / Build → SSH deploy')]:
    card('shared'+str(x),x,2840,510 if x!=1220 else 530,95,title,tech,[line])
for i,(k,t) in enumerate([('request','Request / Điều khiển'),('event','IoT / Streaming'),('data','Xử lý / Dữ liệu'),('deploy','CI/CD / Deployment'),('audit','Thao tác / Phản hồi'),('agent','Agent / LLM / Tool')]):
    x=55+i*390
    edge('legend'+str(i),[(x,2980),(x+40,2980)],k)
    txt(x+50,2985,t,14)
txt(50,3020,'Nét liền: luồng chính · Nét đứt: luồng phụ / vòng chỉnh sửa · Icon vector biểu thị loại thành phần · TLS ingress / host production: TBD',14,False,'#667085')

# Validate geometry before writing. Only component interiors are protected; layer containers may enclose them.
issues=[]
for id,(x,y,w,h) in boxes.items():
    assert x>=0 and y>=0 and x+w<=W and y+h<=H,id
for e in edges:
    for (x1,y1),(x2,y2) in zip(e['points'],e['points'][1:]):
        assert x1==x2 or y1==y2, ('non-orthogonal',e['id'])
        for id,(x,y,w,h) in boxes.items():
            if x1==x2 and x<x1<x+w and max(min(y1,y2),y)<min(max(y1,y2),y+h):issues.append((e['id'],id))
            if y1==y2 and y<y1<y+h and max(min(x1,x2),x)<min(max(x1,x2),x+w):issues.append((e['id'],id))
assert not issues,issues
defs=''.join(f'<marker id="{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{v}"/></marker>' for k,v in F.items())
svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-labelledby="title desc"><title id="title">Smart Farm AIoT — Kiến trúc tổng thể</title><desc id="desc">Kiến trúc hiện có được đối chiếu mã nguồn. Luồng IoT, ứng dụng, AI, RAG và điều khiển an toàn.</desc><defs>{defs}</defs><rect width="{W}" height="{H}" fill="{C["canvas"]}"/><g font-family="Arial, sans-serif">'+''.join(parts)+'</g></svg>'
(OUT/'smart-farm-enterprise-blueprint.svg').write_text(svg,encoding='utf-8')
ET.indent(root)
ET.ElementTree(root).write(OUT/'smart-farm-enterprise-blueprint.drawio',encoding='utf-8',xml_declaration=True)
(OUT/'smart-farm-enterprise-blueprint.scene.json').write_text(json.dumps({'width':W,'height':H,'cards':boxes,'flows':edges,'geometry_issues':issues},ensure_ascii=False,indent=2),encoding='utf-8')
print(f'Created SVG + Draw.io: {len(boxes)} cards, {len(edges)} connectors; no card-interior crossings.')
