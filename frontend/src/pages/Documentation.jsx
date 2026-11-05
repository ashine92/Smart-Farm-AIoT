import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  BookOpen, Wrench, ShieldAlert, FileText, Server, Sparkles, CheckCircle2, 
  ExternalLink, Download, Droplet, Sun, Layers, HelpCircle, Terminal, Cpu, ArrowRight,
  HardDrive, BarChart3, Activity
} from 'lucide-react';
import ToolGuide from '../components/ToolGuide';
import NotionMcpGuide from '../components/NotionMcpGuide';
import GoogleWorkspaceGuide from '../components/GoogleWorkspaceGuide';
import Latex from '../components/Latex';
import EvaluationDashboard from './EvaluationDashboard';
import AIObservability from './AIObservability';

export default function Documentation() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabFromUrl = searchParams.get('tab');
  const [activeTab, setActiveTab] = useState(tabFromUrl || 'agronomy');

  useEffect(() => {
    if (tabFromUrl && tabFromUrl !== activeTab) {
      setActiveTab(tabFromUrl);
    }
  }, [tabFromUrl]);

  const handleTabChange = (tabId) => {
    setActiveTab(tabId);
    setSearchParams({ tab: tabId });
  };

  const tabs = [
    { id: 'agronomy', label: 'Cẩm nang Dứa MD2 & FAO-56', icon: Droplet },
    { id: 'evaluation', label: 'Đánh giá AI & RAG', icon: BarChart3 },
    { id: 'observability', label: 'Giám sát AI (Observability)', icon: Activity },
    { id: 'tools', label: 'Hệ thống AI Tools', icon: Wrench },
    { id: 'mcp', label: 'Kiến trúc MCP & Tích hợp', icon: Server },
    { id: 'notion', label: 'Kết nối Notion MCP', icon: FileText },
    { id: 'google', label: 'Google Drive MCP & Gmail API', icon: HardDrive },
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
              onClick={() => handleTabChange(tab.id)}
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

            {/* FAO-56 Detail & Formula Section (Rendered in LaTex via KaTeX) */}
            <div className="rounded-2xl border border-primary/20 bg-gradient-to-br from-card via-card/95 to-primary/5 p-6 md:p-8 space-y-6 shadow-sm">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-border/60 pb-4">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center font-bold">
                    <Droplet size={22} />
                  </div>
                  <div>
                    <h3 className="text-lg md:text-xl font-bold text-foreground">
                      Công thức Cân bằng Nước Vùng Rễ Hằng Ngày (FAO-56)
                    </h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Tiêu chuẩn quốc tế FAO Irrigation and Drainage Paper 56 (Allen et al., 1998)
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20">
                    Mô hình FAO-56 Chuẩn
                  </span>
                  <span className="px-3 py-1 rounded-full text-xs font-semibold bg-primary/10 text-primary border border-primary/20">
                    Cây dứa MD2
                  </span>
                </div>
              </div>

              <p className="text-xs md:text-sm text-muted-foreground leading-relaxed">
                Hệ thống AI Agent tự động cập nhật độ suy giảm độ ẩm vùng rễ (<Latex math="D_{r,i}" />) vào cuối mỗi ngày dựa trên tích hợp số liệu vi khí hậu IoT, cảm biến độ ẩm đất và dự báo thời tiết 24h:
              </p>

              {/* Main Primary Equation Banner */}
              <div className="p-5 md:p-6 rounded-2xl bg-card/90 border border-primary/30 shadow-md space-y-3 relative overflow-hidden backdrop-blur-sm">
                <div className="text-[11px] font-bold uppercase tracking-wider text-primary flex items-center gap-1.5">
                  <Sparkles size={14} /> Phương trình Cân bằng Nước Tầng Rễ Hằng Ngày
                </div>
                <div className="py-2 text-foreground font-semibold">
                  <Latex
                    block={true}
                    math="D_{r,i} = D_{r,i-1} - (P_i - RO_i) - I_i - CR_i + ET_{c,i} + DP_i"
                    className="text-base md:text-xl text-primary font-bold"
                  />
                </div>
                <p className="text-center text-[11px] text-muted-foreground italic">
                  Đơn vị tính quy chuẩn: milimet (mm) trên toàn bộ chiều sâu tầng rễ hữu hiệu <Latex math="Z_r" />
                </p>
              </div>

              {/* Term Breakdown Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
                <div className="p-4 rounded-xl bg-muted/40 border border-border/60 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">Độ suy giảm độ ẩm</span>
                    <Latex math="D_{r,i}" className="text-primary font-bold" />
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Lượng nước cạn kiệt trong tầng rễ cuối ngày <Latex math="i" /> so với độ ẩm dung tích đồng ruộng (FC).
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-muted/40 border border-border/60 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">Mưa hiệu dụng</span>
                    <Latex math="P_i - RO_i" className="text-emerald-600 dark:text-emerald-400 font-bold" />
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Tổng lượng mưa <Latex math="P_i" /> trừ đi dòng chảy mặt <Latex math="RO_i" /> ngấm trực tiếp vào đất.
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-muted/40 border border-border/60 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">Lượng nước tưới</span>
                    <Latex math="I_i" className="text-blue-600 dark:text-blue-400 font-bold" />
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Chiều sâu nước tưới thực nhận qua béc nhỏ giọt bù áp thấm vào tầng rễ trong ngày.
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-muted/40 border border-border/60 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">Nhu cầu nước bốc thoát</span>
                    <Latex math="ET_{c,i}" className="text-amber-600 dark:text-amber-400 font-bold" />
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Bốc thoát hơi nước cây dứa MD2: <Latex math="ET_{c} = K_c \cdot ET_0" /> (với <Latex math="K_c = 0.30 - 0.50" />).
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-muted/40 border border-border/60 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">Thấm sâu đáy rễ</span>
                    <Latex math="DP_i" className="text-indigo-600 dark:text-indigo-400 font-bold" />
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Thất thoát do trọng lực vượt quá sức chứa đồng ruộng: <Latex math="DP_i = \max(0, -D_{r,i})" />.
                  </p>
                </div>

                <div className="p-4 rounded-xl bg-muted/40 border border-border/60 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-foreground">Dâng mao dẫn ngầm</span>
                    <Latex math="CR_i" className="text-teal-600 dark:text-teal-400 font-bold" />
                  </div>
                  <p className="text-[11px] text-muted-foreground leading-relaxed">
                    Mao dẫn nước từ mực nước ngầm nông lên tầng rễ (với đất đồi dốc thoát nước tốt, <Latex math="CR_i \approx 0" />).
                  </p>
                </div>
              </div>

              {/* Secondary Soil Water Thresholds and Irrigation Rules */}
              <div className="pt-2 border-t border-border/50 space-y-4">
                <h4 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                  Ngưỡng Nước Thổ Nhưỡng & Quy Chuẩn Ra Quyết Định Tưới
                </h4>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {/* TAW & RAW Card */}
                  <div className="p-4 rounded-xl bg-card border border-border/70 space-y-2.5">
                    <div className="text-xs font-bold text-foreground flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-primary" />
                      Tổng lượng nước khả dụng (TAW) & Dễ tiêu (RAW)
                    </div>
                    <div className="py-1">
                      <Latex
                        block={true}
                        math="TAW = 1000 \cdot (\theta_{FC} - \theta_{WP}) \cdot Z_r \approx 49.0\text{ mm}"
                        className="text-xs md:text-sm text-primary font-semibold"
                      />
                    </div>
                    <div className="py-1">
                      <Latex
                        block={true}
                        math="RAW = p \cdot TAW \approx 24.5 - 29.4\text{ mm} \quad (p = 0.50 - 0.60)"
                        className="text-xs md:text-sm text-emerald-600 dark:text-emerald-400 font-semibold"
                      />
                    </div>
                    <p className="text-[11px] text-muted-foreground leading-relaxed">
                      Với đất sét pha cát đặc thù dứa MD2: <Latex math="\theta_{FC} = 0.30" />, <Latex math="\theta_{WP} = 0.16" />, tầng rễ hữu hiệu <Latex math="Z_r = 0.35\text{ m}" />.
                    </p>
                  </div>

                  {/* Trigger & Pump Duration Card */}
                  <div className="p-4 rounded-xl bg-card border border-border/70 space-y-2.5">
                    <div className="text-xs font-bold text-foreground flex items-center gap-2">
                      <span className="w-2 h-2 rounded-full bg-emerald-500" />
                      Quy tắc Kích hoạt Tưới & Thời lượng Chạy bơm
                    </div>
                    <div className="py-1">
                      <Latex
                        block={true}
                        math="I_{gross} = \frac{I_{net}}{\eta_{irr}} = \frac{D_{r,i}}{0.90} \quad \text{khi } D_{r,i} \ge RAW"
                        className="text-xs md:text-sm text-blue-600 dark:text-blue-400 font-semibold"
                      />
                    </div>
                    <div className="py-1">
                      <Latex
                        block={true}
                        math="T_{pump} = \frac{I_{gross} \cdot A}{1000 \cdot Q_{pump}} \quad (\text{giờ})"
                        className="text-xs md:text-sm text-foreground font-semibold"
                      />
                    </div>
                    <p className="text-[11px] text-muted-foreground leading-relaxed">
                      Hiệu suất béc nhỏ giọt bù áp <Latex math="\eta_{irr} = 90\%" />. Tự động liên động hoãn tưới nếu dự báo mưa 24h tới <Latex math="P_{forecast} \ge 15\text{ mm}" />.
                    </p>
                  </div>
                </div>

                {/* Water Stress Coefficient Ks */}
                <div className="p-4 rounded-xl bg-card border border-border/70 space-y-2">
                  <div className="text-xs font-bold text-foreground flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-amber-500" />
                    Hệ số Suy giảm do Stress Hạn hán (<Latex math="K_s" />)
                  </div>
                  <div className="py-1.5 overflow-x-auto">
                    <Latex
                      block={true}
                      math="K_s = \begin{cases} 1, & \text{khi } D_{r,i} \le RAW \\ \dfrac{TAW - D_{r,i}}{(1 - p) \cdot TAW}, & \text{khi } RAW < D_{r,i} \le TAW \\ 0, & \text{khi } D_{r,i} > TAW \end{cases}"
                      className="text-xs md:text-sm text-amber-600 dark:text-amber-400 font-semibold"
                    />
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    Khi <Latex math="D_{r,i} > RAW" />, độ ẩm giảm dưới ngưỡng dễ tiêu khiến khí khổng đóng lại một phần để giảm thoát hơi nước, AI cảnh báo stress nước cấp độ Warning.
                  </p>
                </div>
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

        {activeTab === 'evaluation' && (
          <motion.div
            key="evaluation"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <EvaluationDashboard />
          </motion.div>
        )}

        {activeTab === 'observability' && (
          <motion.div
            key="observability"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <AIObservability />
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

              {/* Callout to Notion MCP Guide */}
              <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/25 flex items-center justify-between flex-wrap gap-3">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-card border border-border flex items-center justify-center font-serif font-black text-sm">
                    N
                  </div>
                  <div>
                    <h4 className="text-xs font-bold text-foreground">Tích hợp Notion MCP Client (Official Streamable HTTP)</h4>
                    <p className="text-[11px] text-muted-foreground">
                      Xem cẩm nang chi tiết kết nối Web OAuth 2.0 PKCE, danh mục tools và hướng dẫn xử lý sự cố.
                    </p>
                  </div>
                </div>
                <button
                  onClick={() => setActiveTab('notion')}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-medium transition-colors"
                >
                  Mở Cẩm nang Notion MCP <ArrowRight size={13} />
                </button>
              </div>
            </div>
          </motion.div>
        )}

        {activeTab === 'notion' && (
          <motion.div
            key="notion"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <NotionMcpGuide />
          </motion.div>
        )}

        {activeTab === 'google' && (
          <motion.div
            key="google"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            className="space-y-6"
          >
            <GoogleWorkspaceGuide />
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
