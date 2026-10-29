import React from 'react';
import { 
  HardDrive, Mail, Shield, CheckCircle2, AlertTriangle, ExternalLink, 
  Terminal, Globe, Lock, Clock, Send, Key, FileText, ArrowRight
} from 'lucide-react';

export default function GoogleWorkspaceGuide() {
  return (
    <div className="space-y-8 text-foreground">
      {/* Hero Overview Banner */}
      <div className="p-6 rounded-2xl bg-gradient-to-br from-blue-500/10 via-primary/5 to-slate-100 dark:from-blue-950/40 dark:via-slate-900/40 dark:to-slate-950/80 border border-blue-500/20 space-y-3">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-xl bg-blue-600 text-white flex items-center justify-center font-bold text-xl shadow-sm">
            <HardDrive size={24} />
          </div>
          <div>
            <h2 className="text-lg md:text-xl font-bold text-foreground flex items-center gap-2">
              Google Drive MCP (Official Hosted) & Gmail REST API
              <span className="px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20">
                Official Google Workspace Integration
              </span>
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              Tích hợp công cụ MCP Google Drive cho Farm AI Agent và hệ thống gửi cảnh báo IoT tự động qua Gmail API v1.
            </p>
          </div>
        </div>
      </div>

      {/* Feature Comparison: Gmail API vs Drive MCP */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {/* Gmail API */}
        <div className="p-5 rounded-2xl border border-border/80 bg-card space-y-3">
          <div className="flex items-center gap-2 text-sm font-bold text-emerald-600 dark:text-emerald-400">
            <Mail size={18} />
            <span>Gmail REST API (Dịch vụ Thông báo & Cảnh báo)</span>
          </div>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Sử dụng endpoint chính thức <code>users.messages.send</code> của Gmail REST API v1 để gửi email cảnh báo độ ẩm đất, nhiệt độ cao, máy bơm lỗi hoặc báo cáo PDF nông trại.
          </p>
          <div className="space-y-1.5 text-xs text-muted-foreground pt-1">
            <div className="flex items-center gap-2">
              <CheckCircle2 size={13} className="text-emerald-500 shrink-0" />
              <span><strong>Scope tối thiểu:</strong> <code>https://www.googleapis.com/auth/gmail.send</code> (chỉ gửi, không đọc hộp thư).</span>
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 size={13} className="text-emerald-500 shrink-0" />
              <span><strong>Chuẩn email:</strong> RFC 2822 MIME message được mã hóa Base64URL an toàn.</span>
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 size={13} className="text-emerald-500 shrink-0" />
              <span><strong>Deterministic Rules:</strong> Cảnh báo do ngưỡng cảm biến kích hoạt với cooldown chống spam.</span>
            </div>
          </div>
        </div>

        {/* Google Drive MCP */}
        <div className="p-5 rounded-2xl border border-border/80 bg-card space-y-3">
          <div className="flex items-center gap-2 text-sm font-bold text-blue-600 dark:text-blue-400">
            <HardDrive size={18} />
            <span>Google Drive MCP (Official Hosted Server)</span>
          </div>
          <p className="text-xs text-muted-foreground leading-relaxed">
            Kết nối trực tiếp tới Google Official Hosted MCP Server tại <code>https://drivemcp.googleapis.com/mcp/v1</code> qua giao thức <strong>Streamable HTTP</strong>.
          </p>
          <div className="space-y-1.5 text-xs text-muted-foreground pt-1">
            <div className="flex items-center gap-2">
              <CheckCircle2 size={13} className="text-blue-500 shrink-0" />
              <span><strong>Giao thức:</strong> Streamable HTTP (chuẩn MCP Protocol 2026-07-28).</span>
            </div>
            <div className="flex items-center gap-2">
              <CheckCircle2 size={13} className="text-blue-500 shrink-0" />
              <span><strong>Danh mục Tools:</strong> 8 công cụ (search_files, read_file_content, download_file_content, ...).</span>
            </div>
            <div className="flex items-center gap-2">
              <AlertTriangle size={13} className="text-amber-500 shrink-0" />
              <span><strong>Trạng thái:</strong> Google Workspace Developer Preview (cần đăng ký Early Access).</span>
            </div>
          </div>
        </div>
      </div>

      {/* Step-by-Step Google Cloud Configuration Guide */}
      <div className="rounded-2xl border border-border/80 bg-card p-6 space-y-5">
        <h3 className="font-bold text-base text-foreground flex items-center gap-2">
          <Key className="text-primary" size={18} />
          Hướng dẫn Thiết lập Google Cloud Project & OAuth 2.0 Web Client
        </h3>

        <div className="space-y-4 text-xs">
          <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border space-y-2">
            <span className="font-bold text-foreground text-xs flex items-center gap-1.5">
              <span className="w-5 h-5 rounded-full bg-primary text-white flex items-center justify-center text-[10px]">1</span>
              Tạo Google Cloud Project và Bật các API bắt buộc
            </span>
            <p className="text-muted-foreground leading-relaxed pl-6">
              Truy cập <a href="https://console.cloud.google.com" target="_blank" rel="noreferrer" className="text-primary underline font-medium inline-flex items-center gap-0.5">Google Cloud Console <ExternalLink size={10} /></a> &rarr; Tạo project mới (hoặc chọn project hiện có) &rarr; Vào <strong>APIs & Services &rarr; Library</strong> và bật:
            </p>
            <ul className="list-disc list-inside text-muted-foreground pl-8 space-y-1">
              <li><code>Gmail API</code> (để gửi thông báo cảnh báo và báo cáo nông trại)</li>
              <li><code>Google Drive API</code> (quản lý file tài liệu)</li>
              <li><code>Google Drive MCP API</code> (Official Hosted Server)</li>
            </ul>
          </div>

          <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border space-y-2">
            <span className="font-bold text-foreground text-xs flex items-center gap-1.5">
              <span className="w-5 h-5 rounded-full bg-primary text-white flex items-center justify-center text-[10px]">2</span>
              Cấu hình OAuth Consent Screen & OAuth Client ID
            </span>
            <p className="text-muted-foreground leading-relaxed pl-6">
              Vào <strong>APIs & Services &rarr; Credentials &rarr; Create Credentials &rarr; OAuth Client ID</strong>:
            </p>
            <ul className="list-disc list-inside text-muted-foreground pl-8 space-y-1">
              <li><strong>Application type:</strong> <code>Web application</code></li>
              <li><strong>Authorized redirect URIs:</strong> Thêm URL ứng dụng (VD: <code>http://localhost:5173/mcp</code> hoặc domain production)</li>
              <li><strong>AI Agent Setting:</strong> Đánh dấu chọn <em>"Use this client for an AI-powered agent"</em> theo hướng dẫn Google Drive MCP</li>
              <li>Sao chép <strong>Client ID</strong> và <strong>Client Secret</strong> dán vào file <code>.env</code>:
                <pre className="mt-1 p-2 rounded-lg bg-slate-900 text-slate-100 font-mono text-[11px]">
GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com{"\n"}
GOOGLE_CLIENT_SECRET=your-client-secret
                </pre>
              </li>
            </ul>
          </div>

          <div className="p-4 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border space-y-2">
            <span className="font-bold text-foreground text-xs flex items-center gap-1.5">
              <span className="w-5 h-5 rounded-full bg-primary text-white flex items-center justify-center text-[10px]">3</span>
              Đăng ký Google Workspace Developer Preview (Cho Google Drive MCP)
            </span>
            <p className="text-muted-foreground leading-relaxed pl-6">
              Google Drive MCP API hiện đang trong giai đoạn <strong>Developer Preview</strong>. Dự án Cloud của bạn cần điền mẫu đăng ký tại:
              <br />
              👉 <a href="https://developers.google.com/workspace/preview" target="_blank" rel="noreferrer" className="text-blue-600 dark:text-blue-400 underline font-semibold inline-flex items-center gap-1 mt-1">
                developers.google.com/workspace/preview <ExternalLink size={11} />
              </a>
              <br />
              <em>Lưu ý: Ngay cả khi Google Drive MCP trả về HTTP 403 do đang đợi duyệt Preview, tính năng Gmail API vẫn hoạt động 100% để gửi cảnh báo IoT.</em>
            </p>
          </div>
        </div>
      </div>

      {/* Official Drive MCP Tools Reference Table */}
      <div className="rounded-2xl border border-border/80 bg-card p-6 space-y-4">
        <h3 className="font-bold text-base text-foreground flex items-center gap-2">
          <Terminal className="text-primary" size={18} />
          Bảng Tra cứu Công cụ Google Drive MCP Chính thức (8 Tools)
        </h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-border text-muted-foreground">
                <th className="py-2.5 px-3 font-semibold">Tên Tool</th>
                <th className="py-2.5 px-3 font-semibold">Loại</th>
                <th className="py-2.5 px-3 font-semibold">Mô tả Chức năng</th>
                <th className="py-2.5 px-3 font-semibold">Kiểm soát An toàn</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/60 text-muted-foreground">
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">search_files</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 font-semibold">Read-only</span></td>
                <td className="py-2 px-3">Tìm kiếm tài liệu trên Google Drive theo từ khóa, query hoặc MIME type</td>
                <td className="py-2 px-3 text-emerald-600 font-medium">Tự động cho phép</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">read_file_content</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 font-semibold">Read-only</span></td>
                <td className="py-2 px-3">Đọc nội dung văn bản file hoặc xuất Docs/Sheets thành plain text</td>
                <td className="py-2 px-3 text-emerald-600 font-medium">Lọc Prompt Injection</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">download_file_content</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 font-semibold">Read-only</span></td>
                <td className="py-2 px-3">Tải luồng dữ liệu nhị phân (blob) của file</td>
                <td className="py-2 px-3 text-emerald-600 font-medium">Giới hạn dung lượng</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">get_file_metadata</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 font-semibold">Read-only</span></td>
                <td className="py-2 px-3">Lấy thông tin metadata file (kích thước, thư mục cha, ngày sửa)</td>
                <td className="py-2 px-3 text-emerald-600 font-medium">Tự động cho phép</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">get_file_permissions</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 font-semibold">Read-only</span></td>
                <td className="py-2 px-3">Xem vai trò quyền hạn và danh sách người được chia sẻ file</td>
                <td className="py-2 px-3 text-emerald-600 font-medium">Tự động cho phép</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">list_recent_files</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 font-semibold">Read-only</span></td>
                <td className="py-2 px-3">Liệt kê danh sách file được sửa đổi gần đây</td>
                <td className="py-2 px-3 text-emerald-600 font-medium">Tự động cho phép</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">create_file</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-amber-500/10 text-amber-600 font-semibold">Mutating</span></td>
                <td className="py-2 px-3">Tạo file mới hoặc thư mục trên Google Drive</td>
                <td className="py-2 px-3 text-amber-600 font-medium">Yêu cầu người dùng xác nhận</td>
              </tr>
              <tr>
                <td className="py-2 px-3 font-mono font-semibold text-foreground">copy_file</td>
                <td className="py-2 px-3"><span className="px-2 py-0.5 rounded-full text-[10px] bg-amber-500/10 text-amber-600 font-semibold">Mutating</span></td>
                <td className="py-2 px-3">Tạo bản sao của file có sẵn trong Google Drive</td>
                <td className="py-2 px-3 text-amber-600 font-medium">Yêu cầu người dùng xác nhận</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      {/* Farm AI Agent Voice / Chat Usage Examples */}
      <div className="rounded-2xl border border-border/80 bg-card p-6 space-y-4">
        <h3 className="font-bold text-base text-foreground flex items-center gap-2">
          <Globe className="text-primary" size={18} />
          Mẫu Câu Lệnh Sử Dụng với Farm AI Agent
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border space-y-1.5">
            <span className="font-semibold text-foreground">🔍 Tra cứu Google Drive</span>
            <p className="text-muted-foreground font-mono">"Tìm tài liệu dứa MD2 trên Google Drive"</p>
            <p className="text-[11px] text-muted-foreground">Agent sẽ gọi tool <code>search_files</code> và trả về danh sách tài liệu.</p>
          </div>
          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border space-y-1.5">
            <span className="font-semibold text-foreground">📄 Đọc nội dung tệp</span>
            <p className="text-muted-foreground font-mono">"Đọc nội dung file [File-ID] trên Google Drive"</p>
            <p className="text-[11px] text-muted-foreground">Agent gọi <code>read_file_content</code> với cơ chế lọc prompt injection.</p>
          </div>
          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border space-y-1.5">
            <span className="font-semibold text-foreground">📋 Liệt kê công cụ Drive</span>
            <p className="text-muted-foreground font-mono">"Liệt kê các công cụ Google Drive"</p>
            <p className="text-[11px] text-muted-foreground">Hiển thị trạng thái kết nối và danh mục tools được phép gọi.</p>
          </div>
          <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border space-y-1.5">
            <span className="font-semibold text-foreground">📨 Gửi báo cáo qua Gmail</span>
            <p className="text-muted-foreground font-mono">"Gửi email báo cáo tình hình nông trại đến engineer@farm.com"</p>
            <p className="text-[11px] text-muted-foreground">Tạo báo cáo tổng hợp và gửi trực tiếp qua Gmail REST API.</p>
          </div>
        </div>
      </div>
    </div>
  );
}
