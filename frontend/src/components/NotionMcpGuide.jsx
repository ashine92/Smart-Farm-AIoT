import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ExternalLink, CheckCircle2, AlertTriangle, ShieldCheck, HelpCircle,
  ChevronDown, ChevronUp, Terminal, Key, Database, BookOpen, Layers,
  Compass, ArrowRight, RefreshCw, FileText, Check, Cpu, Globe
} from 'lucide-react';

export default function NotionMcpGuide() {
  const [activeAccordion, setActiveAccordion] = useState('connect');
  const [expandedFaq, setExpandedFaq] = useState(null);

  const toggleAccordion = (id) => {
    setActiveAccordion(activeAccordion === id ? null : id);
  };

  const toggleFaq = (idx) => {
    setExpandedFaq(expandedFaq === idx ? null : idx);
  };

  // 6.3 Notion Tools List
  const notionTools = [
    {
      name: 'notion-get-self',
      type: 'read',
      desc: 'Lấy thông tin danh tính người dùng và Workspace đang được ủy quyền.',
      input: 'None {}',
      output: 'Object { bot_id, user_name, workspace_name, workspace_id }',
      example: '"Bạn đang kết nối với Notion Workspace nào?"',
      permission: 'Đọc thông tin cơ bản Workspace',
      note: 'Dùng để xác thực kết nối ban đầu và kiểm tra tình trạng active.'
    },
    {
      name: 'notion-get-tool-access',
      type: 'read',
      desc: 'Kiểm tra danh sách quyền và công cụ mà Notion MCP Server cho phép gọi.',
      input: '{ tool_name?: string }',
      output: 'Object { allowed_tools: string[], permissions: {} }',
      example: '"Kiểm tra quyền truy cập công cụ của Notion"',
      permission: 'Read access meta',
      note: 'Xác minh token OAuth có đủ scope để thực thi tool hay không.'
    },
    {
      name: 'notion-search',
      type: 'read',
      desc: 'Tìm kiếm trang (pages), tài liệu và cơ sở dữ liệu (databases) theo từ khóa.',
      input: '{ query: string, filter?: { value: "page" | "database" } }',
      output: 'Array of items { id, title, url, last_edited_time, snippet }',
      example: '"Tìm tài liệu quy trình tưới dứa MD2 trên Notion"',
      permission: 'Đọc các trang được Share cho Integration',
      note: 'Chỉ tìm thấy trang người dùng đã chia sẻ quyền (Share/Invite) khi OAuth.'
    },
    {
      name: 'notion-fetch',
      type: 'read',
      desc: 'Đọc nội dung chi tiết dạng block hoặc markdown của một trang Notion cụ thể.',
      input: '{ page_id: string }',
      output: 'Object { id, title, content_markdown, blocks: [] }',
      example: '"Đọc nội dung trang Notion có ID 8f7e2a9b-..."',
      permission: 'Đọc chi tiết trang',
      note: 'Hỗ trợ trích xuất văn bản, bảng số liệu và danh sách việc cần làm.'
    },
    {
      name: 'notion-query-data-sources',
      type: 'read',
      desc: 'Truy vấn bảng dữ liệu (Database) hoặc Data Sources có điều kiện lọc/sắp xếp.',
      input: '{ database_id: string, filter?: object, sorts?: [] }',
      output: 'Array of rows { id, properties: { Name, Status, Date, ... } }',
      example: '"Truy vấn database Nhật ký bón phân dứa tuần này"',
      permission: 'Đọc database đã chia sẻ',
      note: 'Rất hữu ích để truy xuất nhật ký canh tác có cấu trúc theo ngày.'
    },
    {
      name: 'notion-create-pages',
      type: 'mutating',
      desc: 'Tạo mới một trang hoặc bản ghi cơ sở dữ liệu trong Notion Workspace.',
      input: '{ parent: { page_id | database_id }, properties: {}, content?: string }',
      output: 'Object { id, url, created_time }',
      example: '"[XÁC NHẬN GHI NOTION] Tạo trang nhật ký tỉa chồi lô MD2-03"',
      permission: 'Quyền ghi (Insert/Create)',
      note: 'Cảnh báo an toàn: Thuộc nhóm MUTATING tool, yêu cầu xác nhận 2 bước!'
    },
    {
      name: 'notion-update-page',
      type: 'mutating',
      desc: 'Cập nhật tiêu đề, thuộc tính hoặc nội dung của một trang Notion sẵn có.',
      input: '{ page_id: string, properties?: {}, archived?: boolean }',
      output: 'Object { id, updated_time, properties }',
      example: '"Cập nhật trạng thái lô dứa MD2-01 thành Hoàn thành tưới"',
      permission: 'Quyền sửa (Update/Archive)',
      note: 'Cảnh báo an toàn: Mutating tool, tuyệt đối không gọi tự động nếu chưa xác nhận.'
    },
    {
      name: 'notion-create-comment',
      type: 'mutating',
      desc: 'Thêm bình luận trao đổi vào một trang hoặc block trong Notion.',
      input: '{ parent: { page_id: string }, rich_text: [{ text: { content } }] }',
      output: 'Object { id, discussion_id, created_time }',
      example: '"Thêm bình luận: Đã hoàn tất đo EC đất ngày 26/10"',
      permission: 'Quyền bình luận (Comment)',
      note: 'Mutating tool, giúp kỹ sư nông học để lại ghi chú trực tiếp cho nhân viên.'
    },
    {
      name: 'notion-get-comments',
      type: 'read',
      desc: 'Lấy danh sách các bình luận và phản hồi trên một trang Notion.',
      input: '{ block_id: string }',
      output: 'Array of comments { id, rich_text, created_by, created_time }',
      example: '"Đọc các ghi chú thảo luận về bệnh thối nõn trên trang quy trình"',
      permission: 'Đọc bình luận',
      note: 'Hỗ trợ trao đổi nghiệp vụ trực tiếp trong ngữ cảnh trang.'
    }
  ];

  // 6.4 Examples
  const agentExamples = [
    {
      title: '1. Tìm tài liệu chăm sóc dứa MD2 trên Notion',
      type: 'Đọc (Read)',
      badge: 'Read-only',
      prompt: 'Tìm tài liệu về quy trình chăm sóc và bón phân cho dứa MD2 trên Notion.',
      behavior: 'Agent nhận diện Intent NOTION_RETRIEVAL → Gọi notion-search(query="quy trình chăm sóc dứa MD2") → Hiển thị trích dẫn kèm URL và tóm tắt.'
    },
    {
      title: '2. Tóm tắt một trang tài liệu Notion',
      type: 'Đọc & Tổng hợp',
      badge: 'NLG Synthesis',
      prompt: 'Tóm tắt nội dung trang Notion về quy trình xử lý ra hoa dứa MD2 mà tôi vừa tìm thấy.',
      behavior: 'Agent dùng notion-fetch để lấy toàn bộ nội dung markdown → Đưa vào Qwen LLM để tóm tắt các mốc nồng độ Ethrel, thời điểm ban đêm và lưu ý khí hậu.'
    },
    {
      title: '3. Tra cứu nhật ký canh tác thực địa',
      type: 'Đọc (Read)',
      badge: 'Read-only',
      prompt: 'Tìm nhật ký theo dõi độ ngọt Brix của lô dứa MD2 thu hoạch gần nhất trong Notion.',
      behavior: 'Agent tìm các trang hoặc block có chứa "độ ngọt Brix" / "nhật ký lô" → Trích xuất các chỉ số độ ngọt Brix (13.5 - 15%) kèm liên kết gốc.'
    },
    {
      title: '4. Truy vấn database nhật ký nông trại',
      type: 'Truy vấn Cấu trúc',
      badge: 'Database Query',
      prompt: 'Truy vấn database Notion "Nhật ký tưới tiêu" lọc các đợt tưới bù nước tuần này.',
      behavior: 'Agent gọi notion-query-data-sources với bộ lọc thời gian → Báo cáo tổng số lần tưới, lưu lượng nước thực tế và thời gian vận hành.'
    },
    {
      title: '5. Tìm tài liệu về bệnh nấm Phytophthora',
      type: 'Đọc & Cảnh báo',
      badge: 'Agronomy Safety',
      prompt: 'Tìm trên Notion tài liệu hướng dẫn phòng trừ bệnh thối ngọn do nấm Phytophthora trên dứa.',
      behavior: 'Agent tìm trang tài liệu phòng bệnh → Trích dẫn hoạt chất diệt nấm (Metalaxyl / Fosetyl-Al) và đối chiếu với điều kiện mưa gió thực địa.'
    },
    {
      title: '6. So sánh kiến thức Notion với RAG nội bộ',
      type: 'Lai ghép (Hybrid)',
      badge: 'Hybrid RAG + Notion',
      prompt: 'So sánh hướng dẫn khoảng cách trồng dứa MD2 trong Notion với tài liệu chuẩn FAO-56.',
      behavior: 'Agent thực hiện song song: Tra cứu Notion MCP + Tra cứu RAG nội bộ → So sánh mật độ (55.000 - 65.000 cây/ha), hàng kép và phân tích ưu nhược điểm.'
    },
    {
      title: '7. Tạo nhật ký chăm sóc mới (Cần xác nhận)',
      type: 'Ghi (Mutating)',
      badge: 'Safety Challenge',
      prompt: 'Tạo trang Notion mới trong mục Nhật ký canh tác: "Đã tưới phân NPK lô MD2-02 ngày 26/10".',
      behavior: 'Agent nhận diện Intent NOTION_ACTION → Kích hoạt rào chắn an toàn (Safety Interlock) → Yêu cầu người dùng xác nhận 2 bước hoặc mở tab Tools trên Web Dashboard.'
    },
    {
      title: '8. Tổng hợp báo cáo nông trại đa nguồn',
      type: 'Tổng hợp (Report)',
      badge: 'Multi-source Report',
      prompt: 'Tổng hợp báo cáo tuần: Lấy số liệu cảm biến ThingsBoard kết hợp ghi chú công việc từ Notion.',
      behavior: 'Agent truy xuất telemetry độ ẩm đất 7 ngày qua + các trang nhật ký việc làm trên Notion → Tạo báo cáo hoàn chỉnh có trích dẫn minh bạch.'
    }
  ];

  // 6.5 Troubleshooting
  const troubleshootingItems = [
    {
      error: 'OAuth Authorization thất bại (OAuth State Mismatch / Expired)',
      cause: 'State chống CSRF đã hết hạn (quá 10 phút) hoặc phiên làm việc của trình duyệt bị gián đoạn.',
      fix: 'Quay lại trang Quản lý MCP, nhấn "Connect Notion" để tạo phiên xác thực mới và hoàn thành xác nhận trên Notion trong vòng 10 phút.'
    },
    {
      error: 'Không tìm thấy Workspace mong muốn khi đăng nhập Notion',
      cause: 'Tài khoản Notion đang ở Workspace khác hoặc tài khoản của bạn chưa có quyền Admin/Member trong Workspace đó.',
      fix: 'Tại màn hình ủy quyền của Notion, nhìn góc trên bên phải màn hình để chọn đúng Workspace chứa tài liệu nông trại.'
    },
    {
      error: 'HTTP 401 Unauthorized / Token Expired',
      cause: 'Access Token OAuth đã hết hạn hoặc người dùng đã thu hồi quyền của ứng dụng (Revoke Access) trong cài đặt Notion.',
      fix: 'Hệ thống hỗ trợ tự động Token Rotation. Nếu refresh token không hợp lệ, nhấn "Disconnect" và "Connect Notion" lại để lấy token mới.'
    },
    {
      error: 'MCP Server không phản hồi (Streamable HTTP Timeout)',
      cause: 'Lỗi gián đoạn mạng quốc tế hoặc Notion Hosted MCP Server (https://mcp.notion.com/mcp) phản hồi chậm quá 15 giây.',
      fix: 'Kiểm tra đường truyền Internet. Hệ thống sẽ tự động thử lại hoặc fallback sang SSE endpoint (https://mcp.notion.com/sse).'
    },
    {
      error: 'Tool không xuất hiện trong danh sách MCP Tools',
      cause: 'Workspace chưa có kết nối hoặc quá trình discovery tools bị lỗi.',
      fix: 'Nhấn nút "Test Connection" trên thẻ Notion MCP tại trang Quản lý MCP. Hệ thống sẽ gọi lại tools/list và tự động cập nhật Database.'
    },
    {
      error: 'Tool thiếu quyền truy cập (Permission Denied)',
      cause: 'Ứng dụng chỉ được đọc/sửa các trang mà người dùng chia sẻ trực tiếp.',
      fix: 'Trong Notion, mở trang cần tích hợp → Bấm nút "Share" ở góc trên bên phải → Thêm integration của ứng dụng vào danh sách được phép truy cập.'
    },
    {
      error: 'Tìm kiếm không ra trang Notion (Zero Results)',
      cause: 'Trang chưa được cấp quyền (Invite) hoặc từ khóa tìm kiếm không khớp tiêu đề/nội dung.',
      fix: 'Kiểm tra xem trang đã được Share với Integration hay chưa. Thử tìm kiếm với từ khóa ngắn gọn hơn.'
    },
    {
      error: 'Phiên bản MCP SDK không tương thích (SDK Protocol Version Mismatch)',
      cause: 'Phiên bản giao thức MCP cũ hơn bản negotiation của Notion Server.',
      fix: 'Hệ thống Smart Farm AIoT đã nâng cấp lên MCP Python SDK v1.29.1 hỗ trợ đầy đủ Streamable HTTP tiêu chuẩn mới nhất.'
    }
  ];

  return (
    <div className="space-y-8">
      {/* Overview Banner */}
      <div className="p-6 rounded-2xl bg-gradient-to-r from-amber-500/10 via-emerald-500/10 to-blue-500/10 border border-amber-500/20 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-card border border-border flex items-center justify-center font-bold text-lg shadow-sm">
              <span className="font-serif font-black">N</span>
            </div>
            <div>
              <h2 className="text-lg font-bold text-foreground flex items-center gap-2">
                Tích hợp Notion MCP Server (Official Streamable HTTP)
                <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30">
                  Live MCP
                </span>
              </h2>
              <p className="text-xs text-muted-foreground">
                Kết nối Notion Workspace với Farm AI Agent thông qua giao thức Model Context Protocol chuẩn hóa
              </p>
            </div>
          </div>
          <a
            href="https://developers.notion.com/guides/mcp/get-started-with-mcp"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-lg bg-card border border-border hover:bg-muted text-foreground transition-colors shadow-sm"
          >
            Notion MCP Docs <ExternalLink size={13} />
          </a>
        </div>
      </div>

      {/* 6.1: Hướng dẫn kết nối Notion (Visual Stepper) */}
      <div className="p-6 rounded-2xl bg-card border border-border/70 space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Compass className="text-amber-500" size={20} />
            <h3 className="text-base font-bold text-foreground">6.1. Hướng dẫn Kết nối Notion từng bước</h3>
          </div>
          <span className="text-xs text-muted-foreground font-mono">Web OAuth 2.0 + PKCE</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-3">
          {[
            {
              step: '1',
              title: 'Truy cập Dashboard',
              desc: 'Mở trang Quản lý MCP (/mcp) từ thanh menu bên trái.'
            },
            {
              step: '2',
              title: 'Chọn Connect Notion',
              desc: 'Tại thẻ Notion MCP (Official), nhấn nút "Connect Notion" màu đen/amber.'
            },
            {
              step: '3',
              title: 'Ủy quyền Workspace',
              desc: 'Trình duyệt chuyển sang Notion. Đăng nhập, chọn Workspace và trang cấp quyền.'
            },
            {
              step: '4',
              title: 'Kiểm tra trạng thái',
              desc: 'Quay lại hệ thống, xem trạng thái chuyển sang Connected và hiển thị Workspace.'
            },
            {
              step: '5',
              title: 'Test Connection',
              desc: 'Bấm "Test Connection" để gọi live tools/list và kiểm tra danh tính notion-get-self.'
            }
          ].map((item, idx) => (
            <div key={idx} className="p-4 rounded-xl bg-muted/40 border border-border/50 relative flex flex-col justify-between space-y-2">
              <div className="flex items-center justify-between">
                <span className="w-6 h-6 rounded-full bg-primary/10 text-primary font-bold text-xs flex items-center justify-center border border-primary/20">
                  {item.step}
                </span>
                {idx < 4 && <ArrowRight size={14} className="text-muted-foreground/50 hidden lg:block" />}
              </div>
              <div>
                <h4 className="text-xs font-bold text-foreground">{item.title}</h4>
                <p className="text-[11px] text-muted-foreground mt-1 leading-relaxed">{item.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 6.2: Giải thích Kiến trúc Kết nối */}
      <div className="p-6 rounded-2xl bg-card border border-border/70 space-y-5">
        <div className="flex items-center gap-2">
          <Layers className="text-blue-500" size={20} />
          <h3 className="text-base font-bold text-foreground">6.2. Giải thích Kiến trúc Kết nối & Cơ chế Kỹ thuật</h3>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2">
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Cpu size={14} className="text-blue-500" /> MCP là gì? (Model Context Protocol)
            </h4>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              Chuẩn giao thức mở do Anthropic khởi xướng, cho phép mô hình AI (Client) kết nối hai chiều với các nguồn dữ liệu và công cụ nghiệp vụ (Server) một cách an toàn và nhất quán.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2">
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Globe size={14} className="text-emerald-500" /> Streamable HTTP là gì?
            </h4>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              Transport thế hệ mới của MCP truyền tải qua HTTP POST với Chunked Transfer Encoding / Streaming responses tại <code>https://mcp.notion.com/mcp</code>, tiết kiệm tài nguyên kết nối hơn SSE truyền thống.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2">
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Key size={14} className="text-amber-500" /> OAuth 2.0 + PKCE (RFC 7636)
            </h4>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              Cơ chế ủy quyền bảo mật cao sử dụng <code>code_verifier</code> ngẫu nhiên và <code>code_challenge</code> (băm SHA-256). Ngăn chặn triệt để tấn công đánh cắp mã ủy quyền qua Authorization Code Interception.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2">
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Terminal size={14} className="text-purple-500" /> Notion MCP vs Notion REST API
            </h4>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              Notion REST API đòi hỏi lập trình viên phải tự viết mã gọi từng endpoint. Trong khi Notion MCP tự động công bố JSON Schema của các tools để AI Agent tự suy luận và gọi (Function Calling) linh hoạt.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2">
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <Database size={14} className="text-teal-500" /> Notion MCP vs Knowledge Base RAG
            </h4>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              RAG tìm kiếm trên các vector embeddings đã nạp sẵn vào hệ thống (tài liệu tĩnh, sách cẩm nang). Notion MCP truy xuất dữ liệu sống (live) và có khả năng tương tác ghi/sửa trực tiếp vào Notion Workspace của nông trại.
            </p>
          </div>

          <div className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2">
            <h4 className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <ShieldCheck size={14} className="text-rose-500" /> Bảo mật Token Đa người dùng
            </h4>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              Mỗi người dùng liên kết Workspace riêng. Token được mã hóa AES-Fernet đối xứng ở tầng Database Backend; tuyệt đối không lưu trong localStorage hay gửi ra Frontend.
            </p>
          </div>
        </div>
      </div>

      {/* 6.3: Danh mục Notion Tools (Bảng Hướng Dẫn) */}
      <div className="p-6 rounded-2xl bg-card border border-border/70 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <BookOpen className="text-emerald-500" size={20} />
            <h3 className="text-base font-bold text-foreground">6.3. Danh mục Chi tiết các Notion Tools (Official Supported)</h3>
          </div>
          <a
            href="https://developers.notion.com/guides/mcp/mcp-supported-tools"
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-primary hover:underline flex items-center gap-1 font-medium"
          >
            Tài liệu Supported Tools chính thức <ExternalLink size={12} />
          </a>
        </div>

        <div className="overflow-x-auto border border-border/60 rounded-xl">
          <table className="w-full text-left text-xs">
            <thead className="bg-muted/60 text-muted-foreground font-semibold border-b border-border/60">
              <tr>
                <th className="py-2.5 px-3">Tên Tool</th>
                <th className="py-2.5 px-3">Loại</th>
                <th className="py-2.5 px-3">Chức năng</th>
                <th className="py-2.5 px-3">Input Params</th>
                <th className="py-2.5 px-3">Ví dụ Câu hỏi</th>
                <th className="py-2.5 px-3">Lưu ý & Quyền</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/40">
              {notionTools.map((t) => (
                <tr key={t.name} className="hover:bg-muted/30 transition-colors">
                  <td className="py-2.5 px-3 font-mono font-semibold text-foreground whitespace-nowrap">
                    {t.name}
                  </td>
                  <td className="py-2.5 px-3 whitespace-nowrap">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      t.type === 'mutating'
                        ? 'bg-amber-500/15 text-amber-600 dark:text-amber-400 border border-amber-500/30'
                        : 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                    }`}>
                      {t.type === 'mutating' ? 'Mutating ⚠️' : 'Read-only 🔍'}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 text-muted-foreground min-w-[200px]">
                    {t.desc}
                  </td>
                  <td className="py-2.5 px-3 font-mono text-[11px] text-muted-foreground min-w-[150px]">
                    {t.input}
                  </td>
                  <td className="py-2.5 px-3 text-foreground italic min-w-[180px]">
                    {t.example}
                  </td>
                  <td className="py-2.5 px-3 text-muted-foreground min-w-[180px]">
                    <div className="font-medium text-foreground">{t.permission}</div>
                    <div className="text-[10px] text-muted-foreground/80 mt-0.5">{t.note}</div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 6.4: Ví dụ Sử Dụng Với Farm AI Agent */}
      <div className="p-6 rounded-2xl bg-card border border-border/70 space-y-4">
        <div className="flex items-center gap-2">
          <Terminal className="text-purple-500" size={20} />
          <h3 className="text-base font-bold text-foreground">6.4. Ví dụ Thực Tế Sử Dụng Với Farm AI Agent</h3>
        </div>
        <p className="text-xs text-muted-foreground leading-relaxed">
          Người dùng có thể gõ các câu hỏi hoặc yêu cầu sau trong giao diện Chat Assistant. Farm AI Agent sẽ tự động phân loại intent và gọi Notion MCP Server:
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {agentExamples.map((ex, idx) => (
            <div key={idx} className="p-4 rounded-xl bg-muted/30 border border-border/50 space-y-2 flex flex-col justify-between">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-foreground">{ex.title}</span>
                  <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-primary/10 text-primary border border-primary/20">
                    {ex.badge}
                  </span>
                </div>
                <div className="p-2.5 rounded-lg bg-card border border-border/60 text-xs font-medium text-foreground italic">
                  "{ex.prompt}"
                </div>
              </div>
              <div className="text-[11px] text-muted-foreground leading-relaxed bg-muted/60 p-2 rounded-lg border border-border/40">
                <strong>Hành vi hệ thống:</strong> {ex.behavior}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* 6.5: Troubleshooting & Hướng Dẫn Xử Lý Lỗi */}
      <div className="p-6 rounded-2xl bg-card border border-border/70 space-y-4">
        <div className="flex items-center gap-2">
          <AlertTriangle className="text-amber-500" size={20} />
          <h3 className="text-base font-bold text-foreground">6.5. Xử Lý Sự Cố Thường Gặp (Troubleshooting)</h3>
        </div>
        <p className="text-xs text-muted-foreground">
          Bấm vào từng trường hợp sự cố dưới đây để xem nguyên nhân gốc rễ và hướng dẫn khắc phục cụ thể:
        </p>

        <div className="space-y-2">
          {troubleshootingItems.map((item, idx) => {
            const isOpen = expandedFaq === idx;
            return (
              <div
                key={idx}
                className="border border-border/60 rounded-xl overflow-hidden bg-card transition-colors"
              >
                <button
                  onClick={() => toggleFaq(idx)}
                  className="w-full p-3.5 text-left flex items-center justify-between text-xs font-bold text-foreground hover:bg-muted/40 transition-colors"
                >
                  <div className="flex items-center gap-2">
                    <span className="w-5 h-5 rounded-full bg-amber-500/10 text-amber-600 dark:text-amber-400 flex items-center justify-center text-[10px] font-mono">
                      !
                    </span>
                    {item.error}
                  </div>
                  {isOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                </button>
                {isOpen && (
                  <motion.div
                    initial={{ height: 0, opacity: 0 }}
                    animate={{ height: 'auto', opacity: 1 }}
                    exit={{ height: 0, opacity: 0 }}
                    className="p-3.5 pt-0 border-t border-border/40 text-xs space-y-2 bg-muted/20"
                  >
                    <div>
                      <span className="font-semibold text-rose-500">Nguyên nhân khả dĩ:</span>{' '}
                      <span className="text-muted-foreground">{item.cause}</span>
                    </div>
                    <div>
                      <span className="font-semibold text-emerald-600 dark:text-emerald-400">Cách khắc phục:</span>{' '}
                      <span className="text-foreground">{item.fix}</span>
                    </div>
                  </motion.div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
