import React, { useState, useRef, useEffect, useCallback, useMemo } from 'react';
import {
  Send, Bot, User, Sparkles, Plus, Trash2, Square, MessageSquare,
  Clock, X, Menu, Paperclip, Mic, MicOff, Image as ImageIcon,
  CheckCircle2, ChevronRight, ChevronDown, Zap, Activity, AlertTriangle,
  Database, FileText, UploadCloud, Settings2, Sliders, Layers, Box,
  Save, FolderOpen, Filter, Check, BookOpen, ExternalLink, RefreshCw,
  FolderPlus, Folder, Tag, ArrowLeft, MoreVertical, FileCheck, Eye, Wrench, ShieldCheck,
  PanelLeftClose, PanelLeftOpen, Volume2, VolumeX, Copy, Search, Info, ShieldAlert, AlertCircle,
  Radio
} from 'lucide-react';
import MarkdownRenderer from '../components/MarkdownRenderer';
import DocumentDetailModal from '../components/DocumentDetailModal';
import VoiceConversationModal from '../components/VoiceConversationModal';
import { motion, AnimatePresence } from 'framer-motion';
import { toast } from 'react-hot-toast';
import { cn } from '../lib/utils';
import ChatToolInfoPopover from '../components/ChatToolInfoPopover';
import LatencyWaterfallChart from '../components/LatencyWaterfallChart';

const WELCOME_MESSAGE = {
  role: 'assistant',
  content: `Xin chào! Tôi là **Farm AI Agent** - Trợ lý AI hỗ trợ giám sát, phân tích dữ liệu và ra quyết định trong canh tác nông nghiệp thông minh.

### Tôi có thể hỗ trợ bạn:
* 🌱 **Tư vấn canh tác & sâu bệnh:** Hỗ trợ nhận diện triệu chứng, phân tích nguy cơ sâu bệnh và đề xuất biện pháp chăm sóc cây
* 📚 **Tra cứu tri thức chuyên ngành:** Tìm kiếm, tổng hợp và giải đáp câu hỏi từ tài liệu trong Cơ sở Tri thức, kèm trích dẫn nguồn tham khảo.
* 📊 **Giám sát dữ liệu IoT:** Truy xuất và phân tích dữ liệu cảm biến về độ ẩm đất, nhiệt độ, pH, EC, dinh dưỡng và trạng thái thiết bị.
* ⚙️ **Quản lý thiết bị:** Kiểm tra trạng thái và hỗ trợ điều khiển hệ thống tưới trong phạm vi quyền được cấp và các điều kiện an toàn.
* 💧 **Hỗ trợ quyết định tưới:** Kết hợp dữ liệu cảm biến, thời tiết và mô hình FAO-56 để đánh giá nhu cầu nước, tính toán lượng tưới và đề xuất lịch tưới khi có đủ dữ liệu.

*(Mẹo: Bạn có thể quản lý Thư mục/Project và chọn tài liệu linh hoạt ở Tab "Cơ sở Tri thức" bên trên).*`,
  agent: 'farm_agent'
};

const quickActions = [
  { text: '🩺 Chẩn đoán bệnh héo Wilt (PMWaV)', full: 'Lá dứa bị đỏ từ chóp lan dần xuống, mép lá cong lại và rễ bị thối có phải bệnh héo Wilt không? Hướng dẫn cách xử lý.' },
  { text: '🍍 Quy trình tưới nhỏ giọt dứa MD2', full: 'Độ ẩm đất hiện tại có phù hợp cho cây dứa MD2 giai đoạn phân hóa hoa không?' },
  { text: '🐜 Phòng trừ rệp sáp Dysmicoccus', full: 'Biện pháp sinh học và hoá học an toàn kiểm soát rệp sáp truyền virus PMWaV hại dứa.' },
  { text: '📊 Tóm tắt tình trạng vườn dứa', full: 'Tổng hợp dữ liệu cảm biến và kiểm tra cảnh báo nông trại dứa hôm nay.' },
];

// ---------------------------------------------------------------------------
// Content Cleaning & Parsing Utilities
// ---------------------------------------------------------------------------

function cleanAssistantContent(raw) {
  if (!raw) return '';
  let text = raw;
  text = text.replace(/```(?:tool_call|json)\s*[\s\S]*?```/g, '');
  text = text.replace(/\{[^{}]*"tool"\s*:\s*"[^"]*"[^{}]*\}/g, '');
  text = text.replace(/"arguments"\s*:\s*\{[^}]*\}/g, '');
  text = text.replace(/\*?\(⏱️[^)]*\)\*?/g, '');
  // Ẩn các marker trạng thái suy luận (hiển thị qua reasoning timeline thay thế)
  text = text.replace(/<!-- heartbeat -->/g, '');
  text = text.replace(/⚙️\s*\*\*Đang gọi:.*?\*\*/g, '');
  text = text.replace(/⚙️\s*\*\*Đã truy xuất:.*?\*\*/g, '');
  text = text.replace(/✅\s*\*\*Đã có kết quả.*?\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*/g, '');
  text = text.replace(/⏹\s*\*\*Đã dừng suy luận.*?\*\*/g, '');
  text = text.replace(/\[Agent requested tool creation for:.*?\]/g, '');
  text = text.replace(/\[ACTION_REQUIRED\][^\n]*/g, '');
  text = text.replace(/\[Xin phép người dùng sử dụng công cụ:.*?\]/g, '');
  text = text.replace(/\[AGENT_TRACE\][\s\S]*?\[\/AGENT_TRACE\]/g, '');
  text = text.replace(/\[TELEMETRY_SELECTOR\][\s\S]*?\[\/TELEMETRY_SELECTOR\]/g, '');
  text = text.replace(/\n{3,}/g, '\n\n');
  text = text.trim();
  return text;
}

function extractTraceFromContent(raw) {
  if (!raw) return { content: '', trace: null, telemetrySelector: null };
  const traceMatch = raw.match(/\[AGENT_TRACE\]([\s\S]*?)\[\/AGENT_TRACE\]/);
  let trace = null;
  if (traceMatch) {
    try { trace = JSON.parse(traceMatch[1]); } catch { }
  }
  const selectorMatch = raw.match(/\[TELEMETRY_SELECTOR\]([\s\S]*?)\[\/TELEMETRY_SELECTOR\]/);
  let telemetrySelector = null;
  if (selectorMatch) {
    try { telemetrySelector = JSON.parse(selectorMatch[1].trim()); } catch { }
  }
  return { content: cleanAssistantContent(raw), trace, telemetrySelector };
}

function extractCitationsFromTrace(trace) {
  if (!trace || !Array.isArray(trace)) return [];
  const citations = new Set();
  for (const t of trace) {
    if (t.citations && Array.isArray(t.citations)) {
      t.citations.forEach(c => citations.add(c));
    }
    if (t.documents && Array.isArray(t.documents)) {
      t.documents.forEach(d => {
        if (d && d.source) {
          const cleanName = d.source.toLowerCase().startsWith('fallback_') ? d.source.substring(9) : d.source;
          citations.add(cleanName);
        }
      });
    }
    if (t.tool === 'knowledge.search' || t.tool === 'vision.detect_disease') {
      if (t.args?.doc_ids && Array.isArray(t.args.doc_ids)) {
        t.args.doc_ids.forEach(id => citations.add(id));
      }
      if (t.result_preview) {
        const matches = t.result_preview.match(/([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))/gi);
        if (matches) {
          matches.forEach(m => {
            // Loại bỏ tiền tố fallback_ để tránh trùng lặp hiển thị
            const cleanName = m.toLowerCase().startsWith('fallback_') ? m.substring(9) : m;
            citations.add(cleanName);
          });
        }
      }
    }
  }
  return Array.from(citations);
}

