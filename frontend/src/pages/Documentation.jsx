import React, { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  BookOpen, Wrench, ShieldAlert, FileText, Server, Sparkles, CheckCircle2, 
  ExternalLink, Download, Droplet, Sun, Layers, HelpCircle, Terminal, Cpu, ArrowRight
} from 'lucide-react';
import ToolGuide from '../components/ToolGuide';

export default function Documentation() {
  const [activeTab, setActiveTab] = useState('agronomy');

  const tabs = [
    { id: 'agronomy', label: 'Cẩm nang Dứa MD2 & FAO-56', icon: Droplet },
    { id: 'tools', label: 'Hệ thống AI Tools', icon: Wrench },
    { id: 'mcp', label: 'Kiến trúc MCP & Tích hợp', icon: Server },
    { id: 'safety', label: 'An toàn Vận hành IoT', icon: ShieldAlert },
  ];

  return (
    <div className="max-w-6xl mx-auto pb-16 space-y-8">
      {/* Page Header */}
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-border/60 pb-6"
      >
        <div>
          <h1 className="text-2xl md:text-3xl font-bold bg-gradient-to-r from-primary to-emerald-600 bg-clip-text text-transparent flex items-center gap-3">
            <BookOpen size={30} className="text-primary" />
            Tài liệu Kỹ thuật & Hướng dẫn Vận hành
          </h1>
          <p className="text-muted-foreground mt-1.5 text-sm md:text-base">
            Cẩm nang chuyên sâu về canh tác dứa MD2, mô hình tính toán tưới FAO-56, hệ sinh thái AI Tools và giao thức MCP.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-primary/10 text-primary border border-primary/20">
            MD2 Pineapple AIoT v2.4
          </span>
        </div>
      </motion.div>

      {/* Main Tab Navigation */}
      <div className="flex flex-wrap items-center gap-2 border-b border-border/60 pb-3">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-primary text-primary-foreground shadow-sm'
                  : 'bg-muted/50 hover:bg-muted text-muted-foreground hover:text-foreground'
              }`}
            >
              <Icon size={16} />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Tab Contents */}
      <AnimatePresence mode="wait">
        {activeTab === 'agronomy' && (
          <motion.div
            key="agronomy"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-8"
          >
            {/* MD2 Overview Card */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
              <div className="p-5 rounded-2xl bg-card border border-border/70 space-y-3">
                <div className="w-10 h-10 rounded-xl bg-amber-500/10 text-amber-600 dark:text-amber-400 flex items-center justify-center font-bold">
                  CAM
                </div>
                <h3 className="font-bold text-base text-foreground">Sinh lý Thoát hơi nước (CAM)</h3>
                <p className="text-xs text-muted-foreground leading-relaxed">
                  Dứa MD2 đóng khí khổng vào ban ngày và chỉ mở vào ban đêm để hấp thụ CO2. Lượng bốc thoát hơi nước thực tế (ETc) rất thấp (1.2 - 2.5 mm/ngày). Màng phủ nilon đen giúp giảm 50 - 70% lượng nước bốc hơi từ mặt đất.
                </p>
              </div>

              <div className="p-5 rounded-2xl bg-card border border-border/70 space-y-3">
                <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400 flex items-center justify-center font-bold">
                  FAO
                </div>
                <h3 className="font-bold text-base text-foreground">Mô hình FAO-56 Penman-Monteith</h3>
                <p className="text-xs text-muted-foreground leading-relaxed">
                  Tính toán bốc thoát hơi nước chuẩn ET0 kết hợp hệ số cây trồng dứa MD2: giai đoạn đầu Kc = 0.50, giữa vụ Kc = 0.30 - 0.50, cuối vụ Kc = 0.30. Tỷ lệ cạn kiệt cho phép p = 0.60 với độ sâu rễ hữu hiệu Zr = 30 - 35 cm.
                </p>
              </div>

              <div className="p-5 rounded-2xl bg-card border border-border/70 space-y-3">
                <div className="w-10 h-10 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 flex items-center justify-center font-bold">
                  NPK
                </div>
                <h3 className="font-bold text-base text-foreground">Dinh dưỡng & Xử lý Ra hoa</h3>
                <p className="text-xs text-muted-foreground leading-relaxed">
                  Cây cần Kali cao (bắt buộc dùng K2SO4, tuyệt đối không dùng KCl). Cắt đạm 30 ngày trước khi ép hoa bằng khí đá (CaC2) hoặc Ethrel khi cây đạt từ 1.8 kg trở lên. Cắt tưới trước thu hoạch 10 - 15 ngày để nâng độ đường Brix đạt 14° trở lên.
                </p>
              </div>
            </div>

            {/* FAO-56 Detail & Formula Section */}
            <div className="rounded-2xl border border-border/70 bg-card p-6 space-y-4">
              <div className="flex items-center gap-2 text-lg font-bold text-foreground">
                <Droplet className="text-primary" size={20} />
                Công thức Cân bằng Nước Vùng Rễ Hằng Ngày (FAO-56)
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Hệ thống AI Agent tự động cập nhật độ cạn kiệt độ ẩm vùng rễ (Dr,i) vào cuối mỗi ngày dựa trên số liệu cảm biến IoT và khí quyển:
              </p>
              <div className="p-4 rounded-xl bg-muted/60 font-mono text-xs overflow-x-auto text-foreground/90 space-y-1.5 border border-border/40">
                <p className="font-bold text-primary">D_r,i = D_r,i-1 - (P_i - RO_i) - I_i + ET_c,i + DP_i</p>
                <p className="text-[11px] text-muted-foreground">• D_r: Độ suy giảm độ ẩm vùng rễ (mm). Khi D_r ≥ RAW = p * TAW (27 - 33 mm), AI kích hoạt khuyến cáo tưới.</p>
                <p className="text-[11px] text-muted-foreground">• TAW = 1000 * (FC - PWP) * Zr ≈ 49.0 mm (với đất sét pha cát, FC=0.30, PWP=0.16, Zr=0.35m).</p>
                <p className="text-[11px] text-muted-foreground">• I_net = D_r; Lượng nước tưới thô I_gross = I_net / 0.90 (Hiệu suất béc nhỏ giọt bù áp).</p>
              </div>
            </div>

            {/* Integrated Research Assets */}
            <div className="space-y-4">
              <h3 className="font-bold text-base text-foreground flex items-center gap-2">
                <FileText className="text-primary" size={18} />
                Tài liệu Nghiên cứu Chuyên sâu trong Knowledge Base
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-5 rounded-xl border border-border/60 bg-muted/20 flex flex-col justify-between space-y-3">
                  <div>
                    <h4 className="font-bold text-sm text-foreground">Sổ tay Sinh lý học & Bảo vệ Thực vật Dứa MD2</h4>
                    <p className="text-xs text-muted-foreground mt-1 leading-relaxed">
                      Hướng dẫn chi tiết 5 giai đoạn sinh trưởng (DAP 0 - 540), chẩn đoán bệnh thối nõn (Phytophthora nicotianae), héo đỏ (PMWaV) và tỷ lệ phối trộn phân bón NPK qua hệ thống tưới nhỏ giọt.
                    </p>
                  </div>
                  <div className="text-[11px] font-mono text-primary flex items-center gap-1.5">
                    <CheckCircle2 size={13} /> Lưu trữ tại: docs/research/md2_pineapple_knowledge_base.md
                  </div>
                </div>

                <div className="p-5 rounded-xl border border-border/60 bg-muted/20 flex flex-col justify-between space-y-3">
                  <div>
                    <h4 className="font-bold text-sm text-foreground">Hướng dẫn Tính toán Nhu cầu Nước & Lịch tưới FAO-56</h4>
                    <p className="text-xs text-muted-foreground mt-1 leading-relaxed">
                      Đặc tả kỹ thuật bảng hệ số Kc/Kcb, thông số thổ nhưỡng vùng rễ ráo nước, ngưỡng cạn kiệt RAW và liên động hoãn tưới khi dự báo mưa trong 24 giờ tới ≥ 15 mm.
                    </p>
                  </div>
                  <div className="text-[11px] font-mono text-primary flex items-center gap-1.5">
                    <CheckCircle2 size={13} /> Lưu trữ tại: docs/research/fao56_md2_pineapple_irrigation_guide.md
                  </div>
                </div>
              </div>
            </div>
          </motion.div>
        )}

        {activeTab === 'tools' && (
          <motion.div
            key="tools"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <div className="border-b border-border/50 pb-3">
              <h3 className="text-lg font-bold text-foreground flex items-center gap-2">
                <Wrench className="text-primary" size={20} />
                Danh mục AI Tools (Function Calling)
              </h3>
              <p className="text-xs text-muted-foreground mt-1">
                AI Assistant sử dụng cơ chế ReAct (Reason + Act) kết hợp Tool Calling để truy xuất dữ liệu cảm biến thực địa và thực thi mô hình tính toán:
              </p>
            </div>
            <ToolGuide />
          </motion.div>
        )}

        {activeTab === 'mcp' && (
          <motion.div
            key="mcp"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <div className="p-6 rounded-2xl bg-card border border-border/70 space-y-4">
              <div className="flex items-center gap-2 text-lg font-bold text-foreground">
                <Server className="text-primary" size={20} />
                Kiến trúc Hybrid Model Context Protocol (Option C)
              </div>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Farm AIoT áp dụng mô hình <strong>Hybrid Architecture</strong>: Vòng lặp Chat Assistant nội bộ gọi trực tiếp in-memory vào Domain Services (&lt;1.5ms). Đồng thời, máy chủ công bố một MCP Server Adapter chuẩn hóa giao thức để các AI client ngoại vi (như Claude Desktop, Cursor, AI bên thứ ba) có thể phát hiện và gọi công cụ.
              </p>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
                <div className="p-4 rounded-xl bg-muted/40 border border-border/50 space-y-2">
                  <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                    <Terminal size={14} className="text-blue-500" /> STDIO Transport (Local Host)
                  </span>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Khởi chạy qua tiến trình con cục bộ. Luồng stdout được cô lập 100% cho JSON-RPC 2.0 messages; mọi log hệ thống được điều hướng sang stderr để không làm vỡ frame giao thức.
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-muted/40 border border-border/50 space-y-2">
                  <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                    <Cpu size={14} className="text-emerald-500" /> SSE / HTTP Transport (Remote SaaS)
                  </span>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Kết nối qua Server-Sent Events kèm Bearer JWT. Hỗ trợ đầy đủ phân quyền đa trang trại và kiểm duyệt lệnh tác động vật lý qua mạng an toàn.
                  </p>
                </div>
              </div>

              {/* Sample Config Snippet */}
              <div className="space-y-2 pt-2">
                <span className="text-xs font-semibold text-foreground">Mẫu cấu hình Claude Desktop (claude_desktop_config.json):</span>
                <pre className="p-4 rounded-xl bg-slate-950 text-slate-100 font-mono text-[11px] overflow-x-auto border border-slate-800">
{`{
  "mcpServers": {
    "farm-aiot-md2": {
      "command": "python",
      "args": ["-m", "app.mcp.server", "--transport", "stdio"],
      "env": {
        "FARM_TENANT_ID": "farm_tanlap_01",
        "API_BASE_URL": "http://localhost:8000"
      }
    }
  }
}`}
                </pre>
              </div>
            </div>
          </motion.div>
        )}

        {activeTab === 'safety' && (
          <motion.div
            key="safety"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <div className="bg-amber-500/10 border border-amber-500/20 rounded-2xl p-6 text-amber-900 dark:text-amber-200 space-y-4">
              <div className="flex items-center gap-2 text-lg font-bold text-amber-600 dark:text-amber-400">
                <ShieldAlert size={22} />
                Quy tắc Bắt buộc: Liên động An toàn IoT (IoT Safety Interlock)
              </div>
              <p className="text-xs leading-relaxed opacity-95">
                Hệ thống AI Assistant được kết nối trực tiếp với trạm điều khiển phần cứng tưới và máy bơm công suất lớn qua ThingsBoard RPC. Nhằm ngăn chặn triệt để sự cố vỡ đường ống hoặc chập điện do thao tác nhầm, hệ thống bắt buộc thực thi các nguyên tắc:
              </p>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
                <div className="p-4 rounded-xl bg-card border border-border/70 text-foreground space-y-2">
                  <h4 className="font-bold text-xs flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400">
                    <CheckCircle2 size={14} /> 1. Xác nhận 2 bước (Two-Step Challenge)
                  </h4>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Mọi yêu cầu bật bơm/van đều trả về mã xác thực <code>ACTION_CONFIRMATION_REQUIRED</code> với hạn dùng 60 giây. Thiết bị chỉ kích hoạt sau khi người dùng xác nhận rõ ràng.
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-card border border-border/70 text-foreground space-y-2">
                  <h4 className="font-bold text-xs flex items-center gap-1.5 text-blue-600 dark:text-blue-400">
                    <CheckCircle2 size={14} /> 2. Ràng buộc Ngưỡng Áp lực & Thời tiết
                  </h4>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Tự động ngắt khẩn cấp nếu áp lực đường ống vượt 3.5 bar hoặc dự báo lượng mưa trong 24 giờ tới ≥ 15 mm để tránh ngập úng phát tán nấm <em>Phytophthora</em>.
                  </p>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