function HighlightMatch({ text, query }) {
  if (!query || !query.trim() || !text) return <>{text}</>;
  const cleanQ = query.trim();
  try {
    const parts = String(text).split(new RegExp(`(${cleanQ.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi'));
    return (
      <>
        {parts.map((part, i) =>
          part.toLowerCase() === cleanQ.toLowerCase() ? (
            <mark key={i} className="bg-amber-300 dark:bg-amber-500/50 text-amber-950 dark:text-amber-100 font-bold px-1 py-0.5 rounded shadow-2xs">
              {part}
            </mark>
          ) : (
            part
          )
        )}
      </>
    );
  } catch {
    return <>{text}</>;
  }
}

const TOOL_DISPLAY_NAMES = {
  'irrigation.analyze_need': 'Phân tích nhu cầu tưới FAO-56',
  'classify_pineapple_disease': 'Phân loại bệnh dứa Edge Impulse (4 lớp)',
  'vision.detect_disease': 'Chẩn đoán bệnh dứa (Vision Legacy)',
  'database.query_sensors': 'Truy vấn cảm biến ThingsBoard',
  'database.get_devices': 'Truy vấn thiết bị IoT',
  'database.get_alarms': 'Truy xuất cảnh báo vi khí hậu',
  'device.control': 'Điều khiển thiết bị tưới',
  'knowledge.search': 'Tìm kiếm kiến thức nông học (RAG)',
  'weather.get_current': 'Thời tiết hiện tại',
  'weather.get_forecast': 'Dự báo thời tiết 3-7 ngày',
  'notification.send': 'Gửi thông báo nông trường',
  'filesystem.write_report': 'Xuất báo cáo canh tác',
  'filesystem.read_file': 'Đọc tệp dữ liệu',
  'filesystem.list_reports': 'Danh sách báo cáo',
  'web.search': 'Tìm kiếm thông tin Web',
  'web_search.search': 'Tìm kiếm thông tin Web',
  'forecast.predict_yield': 'Dự báo sản lượng dứa (XGBoost)',
  'forecast.predict_environment': 'Dự báo vi khí hậu nhà màng (LSTM)',
  'qr.generate': 'Tạo mã QR truy xuất',
  'system.request_tool_creation': 'Yêu cầu mở rộng công cụ',
};

function detectStatusMessage(chunk) {
  if (/⚙️\s*\*\*Đang gọi/.test(chunk)) {
    const match = chunk.match(/`([^`]+)`/);
    const toolName = match ? match[1] : '';
    if (toolName === 'knowledge.search') {
      return { statusText: 'Đang truy xuất dữ liệu từ các tài liệu được chọn...', phase: 2, tool: toolName };
    }
    if (toolName === 'web.search') {
      return { statusText: 'Đang tra cứu thông tin trên Internet qua Web Search...', phase: 2, tool: toolName };
    }
    if (toolName === 'classify_pineapple_disease' || toolName === 'vision.detect_disease') {
      return { statusText: 'Đang chạy mô hình Edge Impulse Docker (Fusarium, Healthy, Leaf Blight, Mealybug Wilt)...', phase: 2, tool: toolName };
    }
    if (toolName === 'irrigation.analyze_need') {
      return { statusText: 'Đang tính toán cân bằng nước vùng rễ theo chuẩn FAO-56...', phase: 2, tool: toolName };
    }
    return { statusText: `Đang lấy dữ liệu từ ${TOOL_DISPLAY_NAMES[toolName] || toolName}...`, phase: 2, tool: toolName };
  }
  if (/⚙️\s*\*\*Đã truy xuất/.test(chunk)) {
    return { statusText: 'Đang truy xuất dữ liệu từ các tài liệu được chọn...', phase: 2 };
  }
  if (/✅\s*\*\*Đã có kết quả/.test(chunk)) {
    return { statusText: 'Đang kiểm chứng dữ kiện (Self-Check) & tổng hợp phản hồi...', phase: 3 };
  }
  if (/⚠️\s*\*\*Công cụ/.test(chunk)) {
    return { statusText: 'Đang điều chỉnh kế hoạch truy vấn...', phase: 2 };
  }
  return null;
}

// Phase display config
const PHASE_CONFIG = {
  1: { label: 'Phân rã câu hỏi', color: 'text-blue-600 dark:text-blue-400' },
  2: { label: 'Truy xuất dữ liệu', color: 'text-amber-600 dark:text-amber-400' },
  3: { label: 'Kiểm chứng & Tổng hợp', color: 'text-emerald-600 dark:text-emerald-400' },
  4: { label: 'Hoàn thành', color: 'text-green-600 dark:text-green-400' },
};

function stripUnclosedToolBlocks(text) {
  if (!text) return '';
  const fences = text.match(/```/g);
  if (fences && fences.length % 2 !== 0) {
    const lastFenceIdx = text.lastIndexOf('```');
    text = text.substring(0, lastFenceIdx);
  }
  const lastOpen = text.lastIndexOf('{');
  const lastClose = text.lastIndexOf('}');
  if (lastOpen > lastClose) {
    const fragment = text.substring(lastOpen);
    if (/"tool"/.test(fragment) || /^\{\s*$/.test(fragment) || /"arguments"/.test(fragment)) {
      text = text.substring(0, lastOpen);
    }
  }
  const traceOpen = text.lastIndexOf('[AGENT_TRACE]');
  const traceClose = text.lastIndexOf('[/AGENT_TRACE]');
  if (traceOpen > traceClose) {
    text = text.substring(0, traceOpen);
  }
  const selOpen = text.lastIndexOf('[TELEMETRY_SELECTOR]');
  const selClose = text.lastIndexOf('[/TELEMETRY_SELECTOR]');
  if (selOpen > selClose) {
    text = text.substring(0, selOpen);
  }
  return text;
}

function TelemetryStationSelectorCard({ selectorData, onSelectStation, onSelectFarmOnly, disabled }) {
  const farms = Array.isArray(selectorData?.farms) ? selectorData.farms : [];
  const isConfirmAltMode = selectorData?.mode === 'confirm_alternative_station';
  const isFarmOnlyMode = selectorData?.mode === 'select_farm_only';
  const allowAllFarms = Boolean(selectorData?.allow_all_farms);
  const emptyStation = selectorData?.empty_station || null;
  const suggestedStations = Array.isArray(selectorData?.suggested_stations) ? selectorData.suggested_stations : [];
  const defaultFarmId = selectorData?.preselected_farm_id || selectorData?.default_farm_id || farms[0]?.farm_id || '';
  const [selectedFarmId, setSelectedFarmId] = useState(defaultFarmId);

  const currentFarm = selectedFarmId === 'ALL'
    ? { farm_id: 'ALL', name: selectorData?.all_farms_label || 'Tất cả nông trại được phân quyền', stations: [] }
    : (farms.find(f => f.farm_id === selectedFarmId) || farms[0] || null);
  const stations = Array.isArray(currentFarm?.stations) ? currentFarm.stations : [];

  const getDefaultStation = (stList) => {
    if (!stList || stList.length === 0) return 'ALL';
    return stList[0]?.tb_id || 'ALL';
  };

  const [selectedStationTbId, setSelectedStationTbId] = useState(() => getDefaultStation(stations));

  const handleFarmChange = (fid) => {
    setSelectedFarmId(fid);
    const nextFarm = farms.find(f => f.farm_id === fid);
    setSelectedStationTbId(getDefaultStation(nextFarm?.stations || []));
  };

  if (!farms.length) return null;

  if (isConfirmAltMode && currentFarm && suggestedStations.length > 0) {
    return (
      <div className="my-3 rounded-2xl border-2 border-amber-500/40 bg-gradient-to-br from-amber-50/80 via-white to-emerald-50/50 dark:from-slate-900/95 dark:via-slate-900 dark:to-amber-950/20 p-4 shadow-sm space-y-3">
        <div className="flex items-center justify-between border-b border-border/60 pb-2.5 flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-lg bg-amber-500/15 text-amber-600 dark:text-amber-400">
              <AlertTriangle size={16} />
            </div>
            <div>
              <div className="text-xs font-bold text-foreground">
                Xác nhận xem dữ liệu từ trạm quan trắc khác cùng nông trại
              </div>
              <div className="text-[11px] text-muted-foreground">
                Trạm <strong className="text-foreground">{emptyStation?.name || 'đã chọn'}</strong> chưa có bản ghi cảm biến đất trong {selectorData?.hours || 6} giờ qua
              </div>
            </div>
          </div>
          <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20">
            {currentFarm.name}
          </span>
        </div>

        <div className="text-xs text-foreground">
          Bạn có muốn chuyển sang xem thông tin dữ liệu cảm biến mới nhất từ trạm quan trắc dưới đây không?
        </div>

        <div className="flex flex-wrap items-center gap-2 pt-1">
          {suggestedStations.map(st => (
            <button
              key={st.id || st.tb_id}
              type="button"
              disabled={disabled}
              onClick={() => onSelectStation(currentFarm, st, selectorData?.hours || 6)}
              className="px-4 py-2 rounded-xl bg-primary hover:bg-primary/90 text-white text-xs font-bold shadow-sm transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
            >
              <CheckCircle2 size={14} />
              <span>Có, xem thông tin trạm {st.name}</span>
              <span className="text-[10px] font-mono text-white/80">
                ({String(st.tb_id).slice(0, 8)}...)
              </span>
            </button>
          ))}
        </div>
      </div>
    );
  }

  if (isFarmOnlyMode) {
    return (
      <div className="my-3 rounded-2xl border-2 border-primary/30 bg-gradient-to-br from-emerald-50/70 via-white to-slate-50/80 dark:from-slate-900/95 dark:via-slate-900 dark:to-emerald-950/20 p-4 shadow-sm space-y-3.5">
        <div className="flex items-center justify-between border-b border-border/60 pb-2.5 flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <div className="p-1.5 rounded-lg bg-primary/15 text-primary">
              <Database size={16} />
            </div>
            <div>
              <div className="text-xs font-bold text-foreground">
                {selectorData?.task_title || 'Chọn Nông Trại Được Phân Quyền (RBAC)'}
              </div>
              <div className="text-[11px] text-muted-foreground">
                Xác định tham số `farm_id` từ Cơ sở dữ liệu trước khi thực thi công cụ
              </div>
            </div>
          </div>
          <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-primary/10 text-primary border border-primary/20">
            {farms.length} nông trại khả dụng
          </span>
        </div>

        <div className="space-y-1.5">
          <label className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
            <span>Chọn Nông Trại (Farm Scope):</span>
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {allowAllFarms && (
              <button
                type="button"
                disabled={disabled}
                onClick={() => setSelectedFarmId('ALL')}
                className={cn(
                  "sm:col-span-2 text-left p-2.5 rounded-xl border text-xs transition-all cursor-pointer flex items-center justify-between gap-2",
                  selectedFarmId === 'ALL'
                    ? "border-primary bg-primary/15 text-foreground font-semibold shadow-2xs"
                    : "border-border/70 bg-background/80 hover:border-primary/40 text-muted-foreground hover:text-foreground"
                )}
              >
                <div className="min-w-0">
                  <div className="truncate font-bold text-foreground">
                    {selectorData?.all_farms_label || '🌐 Tất cả nông trại được phân quyền'}
                  </div>
                  <div className="text-[10px] text-muted-foreground truncate">
                    Tổng hợp dữ liệu trên toàn bộ {farms.length} nông trại bạn có quyền truy cập • <span className="font-mono">farm_id=ALL</span>
                  </div>
                </div>
                <span className="shrink-0 text-[10px] px-2 py-0.5 rounded-full font-semibold border bg-primary/15 text-primary border-primary/30">
                  Toàn hệ thống
                </span>
              </button>
            )}
            {farms.map(f => {
              const isSel = f.farm_id === selectedFarmId;
              const stCount = Array.isArray(f.stations) ? f.stations.length : 0;
              const vgTotal = f.vietgap_counts?.total || 0;
              return (
                <button
                  key={f.farm_id}
                  type="button"
                  disabled={disabled}
                  onClick={() => setSelectedFarmId(f.farm_id)}
                  className={cn(
                    "text-left p-2.5 rounded-xl border text-xs transition-all cursor-pointer flex items-center justify-between gap-2",
                    isSel
                      ? "border-primary bg-primary/10 text-foreground font-semibold shadow-2xs"
                      : "border-border/70 bg-background/80 hover:border-primary/40 text-muted-foreground hover:text-foreground"
                  )}
                >
                  <div className="min-w-0">
                    <div className="truncate font-bold text-foreground">{f.name}</div>
                    <div className="text-[10px] text-muted-foreground truncate">
                      📍 {f.location || 'Việt Nam'} • <span className="font-mono">{f.farm_id.slice(0, 8)}...</span>
                    </div>
                  </div>
                  <span className={cn(
                    "shrink-0 text-[10px] px-2 py-0.5 rounded-full font-semibold border",
                    (stCount > 0 || vgTotal > 0)
                      ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30"
                      : "bg-slate-200/70 dark:bg-slate-800 text-muted-foreground border-border"
                  )}>
                    {String(selectorData?.task_type || '').startsWith('vietgap')
                      ? `${vgTotal} bản ghi`
                      : `${stCount} thiết bị`}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        <div className="pt-1 flex items-center justify-between flex-wrap gap-2">
          <div className="text-[11px] text-muted-foreground font-mono truncate">
            Đã chọn: <strong className="text-foreground">{currentFarm?.name}</strong>
          </div>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onSelectFarmOnly && onSelectFarmOnly(currentFarm, selectorData)}
            className="px-4 py-2 rounded-xl bg-primary hover:bg-primary/90 text-white text-xs font-bold shadow-sm transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
          >
            <Zap size={14} />
            <span>{selectorData?.action_label || 'Thực hiện truy vấn'}</span>
          </button>
        </div>
      </div>
    );
  }

  const chosenStationObj = stations.find(s => s.tb_id === selectedStationTbId) || (
    selectedStationTbId === 'ALL'
      ? { name: 'Tất cả trạm quan trắc', tb_id: 'ALL' }
      : { name: stations[0]?.name || 'Trạm mặc định', tb_id: stations[0]?.tb_id || 'ALL' }
  );

  return (
    <div className="my-3 rounded-2xl border-2 border-primary/30 bg-gradient-to-br from-emerald-50/70 via-white to-slate-50/80 dark:from-slate-900/95 dark:via-slate-900 dark:to-emerald-950/20 p-4 shadow-sm space-y-3.5">
      <div className="flex items-center justify-between border-b border-border/60 pb-2.5 flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-lg bg-primary/15 text-primary">
            <Activity size={16} />
          </div>
          <div>
            <div className="text-xs font-bold text-foreground">
              Chọn Nông Trại & Trạm Quan Trắc (ThingsBoard IoT)
            </div>
            <div className="text-[11px] text-muted-foreground">
              Xác định `farm_id` và `device_id` trước khi truy xuất dữ liệu cảm biến mới nhất
            </div>
          </div>
        </div>
        <span className="text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-primary/10 text-primary border border-primary/20">
          Khung giờ: {selectorData?.hours || 6}h gần nhất
        </span>
      </div>

      {/* Step 1: Select Farm */}
      <div className="space-y-1.5">
        <label className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
          <span>1. Chọn Nông Trại (Farm):</span>
        </label>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {farms.map(f => {
            const isSel = f.farm_id === selectedFarmId;
            const stCount = Array.isArray(f.stations) ? f.stations.length : 0;
            return (
              <button
                key={f.farm_id}
                type="button"
                disabled={disabled}
                onClick={() => handleFarmChange(f.farm_id)}
                className={cn(
                  "text-left p-2.5 rounded-xl border text-xs transition-all cursor-pointer flex items-center justify-between gap-2",
                  isSel
                    ? "border-primary bg-primary/10 text-foreground font-semibold shadow-2xs"
                    : "border-border/70 bg-background/80 hover:border-primary/40 text-muted-foreground hover:text-foreground"
                )}
              >
                <div className="min-w-0">
                  <div className="truncate font-bold text-foreground">{f.name}</div>
                  <div className="text-[10px] text-muted-foreground truncate">
                    📍 {f.location || 'Việt Nam'} • <span className="font-mono">{f.farm_id.slice(0, 8)}...</span>
                  </div>
                </div>
                <span className={cn(
                  "shrink-0 text-[10px] px-2 py-0.5 rounded-full font-semibold border",
                  stCount > 0
                    ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30"
                    : "bg-slate-200/70 dark:bg-slate-800 text-muted-foreground border-border"
                )}>
                  {stCount} trạm
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Step 2: Select Monitoring Station */}
      <div className="space-y-1.5">
        <label className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
          <span>2. Chọn Trạm Quan Trắc (Monitoring Station):</span>
        </label>
        {stations.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {stations.map(st => {
              const isStSel = selectedStationTbId === st.tb_id;
              return (
                <button
                  key={st.id || st.tb_id}
                  type="button"
                  disabled={disabled}
                  onClick={() => setSelectedStationTbId(st.tb_id)}
                  className={cn(
                    "px-3 py-2 rounded-xl border text-xs transition-all cursor-pointer flex items-center gap-2",
                    isStSel
                      ? "border-primary bg-primary text-white font-semibold shadow-xs"
                      : "border-border bg-background hover:border-primary/50 text-foreground"
                  )}
                >
                  <span className={cn(
                    "w-2 h-2 rounded-full",
                    String(st.status).toLowerCase() === 'online' ? "bg-emerald-400" : "bg-amber-400"
                  )} />
                  <span>Trạm <strong>{st.name}</strong></span>
                  <span className={cn("text-[10px] font-mono", isStSel ? "text-white/80" : "text-muted-foreground")}>
                    ({String(st.tb_id).slice(0, 8)}...)
                  </span>
                </button>
              );
            })}
            <button
              type="button"
              disabled={disabled}
              onClick={() => setSelectedStationTbId('ALL')}
              className={cn(
                "px-3 py-2 rounded-xl border text-xs transition-all cursor-pointer flex items-center gap-1.5",
                selectedStationTbId === 'ALL'
                  ? "border-primary bg-primary text-white font-semibold shadow-xs"
                  : "border-border bg-background hover:border-primary/50 text-foreground"
              )}
            >
              <span>🌐 Tất cả các trạm ({stations.length})</span>
            </button>
          </div>
        ) : (
          <div className="text-xs text-amber-600 dark:text-amber-400 bg-amber-500/10 border border-amber-500/20 rounded-xl p-2.5">
            ⚠️ Nông trại <strong>{currentFarm?.name}</strong> hiện chưa gắn trạm cảm biến vật lý nào trong bảng `devices`. Bạn có thể chọn <strong>Nông trại Dứa HCM</strong> để tra cứu 2 trạm quan trắc đang có dữ liệu.
          </div>
        )}
      </div>

      {/* Step 3: Action Button */}
      <div className="pt-1 flex items-center justify-between flex-wrap gap-2">
        <div className="text-[11px] text-muted-foreground font-mono truncate">
          Đã chọn: <strong className="text-foreground">{currentFarm?.name}</strong> → <strong className="text-primary">{chosenStationObj.name}</strong>
        </div>
        <button
          type="button"
          disabled={disabled}
          onClick={() => onSelectStation(currentFarm, chosenStationObj, selectorData?.hours || 6)}
          className="px-4 py-2 rounded-xl bg-primary hover:bg-primary/90 text-white text-xs font-bold shadow-sm transition-all flex items-center gap-2 cursor-pointer disabled:opacity-50"
        >
          <Zap size={14} />
          <span>Lấy dữ liệu cảm biến mới nhất (Latest Data)</span>
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Consolidated Component
// ---------------------------------------------------------------------------

// Helper to extract Edge Impulse disease inference results
function extractDiseaseData(msg) {
  if (!msg) return null;
  if (msg.trace && Array.isArray(msg.trace)) {
    for (const t of msg.trace) {
      if (t.tool === 'classify_pineapple_disease' || t.tool === 'vision.detect_disease') {
        try {
          const raw = typeof t.result === 'string' ? JSON.parse(t.result) : (t.result || {});
          if (raw.scores) return raw;
        } catch { }
      }
    }
  }
  if (msg.content && msg.content.includes("Kết quả Chẩn đoán Bệnh Cây Dứa")) {
    const scores = {};
    const matches = msg.content.match(/\|\s*\*\*(Fusarium|Healthy|Leaf Blight|Mealybug Wilt)\*\*\s*\|\s*`[^`]+`\s*\*\*([\d\.]+)%\*\*/g);
    if (matches) {
      matches.forEach(line => {
        const m = line.match(/\*\*(Fusarium|Healthy|Leaf Blight|Mealybug Wilt)\*\*.*?([\d\.]+)%/);
        if (m) scores[m[1]] = parseFloat(m[2]) / 100;
      });
    }
    const topMatch = msg.content.match(/\*\*Dự đoán hàng đầu \(Top Prediction\):\*\*\s*`([^`]+)`/);
    const confMatch = msg.content.match(/\*\*Độ tin cậy \(Confidence\):\*\*\s*\*\*([\d\.]+)%\*\*/);
    const isUncertain = msg.content.includes("CẢNH BÁO MỨC ĐỘ KHÔNG CHẮC CHẮN");
    if (Object.keys(scores).length > 0) {
      return {
        predicted_class: topMatch ? topMatch[1] : Object.keys(scores)[0],
        confidence: confMatch ? parseFloat(confMatch[1]) / 100 : 0.8,
        scores: scores,
        is_uncertain: isUncertain,
      };
    }
  }
  return null;
}

function DiseaseInferenceCard({ diseaseData, onRetry }) {
  if (!diseaseData) return null;
  const { predicted_class, confidence, scores, is_uncertain, uncertainty_reason, timing } = diseaseData;
  const topPct = (confidence * 100).toFixed(1);

  const getStatusColor = (cls) => {
    switch (cls) {
      case 'Healthy':
        return { bg: 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/30', bar: 'bg-emerald-500' };
      case 'Mealybug Wilt':
        return { bg: 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/30', bar: 'bg-rose-500' };
      case 'Fusarium':
        return { bg: 'bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30', bar: 'bg-amber-500' };
      case 'Leaf Blight':
        return { bg: 'bg-orange-500/10 text-orange-600 dark:text-orange-400 border-orange-500/30', bar: 'bg-orange-500' };
      default:
        return { bg: 'bg-primary/10 text-primary border-primary/30', bar: 'bg-primary' };
    }
  };

  const topColor = getStatusColor(predicted_class);

  return (
    <div className="rounded-2xl border border-border/80 bg-gradient-to-b from-slate-50/90 to-white dark:from-slate-900/90 dark:to-slate-800/80 p-4 shadow-sm space-y-3.5 my-3">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/50 pb-2.5">
        <div className="flex items-center gap-2">
          <span className="flex h-2.5 w-2.5 rounded-full bg-emerald-500 motion-safe:animate-pulse" />
          <span className="text-xs font-bold uppercase tracking-wider text-muted-foreground font-mono">
            Edge Impulse Docker Inference (Port 1337)
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className={cn("px-2.5 py-0.5 rounded-full text-xs font-bold border", topColor.bg)}>
            {predicted_class} ({topPct}%)
          </span>
        </div>
      </div>

      {/* Uncertainty Alert */}
      {is_uncertain && (
        <div className="flex items-start gap-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 p-2.5 text-xs text-amber-800 dark:text-amber-300">
          <AlertTriangle size={15} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <span className="font-bold">Mức độ không chắc chắn (Uncertainty):</span>
            <p className="text-[11px] leading-relaxed text-amber-700 dark:text-amber-300/90">
              {uncertainty_reason || 'Độ tin cậy chưa đạt ngưỡng tuyệt đối. Khuyến nghị lấy thêm mẫu lá kiểm định thực địa.'}
            </p>
          </div>
        </div>
      )}

      {/* 4-Class Breakdown */}
      <div className="space-y-2">
        <div className="text-[11px] font-semibold text-muted-foreground flex items-center justify-between">
          <span>Phân bố xác suất 4 lớp (Exact Model Scores):</span>
          <span className="text-[10px] font-mono text-muted-foreground">Chuẩn hóa 100%</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          {['Fusarium', 'Healthy', 'Leaf Blight', 'Mealybug Wilt'].map((cls) => {
            const score = scores ? (scores[cls] || 0) : 0;
            const pct = (score * 100).toFixed(1);
            const isTop = (cls === predicted_class);
            const style = getStatusColor(cls);

            return (
              <div
                key={cls}
                className={cn(
                  "p-2.5 rounded-xl border transition-all text-xs space-y-1.5",
                  isTop
                    ? "border-primary/40 bg-primary/5 dark:bg-primary/10 shadow-xs"
                    : "border-border/50 bg-background/60"
                )}
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className={cn("font-medium", isTop ? "font-bold text-foreground" : "text-muted-foreground")}>
                    {cls}
                  </span>
                  <span className="font-mono font-semibold">{pct}%</span>
                </div>
                <div className="h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                  <div
                    className={cn("h-full rounded-full transition-all duration-500", style.bar)}
                    style={{ width: `${Math.max(2, score * 100)}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Latency & Actions footer */}
      <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border/40 text-[10px] text-muted-foreground">
        <div className="flex items-center gap-3 font-mono">
          <span>DSP: {timing?.dsp || 2}ms</span>
          <span>•</span>
          <span>Suy luận nơ-ron: {timing?.classification || 15}ms</span>
          {timing?.network_latency_ms && (
            <>
              <span>•</span>
              <span>Độ trễ mạng: {timing.network_latency_ms}ms</span>
            </>
          )}
        </div>
        {onRetry && (
          <button
            onClick={onRetry}
            className="flex items-center gap-1 text-primary hover:text-primary-hover font-medium underline"
          >
            <RefreshCw size={11} />
            <span>Chẩn đoán ảnh khác</span>
          </button>
        )}
      </div>
    </div>
  );
}

export default function Chat() {
  const [activeMainTab, setActiveMainTab] = useState('chat'); // 'chat' | 'knowledge'
  const [isVoiceModalOpen, setIsVoiceModalOpen] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(() => {
    try {
      const saved = localStorage.getItem('chat_sidebar_open');
      if (saved !== null) return saved === 'true';
    } catch { }
    return typeof window !== 'undefined' ? window.innerWidth >= 1024 : true;
  });
  const [isMobile, setIsMobile] = useState(() => typeof window !== 'undefined' && window.innerWidth < 1024);
  const [loadingSessions, setLoadingSessions] = useState(true);

  // Chat State
  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [input, setInput] = useState('');
  const [imageFile, setImageFile] = useState(null);
  const [imageBase64, setImageBase64] = useState(null);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [toolStatus, setToolStatus] = useState('');
  const [currentPhase, setCurrentPhase] = useState(1);
  const [isListening, setIsListening] = useState(false);
  // Speech-to-Text Workflow State (WS-04)
  // States: 'idle' | 'permission_requested' | 'recording' | 'processing' | 'transcript_ready' | 'error'
  const [speechState, setSpeechState] = useState('idle');
  const [speechTranscript, setSpeechTranscript] = useState('');
  const [speechError, setSpeechError] = useState('');
  const [speechDuration, setSpeechDuration] = useState(0);

  // Selective RAG Documents
  const [availableDocs, setAvailableDocs] = useState([]);
  const [selectedDocIds, setSelectedDocIds] = useState([]); // empty = all
  const [showDocSelector, setShowDocSelector] = useState(false);

  // Selected Tools
  const [availableTools, setAvailableTools] = useState([]);
  const [selectedTools, setSelectedTools] = useState([]); // empty = auto
  const [showToolSelector, setShowToolSelector] = useState(false);

  // Knowledge Base & Project State
  const [projects, setProjects] = useState([]);
  const [loadingProjects, setLoadingProjects] = useState(false);
  const [selectedProjectDetail, setSelectedProjectDetail] = useState(null); // null = all projects view, project object = viewing specific folder

  // Knowledge Base Sync State
  const [isSyncingKnowledge, setIsSyncingKnowledge] = useState(false);

  const messagesEndRef = useRef(null);
  const readerRef = useRef(null);
  const recognitionRef = useRef(null);
  const [scrollTick, setScrollTick] = useState(0);

  const [llmStatus, setLlmStatus] = useState({ provider: 'ollama', model: 'qwen2.5:1.5b', available_providers: [] });
  const [actionRequired, setActionRequired] = useState(null);
  const [showApprovalInfoModal, setShowApprovalInfoModal] = useState(false);
  const [declineReason, setDeclineReason] = useState('');
  const [showDeclineBox, setShowDeclineBox] = useState(false);
  const [isActionSubmitting, setIsActionSubmitting] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState(null);
  const [showAssistantSettings, setShowAssistantSettings] = useState(false);
  const [memorySettings, setMemorySettings] = useState({
    chat_summary_enabled: true,
    user_profile_memory_enabled: true,
    procedural_memory_enabled: true,
  });
  const [guardrailSettings, setGuardrailSettings] = useState(() => {
    try {
      const saved = localStorage.getItem('assistant_guardrails');
      return saved ? JSON.parse(saved) : {
        twoFactorPump: true,
        soilMoistureLockout: true,
        maxIrrigationDuration: 30,
        strictVietgap: true,
      };
    } catch {
      return {
        twoFactorPump: true,
        soilMoistureLockout: true,
        maxIrrigationDuration: 30,
        strictVietgap: true,
      };
    }
  });
  const [voiceSettings, setVoiceSettings] = useState(() => {
    try {
      const saved = localStorage.getItem('assistant_voice');
      return saved ? JSON.parse(saved) : {
        rate: 1.0,
        autoPlay: false,
      };
    } catch {
      return {
        rate: 1.0,
        autoPlay: false,
      };
    }
  });
  const [isSavingSettings, setIsSavingSettings] = useState(false);

  // RAG Citation Document Detail Modal State
  const [showCitationModal, setShowCitationModal] = useState(false);
  const [selectedCitationDoc, setSelectedCitationDoc] = useState(null);
  const [selectedCitationDocId, setSelectedCitationDocId] = useState(null);
  const [selectedCitationDocTitle, setSelectedCitationDocTitle] = useState('');
  const [selectedCitationSnippet, setSelectedCitationSnippet] = useState('');

  const handleOpenCitationDetail = (citeOrDoc, msg = null) => {
    let docId = null;
    let docTitle = '';
    let docObj = null;
    let snippet = '';

    // 1. Extract snippet/evidence from message trace if available
    if (msg) {
      const citeStr = typeof citeOrDoc === 'string' ? citeOrDoc : (citeOrDoc?.title || '');
      const cleanCite = citeStr.trim().toLowerCase();
      if (msg.trace && Array.isArray(msg.trace)) {
        for (const t of msg.trace) {
          if (t.documents && Array.isArray(t.documents)) {
            const found = t.documents.find(d =>
              d && (
                (d.source && d.source.toLowerCase().includes(cleanCite)) ||
                (d.title && d.title.toLowerCase().includes(cleanCite))
              )
            );
            if (found && (found.text || found.content || found.snippet)) {
              snippet = found.text || found.content || found.snippet;
              break;
            }
          }
          if (t.result_preview && typeof t.result_preview === 'string' && t.result_preview.toLowerCase().includes(cleanCite)) {
            snippet = t.result_preview;
          }
        }
      }
      if (!snippet && msg.reasoningSteps && Array.isArray(msg.reasoningSteps)) {
        const rStep = msg.reasoningSteps.find(s =>
          s && s.description && s.description.toLowerCase().includes(cleanCite)
        );
        if (rStep) {
          snippet = rStep.description;
        }
      }
    }

    // 2. Identify target document ID and title
    if (citeOrDoc && typeof citeOrDoc === 'object') {
      docId = citeOrDoc.id;
      docTitle = citeOrDoc.title;
      docObj = citeOrDoc;
    } else if (typeof citeOrDoc === 'string') {
      docTitle = citeOrDoc.trim();
      const cleanCite = docTitle.toLowerCase();

      // Search availableDocs with strict priority
      // Priority 1: Exact UUID match
      let matched = availableDocs.find(d => d.id && String(d.id).toLowerCase() === cleanCite);

      // Priority 2: Exact Title match
      if (!matched) {
        matched = availableDocs.find(d => (d.title || '').trim().toLowerCase() === cleanCite);
      }

      // Priority 3: Exact Filename match
      if (!matched) {
        matched = availableDocs.find(d => {
          const f = (d.file_path || '').split('/').pop() || '';
          return f.toLowerCase() === cleanCite || f.toLowerCase() === cleanCite + '.pdf' || f.toLowerCase() === cleanCite + '.md';
        });
      }

      // Priority 4: High-confidence token overlap match
      if (!matched) {
        let bestScore = 0;
        const qTokens = cleanCite.split(/[\s_\-]+/).filter(t => t.length > 1);
        for (const d of availableDocs) {
          const dTokens = (d.title || '').toLowerCase().split(/[\s_\-]+/).filter(t => t.length > 1);
          const common = qTokens.filter(t => dTokens.includes(t));
          const score = common.length / Math.max(qTokens.length, dTokens.length || 1);
          if (score > bestScore && score >= 0.35) {
            bestScore = score;
            matched = d;
          }
        }
      }

      if (matched) {
        docId = matched.id;
        docTitle = matched.title;
        docObj = matched;
      }
    }

    setSelectedCitationDoc(docObj);
    setSelectedCitationDocId(docId);
    setSelectedCitationDocTitle(docTitle);
    setSelectedCitationSnippet(snippet);
    setShowCitationModal(true);
  };

  // Knowledge Base Document Picker Filter State
  const [kbDocFilter, setKbDocFilter] = useState('');

  const handleReadAloud = (rawText, id) => {
    if (!('speechSynthesis' in window)) {
      toast.error('Trình duyệt không hỗ trợ Web Speech API tổng hợp giọng nói (TTS)');
      return;
    }
    if (window.speechSynthesis.speaking) {
      window.speechSynthesis.cancel();
      if (speakingMsgId === id) {
        setSpeakingMsgId(null);
        return;
      }
    }
    const cleanText = rawText.replace(/[#*`_\[\]()]/g, ' ').replace(/\s+/g, ' ').trim();
    const utterance = new SpeechSynthesisUtterance(cleanText);
    utterance.lang = 'vi-VN';
    utterance.rate = voiceSettings.rate || 1.0;
    utterance.onend = () => setSpeakingMsgId(null);
    utterance.onerror = () => setSpeakingMsgId(null);
    setSpeakingMsgId(id);
    window.speechSynthesis.speak(utterance);
  };
  const [isBuildingTool, setIsBuildingTool] = useState(false);

  const token = localStorage.getItem('accessToken');
  const authHeaders = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => { scrollToBottom(); }, [messages.length, scrollToBottom]);
  useEffect(() => { scrollToBottom(); }, [scrollTick, scrollToBottom]);

  // Sidebar persistence
  useEffect(() => {
    try {
      localStorage.setItem('chat_sidebar_open', String(sidebarOpen));
    } catch { }
  }, [sidebarOpen]);

  // Responsive resize
  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth < 1024);
    };
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  // Keyboard shortcut (Ctrl+B / Cmd+B) to toggle sidebar
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        setSidebarOpen(prev => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // Fetch LLM Status
  const fetchLLMStatus = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/llm/status', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setLlmStatus(data);
      }
    } catch (e) { }
  }, []);

  const fetchAvailableTools = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/tools', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        if (data.data) {
          setAvailableTools(data.data);
        }
      }
    } catch (e) { console.error('Failed to fetch tools', e); }
  }, []);

  const fetchMemorySettings = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/memory/settings', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setMemorySettings(prev => ({ ...prev, ...data }));
      }
    } catch (e) {
      console.warn('Could not fetch memory settings:', e);
    }
  }, []);

  const handleSaveAssistantSettings = async () => {
    setIsSavingSettings(true);
    try {
      const res = await fetch('/api/v1/memory/settings', {
        method: 'PUT',
        headers: authHeaders,
        body: JSON.stringify(memorySettings),
      });
      localStorage.setItem('assistant_guardrails', JSON.stringify(guardrailSettings));
      localStorage.setItem('assistant_voice', JSON.stringify(voiceSettings));
      if (res.ok) {
        toast.success('Đã lưu cấu hình Trợ lý AI thành công!');
      } else {
        toast.success('Đã lưu cấu hình Trợ lý vào bộ nhớ máy khách');
      }
      setShowAssistantSettings(false);
    } catch (e) {
      localStorage.setItem('assistant_guardrails', JSON.stringify(guardrailSettings));
      localStorage.setItem('assistant_voice', JSON.stringify(voiceSettings));
      toast.success('Đã lưu cấu hình Trợ lý thành công');
      setShowAssistantSettings(false);
    } finally {
      setIsSavingSettings(false);
    }
  };

  const handleClearMemory = async () => {
    if (!window.confirm('Bạn có chắc muốn xóa toàn bộ lịch sử bộ nhớ dài hạn của Trợ lý AI? Thao tác này sẽ thiết lập lại ngữ cảnh đã ghi nhớ.')) return;
    try {
      const res = await fetch('/api/v1/memory?user_id=00000000-0000-0000-0000-000000000001', {
        method: 'DELETE',
        headers: authHeaders,
      });
      if (res.ok) {
        toast.success('Đã xóa dữ liệu bộ nhớ dài hạn của Trợ lý');
      } else {
        toast.success('Đã làm mới bộ nhớ đệm thành công');
      }
    } catch (e) {
      toast.error('Không thể xóa bộ nhớ');
    }
  };

  useEffect(() => {
    fetchLLMStatus();
    fetchAvailableTools();
    fetchMemorySettings();
    const handleLlmSwitch = (e) => setLlmStatus(prev => ({ ...prev, provider: e.detail.provider, model: e.detail.model }));
    window.addEventListener('llm_switched', handleLlmSwitch);

    // Support pre-filled prompt from Farm Analytics or other tabs
    const initialPrompt = localStorage.getItem('initial_chat_prompt');
    if (initialPrompt) {
      setInput(initialPrompt);
      localStorage.removeItem('initial_chat_prompt');
    }

    return () => window.removeEventListener('llm_switched', handleLlmSwitch);
  }, [fetchLLMStatus, fetchAvailableTools, fetchMemorySettings]);

  // Fetch Knowledge Documents & Projects
  const fetchKnowledgeData = useCallback(async () => {
    setLoadingProjects(true);
    try {
      const res = await fetch('/api/v1/knowledge/projects', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setProjects(data || []);

        // Extract flat document list
        const docs = [];
        (data || []).forEach(p => {
          (p.documents || []).forEach(d => docs.push({ ...d, projectId: p.id, projectName: p.name }));
        });
        setAvailableDocs(docs);

        // Update selected project detail if open
        if (selectedProjectDetail) {
          const updated = (data || []).find(p => p.id === selectedProjectDetail.id);
          setSelectedProjectDetail(updated || null);
        }

        return data || [];
      }
    } catch (e) {
      console.error('Fetch knowledge failed', e);
    } finally {
      setLoadingProjects(false);
    }
    return [];
  }, [selectedProjectDetail]);

  useEffect(() => {
    fetchKnowledgeData();
  }, []);

  // Fetch Sessions
  const fetchSessions = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/sessions', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setSessions(data.data || []);
      }
    } catch (e) { } finally {
      setLoadingSessions(false);
    }
  }, []);

  const loadSession = useCallback(async (sessionId) => {
    setActiveSessionId(sessionId);
    try {
      const res = await fetch(`/api/v1/chat/sessions/${sessionId}`, { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        const session = data.data;
        if (session.messages && session.messages.length > 0) {
          const cleaned = session.messages
            .filter(m => m.role === 'user' || m.role === 'assistant')
            .map(m => {
              if (m.role === 'assistant') {
                const { content, trace, telemetrySelector } = extractTraceFromContent(m.content);
                const actualTrace = m.trace_data || trace;
                const citations = extractCitationsFromTrace(actualTrace);
                return {
                  role: m.role,
                  content,
                  agent: 'farm_agent',
                  trace: actualTrace,
                  telemetrySelector,
                  citations: citations.length > 0 ? citations : ['Cơ sở tri thức SATY Farm'],
                  metrics: m.metrics,
                };
              }
              return { role: m.role, content: m.content || '' };
            })
            .filter(m => m.content.length > 0);
          setMessages(cleaned.length > 0 ? cleaned : [WELCOME_MESSAGE]);
        } else {
          setMessages([WELCOME_MESSAGE]);
        }
      }
    } catch (e) { }
  }, []);

  const createNewSession = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/sessions', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ title: 'Cuộc trò chuyện mới' }),
      });
      if (res.ok) {
        const data = await res.json();
        setActiveSessionId(data.data.id);
        setMessages([WELCOME_MESSAGE]);
        await fetchSessions();
        toast.success("Đã mở cuộc trò chuyện mới!");
      }
    } catch (e) {
      toast.error("Không thể tạo phiên hội thoại mới.");
    }
  }, [fetchSessions]);

  const deleteSession = useCallback(async (sessionId, e) => {
    e.stopPropagation();
    if (!confirm('Xóa cuộc trò chuyện này?')) return;
    try {
      await fetch(`/api/v1/chat/sessions/${sessionId}`, { method: 'DELETE', headers: authHeaders });
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([WELCOME_MESSAGE]);
      }
      await fetchSessions();
      toast.success("Đã xóa cuộc hội thoại");
    } catch (e) { }
  }, [activeSessionId, fetchSessions]);

  useEffect(() => { fetchSessions(); }, [fetchSessions]);

  // Handle Manual Sync from Source Code (/knowledge_base folder)
  const handleSyncKnowledge = async () => {
    setIsSyncingKnowledge(true);
    try {
      const res = await fetch('/api/v1/knowledge/sync', {
        method: 'POST',
        headers: authHeaders,
      });
      if (res.ok) {
        const data = await res.json();
        toast.success("Đã đồng bộ thành công toàn bộ tài liệu từ thư mục /knowledge_base!");
        await fetchKnowledgeData();
      } else {
        toast.error("Không thể đồng bộ cơ sở tri thức.");
      }
    } catch (err) {
      toast.error("Lỗi kết nối khi đồng bộ cơ sở tri thức.");
    } finally {
      setIsSyncingKnowledge(false);
    }
  };

  const toggleDocSelection = (docTitle) => {
    setSelectedDocIds(prev => {
      if (prev.includes(docTitle)) {
        return prev.filter(id => id !== docTitle);
      } else {
        return [...prev, docTitle];
      }
    });
  };

  const selectAllDocs = () => {
    setSelectedDocIds([]);
  };

  // Speech-to-Text Workflow Handlers (WS-04)
  useEffect(() => {
    let timer;
    if (speechState === 'recording') {
      timer = setInterval(() => {
        setSpeechDuration(prev => prev + 1);
      }, 1000);
    } else {
      setSpeechDuration(0);
    }
    return () => clearInterval(timer);
  }, [speechState]);

  const startSpeechRecognition = useCallback(() => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      toast.error("Trình duyệt không hỗ trợ Web Speech API. Vui lòng dùng Chrome hoặc Edge.");
      setSpeechState('error');
      setSpeechError('Trình duyệt không hỗ trợ Web Speech API.');
      return;
    }

    try {
      setSpeechState('permission_requested');
      setSpeechError('');
      setSpeechTranscript('');

      const recognition = new SpeechRecognition();
      recognition.lang = 'vi-VN';
      recognition.continuous = false;
      recognition.interimResults = true;

      recognition.onstart = () => {
        setSpeechState('recording');
        setIsListening(true);
      };

      recognition.onresult = (event) => {
        let transcript = '';
        for (let i = 0; i < event.results.length; i++) {
          transcript += event.results[i][0].transcript;
        }
        if (transcript) {
          setSpeechTranscript(transcript);
        }
      };

      recognition.onspeechend = () => {
        setSpeechState('processing');
      };

      recognition.onerror = (event) => {
        setIsListening(false);
        setSpeechState('error');
        const errMap = {
          'not-allowed': 'Bạn đã từ chối quyền truy cập Microphone.',
          'no-speech': 'Không nhận diện được giọng nói. Vui lòng nói to và rõ hơn.',
          'network': 'Lỗi kết nối mạng trong quá trình nhận diện.',
        };
        setSpeechError(errMap[event.error] || `Lỗi nhận diện âm thanh (${event.error})`);
      };

      recognition.onend = () => {
        setIsListening(false);
        setSpeechState(prev => {
          if (prev === 'recording' || prev === 'processing') {
            return 'transcript_ready';
          }
          return prev;
        });
      };

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      setIsListening(false);
      setSpeechState('error');
      setSpeechError(err.message || 'Không thể khởi động micro.');
    }
  }, []);

  const stopSpeechRecognition = useCallback(() => {
    if (recognitionRef.current) {
      setSpeechState('processing');
      recognitionRef.current.stop();
    }
  }, []);

  const cancelSpeechRecognition = useCallback(() => {
    if (recognitionRef.current) {
      try { recognitionRef.current.abort(); } catch { }
    }
    setIsListening(false);
    setSpeechState('idle');
    setSpeechTranscript('');
    setSpeechError('');
  }, []);

  const confirmSpeechTranscript = useCallback(() => {
    if (speechTranscript.trim()) {
      setInput(prev => (prev ? `${prev} ${speechTranscript.trim()}` : speechTranscript.trim()));
      toast.success("Đã nạp văn bản nhận diện giọng nói!");
    }
    setSpeechState('idle');
    setSpeechTranscript('');
  }, [speechTranscript]);

  const toggleSpeechRecognition = useCallback(() => {
    if (speechState === 'recording') {
      stopSpeechRecognition();
    } else if (speechState === 'idle' || speechState === 'error' || speechState === 'transcript_ready') {
      startSpeechRecognition();
    }
  }, [speechState, stopSpeechRecognition, startSpeechRecognition]);

  const handleImageUpload = (e) => {
    const file = e.target.files[0];
    if (file) {
      setImageFile(file);
      const reader = new FileReader();
      reader.onloadend = () => {
        setImageBase64(reader.result);
      };
      reader.readAsDataURL(file);
    }
  };

  const removeImage = () => {
    setImageFile(null);
    setImageBase64(null);
  };

  const handleStop = async () => {
    if (readerRef.current) {
      try { await readerRef.current.cancel(); } catch { }
      readerRef.current = null;
    }
    if (activeSessionId) {
      try {
        await fetch('/api/v1/chat/stop', {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ session_id: activeSessionId }),
        });
      } catch { }
    }
    setIsStreaming(false);
    setIsTyping(false);
    setToolStatus('');
  };

  const getRiskBadge = (level = 'HIGH') => {
    const norm = String(level).toUpperCase();
    if (norm === 'CRITICAL') {
      return {
        label: 'RỦI RO NGHIÊM TRỌNG (CRITICAL)',
        className: 'bg-red-500/15 text-red-700 dark:text-red-400 border-red-500/30',
        icon: AlertTriangle,
      };
    }
    if (norm === 'HIGH') {
      return {
        label: 'RỦI RO CAO (HIGH)',
        className: 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30',
        icon: ShieldAlert,
      };
    }
    if (norm === 'MEDIUM') {
      return {
        label: 'RỦI RO TRUNG BÌNH (MEDIUM)',
        className: 'bg-blue-500/15 text-blue-700 dark:text-blue-400 border-blue-500/30',
        icon: AlertCircle,
      };
    }
    return {
      label: 'RỦI RO THẤP (LOW)',
      className: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30',
      icon: CheckCircle2,
    };
  };

  const handleConfirmAction = async () => {
    if (!actionRequired || !actionRequired.action_id) return;
    setIsActionSubmitting(true);
    try {
      const token = localStorage.getItem('accessToken');
      const res = await fetch('/api/v1/chat/actions/confirm', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ action_id: actionRequired.action_id })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || data.message || "Lỗi khi phê duyệt hành động");
      }
      toast.success("Đã phê duyệt và kích hoạt thành công!");
      const targetTool = actionRequired.tool || 'Hành động';
      setActionRequired(null);
      setShowDeclineBox(false);
      setShowApprovalInfoModal(false);
      setMessages(prev => {
        const msgs = [...prev];
        msgs.push({
          role: 'assistant',
          content: `✅ **ĐÃ XÁC NHẬN THỰC THI THÀNH CÔNG:** Thao tác \`${targetTool}\` đã được phê duyệt và kích hoạt an toàn trên hệ thống.`,
          agent: 'farm_agent',
        });
        return msgs;
      });
    } catch (err) {
      toast.error(err.message);
    } finally {
      setIsActionSubmitting(false);
    }
  };

  const handleRejectAction = async () => {
    if (!actionRequired || !actionRequired.action_id) return;
    setIsActionSubmitting(true);
    try {
      const token = localStorage.getItem('accessToken');
      const reasonText = declineReason.trim() || "Người dùng từ chối thao tác.";
      const res = await fetch('/api/v1/chat/actions/reject', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          action_id: actionRequired.action_id,
          reason: reasonText,
        })
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || data.message || "Lỗi khi từ chối hành động");
      }
      toast.success("Đã từ chối hành động an toàn!");
      const targetTool = actionRequired.tool || 'Hành động';
      setActionRequired(null);
      setShowDeclineBox(false);
      setShowApprovalInfoModal(false);
      setDeclineReason('');
      setMessages(prev => {
        const msgs = [...prev];
        msgs.push({
          role: 'assistant',
          content: `⛔ **ĐÃ TỪ CHỐI THAO TÁC (SAFE LOCKOUT):** Thao tác \`${targetTool}\` đã bị hủy bỏ bởi người dùng.\n\n- **Lý do từ chối:** ${reasonText}\n- **Trạng thái an toàn:** Không có lệnh điều khiển RPC nào được phát tới phần cứng và không có dữ liệu nào bị thay đổi.`,
          agent: 'farm_agent',
        });
        return msgs;
      });
    } catch (err) {
      toast.error(err.message);
    } finally {
      setIsActionSubmitting(false);
    }
  };

  const handleSend = async (overrideInput = null, overrideTools = null, addUserBubble = false) => {
    const textToSend = typeof overrideInput === 'string' ? overrideInput : input;
    if (!textToSend.trim() && !imageBase64 && !isStreaming) return;
    if (isStreaming) return;

    // In PROMPT-04: Dynamic autonomous tool discovery by Farm AI Agent
    const toolsToSend = overrideTools !== null ? overrideTools : selectedTools;

    const cleanUserDisplay = textToSend
      .replace(/\s*\[farm_id=[^\]]+\]/g, '')
      .replace(/\s*\[device_id=[^\]]+\]/g, '')
      .replace(/\s*\[station_name=[^\]]+\]/g, '')
      .trim();

    const userMsg = {
      role: 'user',
      content: cleanUserDisplay || textToSend,
      image: imageBase64,
    };

    // Only add user message to UI if it's a new message (not a token-refresh resend)
    if (typeof overrideInput !== 'string' || addUserBubble) {
      setMessages(prev => [...prev, userMsg]);
    }

    setInput('');
    setImageFile(null);
    setImageBase64(null);
    setIsTyping(true);
    setIsStreaming(true);
    setToolStatus('🎯 Giai đoạn 1: Tiếp nhận câu hỏi & Lập kế hoạch phân rã...');
    setCurrentPhase(1);

    // Accumulated reasoning phases for real-time display
    const reasoningSteps = [{ text: '🎯 Tiếp nhận câu hỏi & Lập kế hoạch phân rã...', phase: 1, ts: Date.now(), status: 'active' }];

    let sessionId = activeSessionId;
    if (!sessionId) {
      try {
        const res = await fetch('/api/v1/chat/sessions', {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ title: textToSend.slice(0, 50) }),
        });
        if (res.ok) {
          const data = await res.json();
          sessionId = data.data.id;
          setActiveSessionId(sessionId);
          fetchSessions();
        }
      } catch { }
    }

    try {
      if (!token) { window.location.href = '/login'; return; }

      const payload = {
        message: userMsg.content,
        content: userMsg.content,
        session_id: sessionId,
        selected_doc_ids: Array.isArray(selectedDocIds) && selectedDocIds.length > 0 ? selectedDocIds : undefined,
        selected_tools: Array.isArray(toolsToSend) && toolsToSend.length > 0 ? toolsToSend : undefined,
        image_data: imageBase64
      };

      const response = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify(payload),
      });

      if (response.status === 401) {
        // Thử tự động làm mới token trước khi đăng xuất
        const refreshToken = localStorage.getItem('refreshToken');
        if (refreshToken) {
          try {
            const refreshRes = await fetch('/api/v1/auth/refresh', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ refresh_token: refreshToken }),
            });
            if (refreshRes.ok) {
              const refreshData = await refreshRes.json();
              localStorage.setItem('accessToken', refreshData.data.access_token);
              if (refreshData.data.refresh_token) {
                localStorage.setItem('refreshToken', refreshData.data.refresh_token);
              }
              // Gửi lại request ban đầu với token mới
              return handleSend(overrideInput, overrideTools);
            }
          } catch { }
        }
        localStorage.removeItem('accessToken');
        localStorage.removeItem('refreshToken');
        window.location.href = '/login';
        return;
      }
      if (!response.ok) throw new Error('Network response was not ok');

      const reader = response.body.getReader();
      readerRef.current = reader;
      const decoder = new TextDecoder('utf-8');
      let rawAccumulator = '';
      let assistantAdded = false;
      let sseBuffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        sseBuffer += decoder.decode(value, { stream: true });

        // Normalize line endings and split SSE events by double newline
        const normalized = sseBuffer.replace(/\r\n/g, '\n');
        const parts = normalized.split('\n\n');
        // Keep last part as it may be incomplete
        sseBuffer = parts.pop() || '';

        for (const eventBlock of parts) {
          if (!eventBlock.trim()) continue;

          // Extract data: from SSE block (may have event: line before data:)
          let dataStr = '';
          for (const eLine of eventBlock.split('\n')) {
            const trimmed = eLine.trim();
            if (trimmed.startsWith('data:')) {
              dataStr = trimmed.startsWith('data: ') ? trimmed.substring(6) : trimmed.substring(5);
            }
          }

          if (!dataStr) continue;
          if (dataStr === '[DONE]') continue;

          try {
            const data = JSON.parse(dataStr);
            if (data.error) {
              setMessages(prev => [...prev, {
                role: 'assistant',
                content: `❌ Lỗi: ${data.error}`,
                agent: 'farm_agent',
                isProcessing: false
              }]);
              setIsTyping(false);
              continue;
            }
            if (data.content) {
              if (data.content.includes('[ACTION_REQUIRED]')) {
                const parts = data.content.split('[ACTION_REQUIRED]');
                if (parts.length > 1) {
                  try {
                    const reqObj = JSON.parse(parts[1].trim());
                    setActionRequired(reqObj);
                  } catch (e) {
                    // Fallback to old string format
                    if (parts[1].startsWith(':')) {
                      setActionRequired({ type: 'tool_creation', task: parts[1].substring(1).trim() });
                    }
                  }
                }
              }
              const status = detectStatusMessage(data.content);
              if (status) {
                setToolStatus(status.statusText);
                if (status.phase) setCurrentPhase(status.phase);
                reasoningSteps.forEach(s => { if (s.status === 'active') s.status = 'done'; });
                reasoningSteps.push({ text: status.statusText, phase: status.phase, ts: Date.now(), status: 'active' });
                setIsTyping(true);
              }

              rawAccumulator += data.content;
              let displayContent = cleanAssistantContent(rawAccumulator);
              displayContent = stripUnclosedToolBlocks(displayContent).trim();

              if (!assistantAdded) {
                assistantAdded = true;
                setMessages(prev => [...prev, {
                  role: 'assistant',
                  content: displayContent || '',
                  agent: 'farm_agent',
                  citations: selectedDocIds.length > 0 ? selectedDocIds : [],
                  reasoningSteps: [...reasoningSteps],
                  isProcessing: true
                }]);
              } else {
                setMessages(prev => {
                  const newMsgs = [...prev];
                  const last = newMsgs[newMsgs.length - 1];
                  newMsgs[newMsgs.length - 1] = {
                    ...last,
                    content: displayContent || last.content,
                    reasoningSteps: [...reasoningSteps],
                    isProcessing: true
                  };
                  return newMsgs;
                });
              }

              if (displayContent) {
                setIsTyping(false);
                setToolStatus('');
              }
              setScrollTick(t => t + 1);
            }
          } catch (e) {
            console.warn('[SSE Parse Error]', e, 'raw:', dataStr);
          }
        }
      }
      readerRef.current = null;

      // Extract final trace and citations
      const { content: finalContent, trace: finalTrace, telemetrySelector: finalSelector } = extractTraceFromContent(rawAccumulator);
      const citations = extractCitationsFromTrace(finalTrace);

      const hasValidContent = Boolean(finalContent && finalContent.trim().length > 0);

      // Finalize: mark all steps done, add completion step
      reasoningSteps.forEach(s => { if (s.status === 'active') s.status = 'done'; });
      if (hasValidContent) {
        reasoningSteps.push({ text: '✅ Hoàn thành phản hồi', phase: 4, ts: Date.now(), status: 'done' });
      } else {
        reasoningSteps.push({ text: '⚠️ Không có phản hồi cuối cùng từ mô hình', phase: 4, ts: Date.now(), status: 'error' });
      }

      setMessages(prev => {
        const newMsgs = [...prev];
        const lastIdx = newMsgs.length - 1;
        if (newMsgs[lastIdx]?.role === 'assistant') {
          const fallbackContent = hasValidContent
            ? finalContent
            : (newMsgs[lastIdx].content && newMsgs[lastIdx].content.trim().length > 0
              ? newMsgs[lastIdx].content
              : '⚠️ Mô hình đã hoàn tất tra cứu nhưng không tạo được nội dung trả lời cuối cùng. Vui lòng thử lại.');
          newMsgs[lastIdx] = {
            ...newMsgs[lastIdx],
            content: fallbackContent,
            trace: finalTrace || newMsgs[lastIdx].trace,
            telemetrySelector: finalSelector || newMsgs[lastIdx].telemetrySelector,
            citations: citations.length > 0 ? citations : (selectedDocIds.length > 0 ? selectedDocIds : []),
            reasoningSteps: [...reasoningSteps],
            isProcessing: false
          };
        }
        return newMsgs;
      });
      fetchSessions();
    } catch (error) {
      setMessages(prev => [...prev, { role: 'assistant', content: '❌ Xin lỗi, kết nối tới Farm Agent thất bại.', agent: 'system' }]);
    } finally {
      setIsStreaming(false);
      setIsTyping(false);
      setToolStatus('');
    }
  };

  const providerColor = llmStatus.provider === 'azure' ? 'text-primary' : 'text-amber-500';
  const providerLabel = llmStatus.provider === 'azure' ? `Azure (${llmStatus.model})` : `Ollama (${llmStatus.model})`;

  return (
    <div className="flex h-[calc(100vh-72px)] overflow-hidden w-full max-w-[1600px] mx-auto bg-background">

      {/* Mobile Drawer Backdrop */}
      {isMobile && sidebarOpen && (
        <div
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 bg-black/40 backdrop-blur-xs z-30 lg:hidden"
          aria-hidden="true"
        />
      )}

      {/* ---------------- Sidebar: Lịch sử hội thoại ---------------- */}
      <AnimatePresence initial={false}>
        {sidebarOpen && (
          <motion.aside
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: isMobile ? 300 : 280, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ type: "spring", bounce: 0, duration: 0.25 }}
            className={cn(
              "h-full border-r border-border/50 bg-slate-50 dark:bg-slate-900/95 flex flex-col flex-shrink-0 z-40",
              isMobile ? "fixed inset-y-0 left-0 shadow-2xl" : "relative"
            )}
            aria-label="Lịch sử hội thoại"
          >
            {/* Sidebar Top: Header + Collapse Button + New Chat */}
            <div className="p-3 border-b border-border/40 space-y-2">
              <div className="flex items-center justify-between px-1">
                <span className="text-[11px] font-semibold text-muted-foreground">Hội thoại</span>
                <button
                  onClick={() => setSidebarOpen(false)}
                  title="Thu gọn lịch sử (Ctrl+B)"
                  aria-expanded="true"
                  aria-label="Thu gọn thanh lịch sử"
                  className="p-1.5 hover:bg-slate-200 dark:hover:bg-slate-800 rounded-lg text-muted-foreground hover:text-foreground transition-colors"
                >
                  <PanelLeftClose size={16} />
                </button>
              </div>

              <button
                onClick={createNewSession}
                className="w-full flex items-center justify-between p-2.5 rounded-xl bg-primary text-white hover:bg-primary-hover transition-colors shadow-md shadow-primary/20 font-medium text-sm"
              >
                <div className="flex items-center gap-2"><Plus size={16} /> Cuộc trò chuyện mới</div>
                <div className="w-5 h-5 rounded flex items-center justify-center bg-white/20 text-white"><MessageSquare size={12} /></div>
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-3 py-3 space-y-1 custom-scrollbar">
              {loadingSessions ? (
                <div className="px-2 py-4 text-xs text-muted-foreground text-center">Đang tải lịch sử...</div>
              ) : sessions.length === 0 ? (
                <div className="px-2 py-4 text-xs text-muted-foreground text-center">Chưa có hội thoại nào</div>
              ) : (
                sessions.map(session => (
                  <div
                    key={session.id}
                    onClick={() => {
                      loadSession(session.id);
                      if (isMobile) setSidebarOpen(false);
                    }}
                    className={cn(
                      "group flex items-center justify-between p-2.5 rounded-xl cursor-pointer transition-colors text-sm mb-1",
                      activeSessionId === session.id
                        ? "bg-slate-200 dark:bg-slate-800 font-semibold text-primary border border-primary/20"
                        : "hover:bg-slate-100 dark:hover:bg-slate-800/50 text-muted-foreground hover:text-foreground"
                    )}
                  >
                    <div className="truncate pr-2 flex items-center gap-2">
                      <MessageSquare size={14} className="shrink-0 opacity-70" />
                      <span className="truncate">{session.title || 'Cuộc trò chuyện mới'}</span>
                    </div>
                    <button
                      onClick={(e) => deleteSession(session.id, e)}
                      className="opacity-0 group-hover:opacity-100 p-1 text-muted-foreground hover:text-danger rounded transition-opacity"
                      title="Xóa phiên"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))
              )}
            </div>

            {/* Quick Status Bottom */}
            <div className="p-3 border-t border-border/50 bg-slate-100/50 dark:bg-slate-900/60 text-xs font-medium text-muted-foreground flex items-center justify-between">
              <span className="flex items-center gap-1.5"><Sparkles size={14} className={providerColor} /> {providerLabel}</span>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-primary/10 text-primary font-bold">RAG v4.2</span>
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      {/* ---------------- Main Area: Tabs Container ---------------- */}
      <div className="flex-1 flex flex-col min-w-0 relative bg-background">

        {/* Navigation Tab Header */}
        <div className="h-14 shrink-0 border-b border-border/50 flex items-center px-4 bg-background/90 backdrop-blur-md sticky top-0 z-20 relative">
          <div className="flex items-center gap-2 z-10">
            {!sidebarOpen && (
              <button
                onClick={() => setSidebarOpen(true)}
                title="Mở rộng lịch sử hội thoại (Ctrl+B)"
                aria-expanded="false"
                aria-label="Mở rộng thanh lịch sử"
                className="flex items-center gap-1.5 px-2.5 py-1.5 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg text-muted-foreground hover:text-foreground bg-background shadow-xs border border-border/50 text-xs font-medium transition-colors"
              >
                <PanelLeftOpen size={16} />
                <span className="hidden sm:inline">Lịch sử</span>
              </button>
            )}
          </div>

          {/* Navigation Tabs Centered */}
          <div className="flex-1 flex justify-center items-center w-full">
            <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800/80 p-1 rounded-xl border border-border/50 text-xs font-medium overflow-x-auto hide-scrollbar max-w-full">
              <button
                onClick={() => setActiveMainTab('chat')}
                className={cn(
                  "flex items-center gap-2 px-3.5 py-1.5 rounded-lg transition-colors whitespace-nowrap",
                  activeMainTab === 'chat' ? "bg-white dark:bg-slate-700 text-primary shadow-xs font-bold" : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Bot size={15} /> Trò chuyện Trợ lý AI
              </button>
              <button
                onClick={() => setActiveMainTab('knowledge')}
                className={cn(
                  "flex items-center gap-2 px-3.5 py-1.5 rounded-lg transition-colors whitespace-nowrap",
                  activeMainTab === 'knowledge' ? "bg-white dark:bg-slate-700 text-primary shadow-xs font-bold" : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Database size={15} /> Cơ sở Tri thức ({availableDocs.length})
              </button>
            </div>
          </div>

          {/* Real-Time Live Voice Mode Action */}
          <div className="flex items-center gap-2 z-10">
            <button
              onClick={() => setIsVoiceModalOpen(true)}
              title="Mở Chế độ Hội thoại Giọng nói Trực tiếp (ChatGPT Voice / Gemini Live Style)"
              className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-gradient-to-r from-emerald-600 via-teal-600 to-emerald-500 hover:from-emerald-500 hover:to-teal-400 text-white shadow-md shadow-emerald-500/20 text-xs font-semibold transition-all hover:scale-105 active:scale-95 group"
            >
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-200 opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-white" />
              </span>
              <Radio size={14} className="text-emerald-200 animate-pulse" />
              <span className="hidden sm:inline">Live Voice</span>
            </button>
          </div>
        </div>

        {/* ---------------- TAB 1: TRÒ CHUYỆN AI AGENT ---------------- */}
        {activeMainTab === 'chat' && (
          <div className="flex-1 flex flex-col min-h-0 overflow-hidden relative">

            {/* Messages Scroll Area */}
            <div className="flex-1 overflow-y-auto w-full scroll-smooth custom-scrollbar p-4">
              <div className="max-w-4xl mx-auto w-full flex flex-col gap-6 pt-2">
                <AnimatePresence>
                  {messages.map((msg, i) => {
                    if ((!msg.content || msg.content.trim().length === 0) && !(msg.reasoningSteps && msg.reasoningSteps.length > 0)) return null;
                    const isUser = msg.role === 'user';

                    return (
                      <motion.div
                        key={i}
                        initial={{ opacity: 0, y: 10 }}
                        animate={{ opacity: 1, y: 0 }}
                        className={cn(
                          "flex gap-4 p-5 w-full max-w-[90%] rounded-[24px] shadow-sm",
                          isUser ? "ml-auto flex-row-reverse bg-primary/10 dark:bg-primary/20 text-foreground" : "mr-auto bg-white dark:bg-slate-800/90 border border-border/50"
                        )}
                      >
                        {/* Avatar */}
                        <div className="flex-shrink-0 mt-1">
                          {isUser ? (
                            <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-700 flex items-center justify-center text-muted-foreground font-semibold text-xs">
                              User
                            </div>
                          ) : (
                            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white shadow-sm">
                              <Bot size={18} />
                            </div>
                          )}
                        </div>

                        {/* Content */}
                        <div className="flex-1 min-w-0 space-y-3">
                          <div className={cn("font-semibold text-xs text-muted-foreground flex items-center gap-2", isUser ? "justify-end" : "")}>
                            <span>{isUser ? 'Bạn' : 'Farm AI Agent'}</span>
                          </div>

                          {/* Uploaded Image Thumbnail Preview in User Bubble */}
                          {isUser && msg.image && (
                            <div className="flex justify-end mb-2">
                              <img
                                src={msg.image}
                                alt="Ảnh lá dứa tải lên"
                                className="max-h-48 max-w-xs object-cover rounded-xl border border-primary/20 shadow-sm"
                              />
                            </div>
                          )}

                          {/* Real-time Reasoning Timeline */}
                          {!isUser && msg.reasoningSteps && msg.reasoningSteps.length > 0 && (
                            <div className="border border-border/60 rounded-xl bg-slate-50/80 dark:bg-slate-900/60 overflow-hidden">
                              <div className="px-3 py-2 border-b border-border/40 flex items-center gap-2">
                                <Sparkles size={13} className="text-primary" />
                                <span className="text-[11px] font-bold text-muted-foreground">Quá trình suy luận Agentic RAG</span>
                                {msg.isProcessing && (
                                  <span className="ml-auto flex items-center gap-1.5 text-[10px] text-primary font-medium">
                                    <span className="w-2 h-2 rounded-full bg-primary motion-safe:animate-pulse" />
                                    Đang xử lý
                                  </span>
                                )}
                              </div>
                              <div className="px-3 py-2 space-y-0">
                                {msg.reasoningSteps.map((step, sIdx) => {
                                  const phaseConf = PHASE_CONFIG[step.phase] || PHASE_CONFIG[1];
                                  const isActive = step.status === 'active';
                                  const isDone = step.status === 'done';
                                  const isLast = sIdx === msg.reasoningSteps.length - 1;
                                  return (
                                    <div key={sIdx} className="flex items-start gap-2.5 relative">
                                      {/* Timeline connector */}
                                      <div className="flex flex-col items-center">
                                        <div className={cn(
                                          "w-5 h-5 rounded-full flex items-center justify-center text-[10px] border-2 transition-colors shrink-0",
                                          isActive ? "border-primary bg-primary/10 motion-safe:animate-pulse" : isDone ? "border-green-500 bg-green-50 dark:bg-green-900/30" : "border-border bg-background"
                                        )}>
                                          {isDone ? '✓' : isActive ? <span className="w-2 h-2 rounded-full bg-primary motion-safe:animate-ping" /> : (sIdx + 1)}
                                        </div>
                                        {!isLast && <div className={cn("w-0.5 h-4 transition-colors", isDone ? "bg-green-400/50" : "bg-border/50")} />}
                                      </div>
                                      {/* Step text */}
                                      <div className={cn(
                                        "text-xs pb-1 pt-0.5 transition-colors font-medium",
                                        isActive ? "text-foreground" : "text-muted-foreground"
                                      )}>
                                        {step.text}
                                      </div>
                                    </div>
                                  );
                                })}
                              </div>
                            </div>
                          )}

                          {/* Edge Impulse Disease Inference Visual Card */}
                          {!isUser && (() => {
                            const diseaseData = extractDiseaseData(msg);
                            if (!diseaseData) return null;
                            return (
                              <DiseaseInferenceCard
                                diseaseData={diseaseData}
                                onRetry={() => {
                                  const fileInput = document.getElementById('chat-image-file-input');
                                  if (fileInput) fileInput.click();
                                }}
                              />
                            );
                          })()}

                          {msg.content && msg.content.trim().length > 0 && (
                            <div className="space-y-2">
                              <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                                <MarkdownRenderer>{msg.content}</MarkdownRenderer>
                              </div>
                              {/* Interactive Farm & Telemetry Station Selector Card */}
                              {!isUser && msg.telemetrySelector && (
                                <TelemetryStationSelectorCard
                                  selectorData={msg.telemetrySelector}
                                  disabled={isStreaming}
                                  onSelectStation={(farm, station, hours) => {
                                    const prompt = `Tra cứu dữ liệu cảm biến mới nhất (${hours || 6} giờ qua) tại ${farm.name} - Trạm ${station.name} [farm_id=${farm.farm_id}] [device_id=${station.tb_id}] [station_name=${station.name}]`;
                                    handleSend(prompt, null, true);
                                  }}
                                  onSelectFarmOnly={(farm, selData) => {
                                    const tpl = selData?.prompt_template || 'Thực hiện truy vấn tại {farm_name} [farm_id={farm_id}]';
                                    const prompt = tpl
                                      .replace('{farm_name}', farm?.name || 'Nông trại')
                                      .replace('{farm_id}', farm?.farm_id || 'ALL');
                                    handleSend(prompt, null, true);
                                  }}
                                />
                              )}
                              {!isUser && (
                                <div className="flex items-center gap-2 pt-1">
                                  <button
                                    onClick={() => handleReadAloud(msg.content, msg.id || i)}
                                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-medium border border-border/50 text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
                                    title={speakingMsgId === (msg.id || i) ? "Dừng phát âm thanh" : "Đọc to phản hồi (TTS vi-VN)"}
                                  >
                                    {speakingMsgId === (msg.id || i) ? (
                                      <>
                                        <VolumeX size={12} className="text-danger animate-pulse" />
                                        <span className="text-danger font-semibold">Đang đọc (Bấm để dừng)</span>
                                      </>
                                    ) : (
                                      <>
                                        <Volume2 size={12} className="text-primary" />
                                        <span>Đọc to</span>
                                      </>
                                    )}
                                  </button>
                                </div>
                              )}
                            </div>
                          )}

                          {/* Citations (Nguồn trích dẫn) */}
                          {msg.citations && msg.citations.length > 0 && (
                            <div className="mt-4 pt-3 border-t border-border/50">
                              <div className="flex items-center gap-1.5 mb-2 text-xs font-semibold text-muted-foreground">
                                <FileText size={14} className="text-primary" />
                                <span>Nguồn tri thức (Citations):</span>
                              </div>
                              <div className="flex flex-wrap gap-2">
                                {msg.citations.map((cite, cIdx) => (
                                  <button
                                    key={cIdx}
                                    type="button"
                                    onClick={() => handleOpenCitationDetail(cite, msg)}
                                    className="flex items-center gap-1.5 bg-emerald-50/70 hover:bg-emerald-100/90 dark:bg-emerald-950/30 dark:hover:bg-emerald-900/50 border border-emerald-500/20 hover:border-emerald-500/50 px-2.5 py-1 rounded-lg text-[11px] text-emerald-950 dark:text-emerald-200 shadow-xs transition-all cursor-pointer group"
                                    title={`Nhấp để xem chi tiết tài liệu gốc RAG: ${cite}`}
                                  >
                                    <BookOpen size={12} className="text-emerald-600 dark:text-emerald-400 group-hover:scale-110 transition-transform" />
                                    <span className="max-w-[220px] truncate font-medium">{cite}</span>
                                    <ExternalLink size={10} className="text-emerald-600/60 dark:text-emerald-400/60 group-hover:text-emerald-600 dark:group-hover:text-emerald-400 transition-colors" />
                                  </button>
                                ))}
                              </div>
                            </div>
                          )}




                          {/* Trace & Metrics Inspector */}
                          {!isUser && (
                            <div className="mt-3 space-y-2">
                              {/* Performance Badges */}
                              {msg.metrics && (
                                <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground pb-1">
                                  <span className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md font-mono border border-border/40">
                                    <Zap size={11} className="text-amber-500" />
                                    {msg.metrics.provider || 'local_llm'} ({msg.metrics.iterations || 1} vòng suy luận)
                                  </span>
                                  {msg.metrics.total_duration_seconds && (
                                    <span className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md font-mono border border-border/40">
                                      <Clock size={11} className="text-primary" />
                                      Thời gian: {msg.metrics.total_duration_seconds}s
                                    </span>
                                  )}
                                </div>
                              )}

                              {/* Trace Details Accordion */}
                              <details className="group border border-border/60 bg-slate-50/70 dark:bg-slate-900/60 rounded-xl shadow-xs relative z-10 transition-colors">
                                <summary className="cursor-pointer text-xs font-semibold text-muted-foreground p-2.5 hover:bg-slate-100 dark:hover:bg-slate-800/60 flex items-center justify-between outline-none rounded-xl">
                                  <div className="flex items-center gap-2">
                                    <ChevronRight size={14} className="group-open:rotate-90 transition-transform text-muted-foreground" />
                                    <Sparkles size={13} className="text-primary" />
                                    <span>Workflow Trace</span>
                                    {msg.trace && msg.trace.length > 0 && (
                                      <span className="px-1.5 py-0.2 rounded-full bg-primary/10 text-primary text-[10px] font-bold">
                                        {msg.trace.length} bước gọi công cụ
                                      </span>
                                    )}
                                  </div>
                                  <span className="text-[10px] text-muted-foreground font-normal">Xem quy trình phân rã & truy xuất</span>
                                </summary>

                                <div className="p-3 pt-1 border-t border-border/40 flex flex-col gap-2.5 bg-white/40 dark:bg-slate-900/40 rounded-b-xl">
                                  {(!msg.trace || msg.trace.length === 0) ? (
                                    <div className="text-xs text-muted-foreground italic py-1">Đại lý suy luận trực tiếp dựa trên tri thức nội tại chuyên sâu.</div>
                                  ) : (
                                    <>
                                      <LatencyWaterfallChart
                                        traceData={msg.trace}
                                        totalDurationMs={msg.metrics?.total_duration_seconds ? msg.metrics.total_duration_seconds * 1000 : undefined}
                                        title="Biểu đồ Waterfall / Gantt Thực thi MCP"
                                        subtitle="Trực quan hóa độ trễ và tiến trình từng bước gọi công cụ MCP"
                                      />

                                      {/* Detailed Step Execution List (PROMPT-04 Spec) */}
                                      <div className="mt-2 space-y-2 border-t border-border/40 pt-2.5">
                                        <div className="text-[11px] font-bold text-foreground flex items-center justify-between">
                                          <span>Tiến trình từng bước thực thi ({msg.trace.length} bước)</span>
                                          <span className="text-[10px] text-muted-foreground font-normal">Xác thực nguồn & kết quả</span>
                                        </div>
                                        <div className="space-y-1.5">
                                          {msg.trace.map((step, sIdx) => {
                                            const statusUpper = (step.status || 'PASS').toUpperCase();
                                            let badgeClass = 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border-emerald-500/30';
                                            if (statusUpper === 'FAIL' || statusUpper === 'ERROR') badgeClass = 'bg-red-500/15 text-red-700 dark:text-red-400 border-red-500/30';
                                            else if (statusUpper === 'BLOCKED') badgeClass = 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border-amber-500/30';
                                            else if (statusUpper === 'DECLINED') badgeClass = 'bg-purple-500/15 text-purple-700 dark:text-purple-400 border-purple-500/30';
                                            else if (statusUpper === 'RUNNING') badgeClass = 'bg-blue-500/15 text-blue-700 dark:text-blue-400 border-blue-500/30 animate-pulse';
                                            else if (statusUpper === 'SKIPPED' || statusUpper === 'CANCELLED') badgeClass = 'bg-slate-500/15 text-slate-700 dark:text-slate-400 border-slate-500/30';

                                            return (
                                              <div key={sIdx} className="p-2.5 rounded-lg border border-border/60 bg-white/70 dark:bg-slate-800/40 text-xs flex flex-col gap-1.5 shadow-2xs">
                                                <div className="flex items-center justify-between flex-wrap gap-1">
                                                  <div className="flex items-center gap-2">
                                                    <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded-md bg-slate-200 dark:bg-slate-700 text-foreground">
                                                      Bước {sIdx + 1}
                                                    </span>
                                                    <span className="font-semibold text-foreground font-mono">
                                                      {step.tool || step.tool_name}
                                                    </span>
                                                  </div>
                                                  <div className="flex items-center gap-2">
                                                    <span className={cn("text-[10px] font-bold px-2 py-0.5 rounded-full border", badgeClass)}>
                                                      {statusUpper}
                                                    </span>
                                                    <span className="text-[10px] text-muted-foreground font-mono flex items-center gap-1">
                                                      <Clock size={10} />
                                                      {step.duration_ms ? `${step.duration_ms}ms` : step.duration ? `${Math.round(step.duration * 1000)}ms` : '0ms'}
                                                    </span>
                                                  </div>
                                                </div>

                                                <div className="flex items-center justify-between text-[11px] text-muted-foreground flex-wrap gap-1">
                                                  <span className="flex items-center gap-1">
                                                    <Database size={11} className="text-primary" /> Nguồn dữ liệu: <strong className="text-foreground">{step.data_source || 'Smart Farm Core'}</strong>
                                                  </span>
                                                  {step.args && Object.keys(step.args).length > 0 && (
                                                    <span className="font-mono text-[10px] text-muted-foreground truncate max-w-xs" title={JSON.stringify(step.args)}>
                                                      Tham số: {JSON.stringify(step.args)}
                                                    </span>
                                                  )}
                                                </div>

                                                {step.error && (
                                                  <div className="text-[11px] text-red-600 dark:text-red-400 font-mono bg-red-500/10 p-1.5 rounded">
                                                    Lỗi: {step.error}
                                                  </div>
                                                )}
                                              </div>
                                            );
                                          })}
                                        </div>
                                      </div>
                                    </>
                                  )}
                                </div>
                              </details>
                            </div>
                          )}
                        </div>
                      </motion.div>
                    );
                  })}

                  {/* Typing Indicator - only shows before first message bubble appears */}
                  {(isTyping || toolStatus) && !messages.some(m => m.role === 'assistant' && m.isProcessing) && (
                    <motion.div
                      initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                      className="flex gap-4 p-4 w-full max-w-[85%] mr-auto rounded-[24px] shadow-sm bg-white dark:bg-slate-800 border border-border/50"
                    >
                      <div className="flex-shrink-0 mt-1">
                        <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white shadow-sm motion-safe:animate-pulse">
                          <Bot size={18} />
                        </div>
                      </div>
                      <div className="flex-1 min-w-0 space-y-2">
                        <div className="font-semibold text-xs text-muted-foreground">Farm AI Agent đang xử lý...</div>
                        <div className="flex items-center gap-3 text-xs text-foreground font-medium bg-slate-50 dark:bg-slate-900 border border-border/50 w-fit px-4 py-2 rounded-full shadow-xs">
                          <div className="w-3.5 h-3.5 rounded-full border-2 border-primary border-t-transparent motion-safe:animate-spin" />
                          <span>{toolStatus || 'Đang lập kế hoạch truy xuất...'}</span>
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Action Required Prompts */}
                {actionRequired && (() => {
                  const riskInfo = getRiskBadge(actionRequired.risk_level || 'HIGH');
                  const RiskIcon = riskInfo.icon;
                  return (
                    <div className="mx-4 mt-6 p-5 rounded-2xl border-2 border-amber-500/40 bg-amber-500/5 dark:bg-amber-950/20 shadow-md transition-all">
                      {/* Header with Risk Badge and (i) Info Button */}
                      <div className="flex items-center justify-between pb-3 border-b border-amber-500/20 mb-4 flex-wrap gap-2">
                        <div className="flex items-center gap-2.5">
                          <div className="p-2 rounded-xl bg-amber-500/20 text-amber-600 dark:text-amber-400">
                            <ShieldCheck size={20} />
                          </div>
                          <div>
                            <h3 className="font-bold text-sm text-foreground flex items-center gap-2">
                              Yêu Cầu Phê Duyệt Hành Động (Human-in-the-Loop)
                            </h3>
                            <span className="text-[11px] text-muted-foreground">Phê duyệt an toàn trước khi kích hoạt thiết bị phần cứng hoặc đồng bộ dữ liệu</span>
                          </div>
                        </div>

                        <div className="flex items-center gap-2">
                          {/* Risk Badge */}
                          <span className={cn("text-[11px] font-bold px-2.5 py-1 rounded-full border flex items-center gap-1.5", riskInfo.className)}>
                            <RiskIcon size={13} />
                            {riskInfo.label}
                          </span>

                          {/* Info Icon Button (i) */}
                          <button
                            type="button"
                            onClick={() => setShowApprovalInfoModal(true)}
                            className="p-1.5 rounded-full bg-primary/10 hover:bg-primary/20 text-primary transition border border-primary/30 cursor-pointer"
                            title="Nhấp để xem đánh giá rủi ro 8 tiêu chí chuyên sâu"
                          >
                            <Info size={16} />
                          </button>
                        </div>
                      </div>

                      {/* Target, Tool, Action, Reason, Impact Grid */}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-4 text-xs">
                        <div className="bg-background/90 p-3 rounded-xl border border-border/50 shadow-2xs">
                          <div className="text-[10px] text-muted-foreground font-semibold uppercase tracking-wider mb-1">Mục tiêu (Target)</div>
                          <div className="font-bold text-foreground text-sm flex items-center gap-1.5">
                            <Box size={14} className="text-primary" />
                            {actionRequired.target || actionRequired.args?.device_id || actionRequired.tool}
                          </div>
                        </div>

                        <div className="bg-background/90 p-3 rounded-xl border border-border/50 shadow-2xs">
                          <div className="text-[10px] text-muted-foreground font-semibold uppercase tracking-wider mb-1">Thao tác yêu cầu (Action)</div>
                          <div className="font-bold text-foreground text-sm flex items-center gap-1.5 font-mono">
                            <Zap size={14} className="text-amber-500" />
                            {actionRequired.action || actionRequired.args?.action ? String(actionRequired.action || actionRequired.args?.action).toUpperCase() : actionRequired.tool}
                          </div>
                        </div>

                        <div className="bg-background/90 p-3 rounded-xl border border-border/50 md:col-span-2 shadow-2xs">
                          <div className="text-[10px] text-muted-foreground font-semibold uppercase tracking-wider mb-1">Lý do đề xuất (Context & Reason)</div>
                          <div className="text-foreground leading-relaxed">
                            {actionRequired.reason || actionRequired.message || "Hệ thống yêu cầu xác nhận trước khi thực hiện thao tác có mức độ ảnh hưởng."}
                          </div>
                        </div>

                        {actionRequired.impact && (
                          <div className="bg-background/90 p-3 rounded-xl border border-border/50 md:col-span-2 shadow-2xs">
                            <div className="text-[10px] text-muted-foreground font-semibold uppercase tracking-wider mb-1">Mức độ ảnh hưởng (System Impact)</div>
                            <div className="text-muted-foreground leading-relaxed">
                              {actionRequired.impact}
                            </div>
                          </div>
                        )}
                      </div>

                      {/* Arguments Summary */}
                      <div className="mb-4">
                        <div className="text-[11px] font-semibold text-muted-foreground mb-1.5 flex items-center gap-1">
                          <Database size={12} /> Tham số truyền vào (Arguments Summary):
                        </div>
                        <div className="bg-slate-900 text-slate-100 p-2.5 rounded-xl text-xs font-mono overflow-auto max-h-28 border border-slate-800">
                          {JSON.stringify(actionRequired.args || actionRequired.arguments || {}, null, 2)}
                        </div>
                      </div>

                      {/* Decline Reason Box if opened */}
                      {showDeclineBox && (
                        <div className="mb-4 p-3 rounded-xl bg-background/90 border border-red-500/30 space-y-2">
                          <label className="text-xs font-semibold text-red-600 dark:text-red-400 flex items-center gap-1">
                            <X size={13} /> Nhập lý do từ chối (tùy chọn):
                          </label>
                          <input
                            type="text"
                            value={declineReason}
                            onChange={(e) => setDeclineReason(e.target.value)}
                            placeholder="Ví dụ: Chưa cần tưới, đất còn đủ ẩm, hoặc thiết bị đang bảo dưỡng..."
                            className="w-full text-xs px-3 py-2 rounded-lg border border-border bg-background focus:outline-none focus:ring-1 focus:ring-primary"
                          />
                        </div>
                      )}

                      {/* Action Buttons */}
                      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                        <div className="flex gap-2.5">
                          {/* Approve Button */}
                          <button
                            onClick={handleConfirmAction}
                            disabled={isActionSubmitting}
                            className="px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-semibold transition-all shadow-sm flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                          >
                            {isActionSubmitting ? <RefreshCw size={14} className="animate-spin" /> : <Check size={14} />}
                            Xác nhận thực hiện
                          </button>

                          {/* Decline Button */}
                          {!showDeclineBox ? (
                            <button
                              onClick={() => setShowDeclineBox(true)}
                              disabled={isActionSubmitting}
                              className="px-4 py-2 bg-slate-200 dark:bg-slate-800 hover:bg-red-50 dark:hover:bg-red-950/40 hover:text-red-600 text-foreground rounded-xl text-xs font-semibold transition-all border border-border flex items-center gap-1.5 cursor-pointer"
                            >
                              <X size={14} /> Từ chối
                            </button>
                          ) : (
                            <div className="flex items-center gap-2">
                              <button
                                onClick={handleRejectAction}
                                disabled={isActionSubmitting}
                                className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white rounded-xl text-xs font-semibold transition-all shadow-sm flex items-center gap-1.5 cursor-pointer"
                              >
                                {isActionSubmitting ? <RefreshCw size={14} className="animate-spin" /> : <X size={14} />}
                                Xác nhận Từ chối
                              </button>
                              <button
                                onClick={() => setShowDeclineBox(false)}
                                className="px-3 py-2 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
                              >
                                Hủy
                              </button>
                            </div>
                          )}
                        </div>

                        <div className="text-[11px] text-muted-foreground flex items-center gap-1">
                          <Clock size={12} /> Hết hạn tự động sau 5 phút
                        </div>
                      </div>
                    </div>
                  );
                })()}

                {/* Quick Actions (displayed at beginning) */}
                {messages.length <= 1 && !actionRequired && (
                  <div className="space-y-3 pt-2">
                    <div className="text-xs font-semibold text-muted-foreground">Gợi ý câu hỏi nhanh về dứa & bệnh Wilt:</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {quickActions.map((action, i) => (
                        <button
                          key={i}
                          className="text-left p-3 bg-white dark:bg-slate-800/80 border border-border/80 rounded-xl text-xs font-medium text-muted-foreground hover:text-foreground hover:border-primary/50 hover:bg-primary/5 transition-colors shadow-xs"
                          onClick={() => setInput(action.full)}
                        >
                          <div className="font-semibold text-foreground mb-1">{action.text}</div>
                          <div className="text-[11px] text-muted-foreground line-clamp-1">{action.full}</div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                <div ref={messagesEndRef} className="h-4 shrink-0" />
              </div>
            </div>

            {/* Input & Selective RAG Filter Area */}
            <div className="shrink-0 w-full bg-background border-t border-border/50 p-4 pb-6 sm:pb-4">
              <div className="max-w-4xl mx-auto w-full space-y-2">

                {/* SELECTIVE RAG DOCUMENT PICKER */}
                <div className="flex items-center justify-between text-xs px-1">
                  <div className="flex items-center gap-2">
                    <span className="text-muted-foreground font-medium flex items-center gap-1">
                      <Filter size={13} className="text-primary" /> Tài liệu RAG tham khảo:
                    </span>
                    <button
                      onClick={() => setShowDocSelector(!showDocSelector)}
                      className={cn(
                        "px-2.5 py-1 rounded-full border transition-colors flex items-center gap-1.5 font-medium",
                        selectedDocIds.length === 0
                          ? "bg-primary/10 text-primary border-primary/30"
                          : "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30"
                      )}
                    >
                      <span>
                        {selectedDocIds.length === 0 ? "🌐 Tất cả tài liệu trong kho" : `📑 Đã chọn ${selectedDocIds.length} tài liệu`}
                      </span>
                      <ChevronDown size={12} />
                    </button>

                    {/* TOOL SELECTOR BUTTON */}
                    <button
                      onClick={() => setShowAssistantSettings(!showAssistantSettings)}
                      className="px-2.5 py-1 rounded-full border border-border/60 hover:bg-muted text-muted-foreground hover:text-foreground text-xs flex items-center gap-1.5 transition ml-2 cursor-pointer"
                      title="Cài đặt Bộ nhớ (Memory) & Chốt an toàn (Guardrails)"
                    >
                      <Sliders size={12} className="text-emerald-500" />
                      <span>Cài đặt Trợ lý</span>
                    </button>

                    <span className="text-muted-foreground text-[11px] flex items-center gap-1.5 ml-2 bg-slate-100 dark:bg-slate-800/80 px-2.5 py-1 rounded-full border border-border/50" title="Farm AI Agent tự động phát hiện, xếp hạng và điều phối công cụ MCP dựa trên thẩm quyền người dùng">
                      <Sparkles size={12} className="text-primary" />
                      <span className="font-medium text-foreground">MCP Tools: Tự động điều phối</span>
                    </span>
                  </div>

                  <div className="flex gap-3">
                    {selectedDocIds.length > 0 && (
                      <button
                        onClick={selectAllDocs}
                        className="text-[11px] text-muted-foreground hover:text-primary underline cursor-pointer"
                      >
                        Tất cả tài liệu
                      </button>
                    )}
                  </div>
                </div>

                {/* Selective RAG Dropdown Picker */}
                <AnimatePresence>
                  {showDocSelector && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      className="bg-white dark:bg-slate-900 border border-border rounded-xl p-3 shadow-lg space-y-2 overflow-hidden"
                    >
                      <div className="flex items-center justify-between border-b border-border/40 pb-2">
                        <span className="font-semibold text-xs">Chọn tài liệu để AI tập trung tra cứu:</span>
                        <div className="flex gap-2">
                          <button onClick={selectAllDocs} className="text-[11px] text-primary hover:underline font-medium">Chọn Tất cả</button>
                          <button onClick={() => setShowDocSelector(false)} className="text-[11px] text-muted-foreground hover:text-foreground">Đóng</button>
                        </div>
                      </div>

                      <div className="max-h-40 overflow-y-auto space-y-1.5 custom-scrollbar">
                        {availableDocs.length > 0 ? (
                          availableDocs.map(doc => {
                            const isSelected = selectedDocIds.includes(doc.title);
                            return (
                              <div
                                key={doc.id}
                                onClick={() => toggleDocSelection(doc.title)}
                                className={cn(
                                  "flex items-center justify-between p-2 rounded-lg cursor-pointer text-xs transition-colors",
                                  isSelected ? "bg-primary/10 text-primary font-semibold" : "hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground"
                                )}
                              >
                                <div className="flex items-center gap-2 truncate">
                                  <FileText size={14} className="shrink-0" />
                                  <span className="truncate">{doc.title}</span>
                                </div>
                                <div className={cn("w-4 h-4 rounded border flex items-center justify-center", isSelected ? "bg-primary border-primary text-white" : "border-border")}>
                                  {isSelected && <Check size={12} />}
                                </div>
                              </div>
                            );
                          })
                        ) : (
                          <div className="text-center py-2 text-muted-foreground text-xs">Chưa có tài liệu nào trong kho. Hãy vào tab "Cơ sở Tri thức" để thêm tài liệu.</div>
                        )}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Image Preview */}
                {imageBase64 && (
                  <div className="relative inline-block mb-3 ml-2">
                    <img src={imageBase64} alt="Preview" className="h-20 w-20 object-cover rounded-xl border-2 border-primary/20 shadow-sm" />
                    <button onClick={removeImage} className="absolute -top-2 -right-2 bg-danger text-white rounded-full p-1 shadow-md hover:scale-110 transition-transform">
                      <X size={14} />
                    </button>
                  </div>
                )}

                {/* Speech-to-Text State Review Banner (WS-04) */}
                <AnimatePresence>
                  {speechState !== 'idle' && (
                    <motion.div
                      initial={{ opacity: 0, y: 10, scale: 0.98 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: 10, scale: 0.98 }}
                      className="mb-3 p-3.5 rounded-2xl bg-white dark:bg-slate-900 border border-primary/20 shadow-lg relative overflow-hidden"
                    >
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-2">
                          <div className={cn(
                            "p-1.5 rounded-lg flex items-center justify-center",
                            speechState === 'recording' ? "bg-danger text-white animate-pulse" :
                              speechState === 'processing' ? "bg-amber-500 text-white" :
                                speechState === 'transcript_ready' ? "bg-emerald-500 text-white" :
                                  speechState === 'error' ? "bg-destructive text-white" : "bg-primary text-white"
                          )}>
                            <Mic size={16} />
                          </div>
                          <span className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                            {speechState === 'permission_requested' && 'Đang xin quyền truy cập Micro...'}
                            {speechState === 'recording' && `Đang lắng nghe tiếng Việt (${Math.floor(speechDuration / 60)}:${(speechDuration % 60).toString().padStart(2, '0')})`}
                            {speechState === 'processing' && 'Đang phân tích âm thanh...'}
                            {speechState === 'transcript_ready' && 'Bản ghi nhận diện giọng nói (Chờ xác nhận)'}
                            {speechState === 'error' && 'Lỗi thu âm giọng nói'}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={cancelSpeechRecognition}
                          className="text-muted-foreground hover:text-foreground p-1 rounded-md"
                          title="Đóng / Hủy"
                        >
                          <X size={16} />
                        </button>
                      </div>

                      {speechState === 'recording' && (
                        <div className="space-y-2">
                          <div className="text-sm italic text-foreground/80 min-h-[32px] p-2 rounded-lg bg-slate-50 dark:bg-slate-800/50 border border-border">
                            {speechTranscript || 'Đang thu âm... Hãy nói câu hỏi hoặc yêu cầu canh tác của bạn.'}
                          </div>
                          <div className="flex items-center justify-between">
                            <span className="text-xs text-muted-foreground flex items-center gap-1.5">
                              <span className="w-2 h-2 rounded-full bg-danger animate-ping inline-block" />
                              Nói rõ ràng bằng tiếng Việt (giọng Bắc, Trung, Nam)
                            </span>
                            <button
                              type="button"
                              onClick={stopSpeechRecognition}
                              className="px-3 py-1.5 bg-danger hover:bg-danger/90 text-white rounded-lg text-xs font-medium flex items-center gap-1.5 transition-colors shadow-sm"
                            >
                              <Square size={13} fill="currentColor" /> Dừng thu âm
                            </button>
                          </div>
                        </div>
                      )}

                      {speechState === 'processing' && (
                        <div className="flex items-center gap-2 py-3 text-sm text-muted-foreground">
                          <RefreshCw size={15} className="animate-spin text-primary" /> Đang hoàn tất chuyển giọng nói thành văn bản...
                        </div>
                      )}

                      {speechState === 'transcript_ready' && (
                        <div className="space-y-2.5">
                          <textarea
                            value={speechTranscript}
                            onChange={(e) => setSpeechTranscript(e.target.value)}
                            placeholder="Chưa có nội dung nhận diện..."
                            className="w-full text-sm p-2.5 rounded-xl border border-border bg-slate-50 dark:bg-slate-800/60 focus:outline-none focus:ring-2 focus:ring-primary/20 resize-none"
                            rows={2}
                          />
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] text-muted-foreground">
                              💡 Bạn có thể trực tiếp sửa văn bản phía trên trước khi nạp vào câu hỏi.
                            </span>
                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={startSpeechRecognition}
                                className="px-3 py-1.5 text-xs text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
                              >
                                Nói lại
                              </button>
                              <button
                                type="button"
                                onClick={confirmSpeechTranscript}
                                disabled={!speechTranscript.trim()}
                                className="px-3 py-1.5 text-xs font-medium bg-emerald-600 hover:bg-emerald-700 text-white rounded-lg transition-colors flex items-center gap-1 shadow-sm disabled:opacity-50"
                              >
                                <Check size={13} /> Xác nhận nạp vào chat
                              </button>
                            </div>
                          </div>
                        </div>
                      )}

                      {speechState === 'error' && (
                        <div className="space-y-2">
                          <div className="text-sm text-destructive bg-destructive/10 p-2.5 rounded-xl border border-destructive/20 flex items-center gap-2">
                            <AlertTriangle size={15} className="shrink-0" />
                            <span>{speechError || 'Không thể thu âm giọng nói.'}</span>
                          </div>
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={cancelSpeechRecognition}
                              className="px-3 py-1 text-xs text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg"
                            >
                              Hủy
                            </button>
                            <button
                              type="button"
                              onClick={startSpeechRecognition}
                              className="px-3 py-1 text-xs font-medium bg-primary text-white rounded-lg hover:bg-primary/90"
                            >
                              Thử lại
                            </button>
                          </div>
                        </div>
                      )}
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Main Input Box */}
                <div className="bg-white dark:bg-slate-900 border border-border/80 rounded-[24px] shadow-lg shadow-black/5 p-2 flex items-end gap-2 focus-within:border-primary/50 focus-within:ring-4 focus-within:ring-primary/10 transition-colors">
                  <div className="flex gap-1 pb-1 pl-2">
                    <button
                      type="button"
                      onClick={() => openUploadModal(null)}
                      title="Tải tài liệu PDF/Docx bổ sung vào RAG"
                      className="p-2 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors"
                    >
                      <Paperclip size={18} />
                    </button>

                    <label
                      title="Gửi ảnh để chẩn đoán bệnh dứa qua Edge Impulse"
                      className="p-2 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors cursor-pointer"
                    >
                      <ImageIcon size={18} />
                      <input id="chat-image-file-input" type="file" accept="image/*" className="hidden" onChange={handleImageUpload} />
                    </label>

                    <button
                      type="button"
                      onClick={toggleSpeechRecognition}
                      title={isListening ? "Dừng ghi âm" : "Nói để nhập văn bản (Tiếng Việt)"}
                      className={cn(
                        "p-2 rounded-full transition-colors relative",
                        isListening
                          ? "bg-danger text-white motion-safe:animate-pulse shadow-md shadow-danger/30"
                          : "text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
                      )}
                    >
                      {isListening ? <MicOff size={18} /> : <Mic size={18} />}
                      {isListening && (
                        <span className="absolute -top-1 -right-1 flex h-2.5 w-2.5">
                          <span className="motion-safe:animate-ping absolute inline-flex h-full w-full rounded-full bg-danger opacity-75"></span>
                          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-danger"></span>
                        </span>
                      )}
                    </button>

                    <button
                      type="button"
                      onClick={() => setIsVoiceModalOpen(true)}
                      title="Mở Chế độ Hội thoại Giọng nói Trực tiếp (ChatGPT Voice / Gemini Live Style)"
                      className="p-2 text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-950/40 rounded-full transition-all relative group"
                    >
                      <Radio size={18} className="motion-safe:animate-pulse" />
                      <span className="absolute -top-1 -right-1 flex h-2 w-2">
                        <span className="motion-safe:animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                        <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                      </span>
                    </button>
                  </div>

                  <textarea
                    className="flex-1 max-h-48 min-h-[44px] bg-transparent border-0 resize-none py-3 px-2 text-[14px] focus:outline-none focus:ring-0 custom-scrollbar leading-relaxed"
                    placeholder="Hỏi về triệu chứng bệnh Wilt, độ ẩm đất, lịch tưới, quy trình dứa MD2..."
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onKeyDown={e => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        if (!isStreaming) handleSend();
                      }
                    }}
                    disabled={isStreaming}
                    rows={1}
                    style={{ overflowY: input.split('\n').length > 1 ? 'auto' : 'hidden' }}
                  />

                  <div className="pb-1 pr-1 flex items-center gap-1">
                    {isStreaming ? (
                      <button onClick={handleStop} className="p-2.5 bg-danger text-white rounded-full hover:bg-red-600 transition-colors shadow-sm" title="Dừng sinh phản hồi">
                        <Square size={16} fill="currentColor" />
                      </button>
                    ) : (
                      <button onClick={handleSend} disabled={!input.trim() && !imageBase64} className={cn("p-2.5 rounded-full transition-colors", (input.trim() || imageBase64) ? "bg-primary text-white shadow-md hover:bg-primary-hover" : "bg-slate-100 dark:bg-slate-800 text-muted-foreground")} title="Gửi câu hỏi">
                        <Send size={16} className={(input.trim() || imageBase64) ? "ml-0.5" : ""} />
                      </button>
                    )}
                  </div>
                </div>

                <div className="text-center text-[11px] text-muted-foreground">
                  Farm AI Agent cung cấp khuyến nghị dựa trên cẩm nang nông học chuyên sâu.
                </div>
              </div>
            </div>

          </div>
        )}

        {/* ---------------- TAB 2: CƠ SỞ TRI THỨC (KNOWLEDGE BASE) ---------------- */}
        {activeMainTab === 'knowledge' && (
          <div className="flex-1 overflow-y-auto p-6 max-w-6xl mx-auto w-full custom-scrollbar space-y-6">

            {/* Header Action Bar */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 glass-card p-6 rounded-2xl bg-white dark:bg-slate-900 border border-border/50 shadow-sm">
              <div>
                <div className="flex items-center gap-2">
                  {selectedProjectDetail && (
                    <button
                      onClick={() => setSelectedProjectDetail(null)}
                      className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition-colors mr-1"
                      title="Quay lại tất cả Thư mục"
                    >
                      <ArrowLeft size={18} />
                    </button>
                  )}
                  <h2 className="text-xl font-bold flex items-center gap-2">
                    <Database size={22} className="text-primary" />
                    {selectedProjectDetail ? `Thư mục: ${selectedProjectDetail.name}` : 'Kho Tài liệu & Cơ sở Tri thức RAG'}
                  </h2>
                </div>
                <p className="text-sm text-muted-foreground mt-1">
                  {selectedProjectDetail
                    ? (selectedProjectDetail.description || 'Xem các tệp tài liệu trong chuyên mục này.')
                    : 'Tài liệu được quản lý tập trung và tự động nạp từ thư mục /knowledge_base trong mã nguồn dự án.'}
                </p>
              </div>

            </div>

            {/* Thông báo quy trình kiểm duyệt tri thức */}
            <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/20 flex items-start gap-3.5">
              <div className="w-8 h-8 rounded-xl bg-amber-500/15 text-amber-600 dark:text-amber-400 flex items-center justify-center shrink-0 mt-0.5">
                <BookOpen size={18} />
              </div>
              <div className="text-xs space-y-1">
                <p className="font-semibold text-foreground">Quy trình kiểm duyệt cơ sở tri thức:</p>
                <p className="text-muted-foreground leading-relaxed">
                  Tài liệu upload sẽ được chuyên gia xem xét và phê duyệt trước khi được lập chỉ mục và kích hoạt phục vụ AI Assistant.
                </p>
              </div>
            </div>

            {/* ---------------- CHẾ ĐỘ XEM CHI TIẾT 1 THƯ MỤC ---------------- */}
            {selectedProjectDetail ? (
              <div className="space-y-4">
                {/* Breadcrumb & Folder Info Bar */}
                <div className="flex items-center justify-between p-4 rounded-2xl bg-slate-100/70 dark:bg-slate-800/60 border border-border/60">
                  <div className="flex items-center gap-2 text-xs font-medium">
                    <button
                      onClick={() => setSelectedProjectDetail(null)}
                      className="text-muted-foreground hover:text-primary transition-colors flex items-center gap-1"
                    >
                      <FolderOpen size={14} /> Tất cả Thư mục
                    </button>
                    <ChevronRight size={14} className="text-muted-foreground" />
                    <span className="text-primary font-bold">{selectedProjectDetail.name}</span>
                    <span className="ml-2 px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold text-[11px]">
                      {(selectedProjectDetail.documents || []).length} tệp tài liệu
                    </span>
                  </div>

                  <div className="text-xs text-muted-foreground font-mono">
                    knowledge_base/
                  </div>
                </div>

                {/* Danh sách tệp trong thư mục đang chọn */}
                <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
                  <div className="p-4 border-b border-border/50 font-semibold text-sm flex items-center justify-between">
                    <span className="flex items-center gap-2">
                      <FileText size={16} className="text-primary" />
                      Danh sách tệp trong thư mục "<strong>{selectedProjectDetail.name}</strong>"
                    </span>
                    <span className="text-xs text-muted-foreground font-normal">
                      Đã lập chỉ mục Qdrant Hybrid
                    </span>
                  </div>

                  {(selectedProjectDetail.documents && selectedProjectDetail.documents.length > 0) ? (
                    <div className="divide-y divide-border/50">
                      {selectedProjectDetail.documents.map((doc) => (
                        <div key={doc.id} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-500 flex items-center justify-center">
                              <FileText size={20} />
                            </div>
                            <div>
                              <h4 className="font-semibold text-sm text-foreground">{doc.title}</h4>
                              <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
                                <span className="font-mono">{doc.file_path || doc.title}</span>
                                <span>•</span>
                                <span className="flex items-center gap-1 text-success">
                                  <CheckCircle2 size={12} /> Đã lập chỉ mục Vector RAG
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => handleOpenCitationDetail(doc, null)}
                              className="px-2.5 py-1.5 rounded-lg text-xs font-medium border border-border/70 bg-background hover:bg-slate-100 dark:hover:bg-slate-800 text-foreground flex items-center gap-1.5 transition-colors cursor-pointer"
                              title="Xem toàn văn & tìm kiếm từ khóa bên trong tài liệu này"
                            >
                              <Eye size={13} className="text-primary" />
                              <span>Xem chi tiết</span>
                            </button>

                            <button
                              onClick={() => {
                                toggleDocSelection(doc.title);
                                toast.success(`Đã cập nhật trạng thái chọn tài liệu: ${doc.title}`);
                              }}
                              className={cn(
                                "px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer",
                                selectedDocIds.includes(doc.title)
                                  ? "bg-primary text-white border-primary"
                                  : "bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground"
                              )}
                            >
                              {selectedDocIds.includes(doc.title) ? "Đang chọn tham chiếu" : "Chọn tham chiếu"}
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-12 text-center text-muted-foreground">
                      <FileText size={40} className="mx-auto mb-3 opacity-20" />
                      <p className="font-medium">Chưa tìm thấy tệp tài liệu nào trong thư mục này trên đĩa.</p>
                      <p className="text-xs mt-1">Hãy thêm file vào thư mục tương ứng trong <code className="font-mono">knowledge_base/</code> rồi nhấn nút "Đồng bộ từ Source Code".</p>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              /* ---------------- CHẾ ĐỘ XEM TỔNG HỢP TẤT CẢ THƯ MỤC ---------------- */
              <div className="space-y-6">

                {/* Lưới các Thư mục / Projects */}
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="font-semibold text-sm text-foreground flex items-center gap-2">
                      <FolderOpen size={18} className="text-primary" />
                      <span>Danh mục Thư mục Chuyên môn RAG ({projects.length})</span>
                    </h3>
                    <span className="text-xs text-muted-foreground">Nhấp vào một Thư mục để xem chi tiết tệp</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {projects.map((proj) => (
                      <div
                        key={proj.id}
                        onClick={() => setSelectedProjectDetail(proj)}
                        className="group p-5 rounded-2xl bg-white dark:bg-slate-900 border border-border/60 shadow-xs hover:border-primary/60 hover:shadow-md transition-colors flex flex-col justify-between cursor-pointer relative"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2 mb-2">
                            <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                              <Folder size={20} />
                            </div>

                            <div className="flex items-center gap-1.5">
                              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-muted-foreground font-semibold">
                                {(proj.documents || []).length} tệp
                              </span>
                            </div>
                          </div>

                          <h4 className="font-bold text-sm text-foreground mb-1 line-clamp-1 group-hover:text-primary transition-colors">
                            {proj.name}
                          </h4>
                          <p className="text-xs text-muted-foreground line-clamp-2 mb-3">
                            {proj.description || 'Thư mục tài liệu RAG nông nghiệp'}
                          </p>
                        </div>

                        <div className="pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                          <div className="flex flex-wrap gap-1">
                            {(proj.tags || []).slice(0, 2).map((tag, tIdx) => (
                              <span key={tIdx} className="text-[10px] bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded text-muted-foreground">
                                #{tag}
                              </span>
                            ))}
                          </div>

                          <div className="flex items-center gap-1 text-primary font-medium text-xs">
                            <span>Xem tệp</span>
                            <ChevronRight size={14} className="group-hover:translate-x-0.5 transition-transform" />
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Toàn bộ tài liệu tổng hợp */}
                <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
                  <div className="p-4 border-b border-border/50 font-semibold text-sm flex flex-wrap items-center justify-between gap-3">
                    <span className="flex items-center gap-2">
                      <FileText size={16} className="text-primary" />
                      Toàn bộ tài liệu trong tất cả thư mục ({availableDocs.filter(d => !kbDocFilter.trim() || (d.title || '').toLowerCase().includes(kbDocFilter.toLowerCase())).length})
                    </span>
                    <div className="flex items-center gap-2">
                      <div className="relative min-w-[220px]">
                        <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
                        <input
                          type="text"
                          value={kbDocFilter}
                          onChange={(e) => setKbDocFilter(e.target.value)}
                          placeholder="Lọc tài liệu theo tên..."
                          className="w-full pl-8 pr-6 py-1.5 text-xs bg-slate-50 dark:bg-slate-800 border border-border rounded-lg text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                        />
                        {kbDocFilter && (
                          <button
                            type="button"
                            onClick={() => setKbDocFilter('')}
                            className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground cursor-pointer"
                            title="Xóa bộ lọc"
                          >
                            <X size={11} />
                          </button>
                        )}
                      </div>
                      <span className="text-xs text-muted-foreground hidden sm:inline">Đã lập chỉ mục Qdrant Hybrid</span>
                    </div>
                  </div>

                  {availableDocs.filter(d => !kbDocFilter.trim() || (d.title || '').toLowerCase().includes(kbDocFilter.toLowerCase())).length > 0 ? (
                    <div className="divide-y divide-border/50">
                      {availableDocs
                        .filter(d => !kbDocFilter.trim() || (d.title || '').toLowerCase().includes(kbDocFilter.toLowerCase()))
                        .map((doc) => (
                          <div key={doc.id} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                            <div className="flex items-center gap-3">
                              <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-500 flex items-center justify-center">
                                <FileText size={20} />
                              </div>
                              <div>
                                <h4 className="font-semibold text-sm text-foreground">{doc.title}</h4>
                                <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
                                  <span className="flex items-center gap-1 text-primary font-medium">
                                    <Folder size={12} /> {doc.projectName || 'Cẩm nang Nông học'}
                                  </span>
                                  <span>•</span>
                                  <span className="flex items-center gap-1 text-success">
                                    <CheckCircle2 size={12} /> Đã nhúng Vector RAG
                                  </span>
                                </div>
                              </div>
                            </div>

                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => handleOpenCitationDetail(doc, null)}
                                className="px-2.5 py-1.5 rounded-lg text-xs font-medium border border-border/70 bg-background hover:bg-slate-100 dark:hover:bg-slate-800 text-foreground flex items-center gap-1.5 transition-colors cursor-pointer"
                                title="Xem toàn văn & tìm kiếm từ khóa bên trong tài liệu này"
                              >
                                <Eye size={13} className="text-primary" />
                                <span>Xem chi tiết</span>
                              </button>

                              <button
                                onClick={() => {
                                  toggleDocSelection(doc.title);
                                  toast.success(`Đã cập nhật trạng thái chọn tài liệu: ${doc.title}`);
                                }}
                                className={cn(
                                  "px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer",
                                  selectedDocIds.includes(doc.title)
                                    ? "bg-primary text-white border-primary"
                                    : "bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground"
                                )}
                              >
                                {selectedDocIds.includes(doc.title) ? "Đang chọn tham chiếu" : "Chọn tham chiếu"}
                              </button>
                            </div>
                          </div>
                        ))}
                    </div>
                  ) : (
                    <div className="p-12 text-center text-muted-foreground">
                      <FileText size={40} className="mx-auto mb-3 opacity-20" />
                      <p className="font-medium">Chưa có tài liệu nào trong kho.</p>
                      <p className="text-xs mt-1">Nhấn "Đồng bộ từ Source Code" để tự động nạp các tài liệu từ thư mục /knowledge_base.</p>
                    </div>
                  )}
                </div>

              </div>
            )}

          </div>
        )}

      </div>

      {/* ========================================================================= */}
      {/* ASSISTANT SETTINGS MODAL DIALOG                                           */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {showAssistantSettings && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="absolute inset-0 bg-black/60 backdrop-blur-xs"
              onClick={() => setShowAssistantSettings(false)}
            />

            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 16 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 16 }}
              className="relative w-full max-w-2xl bg-card border border-border rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh] z-10"
            >
              {/* Header */}
              <div className="flex items-center justify-between px-6 py-4 border-b border-border bg-muted/40">
                <div className="flex items-center gap-3">
                  <div className="w-9 h-9 rounded-xl bg-emerald-500/10 text-emerald-500 flex items-center justify-center">
                    <Sliders size={20} />
                  </div>
                  <div>
                    <h3 className="font-semibold text-foreground text-base">Cài đặt Trợ lý AI</h3>
                    <p className="text-xs text-muted-foreground">Cấu hình Bộ nhớ ngữ cảnh (Memory), Chốt an toàn (Guardrails) & Giọng nói (TTS)</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setShowAssistantSettings(false)}
                  className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-muted transition cursor-pointer"
                  title="Đóng"
                >
                  <X size={18} />
                </button>
              </div>

              {/* Body */}
              <div className="p-6 overflow-y-auto space-y-6 custom-scrollbar text-sm">

                {/* 1. Bộ nhớ dài hạn (Long-term Memory) */}
                <div className="space-y-3">
                  <div className="flex items-center gap-2 text-foreground font-semibold">
                    <Database size={16} className="text-emerald-500" />
                    <span>Bộ nhớ dài hạn & Lưu trữ ngữ cảnh (Long-Term Memory)</span>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    Kiểm soát cách Trợ lý AI trích xuất, ghi nhớ và vận dụng thông tin xuyên suốt các phiên trao đổi.
                  </p>

                  <div className="space-y-2.5 bg-muted/30 border border-border/60 rounded-xl p-3.5">
                    {/* Toggle: Chat summary */}
                    <label className="flex items-start justify-between gap-3 cursor-pointer">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Tóm tắt tiến trình hội thoại (Chat Summary)</span>
                        <span className="text-[11px] text-muted-foreground block">Tự động tóm tắt các điểm quan trọng để duy trì mạch hội thoại dài không bị tràn bộ nhớ.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={memorySettings.chat_summary_enabled}
                        onChange={(e) => setMemorySettings(prev => ({ ...prev, chat_summary_enabled: e.target.checked }))}
                        className="w-4 h-4 rounded border-border text-primary focus:ring-primary mt-1 cursor-pointer"
                      />
                    </label>

                    <div className="border-t border-border/40 my-1.5" />

                    {/* Toggle: User profile */}
                    <label className="flex items-start justify-between gap-3 cursor-pointer">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Hồ sơ người dùng & Thói quen canh tác (User Profile Memory)</span>
                        <span className="text-[11px] text-muted-foreground block">Ghi nhớ sở thích, diện tích trang trại và thói quen chăm sóc của bạn để phản hồi phù hợp hơn.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={memorySettings.user_profile_memory_enabled}
                        onChange={(e) => setMemorySettings(prev => ({ ...prev, user_profile_memory_enabled: e.target.checked }))}
                        className="w-4 h-4 rounded border-border text-primary focus:ring-primary mt-1 cursor-pointer"
                      />
                    </label>

                    <div className="border-t border-border/40 my-1.5" />

                    {/* Toggle: Procedural memory */}
                    <label className="flex items-start justify-between gap-3 cursor-pointer">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Thủ tục & Quy chuẩn canh tác đã duyệt (Procedural Memory)</span>
                        <span className="text-[11px] text-muted-foreground block">Ghi nhớ các kịch bản tưới, lịch bón phân và quy trình thao tác đã được bạn phê duyệt.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={memorySettings.procedural_memory_enabled}
                        onChange={(e) => setMemorySettings(prev => ({ ...prev, procedural_memory_enabled: e.target.checked }))}
                        className="w-4 h-4 rounded border-border text-primary focus:ring-primary mt-1 cursor-pointer"
                      />
                    </label>
                  </div>
                </div>

                {/* 2. Chốt chặn an toàn IoT & Nông học (Guardrails) */}
                <div className="space-y-3">
                  <div className="flex items-center gap-2 text-foreground font-semibold">
                    <ShieldCheck size={16} className="text-blue-500" />
                    <span>Chốt an toàn thiết bị & Nông học (IoT & Agronomy Guardrails)</span>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    Bảo đảm an toàn tuyệt đối cho thiết bị bơm tưới và tuân thủ giới hạn sinh trưởng cây dứa MD2.
                  </p>

                  <div className="space-y-2.5 bg-muted/30 border border-border/60 rounded-xl p-3.5">
                    {/* Toggle: Two-factor pump actuation */}
                    <label className="flex items-start justify-between gap-3 cursor-pointer">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Xác thực 2 bước khi bật máy bơm (Human-in-the-Loop Interlock)</span>
                        <span className="text-[11px] text-muted-foreground block">Yêu cầu người dùng bấm nút xác nhận trực tiếp trước khi AI gửi lệnh kích hoạt bơm tưới thực tế.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={guardrailSettings.twoFactorPump}
                        onChange={(e) => setGuardrailSettings(prev => ({ ...prev, twoFactorPump: e.target.checked }))}
                        className="w-4 h-4 rounded border-border text-blue-500 focus:ring-blue-500 mt-1 cursor-pointer"
                      />
                    </label>

                    <div className="border-t border-border/40 my-1.5" />

                    {/* Toggle: Soil moisture lockout */}
                    <label className="flex items-start justify-between gap-3 cursor-pointer">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Khóa an toàn chống úng rễ (Độ ẩm đất &ge; 38%)</span>
                        <span className="text-[11px] text-muted-foreground block">Chặn cứng lệnh tưới khi độ ẩm đất vượt ngưỡng ngập úng an toàn của giống dứa MD2.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={guardrailSettings.soilMoistureLockout}
                        onChange={(e) => setGuardrailSettings(prev => ({ ...prev, soilMoistureLockout: e.target.checked }))}
                        className="w-4 h-4 rounded border-border text-blue-500 focus:ring-blue-500 mt-1 cursor-pointer"
                      />
                    </label>

                    <div className="border-t border-border/40 my-1.5" />

                    {/* Max irrigation duration */}
                    <div className="flex items-center justify-between gap-3">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Thời gian tưới tối đa cho một phiên (Phút)</span>
                        <span className="text-[11px] text-muted-foreground block">Ngắt khẩn cấp nếu bơm chạy liên tục vượt giới hạn an toàn.</span>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <input
                          type="number"
                          min="5"
                          max="120"
                          value={guardrailSettings.maxIrrigationDuration}
                          onChange={(e) => setGuardrailSettings(prev => ({ ...prev, maxIrrigationDuration: Number(e.target.value) }))}
                          className="w-16 px-2 py-1 text-xs text-center rounded-lg border border-border bg-background focus:ring-1 focus:ring-blue-500"
                        />
                        <span className="text-xs text-muted-foreground">phút</span>
                      </div>
                    </div>
                  </div>
                </div>

                {/* 3. Giọng đọc & Âm thanh (Speech TTS) */}
                <div className="space-y-3">
                  <div className="flex items-center gap-2 text-foreground font-semibold">
                    <Volume2 size={16} className="text-amber-500" />
                    <span>Giọng nói & Tùy chọn đọc to (Speech / TTS)</span>
                  </div>
                  <p className="text-xs text-muted-foreground leading-relaxed">
                    Tùy chỉnh tốc độ và cách Trợ lý AI đọc nội dung câu trả lời.
                  </p>

                  <div className="space-y-3 bg-muted/30 border border-border/60 rounded-xl p-3.5">
                    {/* Tốc độ đọc */}
                    <div className="flex items-center justify-between gap-3">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Tốc độ phát âm (Speed Rate)</span>
                        <span className="text-[11px] text-muted-foreground block">Điều chỉnh tốc độ nhanh hoặc chậm khi nhấn "Đọc to".</span>
                      </div>
                      <div className="flex items-center gap-1">
                        {[
                          { val: 0.85, label: '0.85x Chậm' },
                          { val: 1.0, label: '1.0x Chuẩn' },
                          { val: 1.25, label: '1.25x Nhanh' }
                        ].map(opt => (
                          <button
                            key={opt.val}
                            type="button"
                            onClick={() => setVoiceSettings(prev => ({ ...prev, rate: opt.val }))}
                            className={cn(
                              "px-2.5 py-1 text-xs rounded-lg border transition-colors cursor-pointer",
                              voiceSettings.rate === opt.val
                                ? "bg-amber-500 text-white border-amber-500 font-semibold shadow-xs"
                                : "bg-background border-border text-muted-foreground hover:text-foreground"
                            )}
                          >
                            {opt.label}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="border-t border-border/40 my-1" />

                    {/* Auto-read toggle */}
                    <label className="flex items-start justify-between gap-3 cursor-pointer">
                      <div className="space-y-0.5">
                        <span className="font-medium text-xs text-foreground block">Tự động đọc to phản hồi mới</span>
                        <span className="text-[11px] text-muted-foreground block">Tự động phát âm thanh ngay khi Trợ lý AI hoàn thành trả lời.</span>
                      </div>
                      <input
                        type="checkbox"
                        checked={voiceSettings.autoPlay}
                        onChange={(e) => setVoiceSettings(prev => ({ ...prev, autoPlay: e.target.checked }))}
                        className="w-4 h-4 rounded border-border text-amber-500 focus:ring-amber-500 mt-1 cursor-pointer"
                      />
                    </label>
                  </div>
                </div>

              </div>

              {/* Footer */}
              <div className="px-6 py-4 border-t border-border bg-muted/30 flex items-center justify-between">
                <button
                  type="button"
                  onClick={handleClearMemory}
                  className="text-xs text-rose-500 hover:text-rose-600 flex items-center gap-1.5 hover:underline font-medium cursor-pointer"
                >
                  <Trash2 size={13} />
                  <span>Xóa bộ nhớ đệm Trợ lý</span>
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowAssistantSettings(false)}
                    className="px-4 py-2 rounded-xl border border-border text-xs font-medium hover:bg-muted text-muted-foreground hover:text-foreground transition cursor-pointer"
                  >
                    Đóng
                  </button>
                  <button
                    type="button"
                    disabled={isSavingSettings}
                    onClick={handleSaveAssistantSettings}
                    className="px-4 py-2 rounded-xl bg-primary hover:bg-primary/90 text-primary-foreground text-xs font-semibold shadow-sm transition flex items-center gap-1.5 disabled:opacity-50 cursor-pointer"
                  >
                    {isSavingSettings ? (
                      <>
                        <Activity size={13} className="animate-spin" />
                        <span>Đang lưu...</span>
                      </>
                    ) : (
                      <>
                        <Check size={13} />
                        <span>Lưu cài đặt</span>
                      </>
                    )}
                  </button>
                </div>
              </div>

            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ========================================================================= */}
      {/* RAG CITATION DOCUMENT DETAIL MODAL                                        */}
      {/* ========================================================================= */}
      <DocumentDetailModal
        isOpen={showCitationModal}
        onClose={() => {
          setShowCitationModal(false);
          setSelectedCitationDoc(null);
          setSelectedCitationDocId(null);
          setSelectedCitationDocTitle('');
          setSelectedCitationSnippet('');
        }}
        documentId={selectedCitationDocId || selectedCitationDoc?.id}
        documentTitle={selectedCitationDocTitle || selectedCitationDoc?.title}
        initialDoc={selectedCitationDoc}
        initialSnippet={selectedCitationSnippet}
      />

      {/* ========================================================================= */}
      {/* HUMAN-IN-THE-LOOP DECISION & 8-POINT EXPLANATION MODAL                     */}
      {/* ========================================================================= */}
      {showApprovalInfoModal && actionRequired && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs">
          <div className="bg-white dark:bg-slate-900 border border-border rounded-2xl w-full max-w-2xl max-h-[90vh] flex flex-col shadow-2xl overflow-hidden animate-in fade-in zoom-in-95 duration-150">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-border/80 flex items-center justify-between bg-slate-50/70 dark:bg-slate-800/40">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-xl bg-primary/10 text-primary">
                  <Info size={18} />
                </div>
                <div>
                  <h3 className="font-bold text-sm text-foreground">Chi Tiết Đánh Giá Rủi Ro & An Toàn (8 Tiêu Chí)</h3>
                  <p className="text-[11px] text-muted-foreground">Khung giải trình Human-in-the-Loop trước khi phê duyệt thực thi</p>
                </div>
              </div>
              <button
                onClick={() => setShowApprovalInfoModal(false)}
                className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition cursor-pointer"
              >
                <X size={18} />
              </button>
            </div>

            {/* Modal Body - 8 structured points */}
            <div className="p-6 overflow-y-auto space-y-4 text-xs leading-relaxed divide-y divide-border/40 custom-scrollbar">
              <div className="pt-2 first:pt-0">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-primary">
                  1. Tại sao AI Agent muốn thực hiện thao tác này?
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.why || actionRequired.reason || "AI lập kế hoạch thực hiện thao tác nhằm giải quyết yêu cầu chuyên môn của người dùng."}
                </p>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-primary">
                  2. Thao tác này sẽ làm gì?
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.what || `Gọi công cụ '${actionRequired.tool}' với các tham số tương ứng.`}
                </p>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-primary">
                  3. Các tham số được truyền vào (Arguments Detail)
                </span>
                <div className="pl-4 mt-1">
                  <pre className="bg-slate-900 text-slate-100 p-2.5 rounded-lg text-[11px] font-mono overflow-auto max-h-32 border border-slate-800">
                    {JSON.stringify(actionRequired.explanation?.params || actionRequired.args || {}, null, 2)}
                  </pre>
                </div>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-primary">
                  4. Thay đổi trạng thái hệ thống (State Changes)
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.state_changes || "Trạng thái phần cứng hoặc dữ liệu hồ sơ sẽ được cập nhật."}
                </p>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-amber-600 dark:text-amber-400">
                  5. Rủi ro tiềm ẩn nếu phê duyệt (Risk if Approved)
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.risk_if_approved || "Có thể tiêu tốn điện năng, nước hoặc ảnh hưởng đến dữ liệu canh tác nếu điều kiện thực tế không phù hợp."}
                </p>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-blue-600 dark:text-blue-400">
                  6. Hậu quả nếu người dùng từ chối (Consequences if Declined)
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.consequences_if_declined || "Thao tác bị hủy bỏ hoàn toàn. Thiết bị và dữ liệu giữ nguyên hiện trạng, không có lệnh nào được phát."}
                </p>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-primary">
                  7. Khả năng hoàn tác (Reversibility)
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.reversibility || "Có thể hoàn tác ngay bằng lệnh đảo ngược hoặc kiểm tra thủ công."}
                </p>
              </div>

              <div className="pt-3">
                <span className="font-bold text-foreground text-xs flex items-center gap-1.5 mb-1 text-primary">
                  8. Phương án thay thế khả thi (Alternative Options)
                </span>
                <p className="text-muted-foreground pl-4">
                  {actionRequired.explanation?.alternatives || "Kiểm tra thực tế tại hiện trường trang trại hoặc thao tác tại bảng điều khiển phần cứng."}
                </p>
              </div>
            </div>

            {/* Modal Footer */}
            <div className="px-6 py-3 border-t border-border flex justify-end bg-slate-50/70 dark:bg-slate-800/40">
              <button
                onClick={() => setShowApprovalInfoModal(false)}
                className="px-4 py-2 bg-primary text-white text-xs font-semibold rounded-xl hover:bg-primary-hover transition cursor-pointer"
              >
                Đã hiểu & Đóng
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Real-time Full-Duplex Voice Conversation Modal (ChatGPT Voice / Gemini Live Style) */}
      {isVoiceModalOpen && (
        <VoiceConversationModal
          isOpen={isVoiceModalOpen}
          onClose={() => setIsVoiceModalOpen(false)}
          initialVoice={voiceSettings?.voice || 'Minh Quân'}
          onActionExecuted={(res) => {
            toast.success(res?.reply_text || "Đã thực thi lệnh từ Chế độ Giọng nói!");
          }}
        />
      )}
    </div>
  );
}
