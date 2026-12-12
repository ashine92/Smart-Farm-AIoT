import ChatInteractionCard from '../components/ChatInteractionCard';
import { mergeInteraction, publicDebug, interactionRequest, bindInteraction, messageInteractions, updateInteractionMessage, responseInteractionStatus } from '../lib/chatInteraction';
import { upsertTraceEvent, reconcileTraceSnapshot,isRecoveredEvidenceAnswer } from '../lib/chatTrace';
import React, { useState, useRef, useEffect, useCallback, useMemo, useLayoutEffect } from 'react';
import { clearAuthSession, getAuthSession, getAuthValue, updateSessionTokens, decodeClaims } from '../lib/authSession.js';
import { tabWorkspaceKey, readWorkspace, saveWorkspace, draftFor, attachmentKey, loadDraftImage, saveDraftImage, imageDataUrl } from '../lib/chatWorkspace.js';
import { MCP_TOOLS_CHANGED } from '../lib/mcpSync';
import { createToolCatalogLoader,internalToolNames } from '../lib/toolCatalog';
import {
  Send, Bot, User, Sparkles, Plus, Trash2, Square, MessageSquare,
  Clock, X, Menu, Paperclip, Mic, MicOff, Image as ImageIcon,
  CheckCircle2, ChevronRight, ChevronDown, Zap, Activity, AlertTriangle,
  Database, FileText, UploadCloud, Settings2, Sliders, Layers, Box,
  Save, FolderOpen, Filter, Check, BookOpen, ExternalLink, RefreshCw,
  FolderPlus, Folder, Tag, ArrowLeft, MoreVertical, FileCheck, Eye, Wrench, ShieldCheck,
  PanelLeftClose, PanelLeftOpen, Volume2, VolumeX, Copy, Search, Info, ShieldAlert, AlertCircle,
  Radio,
  Pencil,
  Play, Maximize2, Minimize2
} from 'lucide-react';
import MarkdownRenderer from '../components/MarkdownRenderer';
import DocumentDetailModal from '../components/DocumentDetailModal';
import SourcesPanel from '../components/citations/SourcesPanel';
<<<<<<< HEAD
import { provenanceForMessage } from '../lib/sourceProvenance';
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
import VoiceConversationModal, { NANO_VOICES } from '../components/VoiceConversationModal';
import { motion, AnimatePresence } from 'framer-motion';
import './ChatFocus.css';
import './ChatResponse.css';
import { toast } from 'react-hot-toast';
import { cn } from '../lib/utils';
import ChatToolInfoPopover from '../components/ChatToolInfoPopover';
import LatencyWaterfallChart from '../components/LatencyWaterfallChart';
<<<<<<< HEAD
import {
  ActiveExecutionContextBar,
  MessageExecutionDrawer,
  RoleToolsInspector,
} from '../components/ExecutionContextPanel';
import SensorTelemetryLedger from '../components/SensorTelemetryLedger';
import IrrigationAnalysisCard from '../components/IrrigationAnalysisCard';
import ProcessingProgress from '../components/ProcessingProgress';
import { irrigationBlocks } from '../lib/irrigationAnalysis';
=======
import SensorTelemetryLedger from '../components/SensorTelemetryLedger';
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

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
  text = text.replace(/⚙️\s*\*\*Qwen đã chọn công cụ:.*?\*\*/g, '');
  text = text.replace(/⚙️\s*\*\*Đã truy xuất:.*?\*\*/g, '');
  text = text.replace(/✅\s*\*\*Đã có kết quả.*?\*\*/g, '');
  text = text.replace(/✅\s*\*\*Đã (?:có dữ liệu|xác thực dữ liệu) từ.*?\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*/g, '');
  text = text.replace(/⏹\s*\*\*Đã dừng suy luận.*?\*\*/g, '');
  text = text.replace(/\[Agent requested tool creation for:.*?\]/g, '');
  text = text.replace(/\[ACTION_REQUIRED\][^\n]*/g, '');
  text = text.replace(/\[Xin phép người dùng sử dụng công cụ:.*?\]/g, '');
  text = text.replace(/\[AGENT_TRACE\][\s\S]*?\[\/AGENT_TRACE\]/g, '');
  text = text.replace(/\[AGENT_CITATIONS\][\s\S]*?\[\/AGENT_CITATIONS\]/g, '');
  text = text.replace(/\[AGENT_SANITIZED_CONTENT\][\s\S]*?\[\/AGENT_SANITIZED_CONTENT\]/g, '');
<<<<<<< HEAD
  text = text.replace(/\[AGENT_EXEC_CONTEXT\][\s\S]*?\[\/AGENT_EXEC_CONTEXT\]/g, '');
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
  text = text.replace(/\[TELEMETRY_SELECTOR\][\s\S]*?\[\/TELEMETRY_SELECTOR\]/g, '');
  text = text.replace(/\n{3,}/g, '\n\n');
  text = text.trim();
  return text;
}

function extractTraceFromContent(raw) {
<<<<<<< HEAD
  if (!raw) return { content: '', trace: null, citations: null, telemetrySelector: null, executionContext: null };
=======
  if (!raw) return { content: '', trace: null, citations: null, telemetrySelector: null };
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
  const traceMatch = raw.match(/\[AGENT_TRACE\]([\s\S]*?)\[\/AGENT_TRACE\]/);
  let trace = null;
  if (traceMatch) {
    try { trace = JSON.parse(traceMatch[1]); } catch { }
  }
  const citationsMatch = raw.match(/\[AGENT_CITATIONS\]([\s\S]*?)\[\/AGENT_CITATIONS\]/);
  let citations = null;
  if (citationsMatch) {
    try {
      const parsed = JSON.parse(citationsMatch[1].trim());
      if (Array.isArray(parsed)) citations = parsed;
    } catch { }
  }
  const sanitizedMatch = raw.match(/\[AGENT_SANITIZED_CONTENT\]([\s\S]*?)\[\/AGENT_SANITIZED_CONTENT\]/);
  let sanitizedContent = null;
  if (sanitizedMatch) {
    try {
      const parsedStr = JSON.parse(sanitizedMatch[1].trim());
      if (typeof parsedStr === 'string') sanitizedContent = parsedStr;
    } catch { }
  }
<<<<<<< HEAD
  const execCtxMatch = raw.match(/\[AGENT_EXEC_CONTEXT\]([\s\S]*?)\[\/AGENT_EXEC_CONTEXT\]/);
  let executionContext = null;
  if (execCtxMatch) {
    try {
      const parsedCtx = JSON.parse(execCtxMatch[1].trim());
      if (parsedCtx && typeof parsedCtx === 'object') executionContext = parsedCtx;
    } catch { }
  }
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
  const selectorMatch = raw.match(/\[TELEMETRY_SELECTOR\]([\s\S]*?)\[\/TELEMETRY_SELECTOR\]/);
  let telemetrySelector = null;
  if (selectorMatch) {
    try { telemetrySelector = JSON.parse(selectorMatch[1].trim()); } catch { }
  }
  return {
    content: sanitizedContent !== null ? sanitizedContent : cleanAssistantContent(raw),
    trace,
    citations,
    telemetrySelector,
<<<<<<< HEAD
    executionContext,
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
  };
}

/**
 * Strict legacy converter ONLY for historical DB messages saved before centralized citations.
 * Never inspects t.args.doc_ids, never regex-scrapes result_preview, never emits defaults.
 */
function extractLegacyVerifiedCitations(trace) {
  if (!trace || !Array.isArray(trace)) return [];
  const results = [];
  const seenKeys = new Set();

  for (const t of trace) {
    if (!t || t.is_error || t.status === 'error') continue;
    const out = t.output_data;
    if (!out || typeof out !== 'object') continue;

    if (t.tool === 'knowledge.search' && out.status === 'success' && Array.isArray(out.documents)) {
      for (const d of out.documents) {
        if (!d || !(d.content || d.text || d.snippet)) continue;
        const key = `${d.document_id || d.source || d.title}::${d.chunk_id || ''}`;
        if (seenKeys.has(key)) continue;
        seenKeys.add(key);
        results.push({
          citation_index: results.length + 1,
          evidence_id: `LEGACY_RAG_${results.length + 1}`,
          source_type: 'rag_document',
          group_key: 'rag',
          group_label: 'Cơ sở tri thức RAG',
          title: d.title || d.source || 'Tài liệu kỹ thuật',
          subtitle: d.section || undefined,
          document_id: d.document_id || undefined,
          chunk_id: d.chunk_id || undefined,
          author: d.author || undefined,
          publication_year: d.publication_year || undefined,
          physical_page: d.physical_page || d.page || undefined,
          printed_page: d.printed_page || undefined,
          section: d.section || undefined,
          snippet: d.content || d.text || d.snippet || '',
          score: typeof d.score === 'number' ? d.score : undefined,
          has_original_pdf: Boolean(d.has_original_pdf || d.pdf_url),
          pdf_url: d.pdf_url || undefined,
        });
      }
    } else if ((t.tool === 'web.search' || t.tool === 'web_search.search') && Array.isArray(out.results)) {
      for (const r of out.results) {
        if (!r || !r.url || !/^https?:\/\//i.test(r.url)) continue;
        if (seenKeys.has(r.url)) continue;
        seenKeys.add(r.url);
        results.push({
          citation_index: results.length + 1,
          evidence_id: `LEGACY_WEB_${results.length + 1}`,
          source_type: 'web_search',
          group_key: 'web',
          group_label: 'Nguồn thông tin trực tuyến',
          title: r.title || r.url,
          domain: r.domain || undefined,
          url: r.url,
          published_date: r.published_date || undefined,
          retrieved_at: r.retrieved_at || undefined,
          snippet: r.snippet || '',
        });
      }
    }
  }
  return results;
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
  'weather.get_forecast': 'Dự báo thời tiết theo ngày hoặc giờ',
  'notification.send': 'Gửi thông báo nông trường',
  'filesystem.write_report': 'Xuất báo cáo canh tác',
  'filesystem.read_file': 'Đọc tệp dữ liệu',
  'filesystem.list_reports': 'Danh sách báo cáo',
  'web.search': 'Tìm kiếm thông tin Web',
  'web_search.search': 'Tìm kiếm thông tin Web',
  'forecast.predict_yield': 'Dự báo sản lượng dứa (XGBoost)',
  'system.request_tool_creation': 'Yêu cầu mở rộng công cụ',
};

function detectStatusMessage(chunk) {
  if (/⚙️\s*\*\*(?:Đang gọi|Qwen đã chọn công cụ)/.test(chunk)) {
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
  if (/✅\s*\*\*Đã (?:có kết quả|có dữ liệu|xác thực dữ liệu)/.test(chunk)) {
    return { statusText: 'Đang kiểm chứng dữ kiện & tổng hợp phản hồi...', phase: 3 };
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
  const citeOpen = text.lastIndexOf('[AGENT_CITATIONS]');
  const citeClose = text.lastIndexOf('[/AGENT_CITATIONS]');
  if (citeOpen > citeClose) {
    text = text.substring(0, citeOpen);
  }
  const sanOpen = text.lastIndexOf('[AGENT_SANITIZED_CONTENT]');
  const sanClose = text.lastIndexOf('[/AGENT_SANITIZED_CONTENT]');
  if (sanOpen > sanClose) {
    text = text.substring(0, sanOpen);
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

const METRIC_LABELS_VI = {
  soil_temperature: { label: 'Nhiệt độ đất', unit: '°C' },
  temperature: { label: 'Nhiệt độ không khí', unit: '°C' },
  soil_moisture: { label: 'Độ ẩm đất', unit: '%' },
  humidity: { label: 'Độ ẩm không khí', unit: '%' },
  ph: { label: 'Độ pH đất', unit: '' },
  ec: { label: 'Độ dẫn điện đất (EC)', unit: 'µS/cm' },
  salinity: { label: 'Độ mặn đất (Salinity)', unit: 'mg/L' },
  npk_n: { label: 'Hàm lượng Đạm (N)', unit: 'mg/kg' },
  npk_p: { label: 'Hàm lượng Lân (P)', unit: 'mg/kg' },
  npk_k: { label: 'Hàm lượng Kali (K)', unit: 'mg/kg' },
  light: { label: 'Cường độ ánh sáng', unit: 'lux' },
  pump: { label: 'Trạng thái máy bơm', unit: '' },
};

function extractSensorLedger(msg) {
  if (!msg || !Array.isArray(msg.trace)) return null;
  for (let idx = msg.trace.length - 1; idx >= 0; idx--) {
    const t = msg.trace[idx];
    if (!t) continue;
    if (t.sensor_ledger) return t.sensor_ledger;

    // Upgrade legacy saved messages in chat history that have projected_data + output_data
    if (t.tool === 'database.query_sensors' && Array.isArray(t.output_data || t.response)) {
      const rawRows = t.output_data || t.response;
      const projMeta = t.projected_data || {};
      const reqMetrics = Array.isArray(projMeta.requested_metrics) && projMeta.requested_metrics.length > 0
        ? projMeta.requested_metrics
        : (Array.isArray(t.requested_metrics) ? t.requested_metrics : []);
      const temporalStatus = projMeta.overall_temporal_status || t.temporal_status || (
        rawRows.length === 0
          ? 'NO_DATA'
          : (rawRows.some((r) => r && r.in_requested_window === false) ? 'NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK' : 'IN_WINDOW_HISTORICAL')
      );

      const seenStations = new Set();
      const stationRows = [];
      for (const r of rawRows) {
        if (!r || typeof r !== 'object') continue;
        const stName = r.station_name || r.device_id || 'Station';
        if (seenStations.has(stName)) continue;
        seenStations.add(stName);

        const keys = reqMetrics.length > 0
          ? reqMetrics
          : Object.keys(METRIC_LABELS_VI).filter((k) => r[k] !== null && r[k] !== undefined);
        const readings = keys.map((k) => {
          const meta = METRIC_LABELS_VI[k] || { label: k, unit: '' };
          const val = r[k];
          if (val === null || val === undefined) {
            return { key: k, label: meta.label, value: null, unit: meta.unit, formatted: 'Thiếu dữ liệu', missing: true };
          }
          const sep = (meta.unit === '°C' || meta.unit === '%') ? '' : (meta.unit ? ' ' : '');
          const formatted = k === 'pump'
            ? (Number(val) > 0.5 ? 'Đang BẬT (ON)' : 'Đang TẮT (OFF)')
            : `${val}${sep}${meta.unit}`.trim();
          return { key: k, label: meta.label, value: val, unit: meta.unit, formatted, missing: false };
        });

        stationRows.push({
          station_name: stName,
          device_id: typeof r.device_id === 'string' && !r.device_id.includes(',') ? r.device_id : '',
          is_online: Boolean(r.is_online),
          recorded_at: r.recorded_at || 'N/A',
          age_human_vi: '',
          is_fresh: temporalStatus === 'CURRENT_FRESH',
          is_out_of_window: temporalStatus === 'NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK',
          readings,
        });
      }

      const titleLabels = reqMetrics.map((k) => METRIC_LABELS_VI[k]?.label).filter(Boolean);
      return {
        title: titleLabels.length > 0 && titleLabels.length <= 4 ? titleLabels.join(', ') : 'Số liệu quan trắc cảm biến',
        hours_requested: Number(t.args?.hours || 24),
        query_timestamp: projMeta.query_timestamp || 'N/A',
        window_start_timestamp: '24 giờ trước',
        overall_temporal_status: temporalStatus,
        any_device_online: stationRows.some((s) => s.is_online),
        source_label: 'ThingsBoard Cloud',
        freshness_window_minutes: 10,
        primary_rows: stationRows,
        secondary_stale_rows: [],
        historical_stats: [],
        missing_metric_labels: [],
        all_requested_missing: stationRows.length > 0 && stationRows.every((s) => s.readings.every((rd) => rd.missing)),
        validation_warnings: [],
      };
    }
  }
  return null;
}

function isSensorQueryInProgress(msg) {
  if (!msg || msg.role !== 'assistant' || !msg.isProcessing) return false;
  if (Array.isArray(msg.reasoningSteps)) {
    return msg.reasoningSteps.some(
      (s) =>
        s?.status === 'active' &&
        (s?.tool === 'database.query_sensors' ||
          /database\.query_sensors|Truy vấn cảm biến ThingsBoard/i.test(String(s?.text || '')))
    );
  }
  return false;
}

function extractSensorQueryError(msg) {
  if (!msg || msg.role !== 'assistant' || msg.isProcessing) return null;
  if (extractSensorLedger(msg)) return null;

  if (Array.isArray(msg.trace)) {
    const failedSensorStep = msg.trace.find((s) => {
      if (s?.tool !== 'database.query_sensors' && s?.tool_name !== 'database.query_sensors') {
        return false;
      }
      const st = String(s?.status || '').toUpperCase();
      return st === 'FAIL' || st === 'ERROR' || st === 'TIMEOUT' || Boolean(s?.error);
    });
    if (failedSensorStep) {
      return {
        message:
          failedSensorStep.error ||
          'Timeout hoặc gián đoạn kết nối khi truy xuất cảm biến từ ThingsBoard / PostgreSQL.',
        queryTimestamp: failedSensorStep.timestamp || null,
      };
    }
  }

  const rawContent = String(msg.content || '').trim();
  if (/^❌\s*\*\*Không thể truy xuất dữ liệu cảm biến/m.test(rawContent)) {
    const detailMatch = rawContent.match(/\*\*Chi tiết lỗi:\*\*\s*`?([^`\n]+)`?/i);
    return {
      message: detailMatch
        ? detailMatch[1].trim()
        : 'Không thể kết nối tới dịch vụ truy vấn cảm biến IoT.',
      queryTimestamp: null,
    };
  }

  return null;
}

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

// ---------------------------------------------------------------------------
// Error Recovery & Side-by-Side Artifact Panel Helpers
// ---------------------------------------------------------------------------

function stripMarkdownDecorators(cellText) {
  if (!cellText) return '';
  return String(cellText)
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .trim();
}

function parseMarkdownTableBlock(tableRaw) {
  const lines = String(tableRaw || '')
    .trim()
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter((l) => l.startsWith('|') && l.endsWith('|'));

  if (lines.length < 3) return null;

  const parseRow = (line) =>
    line
      .slice(1, -1)
      .split('|')
      .map((c) => c.trim());

  const headers = parseRow(lines[0]);
  const separator = lines[1];
  if (!/^[\s|:\-]+$/.test(separator)) return null;

  const rows = lines.slice(2).map(parseRow);
  return { headers, rows };
}

const SENSOR_TABLE_KEYWORDS = /(trạm|cảm biến|nhiệt độ|độ ẩm|ph\b|ec\b|npk|thời gian|giá trị|ngưỡng|trạng thái|thiết bị|zone|telemetry|sensor|thống kê|tổng hợp|lịch tưới|dinh dưỡng|độ dẫn)/i;

function extractTableArtifactsFromMarkdown(rawMarkdown, msgIdx = 0) {
  if (!rawMarkdown || typeof rawMarkdown !== 'string') {
    return { segments: [{ type: 'markdown', content: '' }], artifacts: [] };
  }

  // Match GFM markdown tables
  const tableRegex = /(?:^|\n)((?:\|[^\n]+\|\r?\n)\|[\s:\-|]+\|\r?\n(?:\|[^\n]+\|(?:\r?\n|$))+)/g;
  const segments = [];
  const artifacts = [];
  let lastIndex = 0;
  let match;
  let tableCounter = 0;

  while ((match = tableRegex.exec(rawMarkdown)) !== null) {
    const fullMatch = match[0];
    const tableBlock = match[1];
    const matchStart = match.index + (fullMatch.startsWith('\n') ? 1 : 0);
    const matchEnd = tableRegex.lastIndex;

    const parsed = parseMarkdownTableBlock(tableBlock);
    if (!parsed) continue;

    const { headers, rows } = parsed;
    const isSensorOrLargeTable =
      rows.length >= 3 ||
      headers.length >= 4 ||
      tableBlock.length >= 240 ||
      SENSOR_TABLE_KEYWORDS.test(headers.join(' ')) ||
      SENSOR_TABLE_KEYWORDS.test(tableBlock);

    if (!isSensorOrLargeTable) {
      continue;
    }

    const precedingText = rawMarkdown.substring(lastIndex, matchStart);
    if (precedingText.trim().length > 0) {
      segments.push({ type: 'markdown', content: precedingText });
    }

    // Infer table title from nearest heading in preceding text
    let inferredTitle = 'Bảng tổng hợp số liệu trạm cảm biến IoT';
    const preLines = precedingText.trim().split(/\r?\n/).filter(Boolean);
    for (let k = preLines.length - 1; k >= Math.max(0, preLines.length - 4); k--) {
      const candidate = preLines[k].trim();
      const headingMatch = candidate.match(/^(?:#{1,4}\s+|\*\*)([^*#\n:]+)(?:\*\*)?:?$/);
      if (headingMatch && headingMatch[1].trim().length > 3) {
        inferredTitle = headingMatch[1].trim();
        break;
      }
    }

    tableCounter += 1;
    const artifact = {
      id: `artifact-msg-${msgIdx}-tbl-${tableCounter}`,
      msgIdx,
      tableIndex: tableCounter,
      title: inferredTitle,
      headers,
      rows,
      rowCount: rows.length,
      colCount: headers.length,
      rawMarkdown: tableBlock.trim(),
      isSensorTable: SENSOR_TABLE_KEYWORDS.test(headers.join(' ') + ' ' + inferredTitle),
    };

    artifacts.push(artifact);
    segments.push({ type: 'artifact', artifact });
    lastIndex = matchEnd;
  }

  if (lastIndex < rawMarkdown.length) {
    const tail = rawMarkdown.substring(lastIndex);
    if (tail.trim().length > 0) {
      segments.push({ type: 'markdown', content: tail });
    }
  }

  if (segments.length === 0) {
    segments.push({ type: 'markdown', content: rawMarkdown });
  }

  return { segments, artifacts };
}

function detectMessageErrorInfo(msg) {
  if (!msg || msg.role !== 'assistant' || msg.isProcessing) {
    return { hasError: false, failedTool: null, errorSummary: '' };
  }
  if (extractSensorLedger(msg)) {
    return { hasError: false, failedTool: null, errorSummary: '' };
  }
<<<<<<< HEAD
  if(isRecoveredEvidenceAnswer(msg))return {hasError:false,failedTool:null,errorSummary:''};
  const terminal = (msg.trace || []).findLast?.(step => step?.phase === 'response');
  const failedExecution = (msg.trace || []).some(step => step?.tool &&
    ['execution','handler','registry'].includes(step.phase) && ['error','timeout','failed'].includes(String(step.status).toLowerCase()));
  const synthesisReason = terminal?.stop_reason || msg.metrics?.stop_reason;
  if (['MODEL_AUTH_FAILED','EVALUATION_BUDGET_BLOCKED','STREAM_FAILED'].includes(synthesisReason) && !failedExecution) {
    return {hasError:true,errorKind:'model',failedTool:null,errorSummary:
      synthesisReason==='MODEL_AUTH_FAILED' ? 'Dịch vụ mô hình chưa xác thực được; chưa thực thi công cụ.' :
      synthesisReason==='EVALUATION_BUDGET_BLOCKED' ? 'Ngân sách đã chặn lời gọi mô hình; chưa có xác nhận thực thi.' : 'Lời gọi mô hình bị gián đoạn; chưa có kết luận được xác minh.'};
  }
  if (['SYNTHESIS_PARTIAL','SYNTHESIS_FAILED','SYNTHESIS_TIMEOUT'].includes(synthesisReason) && !failedExecution) {
    return {hasError:true,errorKind:'synthesis',failedTool:null,
      errorSummary:synthesisReason === 'SYNTHESIS_TIMEOUT' ? 'Mô hình tổng hợp đã hết thời gian; chưa có câu trả lời được xác minh.' : synthesisReason === 'SYNTHESIS_FAILED' ? 'Câu trả lời của mô hình chưa vượt qua kiểm tra nguồn; không đồng nghĩa công cụ thiếu dữ liệu.' : 'Phản hồi của mô hình chưa cung cấp đủ phát biểu có căn cứ để trả lời yêu cầu.'};
  }
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

  const content = String(msg.content || '').trim();
  let failedTool = null;
  let stepErrorMsg = '';

  if (Array.isArray(msg.trace)) {
    const failedStep = msg.trace.find((s) => {
      const st = String(s?.status || '').toUpperCase();
      return st === 'FAIL' || st === 'ERROR' || st === 'TIMEOUT' || Boolean(s?.error);
    });
    if (failedStep) {
      failedTool = failedStep.tool || failedStep.tool_name || null;
      stepErrorMsg = failedStep.error || `Bước gọi công cụ ${failedTool || 'MCP'} gặp sự cố.`;
    }
  }

  const hasReasoningError =
    Array.isArray(msg.reasoningSteps) &&
    msg.reasoningSteps.some((s) => s?.status === 'error');

  const isErrorContent =
    msg.isError === true ||
    content.startsWith('❌') ||
    content.startsWith('⚠️') ||
    /❌\s*Lỗi|kết nối tới Farm Agent thất bại|không tạo được nội dung trả lời cuối cùng|Lỗi thực thi công cụ|Tool execution failed|timeout|Không thể truy xuất dữ liệu/i.test(content);

  const hasError = Boolean(isErrorContent || failedTool || stepErrorMsg || hasReasoningError);

  if (!hasError) {
    return { hasError: false, failedTool: null, errorSummary: '' };
  }

  const errorSummary =
    stepErrorMsg ||
    (content.startsWith('❌') || content.startsWith('⚠️')
      ? content.split('\n')[0].replace(/^[❌⚠️\s]+/, '').trim()
      : 'Quá trình gọi công cụ hoặc truy xuất dữ liệu gặp gián đoạn.');

  return {
    hasError: true,
    failedTool,
    errorSummary,
  };
}

function downloadArtifactAsCsv(artifact) {
  if (!artifact) return;
  const escapeCsv = (val) => {
    const clean = stripMarkdownDecorators(val).replace(/"/g, '""');
    return `"${clean}"`;
  };
  const headerLine = artifact.headers.map(escapeCsv).join(',');
  const rowLines = artifact.rows.map((r) => r.map(escapeCsv).join(','));
  const csvContent = '\uFEFF' + [headerLine, ...rowLines].join('\r\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${(artifact.title || 'bang_so_lieu_iot').toLowerCase().replace(/[^a-z0-9]+/gi, '_')}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
  toast.success('Đã tải xuống bảng số liệu CSV!');
}

function ErrorRecoveryBanner({
  errorInfo,
  onRetryAlternative,
  onSkipTool,
  disabled,
  alternativeSuggestions = [],
}) {
  const [showSuggestions, setShowSuggestions] = useState(false);

  if (!errorInfo?.hasError) return null;

  return (
    <div className="my-2.5 rounded-2xl border border-amber-500/40 bg-gradient-to-r from-amber-500/10 via-rose-500/5 to-slate-500/5 dark:from-amber-950/35 dark:via-rose-950/20 dark:to-slate-900/60 p-3.5 shadow-xs space-y-2.5">
      <div className="flex items-start justify-between gap-2.5">
        <div className="flex items-start gap-2.5">
          <div className="p-1.5 rounded-xl bg-amber-500/20 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5">
            <AlertTriangle size={15} />
          </div>
          <div className="space-y-0.5">
            <div className="text-xs font-bold text-foreground flex items-center gap-2 flex-wrap">
              <span>{errorInfo.errorKind === 'model' ? 'Sự cố mô hình' : errorInfo.errorKind === 'synthesis' ? 'Chưa có câu trả lời được xác minh' : 'Sự cố thực thi'}</span>
              {errorInfo.failedTool && (
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/30">
                  Tool: {TOOL_DISPLAY_NAMES[errorInfo.failedTool] || errorInfo.failedTool}
                </span>
              )}
            </div>
            <p className="text-[11px] text-muted-foreground leading-relaxed">
              {errorInfo.errorSummary}
            </p>
          </div>
        </div>
      </div>

      {/* Direct Recovery Action Buttons */}
      <div className="flex flex-wrap items-center gap-2 pt-0.5">
        <button
          type="button"
          disabled={disabled}
          onClick={() => onRetryAlternative(null)}
          className="px-3 py-1.5 rounded-xl bg-primary hover:bg-primary/90 text-white text-xs font-semibold shadow-xs transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          title="Tự động thử lại câu hỏi theo hướng tiếp cận hoặc gợi ý thay thế"
        >
          <RefreshCw size={13} />
          <span>Thử lại với gợi ý khác</span>
        </button>

        {!['synthesis','model'].includes(errorInfo.errorKind) && <button
          type="button"
          disabled={disabled}
          onClick={onSkipTool}
          className="px-3 py-1.5 rounded-xl bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-foreground border border-border/80 text-xs font-semibold transition-all flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          title="Bỏ qua bước gọi công cụ đang lỗi và yêu cầu AI trả lời trực tiếp dựa trên tri thức sẵn có"
        >
          <Zap size={13} className="text-amber-500" />
          <span>Bỏ qua bước gọi Tool</span>
        </button>}

        {alternativeSuggestions.length > 0 && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => setShowSuggestions((prev) => !prev)}
            className="ml-auto text-[11px] font-medium text-primary hover:underline flex items-center gap-1 cursor-pointer"
          >
            <span>{showSuggestions ? 'Ẩn gợi ý' : 'Chọn câu hỏi gợi ý'}</span>
            <ChevronDown size={12} className={cn('transition-transform', showSuggestions && 'rotate-180')} />
          </button>
        )}
      </div>

      {/* Optional Expandable Quick Alternative Prompts */}
      <AnimatePresence>
        {showSuggestions && alternativeSuggestions.length > 0 && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="pt-1.5 border-t border-border/40 flex flex-wrap gap-1.5 overflow-hidden"
          >
            {alternativeSuggestions.map((sug, idx) => (
              <button
                key={idx}
                type="button"
                disabled={disabled}
                onClick={() => onRetryAlternative(sug)}
                className="text-left text-[11px] px-2.5 py-1 rounded-lg bg-background/90 hover:bg-primary/10 hover:text-primary border border-border/60 transition-colors cursor-pointer truncate max-w-full"
              >
                💡 {sug}
              </button>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function ArtifactPreviewCard({ artifact, isActive, onOpen }) {
  if (!artifact) return null;
  const previewRows = artifact.rows.slice(0, 2);
  const previewCols = artifact.headers.slice(0, 4);

  return (
    <div
      className={cn(
        'my-3 rounded-2xl border p-3.5 transition-all shadow-xs space-y-2.5',
        isActive
          ? 'border-primary bg-primary/5 dark:bg-primary/10 ring-1 ring-primary/30'
          : 'border-border/80 bg-slate-50/90 dark:bg-slate-900/75 hover:border-primary/50'
      )}
    >
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-9 h-9 rounded-xl bg-primary/15 text-primary flex items-center justify-center shrink-0">
            <Layers size={18} />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h4 className="text-xs font-bold text-foreground truncate">
                {artifact.title}
              </h4>
              <span className="shrink-0 text-[10px] font-mono font-semibold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/25">
                {artifact.rowCount} hàng × {artifact.colCount} cột
              </span>
            </div>
            <p className="text-[11px] text-muted-foreground truncate">
              Đã tách sang Artifact Panel bên phải để giữ khung hội thoại gọn gàng
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            onClick={() => downloadArtifactAsCsv(artifact)}
            className="px-2.5 py-1.5 rounded-xl border border-border/70 bg-background hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground text-[11px] font-medium transition-colors cursor-pointer"
            title="Tải xuống bảng dữ liệu định dạng CSV"
          >
            Xuất CSV
          </button>
          <button
            type="button"
            onClick={() => onOpen(artifact)}
            className={cn(
              'px-3 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 cursor-pointer shadow-2xs',
              isActive
                ? 'bg-primary text-white'
                : 'bg-primary/15 hover:bg-primary text-primary hover:text-white border border-primary/30'
            )}
          >
            <Eye size={13} />
            <span>{isActive ? 'Đang xem ở Panel phải' : 'Mở bảng bên phải'}</span>
          </button>
        </div>
      </div>

      {/* Mini 2-row summary preview */}
      {previewRows.length > 0 && (
        <div className="rounded-xl border border-border/60 bg-background/80 overflow-hidden text-[11px]">
          <div className="grid grid-cols-4 gap-2 px-3 py-1.5 bg-slate-100/80 dark:bg-slate-800/80 font-semibold text-muted-foreground border-b border-border/40">
            {previewCols.map((h, idx) => (
              <div key={idx} className="truncate">{stripMarkdownDecorators(h)}</div>
            ))}
          </div>
          <div className="divide-y divide-border/30">
            {previewRows.map((r, rIdx) => (
              <div key={rIdx} className="grid grid-cols-4 gap-2 px-3 py-1.5 text-foreground/90">
                {previewCols.map((_, cIdx) => (
                  <div key={cIdx} className="truncate font-mono text-[10px]">
                    {stripMarkdownDecorators(r[cIdx] || '—')}
                  </div>
                ))}
              </div>
            ))}
          </div>
          {artifact.rowCount > 2 && (
            <div
              onClick={() => onOpen(artifact)}
              className="px-3 py-1 bg-slate-50 dark:bg-slate-900/50 text-[10px] text-primary font-semibold text-center cursor-pointer hover:underline border-t border-border/30"
            >
              + Xem toàn bộ {artifact.rowCount} bản ghi & {artifact.colCount} cột trong Artifact Panel →
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ArtifactSidePanel({
  artifact,
  allArtifacts = [],
  viewedArtifactIds = new Set(),
  onSelectArtifact,
  onDismissArtifact,
  onDismissViewed,
  onClose,
  isExpanded,
  onToggleExpand,
}) {
  const [searchFilter, setSearchFilter] = useState('');
  const [viewMode, setViewMode] = useState('table'); // 'table' | 'markdown'

  if (!artifact) return null;

  const filteredRows = artifact.rows.filter((row) => {
    if (!searchFilter.trim()) return true;
    const q = searchFilter.toLowerCase();
    return row.some((cell) => String(cell || '').toLowerCase().includes(q));
  });

  const getCellBadgeStyle = (cellText) => {
    const clean = stripMarkdownDecorators(cellText).toLowerCase();
    if (/^(online|bình thường|tốt|đạt|ổn định|an toàn|healthy)$/i.test(clean) || clean.includes('🟢')) {
      return 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30 font-semibold px-2 py-0.5 rounded-full inline-block';
    }
    if (/^(cảnh báo|thấp|cao|warning|offline|chú ý)$/i.test(clean) || clean.includes('🟡') || clean.includes('⚠️')) {
      return 'bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-500/30 font-semibold px-2 py-0.5 rounded-full inline-block';
    }
    if (/^(nguy hiểm|lỗi|critical|vượt ngưỡng|khẩn cấp)$/i.test(clean) || clean.includes('🔴')) {
      return 'bg-rose-500/15 text-rose-700 dark:text-rose-400 border border-rose-500/30 font-semibold px-2 py-0.5 rounded-full inline-block';
    }
    return '';
  };

  return (
    <motion.aside
      initial={{ x: 30, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      exit={{ x: 30, opacity: 0 }}
      transition={{ type: 'spring', bounce: 0, duration: 0.28 }}
      className={cn(
        "absolute inset-y-0 right-0 2xl:relative 2xl:inset-auto h-full min-h-0 min-w-0 w-full sm:w-[500px] border-l border-border/70 bg-white dark:bg-slate-900 flex flex-col shrink-0 z-30 shadow-xl max-w-full",
        isExpanded ? "2xl:w-[56%]" : "2xl:w-[min(42%,500px)]"
      )}
      aria-label="Artifact Panel bảng số liệu cảm biến"
    >
      {/* Top Header */}
      <div className="px-4 py-3 border-b border-border/60 bg-slate-50/80 dark:bg-slate-900/90 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="p-2 rounded-xl bg-primary/15 text-primary shrink-0">
            <Layers size={17} />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h3 className="text-xs font-bold text-foreground truncate">
                {artifact.title}
              </h3>
              <span className="shrink-0 text-[10px] font-mono font-bold px-2 py-0.5 rounded-full bg-primary/10 text-primary">
                Artifact
              </span>
            </div>
            <p className="text-[11px] text-muted-foreground truncate">
              {artifact.rowCount} bản ghi • {artifact.colCount} trường số liệu trạm cảm biến
            </p>
          </div>
        </div>

        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => {
              navigator.clipboard.writeText(artifact.rawMarkdown);
              toast.success('Đã sao chép bảng Markdown!');
            }}
            className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition-colors cursor-pointer"
            title="Sao chép bảng Markdown"
          >
            <Copy size={14} />
          </button>
          <button
            type="button"
            onClick={() => downloadArtifactAsCsv(artifact)}
            className="px-2.5 py-1 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30 text-[11px] font-semibold transition-colors cursor-pointer"
            title="Xuất bảng ra tệp CSV / Excel"
          >
            Xuất CSV
          </button>
          {onDismissArtifact && (
            <button
              type="button"
              onClick={() => onDismissArtifact(artifact.id)}
              className="px-2 py-1 rounded-lg hover:bg-rose-500/15 text-muted-foreground hover:text-rose-600 dark:hover:text-rose-400 border border-border/60 text-[11px] font-medium transition-colors cursor-pointer flex items-center gap-1"
              title="Xóa / đóng bảng này khỏi danh sách Artifacts"
            >
              <Trash2 size={12} />
              <span className="hidden sm:inline">Bỏ bảng</span>
            </button>
          )}
          <button
            type="button"
            onClick={onToggleExpand}
            className="p-1.5 rounded-lg hover:bg-slate-200 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition-colors cursor-pointer hidden lg:flex"
            title={isExpanded ? 'Thu gọn chiều rộng panel' : 'Mở rộng chiều rộng panel'}
          >
            {isExpanded ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-rose-500/15 text-muted-foreground hover:text-rose-500 transition-colors cursor-pointer"
            title="Đóng Artifact Panel"
          >
            <X size={16} />
          </button>
        </div>
      </div>

      {/* Multi-Artifact Switcher & Search Filter Toolbar */}
      <div className="p-3 border-b border-border/50 bg-background/60 space-y-2">
        {allArtifacts.length > 1 && (
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 overflow-x-auto hide-scrollbar pb-1 flex-1 min-w-0">
              {allArtifacts.map((art, idx) => {
                const isCurrent = art.id === artifact.id;
                const isViewed = viewedArtifactIds.has(art.id);
                return (
                  <div
                    key={art.id}
                    className={cn(
                      'inline-flex items-center rounded-lg text-[11px] font-semibold whitespace-nowrap transition-colors border shrink-0',
                      isCurrent
                        ? 'bg-primary text-white border-primary shadow-2xs'
                        : 'bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground border-border/50'
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => onSelectArtifact(art)}
                      className="px-2.5 py-1 cursor-pointer flex items-center gap-1"
                    >
                      <span>Bảng #{idx + 1}: {art.title.slice(0, 20)} ({art.rowCount})</span>
                      {!isCurrent && isViewed && (
                        <span className="text-[9px] opacity-75 font-normal">(đã xem)</span>
                      )}
                    </button>
                    {onDismissArtifact && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDismissArtifact(art.id);
                        }}
                        title="Đóng bảng này khỏi danh sách"
                        className={cn(
                          'pr-2 pl-1 py-1 cursor-pointer transition-opacity opacity-70 hover:opacity-100',
                          isCurrent ? 'text-white' : 'hover:text-rose-500'
                        )}
                      >
                        <X size={11} />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
            {onDismissViewed && allArtifacts.filter((a) => viewedArtifactIds.has(a.id)).length > 0 && (
              <button
                type="button"
                onClick={onDismissViewed}
                title="Đóng bớt các bảng đã xem khỏi danh sách"
                className="px-2 py-1 rounded-lg border border-border/60 bg-slate-100 dark:bg-slate-800 hover:bg-rose-500/10 hover:text-rose-600 dark:hover:text-rose-400 text-[10px] font-semibold whitespace-nowrap shrink-0 cursor-pointer transition-colors"
              >
                Đóng bảng đã xem
              </button>
            )}
          </div>
        )}

        <div className="flex items-center gap-2">
          <div className="relative flex-1">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input
              type="text"
              value={searchFilter}
              onChange={(e) => setSearchFilter(e.target.value)}
              placeholder="Lọc nhanh trạm cảm biến, chỉ số, trạng thái..."
              className="w-full pl-8 pr-7 py-1.5 text-xs rounded-xl border border-border bg-slate-50 dark:bg-slate-800/80 text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
            />
            {searchFilter && (
              <button
                type="button"
                onClick={() => setSearchFilter('')}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              >
                <X size={12} />
              </button>
            )}
          </div>

          <div className="flex items-center bg-slate-100 dark:bg-slate-800 p-0.5 rounded-xl border border-border/60 text-[11px] font-medium shrink-0">
            <button
              type="button"
              onClick={() => setViewMode('table')}
              className={cn(
                'px-2.5 py-1 rounded-lg transition-colors cursor-pointer',
                viewMode === 'table' ? 'bg-white dark:bg-slate-700 text-primary font-bold shadow-2xs' : 'text-muted-foreground'
              )}
            >
              Bảng
            </button>
            <button
              type="button"
              onClick={() => setViewMode('markdown')}
              className={cn(
                'px-2.5 py-1 rounded-lg transition-colors cursor-pointer',
                viewMode === 'markdown' ? 'bg-white dark:bg-slate-700 text-primary font-bold shadow-2xs' : 'text-muted-foreground'
              )}
            >
              Markdown
            </button>
          </div>
        </div>
      </div>

      {/* Table / Markdown Content Body */}
      <div className="flex-1 overflow-auto custom-scrollbar p-3">
        {viewMode === 'table' ? (
          <div className="rounded-xl border border-border/70 overflow-hidden shadow-2xs bg-background">
            <div className="overflow-x-auto custom-scrollbar">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-100 dark:bg-slate-800/90 border-b border-border/70 text-foreground font-bold">
                    <th className="py-2.5 px-3 text-[10px] font-mono text-muted-foreground w-10 text-center border-r border-border/40">
                      #
                    </th>
                    {artifact.headers.map((header, hIdx) => (
                      <th key={hIdx} className="py-2.5 px-3 whitespace-nowrap">
                        {stripMarkdownDecorators(header)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {filteredRows.length > 0 ? (
                    filteredRows.map((row, rIdx) => (
                      <tr
                        key={rIdx}
                        className="hover:bg-primary/5 dark:hover:bg-primary/10 transition-colors odd:bg-white even:bg-slate-50/50 dark:odd:bg-slate-900 dark:even:bg-slate-800/30"
                      >
                        <td className="py-2 px-2.5 text-[10px] font-mono text-muted-foreground text-center border-r border-border/30">
                          {rIdx + 1}
                        </td>
                        {artifact.headers.map((_, cIdx) => {
                          const cellVal = row[cIdx] ?? '';
                          const badgeStyle = getCellBadgeStyle(cellVal);
                          return (
                            <td key={cIdx} className="py-2 px-3 align-middle">
                              {badgeStyle ? (
                                <span className={cn('text-[11px]', badgeStyle)}>
                                  {stripMarkdownDecorators(cellVal)}
                                </span>
                              ) : (
                                <span className={cn('text-foreground', cIdx === 0 && 'font-semibold')}>
                                  {stripMarkdownDecorators(cellVal)}
                                </span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))
                  ) : (
                    <tr>
                      <td colSpan={artifact.headers.length + 1} className="py-8 text-center text-muted-foreground text-xs">
                        Không tìm thấy dòng số liệu nào khớp với từ khóa "{searchFilter}".
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        ) : (
          <div className="prose prose-sm dark:prose-invert max-w-none p-3 rounded-xl border border-border/60 bg-slate-50/50 dark:bg-slate-950/50">
            <MarkdownRenderer>{artifact.rawMarkdown}</MarkdownRenderer>
          </div>
        )}
      </div>

      {/* Footer Info */}
      <div className="px-4 py-2.5 border-t border-border/60 bg-slate-50/70 dark:bg-slate-900/80 flex items-center justify-between text-[11px] text-muted-foreground">
        <span>
          Hiển thị <strong>{filteredRows.length}</strong> / {artifact.rowCount} dòng số liệu
        </span>
        <span className="font-mono text-[10px] text-primary font-semibold">
          Side-by-Side Artifact View
        </span>
      </div>
    </motion.aside>
  );
}

export default function Chat() {
  const [workspaceScope]=useState(()=>tabWorkspaceKey(decodeClaims(getAuthSession()?.accessToken)));
  const [restoredWorkspace]=useState(()=>readWorkspace(workspaceScope));
  const restoredDraft=restoredWorkspace?.drafts?.[restoredWorkspace.sessionId||'new']||{};
  const [workspaceWarning,setWorkspaceWarning]=useState('');
  const [historyLoading,setHistoryLoading]=useState(!!restoredWorkspace?.sessionId);
  const [unverifiedPreviousTurn,setUnverifiedPreviousTurn]=useState(!!restoredWorkspace?.inFlight);
  const [recoveryNotice,setRecoveryNotice]=useState(restoredWorkspace?.inFlight
    ? 'Trang đã tải lại khi agent đang xử lý. Trạng thái lượt trước cần đối chiếu lịch sử; hệ thống không tự gửi lại yêu cầu.'
    : restoredWorkspace ? 'Đã khôi phục phiên hội thoại và bản nháp của tab này.' : '');
  const [conversationFocus, setConversationFocus] = useState(() => {
    try { return localStorage.getItem('chat_conversation_focus') === 'true'; } catch { return false; }
  });
  const [voiceMinimized, setVoiceMinimized] = useState(false);
  const [voiceConnectionStatus, setVoiceConnectionStatus] = useState('disconnected');
  const [activeMainTab, setActiveMainTab] = useState('chat'); // 'chat' | 'knowledge'
  const [isVoiceModalOpen, setIsVoiceModalOpen] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(restoredWorkspace?.sessionId||null);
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
  const [input, setInput] = useState(restoredDraft.input||'');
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
  const [selectedDocIds, setSelectedDocIds] = useState(restoredDraft.selectedDocIds||[]); // empty = all
  const [showDocSelector, setShowDocSelector] = useState(false);

  // Selected Tools
  const [availableTools, setAvailableTools] = useState([]);
  const previousAvailableToolsRef = useRef(null);
  const [toolsLoader] = useState(()=>createToolCatalogLoader({getSession:getAuthSession}));
  const [selectedTools, setSelectedTools] = useState(restoredDraft.selectedTools||[]); // empty = auto
  const [showToolSelector, setShowToolSelector] = useState(false);

  // Knowledge Base & Project State
  const [projects, setProjects] = useState([]);
  const [loadingProjects, setLoadingProjects] = useState(false);
  const [selectedProjectDetail, setSelectedProjectDetail] = useState(null); // null = all projects view, project object = viewing specific folder

  // Knowledge Base Sync State
  const [isSyncingKnowledge, setIsSyncingKnowledge] = useState(false);

  const messagesScrollRef = useRef(null);
  const followConversationRef = useRef(true);
  const focusScrollSnapshot = useRef(null);
  const focusActive = conversationFocus && activeMainTab === 'chat';
  const toggleConversationFocus = () => {
    const container = messagesScrollRef.current;
    if (container) focusScrollSnapshot.current = {
      top: container.scrollTop,
      follow: container.scrollHeight - container.clientHeight - container.scrollTop < 32,
    };
    setConversationFocus(previous => {
      const next = !previous;
      try { localStorage.setItem('chat_conversation_focus', String(next)); } catch { }
      return next;
    });
  };
  useLayoutEffect(() => {
    const snapshot = focusScrollSnapshot.current;
    const container = messagesScrollRef.current;
    if (!snapshot || !container) return;
    followConversationRef.current = snapshot.follow;
    container.scrollTo({ top: snapshot.follow ? container.scrollHeight : snapshot.top, behavior: 'instant' });
    focusScrollSnapshot.current = null;
  }, [focusActive]);
  const readerRef = useRef(null);
  const recognitionRef = useRef(null);
  const [scrollTick, setScrollTick] = useState(0);

  const [llmStatus, setLlmStatus] = useState({ provider: 'ollama', model: 'qwen2.5:1.5b', available_providers: [] });
  const [actionRequired, setActionRequired] = useState(null);
  const [chatInteractions, setChatInteractions] = useState([]);
  const [interactionBusy, setInteractionBusy] = useState({});
  const interactionLocks = useRef(new Set());
  const sendInFlight = useRef(false);
  const activeSessionRef = useRef(activeSessionId);
  const viewIdentity = useRef({sessionId: activeSessionId});
  if (viewIdentity.current.sessionId !== activeSessionId) viewIdentity.current = {sessionId: activeSessionId};
  activeSessionRef.current = activeSessionId;
  const activeTurnRef = useRef(null);
  const imageRevision=useRef(0);
  const [imageHydratedKey,setImageHydratedKey]=useState(null);
  const currentImageKey=attachmentKey(workspaceScope,activeSessionId);
  const workspaceLatest=useRef(null);
  workspaceLatest.current={sessionId:activeSessionId,input,selectedTools,selectedDocIds,inFlight:isStreaming||unverifiedPreviousTurn};
  const flushWorkspace=useCallback(()=>{
    if(tabWorkspaceKey(decodeClaims(getAuthSession()?.accessToken))!==workspaceScope)return;
    try{saveWorkspace(workspaceScope,workspaceLatest.current);}catch{setWorkspaceWarning('Trình duyệt chưa lưu được bản nháp để khôi phục. Hãy giữ tab mở hoặc sao chép nội dung quan trọng.');}
  },[workspaceScope]);
  useEffect(()=>{flushWorkspace();},[activeSessionId,input,selectedTools,selectedDocIds,isStreaming,unverifiedPreviousTurn,flushWorkspace]);
  useEffect(()=>{
    const hidden=()=>{if(document.hidden)flushWorkspace();};
    window.addEventListener('pagehide',flushWorkspace);document.addEventListener('visibilitychange',hidden);
    document.addEventListener('freeze',flushWorkspace);
    return()=>{window.removeEventListener('pagehide',flushWorkspace);document.removeEventListener('visibilitychange',hidden);document.removeEventListener('freeze',flushWorkspace);};
  },[flushWorkspace]);
  useEffect(()=>{
    const revision=++imageRevision.current;let alive=true;
    setImageFile(null);setImageBase64(null);
    loadDraftImage(currentImageKey).then(async file=>{
      if(!alive||revision!==imageRevision.current)return;
      const data=file?await imageDataUrl(file):null;
      if(!alive||revision!==imageRevision.current)return;
      setImageFile(file);setImageBase64(data);setImageHydratedKey(currentImageKey);
    }).catch(()=>{if(alive)setWorkspaceWarning('Chưa khôi phục được ảnh đính kèm. Hãy chọn lại ảnh trước khi gửi.');});
    return()=>{alive=false;};
  },[currentImageKey]);
  useEffect(()=>{
    if(currentImageKey&&imageHydratedKey===currentImageKey)saveDraftImage(currentImageKey,imageFile)
      .catch(()=>setWorkspaceWarning('Ảnh vẫn ở tab hiện tại nhưng chưa lưu được để khôi phục sau reload.'));
  },[currentImageKey,imageHydratedKey,imageFile]);
  useEffect(() => {
    let cancelled = false;
    setChatInteractions([]);

    if (!activeSessionId) return;
    fetch(`/api/v1/chat/actions?session_id=${encodeURIComponent(activeSessionId)}`, { headers: { Authorization: `Bearer ${getAuthValue('accessToken')}` } })
      .then(response => response.ok ? response.json() : { interactions: [] })
      .then(data => { if (!cancelled) setChatInteractions(previous => (data.interactions || []).reduce(mergeInteraction, previous)); })
      .catch(() => { if (!cancelled) setChatInteractions([]); });
    return () => { cancelled = true; };
  }, [activeSessionId]);

  useEffect(() => {
    const receive = event => {
      if (event.detail?.session_id === activeSessionRef.current) setChatInteractions(previous => mergeInteraction(previous, event.detail));
    };
    window.addEventListener('chat_interaction', receive);
    return () => window.removeEventListener('chat_interaction', receive);
  }, []);

  const submitChatInteraction = async (item, action, choice) => {
    const ownerSession = item.session_id;
    const ownerView = viewIdentity.current;
    if (ownerSession !== activeSessionRef.current || interactionLocks.current.has(item.action_id)) return;
    interactionLocks.current.add(item.action_id);
    setInteractionBusy(previous => ({ ...previous, [item.action_id]: true }));
    setChatInteractions(previous => mergeInteraction(previous, {...item, status:'SUBMITTING'}));
    try {
      const request = interactionRequest(item, action, choice, ownerSession, getAuthValue('farmId'));
      const response = await fetch(request.url, { method:'POST', headers:{'Content-Type':'application/json', Authorization:`Bearer ${getAuthValue('accessToken')}`}, body:JSON.stringify(request.body) });
      const data = await response.json();
      if (viewIdentity.current !== ownerView || activeSessionRef.current !== ownerSession) return;
      const status = responseInteractionStatus(response, data);
      setChatInteractions(previous => mergeInteraction(previous, {...item, ...data.action, status,
        ...(data.control_result?.rpc_accepted_at ? {rpc_accepted_at:data.control_result.rpc_accepted_at} : {}),
        ...(data.control_result?.cycle ? {cycle:data.control_result.cycle} : {}),
        message: data.message ? undefined : typeof data.detail === 'string' ? data.detail : undefined}));
      if (data.interaction) setChatInteractions(previous => mergeInteraction(previous, bindInteraction(data.interaction, item)));
      // Never promote an action's choice into a new turn's selected_device_id.
      setMessages(previous => updateInteractionMessage(previous, item, data, ownerSession));
    } catch {
      if (viewIdentity.current === ownerView && activeSessionRef.current === ownerSession) setChatInteractions(previous => mergeInteraction(previous, {...item, status:'UNKNOWN', message:'Mất kết nối; chưa xác minh kết quả. Không tự gửi lại lệnh.'}));
    } finally {
      interactionLocks.current.delete(item.action_id);
      setInteractionBusy(previous => ({...previous,[item.action_id]:false}));
    }
  };

  const [showApprovalInfoModal, setShowApprovalInfoModal] = useState(false);
  const [declineReason, setDeclineReason] = useState('');
  const [showDeclineBox, setShowDeclineBox] = useState(false);
  const [isActionSubmitting, setIsActionSubmitting] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState(null);
  const [showAssistantSettings, setShowAssistantSettings] = useState(false);
  const [assistantSettingsTab, setAssistantSettingsTab] = useState('memories');
  const [semanticMemories, setSemanticMemories] = useState([]);
  const [isLoadingMemories, setIsLoadingMemories] = useState(false);
  const [editingMemoryId, setEditingMemoryId] = useState(null);
  const [editSubject, setEditSubject] = useState('');
  const [editContent, setEditContent] = useState('');
  const [isAddingMemory, setIsAddingMemory] = useState(false);
  const [newSubject, setNewSubject] = useState('');
  const [newContent, setNewContent] = useState('');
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
      if (saved) {
        const parsed = JSON.parse(saved);
        return {
          voice: parsed.voice || 'Minh Quân',
          rate: parsed.rate || 1.0,
          autoPlay: Boolean(parsed.autoPlay),
        };
      }
      return {
        voice: 'Minh Quân',
        rate: 1.0,
        autoPlay: false,
      };
    } catch {
      return {
        voice: 'Minh Quân',
        rate: 1.0,
        autoPlay: false,
      };
    }
  });
  const [isSavingSettings, setIsSavingSettings] = useState(false);

  // RAG Citation Document Detail Modal State & Inline Citation Target
  const [showCitationModal, setShowCitationModal] = useState(false);
  const [selectedCitationDoc, setSelectedCitationDoc] = useState(null);
  const [selectedCitationDocId, setSelectedCitationDocId] = useState(null);
  const [selectedCitationDocTitle, setSelectedCitationDocTitle] = useState('');
  const [selectedCitationSnippet, setSelectedCitationSnippet] = useState('');
  const [selectedCitationPage, setSelectedCitationPage] = useState(null);
  const [selectedCitationChunkId, setSelectedCitationChunkId] = useState(null);
  const [selectedCitationMeta, setSelectedCitationMeta] = useState(null);
  const [selectedCitationInitialTab, setSelectedCitationInitialTab] = useState('chunks');
  const [activeCitationTarget, setActiveCitationTarget] = useState({});

  // Side-by-Side Artifact Panel State (for large sensor summary tables)
  const [activeArtifact, setActiveArtifact] = useState(null);
  const [isArtifactExpanded, setIsArtifactExpanded] = useState(false);
  const [viewedArtifactIds, setViewedArtifactIds] = useState(() => new Set());
  const [dismissedArtifactIds, setDismissedArtifactIds] = useState(() => new Set());
  const [showArtifactMenu, setShowArtifactMenu] = useState(false);
  const artifactMenuRef = useRef(null);
  const lastAutoOpenedArtifactIdRef = useRef(null);

  // Collect all table artifacts across messages in the current conversation
  const allConversationArtifacts = useMemo(() => {
    const list = [];
    messages.forEach((m, idx) => {
      if (m.role === 'assistant' && m.content && !m.isProcessing && !extractSensorLedger(m)) {
        const { artifacts } = extractTableArtifactsFromMarkdown(m.content, idx);
        if (artifacts.length > 0) {
          list.push(...artifacts);
        }
      }
    });
    return list;
  }, [messages]);

  const visibleArtifacts = useMemo(
    () => allConversationArtifacts.filter((a) => !dismissedArtifactIds.has(a.id)),
    [allConversationArtifacts, dismissedArtifactIds]
  );

  const viewedVisibleArtifacts = useMemo(
    () => visibleArtifacts.filter((a) => viewedArtifactIds.has(a.id)),
    [visibleArtifacts, viewedArtifactIds]
  );

  // Mark active artifact as viewed automatically whenever opened
  useEffect(() => {
    if (!activeArtifact?.id) return;
    setViewedArtifactIds((prev) => {
      if (prev.has(activeArtifact.id)) return prev;
      const next = new Set(prev);
      next.add(activeArtifact.id);
      return next;
    });
  }, [activeArtifact?.id]);

  // Close artifact dropdown menu on outside click
  useEffect(() => {
    if (!showArtifactMenu) return undefined;
    const handleOutside = (e) => {
      if (artifactMenuRef.current && !artifactMenuRef.current.contains(e.target)) {
        setShowArtifactMenu(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, [showArtifactMenu]);

  const handleOpenArtifact = useCallback((art) => {
    if (!art) return;
    setDismissedArtifactIds((prev) => {
      if (!prev.has(art.id)) return prev;
      const next = new Set(prev);
      next.delete(art.id);
      return next;
    });
    setActiveArtifact(art);
    setShowArtifactMenu(false);
  }, []);

  const handleDismissArtifact = useCallback(
    (artId) => {
      if (!artId) return;
      setDismissedArtifactIds((prev) => {
        const next = new Set(prev);
        next.add(artId);
        return next;
      });
      if (activeArtifact?.id === artId) {
        const remaining = visibleArtifacts.filter((a) => a.id !== artId);
        setActiveArtifact(remaining.length > 0 ? remaining[remaining.length - 1] : null);
      }
    },
    [activeArtifact?.id, visibleArtifacts]
  );

  const handleDismissViewedArtifacts = useCallback(() => {
    const idsToDismiss = visibleArtifacts
      .filter((a) => viewedArtifactIds.has(a.id))
      .map((a) => a.id);
    if (idsToDismiss.length === 0) return;

    setDismissedArtifactIds((prev) => {
      const next = new Set(prev);
      idsToDismiss.forEach((id) => next.add(id));
      return next;
    });

    if (activeArtifact && idsToDismiss.includes(activeArtifact.id)) {
      const unviewedRemaining = visibleArtifacts.filter((a) => !idsToDismiss.includes(a.id));
      setActiveArtifact(
        unviewedRemaining.length > 0 ? unviewedRemaining[unviewedRemaining.length - 1] : null
      );
    }
    setShowArtifactMenu(false);
  }, [visibleArtifacts, viewedArtifactIds, activeArtifact]);

  const handleDismissAllArtifacts = useCallback(() => {
    setDismissedArtifactIds(new Set(allConversationArtifacts.map((a) => a.id)));
    setActiveArtifact(null);
    setShowArtifactMenu(false);
  }, [allConversationArtifacts]);

  const handleRestoreArtifacts = useCallback(() => {
    setDismissedArtifactIds(new Set());
    if (allConversationArtifacts.length > 0) {
      setActiveArtifact(allConversationArtifacts[allConversationArtifacts.length - 1]);
    }
    setShowArtifactMenu(false);
  }, [allConversationArtifacts]);

  // Auto-open Side-by-Side Artifact Panel when a newly completed message contains a large/sensor table
  useEffect(() => {
    if (allConversationArtifacts.length === 0) return;
    const latest = allConversationArtifacts[allConversationArtifacts.length - 1];
    if (
      latest &&
      latest.msgIdx === messages.length - 1 &&
      lastAutoOpenedArtifactIdRef.current !== latest.id
    ) {
      lastAutoOpenedArtifactIdRef.current = latest.id;
      setActiveArtifact(latest);
    }
  }, [allConversationArtifacts, messages.length]);

  const findPrecedingUserPrompt = useCallback(
    (msgIndex) => {
      for (let idx = msgIndex - 1; idx >= 0; idx--) {
        if (messages[idx]?.role === 'user' && messages[idx]?.content) {
          return messages[idx].content;
        }
      }
      const lastUser = [...messages].reverse().find((m) => m.role === 'user' && m.content);
      return lastUser?.content || 'Tổng hợp tình trạng cảm biến và khuyến nghị canh tác nông trại dứa hôm nay.';
    },
    [messages]
  );

  const buildAlternativeSuggestions = useCallback(
    (msgIndex) => {
      const basePrompt = findPrecedingUserPrompt(msgIndex);
      return [
        `Tra cứu dữ liệu tổng hợp từ tất cả các trạm cảm biến khả dụng: ${basePrompt}`,
        `Phân tích câu hỏi dựa trên tài liệu Cẩm nang Nông học RAG: ${basePrompt}`,
        'Tổng hợp bảng số liệu cảm biến nhiệt độ, độ ẩm đất, pH, EC mới nhất của nông trại dứa.',
      ];
    },
    [findPrecedingUserPrompt]
  );

  const handleOpenCitationDetail = (citeOrDoc, msg = null, tabMode = null) => {
    let docId = null;
    let docTitle = '';
    let docObj = null;
    let snippet = '';
    let physicalPage = null;
    let chunkId = null;
    let citationMeta = null;

    // 1. Structured VerifiedCitation object from CentralizedCitationManager
    if (citeOrDoc && typeof citeOrDoc === 'object' && (citeOrDoc.source_type || citeOrDoc.document_id)) {
      docId = citeOrDoc.document_id || citeOrDoc.id || null;
      docTitle = citeOrDoc.title || '';
      snippet = citeOrDoc.snippet || '';
      physicalPage = citeOrDoc.physical_page || null;
      chunkId = citeOrDoc.chunk_id || null;
      citationMeta = citeOrDoc;
      if (docId) {
        docObj = availableDocs.find(d => d.id && String(d.id) === String(docId)) || null;
      }
      if (!docId && docTitle) {
        const cleanTitle = docTitle.trim().toLowerCase();
        const matched = availableDocs.find(d => (d.title || '').trim().toLowerCase() === cleanTitle);
        if (matched) {
          docId = matched.id;
          docObj = matched;
        }
      }
    } else if (citeOrDoc && typeof citeOrDoc === 'object') {
      // Knowledge Base Document Picker object
      docId = citeOrDoc.id;
      docTitle = citeOrDoc.title;
      docObj = citeOrDoc;
    } else if (typeof citeOrDoc === 'string') {
      docTitle = citeOrDoc.trim();
      const cleanCite = docTitle.toLowerCase();

      if (msg && Array.isArray(msg.trace)) {
        for (const t of msg.trace) {
          const docs = t.output_data?.documents || t.documents;
          if (Array.isArray(docs)) {
            const found = docs.find(d =>
              d && (
                (d.source && d.source.toLowerCase().includes(cleanCite)) ||
                (d.title && d.title.toLowerCase().includes(cleanCite))
              )
            );
            if (found) {
              snippet = found.content || found.text || found.snippet || '';
              docId = found.document_id || docId;
              physicalPage = found.physical_page || found.page || null;
              chunkId = found.chunk_id || null;
              break;
            }
          }
        }
      }

      let matched = availableDocs.find(d => d.id && String(d.id).toLowerCase() === cleanCite);
      if (!matched) {
        matched = availableDocs.find(d => (d.title || '').trim().toLowerCase() === cleanCite);
      }
      if (!matched) {
        matched = availableDocs.find(d => {
          const f = (d.file_path || '').split('/').pop() || '';
          return f.toLowerCase() === cleanCite || f.toLowerCase() === cleanCite + '.pdf' || f.toLowerCase() === cleanCite + '.md';
        });
      }
      if (matched) {
        docId = matched.id;
        docTitle = matched.title;
        docObj = matched;
      }
    }

    const resolvedTab = tabMode || (snippet ? 'snippet' : 'chunks');
    setSelectedCitationDoc(docObj);
    setSelectedCitationDocId(docId);
    setSelectedCitationDocTitle(docTitle);
    setSelectedCitationSnippet(snippet);
    setSelectedCitationPage(physicalPage);
    setSelectedCitationChunkId(chunkId);
    setSelectedCitationMeta(citationMeta);
    setSelectedCitationInitialTab(resolvedTab);
    setShowCitationModal(true);
  };

  // Knowledge Base Document Picker Filter State
  const [kbDocFilter, setKbDocFilter] = useState('');
  const [previewingVoiceId, setPreviewingVoiceId] = useState(null);
  const [isLoadingVoiceTts, setIsLoadingVoiceTts] = useState(false);
  const ttsAudioRef = useRef(null);
  const ttsAbortRef = useRef(null);

  const stopAllTtsPlayback = useCallback(() => {
    if (ttsAbortRef.current) {
      try {
        ttsAbortRef.current.abort();
      } catch {
        // ignore
      }
      ttsAbortRef.current = null;
    }
    if (ttsAudioRef.current) {
      try {
        ttsAudioRef.current.pause();
        if (ttsAudioRef.current._blobUrl) {
          URL.revokeObjectURL(ttsAudioRef.current._blobUrl);
        }
      } catch {
        // ignore
      }
      ttsAudioRef.current = null;
    }
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  }, []);

  const speakBrowserFallback = useCallback((text, voiceName, rate, onDone) => {
    if (!('speechSynthesis' in window)) {
      onDone?.();
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = 'vi-VN';
      utterance.rate = rate || 1.0;
      const voices = window.speechSynthesis.getVoices();
      const isFemale = ['Ái Hân', 'Mỹ Duyên', 'Xuân Tiên', 'Mai Anh', 'Trúc Ly'].includes(voiceName);
      const viVoices = voices.filter(v => v.lang.startsWith('vi') || v.lang.includes('VN') || v.lang.includes('vi_VN'));
      if (viVoices.length > 0) {
        const matched = viVoices.find(v => {
          const name = v.name.toLowerCase();
          return isFemale
            ? (name.includes('female') || name.includes('nữ') || name.includes('hoaimy') || name.includes('linh') || name.includes('an'))
            : (name.includes('male') || name.includes('nam') || name.includes('namminh'));
        });
        utterance.voice = matched || viVoices[0];
      }
      utterance.onend = () => onDone?.();
      utterance.onerror = () => onDone?.();
      window.speechSynthesis.speak(utterance);
    } catch {
      onDone?.();
    }
  }, []);

  const handlePreviewVoice = async (voiceItem) => {
    if (previewingVoiceId === voiceItem.id) {
      stopAllTtsPlayback();
      setPreviewingVoiceId(null);
      setIsLoadingVoiceTts(false);
      return;
    }

    stopAllTtsPlayback();
    setSpeakingMsgId(null);
    setPreviewingVoiceId(voiceItem.id);
    setIsLoadingVoiceTts(true);

    const sample = `Xin chào! Tôi là ${voiceItem.name}, trợ lý nông nghiệp thông minh đồng hành cùng bạn.`;
    const controller = new AbortController();
    ttsAbortRef.current = controller;

    try {
      const res = await fetch('/api/v1/speech/synthesize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: sample,
          voice_id: voiceItem.id,
          speed: voiceSettings.rate || 1.0,
          provider: 'cit_voice_studio',
        }),
        signal: controller.signal,
      });

      const contentType = res.headers.get('content-type') || '';
      if (res.ok && contentType.includes('audio/')) {
        const blob = await res.blob();
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio._blobUrl = url;
        ttsAudioRef.current = audio;
        setIsLoadingVoiceTts(false);

        audio.onended = () => {
          URL.revokeObjectURL(url);
          if (ttsAudioRef.current === audio) ttsAudioRef.current = null;
          setPreviewingVoiceId(null);
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          if (ttsAudioRef.current === audio) ttsAudioRef.current = null;
          setPreviewingVoiceId(null);
        };
        await audio.play();
        return;
      }

      // Fallback if CIT Voice Studio is offline
      setIsLoadingVoiceTts(false);
      toast('Máy chủ VieNeu-TTS đang ngoại tuyến, phát tạm bằng giọng trình duyệt.', { icon: 'ℹ️' });
      speakBrowserFallback(sample, voiceItem.id, voiceSettings.rate || 1.0, () => {
        setPreviewingVoiceId(null);
      });
    } catch (e) {
      if (e.name === 'AbortError') return;
      console.warn('Voice preview error:', e);
      setIsLoadingVoiceTts(false);
      speakBrowserFallback(sample, voiceItem.id, voiceSettings.rate || 1.0, () => {
        setPreviewingVoiceId(null);
      });
    }
  };

  const handleReadAloud = async (rawText, id) => {
    if (speakingMsgId === id) {
      stopAllTtsPlayback();
      setSpeakingMsgId(null);
      setIsLoadingVoiceTts(false);
      return;
    }

    stopAllTtsPlayback();
    setPreviewingVoiceId(null);
    const cleanText = rawText.replace(/[#*`_\[\]()]/g, ' ').replace(/\s+/g, ' ').trim();
    if (!cleanText) return;

    const targetVoice = voiceSettings.voice || 'Minh Quân';
    setSpeakingMsgId(id);
    setIsLoadingVoiceTts(true);

    const controller = new AbortController();
    ttsAbortRef.current = controller;

    try {
      const res = await fetch('/api/v1/speech/synthesize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text: cleanText,
          voice_id: targetVoice,
          speed: voiceSettings.rate || 1.0,
          provider: 'cit_voice_studio',
        }),
        signal: controller.signal,
      });

      const contentType = res.headers.get('content-type') || '';
      if (res.ok && contentType.includes('audio/')) {
        const blob = await res.blob();
        if (controller.signal.aborted) return;
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio._blobUrl = url;
        ttsAudioRef.current = audio;
        setIsLoadingVoiceTts(false);

        audio.onended = () => {
          URL.revokeObjectURL(url);
          if (ttsAudioRef.current === audio) ttsAudioRef.current = null;
          setSpeakingMsgId(null);
        };
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          if (ttsAudioRef.current === audio) ttsAudioRef.current = null;
          setSpeakingMsgId(null);
        };
        await audio.play();
        return;
      }

      setIsLoadingVoiceTts(false);
      speakBrowserFallback(cleanText, targetVoice, voiceSettings.rate || 1.0, () => {
        setSpeakingMsgId(null);
      });
    } catch (e) {
      if (e.name === 'AbortError') return;
      setIsLoadingVoiceTts(false);
      speakBrowserFallback(cleanText, targetVoice, voiceSettings.rate || 1.0, () => {
        setSpeakingMsgId(null);
      });
    }
  };
  const [isBuildingTool, setIsBuildingTool] = useState(false);

  const token = getAuthValue('accessToken');
  const authHeaders = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };

  const scrollToBottom = useCallback(() => {
    // Scroll only the message list; scrollIntoView also moves ancestor containers.
    const container = messagesScrollRef.current;
    if (followConversationRef.current) container?.scrollTo({ top: container.scrollHeight, behavior: 'instant' });
  }, []);

  useEffect(() => { scrollToBottom(); }, [messages.length, scrollToBottom]);
  useEffect(() => { scrollToBottom(); }, [scrollTick, scrollToBottom]);

  // Sensor cards and restored tables can change height after the message renders.
  useEffect(() => {
    const content = messagesScrollRef.current?.firstElementChild;
    if (!content) return;
    const observer = new ResizeObserver(scrollToBottom);
    observer.observe(content);
    observer.observe(messagesScrollRef.current);
    return () => observer.disconnect();
  }, [activeMainTab, scrollToBottom]);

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

  const [previewExecContext, setPreviewExecContext] = useState(null);
  const [lastVoiceTranscript, setLastVoiceTranscript] = useState('');

  const fetchContextPreview = useCallback(async (overrideSessionId = null) => {
    try {
      const currentFarmId = getAuthValue('farmId') || '';
      const sid = overrideSessionId ?? activeSessionId ?? '';
      const qs = new URLSearchParams();
      if (currentFarmId) qs.set('farm_id', currentFarmId);
      if (sid) qs.set('session_id', sid);
      const url = `/api/v1/chat/context-preview${qs.toString() ? `?${qs.toString()}` : ''}`;
      const res = await fetch(url, { headers: authHeaders });
      if (res.ok) {
        const json = await res.json();
        if (json?.data) {
          setPreviewExecContext(json.data);
        }
      }
    } catch {
      // Non-blocking UI preview
    }
  }, [activeSessionId]);

  useEffect(() => {
    fetchContextPreview();
  }, [fetchContextPreview]);

  const fetchAvailableTools = useCallback(async () => {
    try {
      const tools = await toolsLoader.load();
      if (tools) {
          const names = new Set(tools.map(tool => tool.name));
          const previous = previousAvailableToolsRef.current;
          if (previous) {
            const removed = [...previous].filter(name => !names.has(name));
            const added = [...names].filter(name => !previous.has(name));
            if (removed.length) toast(`Công cụ không còn khả dụng và đã ẩn khỏi Trợ lý AI: ${removed.join(', ')}`, { duration: 6000 });
            if (added.length) toast.success(`Công cụ đã khả dụng trong Trợ lý AI: ${added.join(', ')}`, { duration: 6000 });
          }
          previousAvailableToolsRef.current = names;
          setAvailableTools(tools);
          setPreviewExecContext(previous => previous ? {
            ...previous,
            tool_context: { ...previous.tool_context, user_usable_count: tools.length, usable_tool_names: [...names] },
          } : previous);
          setSelectedTools(selected => selected.filter(name => names.has(name)));
      }
    } catch (e) { if(e.name!=='AbortError')console.error('Failed to fetch tools', {status:e.status||null}); }
  }, [toolsLoader]);

  useEffect(() => {
    const refresh = () => { if (!document.hidden) fetchAvailableTools(); };
    const onStorage = event => { if (event.key === MCP_TOOLS_CHANGED) refresh(); };
    const timer = window.setInterval(refresh, 5000);
    window.addEventListener(MCP_TOOLS_CHANGED, refresh);
    window.addEventListener('storage', onStorage);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      toolsLoader.cancel();
      window.clearInterval(timer);
      window.removeEventListener(MCP_TOOLS_CHANGED, refresh);
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, [fetchAvailableTools, toolsLoader]);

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
        toast.success('Đã xóa toàn bộ bộ nhớ dài hạn của Trợ lý');
        setSemanticMemories([]);
      } else {
        toast.success('Đã làm mới bộ nhớ đệm thành công');
      }
    } catch (e) {
      toast.error('Không thể xóa bộ nhớ');
    }
  };

  const fetchSemanticMemories = useCallback(async () => {
    setIsLoadingMemories(true);
    try {
      const res = await fetch('/api/v1/memory', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setSemanticMemories(Array.isArray(data) ? data : []);
      }
    } catch (e) {
      console.warn('Could not fetch semantic memories:', e);
    } finally {
      setIsLoadingMemories(false);
    }
  }, []);

  const handleStartEditMemory = (mem) => {
    setEditingMemoryId(mem.id);
    setEditSubject(mem.subject || '');
    setEditContent(mem.content || '');
  };

  const handleCancelEditMemory = () => {
    setEditingMemoryId(null);
    setEditSubject('');
    setEditContent('');
  };

  const handleSaveEditMemory = async (memId) => {
    if (!editContent.trim()) {
      toast.error('Nội dung sự thật không được để trống');
      return;
    }
    try {
      const res = await fetch(`/api/v1/memory/${memId}`, {
        method: 'PUT',
        headers: { ...authHeaders, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          subject: editSubject.trim() || undefined,
          content: editContent.trim(),
        }),
      });
      if (res.ok) {
        toast.success('Đã cập nhật sự thật thành công');
        setEditingMemoryId(null);
        fetchSemanticMemories();
      } else {
        toast.error('Cập nhật thất bại');
      }
    } catch (e) {
      toast.error('Lỗi kết nối khi cập nhật sự thật');
    }
  };

  const handleDeleteMemory = async (memId) => {
    if (!window.confirm('Bạn có chắc muốn xóa sự thật này khỏi trí nhớ Agent?')) return;
    try {
      const res = await fetch(`/api/v1/memory/${memId}`, {
        method: 'DELETE',
        headers: authHeaders,
      });
      if (res.ok) {
        toast.success('Đã xóa sự thật khỏi bộ nhớ');
        setSemanticMemories(prev => prev.filter(m => m.id !== memId));
      } else {
        toast.error('Xóa sự thật thất bại');
      }
    } catch (e) {
      toast.error('Lỗi khi xóa sự thật');
    }
  };

  const handleCreateMemory = async (e) => {
    e?.preventDefault();
    if (!newSubject.trim() || !newContent.trim()) {
      toast.error('Vui lòng nhập đầy đủ Chủ đề và Nội dung sự thật');
      return;
    }
    try {
      const res = await fetch('/api/v1/memory', {
        method: 'POST',
        headers: { ...authHeaders, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          subject: newSubject.trim(),
          content: newContent.trim(),
          memory_type: 'farm_fact',
          confidence: 1.0,
        }),
      });
      if (res.ok) {
        toast.success('Đã thêm sự thật vào bộ nhớ Agent');
        setNewSubject('');
        setNewContent('');
        setIsAddingMemory(false);
        fetchSemanticMemories();
      } else {
        toast.error('Thêm thất bại');
      }
    } catch (e) {
      toast.error('Lỗi kết nối khi thêm sự thật');
    }
  };

  useEffect(() => {
    if (showAssistantSettings) {
      fetchSemanticMemories();
    }
  }, [showAssistantSettings, fetchSemanticMemories]);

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

  const loadSession = useCallback(async (sessionId, {restore=false}={}) => {
    flushWorkspace();
    if(!restore){
      const draft=draftFor(workspaceScope,sessionId);
      setInput(draft.input||'');setSelectedTools(draft.selectedTools||[]);setSelectedDocIds(draft.selectedDocIds||[]);
      setRecoveryNotice('');
      setUnverifiedPreviousTurn(false);
    }
    setHistoryLoading(true);
    followConversationRef.current = true;
    setActiveArtifact(null);
    setViewedArtifactIds(new Set());
    setDismissedArtifactIds(new Set());
    setShowArtifactMenu(false);
    lastAutoOpenedArtifactIdRef.current = null;
    const ownerView={sessionId};viewIdentity.current = ownerView;
    activeSessionRef.current = sessionId;
    setActiveSessionId(sessionId);
    try {
      const currentToken=getAuthSession()?.accessToken;
      const res = await fetch(`/api/v1/chat/sessions/${encodeURIComponent(sessionId)}`, { headers: {...authHeaders,Authorization:`Bearer ${currentToken}`} });
      if (res.ok) {
        const data = await res.json();
        if (viewIdentity.current !== ownerView || activeSessionRef.current !== sessionId) return;
        const session = data.data;
        if (session.messages && session.messages.length > 0) {
          const cleaned = session.messages
            .filter(m => m.role === 'user' || m.role === 'assistant')
            .map(m => {
              if (m.role === 'assistant') {
<<<<<<< HEAD
                const {
                  content,
                  trace,
                  citations: parsedCitations,
                  telemetrySelector,
                  executionContext: parsedExecCtx,
                } = extractTraceFromContent(m.content);
                const rawTrace = m.trace_data || trace;
                const actualTrace = Array.isArray(rawTrace)
                  ? reconcileTraceSnapshot([], rawTrace)
                  : [];
=======
                const { content, trace, citations: parsedCitations, telemetrySelector } = extractTraceFromContent(m.content);
                const actualTrace = m.trace_data || trace;
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                const hasCentralizedCitations =
                  (m.metrics && Array.isArray(m.metrics.citations)) ||
                  Array.isArray(parsedCitations) ||
                  (Array.isArray(m.citations) && m.citations.length > 0);
                const verifiedCitations = hasCentralizedCitations
                  ? (Array.isArray(m.citations) && m.citations.length > 0
                    ? m.citations
                    : (m.metrics?.citations ?? parsedCitations ?? []))
                  : extractLegacyVerifiedCitations(actualTrace);
                return {
                  id: m.id,
                  role: m.role,
                  content,
                  agent: 'farm_agent',
                  trace: actualTrace,
                  telemetrySelector,
                  citations: verifiedCitations,
                  metrics: m.metrics,
                  executionContext: m.metrics?.execution_context || parsedExecCtx || null,
                };
              }
              return { role: m.role, content: m.content || '' };
            })
            .filter(m => m.content.length > 0);
          setMessages(cleaned.length > 0 ? cleaned : [WELCOME_MESSAGE]);
        } else {
          setMessages([WELCOME_MESSAGE]);
        }
      } else if(viewIdentity.current===ownerView){
        setWorkspaceWarning('Chưa tải được lịch sử hội thoại. Bản nháp được giữ; bạn có thể tải lại lịch sử khi kết nối ổn định.');
      }
    } catch (e) {if(viewIdentity.current===ownerView)setWorkspaceWarning('Mất kết nối khi tải lịch sử. Bản nháp được giữ; không tự gửi lại yêu cầu.');}
    finally{if(viewIdentity.current===ownerView)setHistoryLoading(false);}
  }, [workspaceScope,flushWorkspace]);

  const restoredSessionLoaded=useRef(false);
  useEffect(()=>{
    if(restoredSessionLoaded.current)return;
    restoredSessionLoaded.current=true;
    if(restoredWorkspace?.sessionId)loadSession(restoredWorkspace.sessionId,{restore:true});
  },[loadSession,restoredWorkspace]);

  const [creatingSession, setCreatingSession] = useState(false);
  const creatingSessionRef = useRef(false);
  const createNewSession = useCallback(async () => {
    if (creatingSessionRef.current) return;
    creatingSessionRef.current = true;
    setCreatingSession(true);
    try {
      const res = await fetch('/api/v1/chat/sessions', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ title: 'Cuộc trò chuyện mới' }),
      });
      if (res.ok) {
        const data = await res.json();
        viewIdentity.current = {sessionId:data.data.id};
        activeSessionRef.current = data.data.id;
        flushWorkspace();setInput('');setSelectedTools([]);setSelectedDocIds([]);setRecoveryNotice('');setUnverifiedPreviousTurn(false);
        setActiveSessionId(data.data.id);
        setActiveArtifact(null);
        setViewedArtifactIds(new Set());
        setDismissedArtifactIds(new Set());
        setShowArtifactMenu(false);
        lastAutoOpenedArtifactIdRef.current = null;
        setMessages([WELCOME_MESSAGE]);
        await fetchSessions();
        toast.success("Đã mở cuộc trò chuyện mới!");
      } else { toast.error("Không thể tạo phiên hội thoại mới."); }
    } catch (e) {
      toast.error("Không thể tạo phiên hội thoại mới.");
    } finally {
      creatingSessionRef.current = false;
      setCreatingSession(false);
    }
  }, [fetchSessions,flushWorkspace]);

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

  const toggleToolSelection = useCallback((toolName) => {
    setSelectedTools((prev) =>
      prev.includes(toolName) ? prev.filter((t) => t !== toolName) : [...prev, toolName]
    );
  }, []);

  const clearPinnedTools = useCallback(() => {
    setSelectedTools([]);
  }, []);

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
      const cleanSpeech = speechTranscript.trim();
      setInput(prev => (prev ? `${prev} ${cleanSpeech}` : cleanSpeech));
      setLastVoiceTranscript(cleanSpeech);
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
      const revision=++imageRevision.current;
      setImageHydratedKey(currentImageKey);
      setImageFile(file);
      const reader = new FileReader();
      reader.onloadend = () => {
        if(revision===imageRevision.current)setImageBase64(reader.result);
      };
      reader.readAsDataURL(file);
    }
  };

  const removeImage = () => {
    imageRevision.current++;setImageHydratedKey(currentImageKey);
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
      const token = getAuthValue('accessToken');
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
      const token = getAuthValue('accessToken');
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
    let streamRequestId = null;
    const textToSend = typeof overrideInput === 'string' ? overrideInput : input;
    if (!textToSend.trim() && !imageBase64 && !isStreaming) return;
    if (isStreaming || historyLoading || creatingSessionRef.current || sendInFlight.current) return;
    sendInFlight.current = true;
    setUnverifiedPreviousTurn(false);setRecoveryNotice('');
    followConversationRef.current = true;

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

    const capturedVoice = typeof overrideInput === 'string' ? '' : lastVoiceTranscript;
    setInput('');
    setLastVoiceTranscript('');
    setImageFile(null);
    setImageBase64(null);
    setIsTyping(true);
    setIsStreaming(true);
    setToolStatus('Đang gửi yêu cầu…');
    setCurrentPhase(1);

    // Accumulated reasoning phases for real-time display
    const reasoningSteps = [{ text: 'Đang gửi yêu cầu…', phase: 1, ts: Date.now(), status: 'active' }];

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
      if (!token) { clearAuthSession(); return; }

      const activeFarmId = getAuthValue('farmId');
      const resolvedModality = capturedVoice
        ? (imageBase64 ? 'multimodal' : 'voice')
        : (imageBase64 ? 'image' : 'text');
      const turnRequestId = crypto.randomUUID();
      activeTurnRef.current = turnRequestId;
      streamRequestId = turnRequestId;
      const turnClientId = `turn_${turnRequestId}`;
      const payload = {
        message: userMsg.content,
        content: userMsg.content,
        session_id: sessionId,
        request_id: turnRequestId,
        farm_id: activeFarmId || undefined,
        // Device inheritance is resolved from verified backend session metadata.
        selected_doc_ids: Array.isArray(selectedDocIds) && selectedDocIds.length > 0 ? selectedDocIds : undefined,
        selected_tools: Array.isArray(toolsToSend) && toolsToSend.length > 0 ? toolsToSend : undefined,
        image_data: imageBase64,
        input_modality: resolvedModality,
        voice_transcript: capturedVoice || undefined,
        stt_provider: capturedVoice ? 'web_speech_api' : undefined,
      };

      const response = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify(payload),
      });

      if (response.status === 401) {
        // Thử tự động làm mới token trước khi đăng xuất
        const refreshToken = getAuthSession()?.refreshToken;
        if (refreshToken) {
          try {
            const refreshRes = await fetch('/api/v1/auth/refresh', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ refresh_token: refreshToken }),
            });
            if (refreshRes.ok) {
              const refreshData = await refreshRes.json();
              if (!updateSessionTokens(refreshData.data, refreshToken)) throw new Error('Login session expired');
              // Gửi lại request ban đầu với token mới
              sendInFlight.current = false;
              return await handleSend(overrideInput, overrideTools);
            }
            if (![401,403].includes(refreshRes.status) && getAuthSession()) throw new Error('AUTH_REFRESH_SERVICE_UNAVAILABLE');
            if ([401,403].includes(refreshRes.status)) clearAuthSession();
          } catch (error) {
            if (getAuthSession()) throw new Error('Chưa làm mới được phiên do dịch vụ/mạng. Hội thoại được giữ; không tự gửi lại thao tác.');
          }
        }
        clearAuthSession();
        return;
      }
      if (!response.ok) throw new Error('Network response was not ok');

      const reader = response.body.getReader();
      readerRef.current = reader;
      const decoder = new TextDecoder('utf-8');
      let rawAccumulator = '';
      let sseVerifiedCitations = null;
      let sseSanitizedContent = null;
<<<<<<< HEAD
      let sseExecutionContext = null;
      let streamedTurnTrace = [];
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
      let assistantAdded = false;
      let serverAssistantId = null;
      let sseBuffer = '';

      const updateCurrentAssistantTurn = (patchFn) => {
        setMessages((prev) => {
          if (activeSessionRef.current !== sessionId) return prev;
          const idx = prev.findIndex((m) => m.clientTurnId === turnClientId);
          if (idx === -1) {
            const initial = patchFn({
              clientTurnId: turnClientId,
              id: serverAssistantId,
              requestId: turnRequestId,
              role: 'assistant',
              content: '',
              agent: 'farm_agent',
              trace: streamedTurnTrace,
              citations: [],
              executionContext: sseExecutionContext,
              reasoningSteps: [...reasoningSteps],
              isProcessing: true,
            });
            return [...prev, initial];
          }
          const next = [...prev];
          next[idx] = patchFn(next[idx]);
          return next;
        });
        assistantAdded = true;
      };

      let sawDoneMarker = false;
      let sawPendingInteraction = false;
      let streamFailure = null;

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
          if (!eventBlock.trim() || sawDoneMarker) continue;

          // Extract data: from SSE block (may have event: line before data:)
          let dataStr = '';
          for (const eLine of eventBlock.split('\n')) {
            const trimmed = eLine.trim();
            if (trimmed.startsWith('data:')) {
              dataStr = trimmed.startsWith('data: ') ? trimmed.substring(6) : trimmed.substring(5);
            }
          }

          if (!dataStr) continue;
          if (dataStr === '[DONE]') {
            sawDoneMarker = true;
            continue;
          }

          try {
            const data = JSON.parse(dataStr);
            if (data.assistant_message_id) serverAssistantId = data.assistant_message_id;
            if (activeSessionRef.current !== sessionId) continue;
            const evReqId =
              data.request_id ||
              data.turn_id ||
              data.trace_event?.request_id ||
              data.tool_event?.request_id ||
              null;
            if (evReqId && evReqId !== turnRequestId) {
              continue;
            }
            if (data.error) {
              toast.error(data.error, { duration: 8000 });
              streamFailure = data;
              streamedTurnTrace = upsertTraceEvent(streamedTurnTrace, {
                event_id: `${turnRequestId}:stream-error`, request_id: turnRequestId,
                phase: 'response', status: 'error', stop_reason: data.error_code || 'STREAM_FAILED',
              }, turnRequestId);
              updateCurrentAssistantTurn(curr => ({...curr, content:data.error,
                trace:streamedTurnTrace, isProcessing:false, terminalStopReason:data.error_code || 'STREAM_FAILED'}));
              setIsTyping(false);
              continue;
            }
            if (Array.isArray(data.citations)) {
              sseVerifiedCitations = data.citations;
            }
            if (typeof data.sanitized_content === 'string') {
              sseSanitizedContent = data.sanitized_content;
            }
<<<<<<< HEAD
            if (data.execution_context && typeof data.execution_context === 'object') {
              sseExecutionContext = data.execution_context;
              setPreviewExecContext(data.execution_context);
              if (assistantAdded) {
                updateCurrentAssistantTurn((curr) => ({
                  ...curr,
                  executionContext: data.execution_context,
                }));
=======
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
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
              }
            }
            if (data.trace_event && typeof data.trace_event === 'object') {
              streamedTurnTrace = upsertTraceEvent(streamedTurnTrace, data.trace_event, turnRequestId);
              if (assistantAdded) {
                updateCurrentAssistantTurn((curr) => ({
                  ...curr,
                  trace: streamedTurnTrace,
                  executionContext: sseExecutionContext || curr.executionContext,
                  reasoningSteps: [...reasoningSteps],
                  isProcessing: true,
                }));
              }
            }
            if (data.tool_event && typeof data.tool_event === 'object') {
              streamedTurnTrace = upsertTraceEvent(streamedTurnTrace, data.tool_event, turnRequestId);
              updateCurrentAssistantTurn((curr) => ({
                ...curr,
                trace: streamedTurnTrace,
                executionContext: sseExecutionContext || curr.executionContext,
                reasoningSteps: [...reasoningSteps],
                isProcessing: true,
              }));
            }
            if (data.interaction) {
              const item = bindInteraction(data.interaction, { session_id: sessionId, request_id: turnRequestId,
                assistant_message_id: data.assistant_message_id });
              if (item.session_id === sessionId && (item.request_id || item.turn_id) === turnRequestId) {
                sawPendingInteraction = true;
                updateCurrentAssistantTurn(current => ({ ...current, id: data.assistant_message_id || current.id }));
                setChatInteractions(previous => mergeInteraction(previous, item));
              }
            }
            if (data.progress && typeof data.progress.label === 'string') {
              setToolStatus(data.progress.label);
              if (typeof data.progress.phase === 'string') setCurrentPhase(data.progress.phase);
            }
            if (data.debug) console.debug('[Chat operation]', publicDebug(data.debug));
            if (data.content) {
              // Cards come exclusively from structured backend control events.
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

<<<<<<< HEAD
              updateCurrentAssistantTurn((curr) => ({
                ...curr,
                content: displayContent || curr.content || '',
                trace: streamedTurnTrace,
                executionContext: sseExecutionContext || curr.executionContext,
                reasoningSteps: [...reasoningSteps],
                isProcessing: true,
              }));
=======
              if (!assistantAdded) {
                assistantAdded = true;
                setMessages(prev => [...prev, {
                  role: 'assistant',
                  content: displayContent || '',
                  agent: 'farm_agent',
                  citations: [],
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
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

              if (displayContent) {
                setIsTyping(false);
                setToolStatus('');
              }
              setScrollTick(t => t + 1);
            }
          } catch (e) {
            console.warn('[SSE Parse Error]', { name: e.name });
          }
        }
      }
      readerRef.current = null;

      // Extract final trace and centralized verified citations (preferring structured SSE fields)
      const {
        content: parsedContent,
        trace: finalTrace,
        citations: inlineStreamedCitations,
<<<<<<< HEAD
        telemetrySelector: finalSelector,
        executionContext: inlineExecCtx,
      } = extractTraceFromContent(rawAccumulator);
      const finalContent =
        sseSanitizedContent !== null ? sseSanitizedContent : parsedContent;
      const reconciledTurnTrace = reconcileTraceSnapshot(
        streamedTurnTrace,
        finalTrace,
        turnRequestId
      );
=======
        telemetrySelector: finalSelector
      } = extractTraceFromContent(rawAccumulator);
      const finalContent =
        sseSanitizedContent !== null ? sseSanitizedContent : parsedContent;
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
      const verifiedCitations = Array.isArray(sseVerifiedCitations)
        ? sseVerifiedCitations
        : Array.isArray(inlineStreamedCitations)
          ? inlineStreamedCitations
<<<<<<< HEAD
          : extractLegacyVerifiedCitations(reconciledTurnTrace);

      const hasValidContent = Boolean(finalContent && finalContent.trim().length > 0);

      // Text may describe a timeout or a block; it is not proof of success.
      const responsePhase = [...reconciledTurnTrace].reverse().find(it => it?.phase === 'response');
      const responseSucceeded = responsePhase?.status === 'success' || responsePhase?.stop_reason === 'ANSWER';
      reasoningSteps.forEach(s => { if (s.status === 'active') s.status = responseSucceeded ? 'done' : 'ended'; });
      if (!hasValidContent) reasoningSteps.push({ text: 'Không có phản hồi cuối cùng từ mô hình', phase: 4, ts: Date.now(), status: 'error' });
=======
          : extractLegacyVerifiedCitations(finalTrace);

      const hasValidContent = Boolean(finalContent && finalContent.trim().length > 0);

      // Finalize: mark all steps done, add completion step
      reasoningSteps.forEach(s => { if (s.status === 'active') s.status = 'done'; });
      if (hasValidContent) {
        reasoningSteps.push({ text: 'Hoàn thành phản hồi', phase: 4, ts: Date.now(), status: 'done' });
      } else {
        reasoningSteps.push({ text: 'Không có phản hồi cuối cùng từ mô hình', phase: 4, ts: Date.now(), status: 'error' });
      }
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

      if (assistantAdded || hasValidContent || reconciledTurnTrace.length > 0) {
        const terminalPhase = [...reconciledTurnTrace].reverse().find((it) => it?.phase === 'response');
        const terminalStopReason = terminalPhase?.stop_reason || (sawPendingInteraction ? 'WAITING_USER' : 'COMPLETED');
        updateCurrentAssistantTurn((curr) => {
          const fallbackContent = streamFailure ? streamFailure.error : hasValidContent
            ? finalContent
            : (curr.content && curr.content.trim().length > 0
              ? curr.content
              : '⚠️ Mô hình đã hoàn tất tra cứu nhưng không tạo được nội dung trả lời cuối cùng. Vui lòng thử lại.');
          return {
            ...curr,
            content: fallbackContent,
<<<<<<< HEAD
            trace: reconciledTurnTrace.length > 0 ? reconciledTurnTrace : curr.trace,
            telemetrySelector: finalSelector || curr.telemetrySelector,
            executionContext: sseExecutionContext || inlineExecCtx || curr.executionContext || null,
=======
            trace: finalTrace || newMsgs[lastIdx].trace,
            telemetrySelector: finalSelector || newMsgs[lastIdx].telemetrySelector,
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
            citations: verifiedCitations,
            reasoningSteps: [...reasoningSteps],
            isProcessing: false,
            isFinalized: !sawPendingInteraction && terminalStopReason !== 'WAITING_USER',
            terminalStopReason,
          };
        });
      }
      fetchSessions();
      if (activeSessionRef.current === sessionId) fetchContextPreview(sessionId);
    } catch (error) {
      if (activeSessionRef.current === sessionId) setMessages(prev => [...prev, { role: 'assistant', content: '❌ Xin lỗi, kết nối tới Farm Agent thất bại.', agent: 'system' }]);
    } finally {
      if (streamRequestId && activeTurnRef.current !== streamRequestId) return;
      sendInFlight.current = false;
      setIsStreaming(false);
      setIsTyping(false);
      setToolStatus('');
    }
  };

  const providerColor = llmStatus.provider === 'azure' ? 'text-primary' : 'text-amber-500';
  const providerLabel = llmStatus.provider === 'azure' ? `Azure (${llmStatus.model})` : `Ollama (${llmStatus.model})`;

  return (
    <div className="flex flex-1 min-h-0 overflow-hidden w-full max-w-[1600px] mx-auto bg-background">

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
                disabled={creatingSession}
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
      <div data-conversation-focus={focusActive} className={cn("chat-focus-shell flex-1 flex flex-col min-w-0 min-h-0 relative bg-background", focusActive && "is-conversation-focused")}>

        {/* Navigation Tab Header */}
        <div className="chat-page-toolbar h-14 shrink-0 border-b border-border/50 flex items-center pl-4 pr-14 bg-background/90 backdrop-blur-md sticky top-0 z-20 relative" aria-label="Thanh tiêu đề trang chat">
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

          <span className="chat-focus-title text-sm font-semibold text-foreground">Hội thoại</span>
          {isVoiceModalOpen && voiceMinimized && focusActive && <div className="chat-live-compact flex items-center gap-1 ml-auto mr-2 text-xs text-emerald-600">
            <button type="button" onClick={() => setVoiceMinimized(false)} aria-label="Mở Live Voice đang hoạt động" className="inline-flex items-center gap-1 min-h-10 rounded-lg px-2 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary">
              <Radio size={14} /><span role="status">Live Voice{voiceConnectionStatus === 'connected' ? ' đang hoạt động' : voiceConnectionStatus === 'connecting' ? ' đang kết nối' : ' đang mở'}</span>
            </button>
            <button type="button" aria-label="Dừng Live Voice" title="Dừng Live Voice" onClick={() => setIsVoiceModalOpen(false)} className="min-h-10 min-w-10 inline-flex items-center justify-center rounded-lg border border-border focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"><Square size={14} /></button>
          </div>}
          {activeMainTab === 'chat' && <button type="button" onClick={toggleConversationFocus}
            aria-label={focusActive ? 'Hiện thanh công cụ' : 'Tập trung hội thoại'} aria-pressed={focusActive}
            title={focusActive ? 'Hiện thanh công cụ' : 'Tập trung hội thoại'}
            className="chat-focus-toggle absolute right-2 top-1/2 -translate-y-1/2 min-h-10 min-w-10 inline-flex items-center justify-center rounded-lg border border-border/60 bg-background text-muted-foreground hover:text-primary hover:bg-primary/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
            {focusActive ? <Minimize2 size={18} /> : <Maximize2 size={18} />}
          </button>}
          {/* Navigation Tabs Centered */}
          <div data-focus-region="navigation" className="chat-focus-navigation flex-1 flex justify-center items-center w-full">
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

          {/* Real-Time Live Voice Mode & Artifact Panel Toggle + Dismiss Menu */}
          <div className="chat-focus-actions flex items-center gap-2 z-20">
            {allConversationArtifacts.length > 0 && activeMainTab === 'chat' && (
              <div ref={artifactMenuRef} className="relative flex items-center">
                {visibleArtifacts.length > 0 ? (
                  <div
                    className={cn(
                      "inline-flex items-center rounded-xl border text-xs font-semibold transition-colors",
                      activeArtifact
                        ? "bg-primary/15 border-primary/40 text-primary shadow-2xs"
                        : "bg-slate-100 dark:bg-slate-800 border-border/60 text-muted-foreground hover:text-foreground"
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        if (activeArtifact) {
                          setActiveArtifact(null);
                        } else {
                          handleOpenArtifact(visibleArtifacts[visibleArtifacts.length - 1]);
                        }
                      }}
                      title="Đóng / Mở bảng dữ liệu ở Panel bên phải"
                      className="flex items-center gap-1.5 pl-3 pr-2 py-1.5 cursor-pointer"
                    >
                      <Layers size={14} className="text-primary" />
                      <span className="hidden md:inline">Artifacts</span>
                      <span className="px-1.5 py-0.2 rounded-full bg-primary text-white text-[10px] font-bold">
                        {visibleArtifacts.length}
                      </span>
                    </button>
                    <button
                      type="button"
                      aria-expanded={showArtifactMenu}
                      onClick={() => setShowArtifactMenu((prev) => !prev)}
                      title="Quản lý và đóng bớt các bảng đã xem"
                      className="px-2 py-1.5 border-l border-border/50 hover:bg-black/5 dark:hover:bg-white/5 rounded-r-xl cursor-pointer flex items-center"
                    >
                      <ChevronDown size={13} />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setShowArtifactMenu((prev) => !prev)}
                    title="Các bảng dữ liệu đã được đóng bớt — bấm để xem lại hoặc khôi phục"
                    className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-border/60 bg-slate-100/70 dark:bg-slate-800/70 text-muted-foreground hover:text-foreground text-xs font-medium cursor-pointer"
                  >
                    <Layers size={13} />
                    <span className="hidden md:inline">Đã ẩn {dismissedArtifactIds.size} bảng</span>
                    <ChevronDown size={12} />
                  </button>
                )}

                {showArtifactMenu && (
                  <div className="absolute right-0 top-full mt-2 w-80 rounded-xl border border-border bg-white dark:bg-slate-900 shadow-xl p-2.5 z-50 space-y-2 text-xs">
                    <div className="flex items-center justify-between pb-1.5 border-b border-border/50">
                      <span className="font-semibold text-foreground">
                        Bảng dữ liệu trong phiên ({visibleArtifacts.length}/{allConversationArtifacts.length})
                      </span>
                      <button
                        type="button"
                        onClick={() => setShowArtifactMenu(false)}
                        className="text-muted-foreground hover:text-foreground p-0.5 cursor-pointer"
                      >
                        <X size={13} />
                      </button>
                    </div>

                    {visibleArtifacts.length > 0 ? (
                      <div className="max-h-52 overflow-y-auto space-y-1 custom-scrollbar">
                        {visibleArtifacts.map((art, idx) => {
                          const isViewed = viewedArtifactIds.has(art.id);
                          const isCurrent = activeArtifact?.id === art.id;
                          return (
                            <div
                              key={art.id}
                              className={cn(
                                "flex items-center justify-between gap-2 px-2 py-1.5 rounded-lg border transition-colors",
                                isCurrent
                                  ? "bg-primary/10 border-primary/30 text-foreground"
                                  : "border-transparent hover:bg-slate-100 dark:hover:bg-slate-800"
                              )}
                            >
                              <button
                                type="button"
                                onClick={() => handleOpenArtifact(art)}
                                className="flex-1 min-w-0 text-left cursor-pointer"
                              >
                                <div className="font-medium text-foreground truncate">
                                  #{idx + 1}. {art.title}
                                </div>
                                <div className="text-[10px] text-muted-foreground flex items-center gap-2">
                                  <span>{art.rowCount} dòng</span>
                                  <span>{isViewed ? 'Đã xem' : 'Chưa xem'}</span>
                                </div>
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDismissArtifact(art.id)}
                                title="Đóng / bỏ bảng này khỏi danh sách"
                                className="p-1 rounded hover:bg-rose-500/15 text-muted-foreground hover:text-rose-500 cursor-pointer shrink-0"
                              >
                                <X size={13} />
                              </button>
                            </div>
                          );
                        })}
                      </div>
                    ) : (
                      <div className="py-2 text-center text-muted-foreground text-[11px]">
                        Tất cả bảng dữ liệu trong phiên đã được đóng gọn.
                      </div>
                    )}

                    <div className="pt-1.5 border-t border-border/50 flex flex-wrap items-center justify-between gap-1.5">
                      {viewedVisibleArtifacts.length > 0 && (
                        <button
                          type="button"
                          onClick={handleDismissViewedArtifacts}
                          className="px-2.5 py-1 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 text-amber-700 dark:text-amber-300 border border-amber-500/30 font-semibold text-[11px] cursor-pointer transition-colors"
                        >
                          Đóng bảng đã xem ({viewedVisibleArtifacts.length})
                        </button>
                      )}

                      {visibleArtifacts.length > 0 && (
                        <button
                          type="button"
                          onClick={handleDismissAllArtifacts}
                          className="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-rose-500/15 hover:text-rose-600 dark:hover:text-rose-400 border border-border/60 font-medium text-[11px] cursor-pointer transition-colors"
                        >
                          Đóng tất cả ({visibleArtifacts.length})
                        </button>
                      )}

                      {dismissedArtifactIds.size > 0 && (
                        <button
                          type="button"
                          onClick={handleRestoreArtifacts}
                          className="px-2.5 py-1 rounded-lg bg-primary/10 hover:bg-primary/20 text-primary border border-primary/30 font-medium text-[11px] cursor-pointer transition-colors"
                        >
                          Khôi phục ({dismissedArtifactIds.size})
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
            <button
              onClick={() => { setVoiceMinimized(false); setIsVoiceModalOpen(true); }}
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
          <div className="flex-1 flex min-h-0 overflow-hidden relative">
            <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden relative">

              {/* Messages Scroll Area */}
              <div ref={messagesScrollRef} data-chat-messages onScroll={event => {
                const container = event.currentTarget;
                followConversationRef.current = container.scrollHeight - container.clientHeight - container.scrollTop < 32;
              }} className="flex-1 min-h-0 overflow-y-auto overscroll-contain w-full scroll-smooth custom-scrollbar p-4">
                <div className="max-w-4xl mx-auto w-full flex flex-col gap-6 pt-2">
                  <AnimatePresence>
                    {messages.map((msg, i) => {
                      if ((!msg.content || msg.content.trim().length === 0) && !(msg.reasoningSteps && msg.reasoningSteps.length > 0) && !messageInteractions(msg, chatInteractions, activeSessionId).length) return null;
                      const isUser = msg.role === 'user';

                      return (
                        <motion.div
                          key={msg.clientTurnId || msg.id || i}
                          data-chat-message-id={msg.id || msg.clientTurnId}
                          initial={{ opacity: 0, y: 10 }}
                          animate={{ opacity: 1, y: 0 }}
                          className={cn(
                            "flex gap-2 sm:gap-4 p-3 sm:p-5 w-full max-w-full sm:max-w-[90%] rounded-[24px] shadow-sm",
                            !isUser && 'chat-assistant-message',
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

                            {!isUser && <ProcessingProgress message={msg} />}

<<<<<<< HEAD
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

                            {/* Modern AgriTech Sensor Telemetry Cards (Loading, Live, Stale, Empty & Error States) */}
                            {!isUser && (() => {
                              if (isSensorQueryInProgress(msg)) {
                                return <SensorTelemetryLedger isLoading={true} />;
                              }
                              if (msg.isProcessing) return null;
                              const sensorLedger = extractSensorLedger(msg);
                              if (sensorLedger) {
                                return <SensorTelemetryLedger ledger={sensorLedger} />;
                              }
                              const sensorQueryErr = extractSensorQueryError(msg);
                              if (sensorQueryErr) {
                                const baseQuery = findPrecedingUserPrompt(i);
                                return (
                                  <SensorTelemetryLedger
                                    error={sensorQueryErr}
                                    onRetry={
                                      !isStreaming && baseQuery
                                        ? () => handleSend(baseQuery, null, true)
                                        : null
                                    }
                                  />
                                );
                              }
                              return null;
                            })()}

                            {msg.content && msg.content.trim().length > 0 && (() => {
                              const hasSensorLedger = !isUser && !msg.isProcessing && Boolean(extractSensorLedger(msg));
                              const hasSensorErrorCard = !isUser && !msg.isProcessing && Boolean(extractSensorQueryError(msg));
                              const isDeterministicSensorDump =
                                (hasSensorLedger && /^###\s*(?:📊\s*)?Kết quả truy vấn:/m.test(msg.content.trim())) ||
                                (hasSensorErrorCard && /^❌\s*\*\*Không thể truy xuất dữ liệu cảm biến/m.test(msg.content.trim()));
                              return (
                                <div className="space-y-2">
                                  {!isDeterministicSensorDump && (
                                    !isUser && !msg.isProcessing ? (() => {
                                      const blocks = irrigationBlocks(msg);
                                      if (blocks) return blocks.map((block, blockIndex) => block.type === 'irrigation_analysis'
                                        ? <IrrigationAnalysisCard key={`irrigation-${blockIndex}`} data={block.data} />
                                        : <div key={`text-${blockIndex}`} className="prose prose-sm dark:prose-invert max-w-none break-words chat-markdown"><MarkdownRenderer citations={msg.citations}>{block.content}</MarkdownRenderer></div>);
                                      const { segments } = extractTableArtifactsFromMarkdown(msg.content, i);
                                      return segments.map((seg, segIdx) => {
                                        if (seg.type === 'artifact') {
                                          return (
                                            <ArtifactPreviewCard
                                              key={seg.artifact.id || segIdx}
                                              artifact={seg.artifact}
                                              isActive={activeArtifact?.id === seg.artifact.id}
                                              onOpen={(art) => handleOpenArtifact(art)}
                                            />
                                          );
                                        }
                                        return (
                                          <div
                                            key={segIdx}
                                            className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown"
                                          >
                                            <MarkdownRenderer
                                              citations={msg.citations}
                                              onCitationClick={(citeObj) =>
                                                setActiveCitationTarget({
                                                  msgKey: msg.id || i,
                                                  index: citeObj.citation_index,
                                                  ts: Date.now(),
                                                })
                                              }
                                            >
                                              {seg.content}
                                            </MarkdownRenderer>
                                          </div>
                                        );
                                      });
                                    })() : (
                                      <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                                        <MarkdownRenderer
                                          citations={!isUser ? msg.citations : null}
=======
                          {/* Modern AgriTech Sensor Telemetry Cards (Loading, Live, Stale, Empty & Error States) */}
                          {!isUser && (() => {
                            if (isSensorQueryInProgress(msg)) {
                              return <SensorTelemetryLedger isLoading={true} />;
                            }
                            if (msg.isProcessing) return null;
                            const sensorLedger = extractSensorLedger(msg);
                            if (sensorLedger) {
                              return <SensorTelemetryLedger ledger={sensorLedger} />;
                            }
                            const sensorQueryErr = extractSensorQueryError(msg);
                            if (sensorQueryErr) {
                              const baseQuery = findPrecedingUserPrompt(i);
                              return (
                                <SensorTelemetryLedger
                                  error={sensorQueryErr}
                                  onRetry={
                                    !isStreaming && baseQuery
                                      ? () => handleSend(baseQuery, null, true)
                                      : null
                                  }
                                />
                              );
                            }
                            return null;
                          })()}

                          {msg.content && msg.content.trim().length > 0 && (() => {
                            const hasSensorLedger = !isUser && !msg.isProcessing && Boolean(extractSensorLedger(msg));
                            const hasSensorErrorCard = !isUser && !msg.isProcessing && Boolean(extractSensorQueryError(msg));
                            const isDeterministicSensorDump =
                              (hasSensorLedger && /^###\s*(?:📊\s*)?Kết quả truy vấn:/m.test(msg.content.trim())) ||
                              (hasSensorErrorCard && /^❌\s*\*\*Không thể truy xuất dữ liệu cảm biến/m.test(msg.content.trim()));
                            return (
                            <div className="space-y-2">
                              {!isDeterministicSensorDump && (
                                !isUser && !msg.isProcessing ? (() => {
                                  const { segments } = extractTableArtifactsFromMarkdown(msg.content, i);
                                  return segments.map((seg, segIdx) => {
                                    if (seg.type === 'artifact') {
                                      return (
                                        <ArtifactPreviewCard
                                          key={seg.artifact.id || segIdx}
                                          artifact={seg.artifact}
                                          isActive={activeArtifact?.id === seg.artifact.id}
                                          onOpen={(art) => setActiveArtifact(art)}
                                        />
                                      );
                                    }
                                    return (
                                      <div
                                        key={segIdx}
                                        className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown"
                                      >
                                        <MarkdownRenderer
                                          citations={msg.citations}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                                          onCitationClick={(citeObj) =>
                                            setActiveCitationTarget({
                                              msgKey: msg.id || i,
                                              index: citeObj.citation_index,
                                              ts: Date.now(),
                                            })
                                          }
                                        >
<<<<<<< HEAD
                                          {msg.content}
                                        </MarkdownRenderer>
                                      </div>
                                    )
                                  )}

                                  {/* Error Recovery UI Banner with Direct Action Buttons */}
                                  {!isUser && (() => {
                                    if (irrigationBlocks(msg)) return null; // The structured block already explains this result/error.
                                    const errInfo = detectMessageErrorInfo(msg);
                                    if (!errInfo.hasError) return null;
                                    const altList = buildAlternativeSuggestions(i);
                                    return (
                                      <ErrorRecoveryBanner
                                        errorInfo={errInfo}
                                        disabled={isStreaming}
                                        alternativeSuggestions={altList}
                                        onRetryAlternative={(chosenPrompt) => {
                                          const promptToRun = chosenPrompt || altList[0];
                                          toast.success('Đang thử lại với hướng tiếp cận gợi ý mới...');
                                          handleSend(promptToRun, null, true);
                                        }}
                                        onSkipTool={() => {
                                          const baseQuery = findPrecedingUserPrompt(i);
                                          toast.success('Đã bỏ qua bước gọi Tool lỗi, đang tổng hợp từ tri thức sẵn có...');
                                          handleSend(
                                            `${baseQuery} (Lưu ý: Bỏ qua bước gọi công cụ vừa gặp sự cố, hãy phân tích và trả lời trực tiếp dựa trên dữ liệu hiện có và Cẩm nang Nông học RAG)`,
                                            [],
                                            true
                                          );
                                        }}
                                      />
                                    );
                                  })()}
=======
                                          {seg.content}
                                        </MarkdownRenderer>
                                      </div>
                                    );
                                  });
                                })() : (
                                  <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                                    <MarkdownRenderer
                                      citations={!isUser ? msg.citations : null}
                                      onCitationClick={(citeObj) =>
                                        setActiveCitationTarget({
                                          msgKey: msg.id || i,
                                          index: citeObj.citation_index,
                                          ts: Date.now(),
                                        })
                                      }
                                    >
                                      {msg.content}
                                    </MarkdownRenderer>
                                  </div>
                                )
                              )}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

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
                                    <div className="flex items-center gap-2 pt-1 flex-wrap">
                                      <button
                                        onClick={() => handleReadAloud(msg.content, msg.id || i)}
                                        className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-medium border border-border/50 text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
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
                              );
                            })()}

                            {/* Nguồn dữ liệu & Tài liệu tham chiếu (Verified Citations) */}
                            {!isUser && !msg.isProcessing && ((Array.isArray(msg.citations) && msg.citations.length > 0) || provenanceForMessage(msg).length > 0) && (
                              <SourcesPanel
                                citations={msg.citations}
                                provenance={provenanceForMessage(msg)}
                                messageId={String(msg.id || i)}
                                activeCitationIndex={
                                  activeCitationTarget.msgKey === (msg.id || i)
                                    ? activeCitationTarget
                                    : null
                                }
                                onOpenDocument={(cite, tabMode) =>
                                  handleOpenCitationDetail(cite, msg, tabMode)
                                }
                              />
                            )}




                            {!isUser && messageInteractions(msg, chatInteractions, activeSessionId).map(item => {
                              const result = (msg.interactionResults || msg.metrics?.continuations || []).find(r => r.action_id === item.action_id);
                              return <ChatInteractionCard key={item.action_id} interaction={item} busy={Boolean(interactionBusy[item.action_id])} onSubmit={submitChatInteraction}>
                                {result?.message && !(irrigationBlocks(msg) && irrigationBlocks({trace:result.trace,requestId:msg.requestId || msg.metrics?.request_id})) && <div data-action-result={item.action_id} className="prose prose-sm max-w-none"><MarkdownRenderer citations={result.citations || []}>{cleanAssistantContent(result.message)}</MarkdownRenderer></div>}
                              </ChatInteractionCard>;
                            })}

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

                                {/* Unified 7-Layer Execution Context & MCP Trace Drawer */}
                                {msg !== WELCOME_MESSAGE && (
                                  <MessageExecutionDrawer
                                    trace={msg.trace}
                                    executionContext={msg.executionContext || msg.metrics?.execution_context || null}
                                    totalDurationMs={msg.metrics?.total_duration_seconds ? msg.metrics.total_duration_seconds * 1000 : undefined}
                                    isActionDisabled={isStreaming}
                                    onRetryStep={() => {
                                      const altList = buildAlternativeSuggestions(i);
                                      handleSend(altList[0], null, true);
                                    }}
                                    onSkipStep={(failedStep) => {
                                      const baseQuery = findPrecedingUserPrompt(i);
                                      handleSend(
                                        `${baseQuery} (Lưu ý: Bỏ qua bước gọi công cụ ${failedStep.tool || failedStep.tool_name || ''} vừa lỗi, hãy trả lời trực tiếp dựa trên tri thức nông học)`,
                                        [],
                                        true
                                      );
                                    }}
                                  />
<<<<<<< HEAD
                                )}
                              </div>
                            )}
                          </div>
                        </motion.div>
                      );
                    })}
=======
                                );
                              })()}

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
                                <div className="flex items-center gap-2 pt-1 flex-wrap">
                                  <button
                                    onClick={() => handleReadAloud(msg.content, msg.id || i)}
                                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11px] font-medium border border-border/50 text-muted-foreground hover:text-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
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
                            );
                          })()}

                          {/* Nguồn dữ liệu & Tài liệu tham chiếu (Verified Citations) */}
                          {!isUser && !msg.isProcessing && Array.isArray(msg.citations) && msg.citations.length > 0 && (
                            <SourcesPanel
                              citations={msg.citations}
                              messageId={String(msg.id || i)}
                              activeCitationIndex={
                                activeCitationTarget.msgKey === (msg.id || i)
                                  ? activeCitationTarget
                                  : null
                              }
                              onOpenDocument={(cite, tabMode) =>
                                handleOpenCitationDetail(cite, msg, tabMode)
                              }
                            />
                          )}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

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

                  {messages.some(message => message.metrics?.interaction_pending) && chatInteractions.length === 0 && <p role="status" className="text-sm text-muted-foreground">Các lựa chọn hoặc xác nhận cũ không còn hiệu lực. Vui lòng tạo yêu cầu mới.</p>}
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

                  <div className="h-4 shrink-0" />
                </div>
              </div>

              {/* Input & Selective RAG Filter Area */}
              <div className="shrink-0 w-full bg-background border-t border-border/50 p-4 pb-6 sm:pb-4">
                <div className="max-w-4xl mx-auto w-full space-y-2">
                  {(recoveryNotice||historyLoading)&&<div role="status" className="text-xs text-muted-foreground leading-relaxed">
                    {historyLoading?'Đang khôi phục lịch sử hội thoại…':recoveryNotice}
                    {!historyLoading&&activeSessionId&&recoveryNotice&&<button type="button" className="ml-2 underline text-primary focus-visible:outline focus-visible:outline-2" onClick={()=>loadSession(activeSessionId,{restore:true})}>Tải lại lịch sử</button>}
                    {!historyLoading&&recoveryNotice&&<button type="button" aria-label="Ẩn thông báo khôi phục" className="ml-2 underline focus-visible:outline focus-visible:outline-2" onClick={()=>{setRecoveryNotice('');setUnverifiedPreviousTurn(false);}}>Ẩn</button>}
                  </div>}
                  {workspaceWarning&&<p role="alert" className="text-xs text-amber-700 dark:text-amber-300 leading-relaxed">{workspaceWarning}</p>}

                  <div data-focus-region="context" hidden={focusActive} className="chat-focus-context">
                    {/* ACTIVE 7-LAYER EXECUTION CONTEXT STRIP (HALLMARK TECHNICAL) */}
                    <ActiveExecutionContextBar
                      previewContext={previewExecContext}
                      selectedDocIds={selectedDocIds}
                      availableDocsCount={availableDocs.length}
                      availableToolsCount={availableTools.length}
                      selectedTools={selectedTools}
                      hasVoiceInput={Boolean(lastVoiceTranscript)}
                      hasImageInput={Boolean(imageBase64)}
                      showDocSelector={showDocSelector}
                      onToggleDocSelector={() => {
                        setShowToolSelector(false);
                        setShowDocSelector(!showDocSelector);
                      }}
                      onSelectAllDocs={selectAllDocs}
                      showToolInspector={showToolSelector}
                      onToggleToolInspector={() => {
                        setShowDocSelector(false);
                        setShowToolSelector(!showToolSelector);
                      }}
                      onClearPinnedTools={clearPinnedTools}
                      onToggleAssistantSettings={() => setShowAssistantSettings(!showAssistantSettings)}
                    />

                    {/* Role-Scoped MCP Tools Inspector */}
                    {showToolSelector && (
                      <RoleToolsInspector
                        availableTools={availableTools}
                        onSelectInternalTools={() => setSelectedTools(internalToolNames(availableTools))}
                        selectedTools={selectedTools}
                        previewContext={previewExecContext}
                        onToggleTool={toggleToolSelection}
                        onClearPinnedTools={clearPinnedTools}
                        onClose={() => setShowToolSelector(false)}
                      />
                    )}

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

                  </div>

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
                        onClick={() => { setVoiceMinimized(false); setIsVoiceModalOpen(true); }}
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
                      disabled={isStreaming || creatingSession}
                      rows={1}
                      style={{ overflowY: input.split('\n').length > 1 ? 'auto' : 'hidden' }}
                    />

                    <div className="pb-1 pr-1 flex items-center gap-1">
                      {isStreaming ? (
                        <button onClick={handleStop} className="p-2.5 bg-danger text-white rounded-full hover:bg-red-600 transition-colors shadow-sm" title="Dừng sinh phản hồi">
                          <Square size={16} fill="currentColor" />
                        </button>
                      ) : (
                        <button onClick={handleSend} disabled={creatingSession||historyLoading||(!input.trim() && !imageBase64)} className={cn("p-2.5 rounded-full transition-colors", (input.trim() || imageBase64) ? "bg-primary text-white shadow-md hover:bg-primary-hover" : "bg-slate-100 dark:bg-slate-800 text-muted-foreground")} title="Gửi câu hỏi">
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

            {/* Side-by-Side Right Artifact Panel for Large Sensor Summary Tables */}
            <AnimatePresence>
              {activeArtifact && (
                <ArtifactSidePanel
                  key="side-by-side-artifact-panel"
                  artifact={activeArtifact}
                  allArtifacts={visibleArtifacts}
                  viewedArtifactIds={viewedArtifactIds}
                  onSelectArtifact={(art) => handleOpenArtifact(art)}
                  onDismissArtifact={handleDismissArtifact}
                  onDismissViewed={handleDismissViewedArtifacts}
                  onClose={() => setActiveArtifact(null)}
                  isExpanded={isArtifactExpanded}
                  onToggleExpand={() => setIsArtifactExpanded((prev) => !prev)}
                />
              )}
            </AnimatePresence>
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
                    <p className="text-xs text-muted-foreground">Quản lý Bộ nhớ sự thật (Semantic Memory), Chốt an toàn (Guardrails) & Giọng nói (TTS)</p>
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

              {/* Navigation Tabs */}
              <div className="flex items-center gap-2 px-6 border-b border-border bg-muted/20 overflow-x-auto">
                <button
                  type="button"
                  onClick={() => setAssistantSettingsTab('memories')}
                  className={cn(
                    "px-3.5 py-2.5 text-xs font-semibold border-b-2 transition-all flex items-center gap-2 cursor-pointer shrink-0",
                    assistantSettingsTab === 'memories'
                      ? "border-emerald-500 text-emerald-600 dark:text-emerald-400"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Database size={14} />
                  <span>Bộ nhớ Sự thật (Semantic Memory)</span>
                  <span className="px-1.5 py-0.2 rounded-full text-[10px] bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-bold">
                    {semanticMemories.length}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setAssistantSettingsTab('guardrails')}
                  className={cn(
                    "px-3.5 py-2.5 text-xs font-semibold border-b-2 transition-all flex items-center gap-2 cursor-pointer shrink-0",
                    assistantSettingsTab === 'guardrails'
                      ? "border-primary text-primary"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  )}
                >
                  <ShieldCheck size={14} />
                  <span>Chốt An toàn & Cấu hình</span>
                </button>
                <button
                  type="button"
                  onClick={() => setAssistantSettingsTab('voice')}
                  className={cn(
                    "px-3.5 py-2.5 text-xs font-semibold border-b-2 transition-all flex items-center gap-2 cursor-pointer shrink-0",
                    assistantSettingsTab === 'voice'
                      ? "border-amber-500 text-amber-600 dark:text-amber-400"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Volume2 size={14} />
                  <span>Giọng nói (TTS)</span>
                </button>
              </div>

              {/* Body */}
              <div className="p-6 overflow-y-auto space-y-6 custom-scrollbar text-sm">

                {/* TAB 1: BỘ NHỚ SỰ THẬT (SEMANTIC FACT MEMORY) */}
                {assistantSettingsTab === 'memories' && (
                  <div className="space-y-4">
                    {/* Header banner */}
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-emerald-500/5 border border-emerald-500/20 rounded-xl p-3.5">
                      <div className="space-y-0.5">
                        <div className="flex items-center gap-2 font-semibold text-foreground text-xs">
                          <Sparkles size={14} className="text-emerald-500" />
                          <span>Danh sách Dữ kiện Nông trại (Semantic Fact Memory)</span>
                        </div>
                        <p className="text-[11px] text-muted-foreground leading-relaxed">
                          Các sự thật thực tế Agent đã học và lưu trữ vector BGE-M3 trong Qdrant. Bạn có toàn quyền xem, sửa hoặc xóa.
                        </p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          onClick={fetchSemanticMemories}
                          disabled={isLoadingMemories}
                          className="px-2.5 py-1.5 rounded-lg border border-border bg-background hover:bg-muted text-xs text-muted-foreground hover:text-foreground transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                          title="Tải lại danh sách"
                        >
                          <RefreshCw size={12} className={isLoadingMemories ? "animate-spin text-emerald-500" : ""} />
                          <span>Làm mới</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setIsAddingMemory(!isAddingMemory)}
                          className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium transition flex items-center gap-1.5 shadow-xs cursor-pointer"
                        >
                          <Plus size={13} />
                          <span>Thêm sự thật</span>
                        </button>
                      </div>
                    </div>

                    {/* Form thêm mới sự thật */}
                    {isAddingMemory && (
                      <form onSubmit={handleCreateMemory} className="bg-muted/40 border border-emerald-500/30 rounded-xl p-4 space-y-3 animate-in fade-in slide-in-from-top-2 duration-200">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-xs text-foreground flex items-center gap-1.5">
                            <Plus size={14} className="text-emerald-500" />
                            <span>Thêm sự thật mới vào bộ nhớ Agent</span>
                          </span>
                          <button
                            type="button"
                            onClick={() => setIsAddingMemory(false)}
                            className="text-muted-foreground hover:text-foreground text-xs cursor-pointer"
                          >
                            Đóng
                          </button>
                        </div>
                        <div className="space-y-2">
                          <div>
                            <label className="text-[11px] font-medium text-muted-foreground block mb-1">Chủ đề (Subject / Tag):</label>
                            <input
                              type="text"
                              value={newSubject}
                              onChange={(e) => setNewSubject(e.target.value)}
                              placeholder="Ví dụ: Phân khu lô B2, Đất đỏ bazan, Kho vật tư..."
                              className="w-full px-3 py-1.5 text-xs rounded-lg border border-border bg-background focus:ring-1 focus:ring-emerald-500 outline-none text-foreground"
                            />
                          </div>
                          <div>
                            <label className="text-[11px] font-medium text-muted-foreground block mb-1">Nội dung sự thật (Content):</label>
                            <textarea
                              rows={2}
                              value={newContent}
                              onChange={(e) => setNewContent(e.target.value)}
                              placeholder="Ví dụ: Lô B2 chuyên trồng giống dứa MD2 xuất khẩu, độ pH đất 5.2..."
                              className="w-full px-3 py-1.5 text-xs rounded-lg border border-border bg-background focus:ring-1 focus:ring-emerald-500 outline-none text-foreground resize-none"
                            />
                          </div>
                        </div>
                        <div className="flex items-center justify-end gap-2 pt-1">
                          <button
                            type="button"
                            onClick={() => setIsAddingMemory(false)}
                            className="px-3 py-1.5 rounded-lg border border-border text-xs text-muted-foreground hover:bg-muted cursor-pointer"
                          >
                            Hủy
                          </button>
                          <button
                            type="submit"
                            className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-xs cursor-pointer"
                          >
                            Lưu vào Trí nhớ
                          </button>
                        </div>
                      </form>
                    )}

                    {/* Danh sách các Facts */}
                    <div className="space-y-2.5 max-h-[300px] overflow-y-auto pr-1">
                      {isLoadingMemories ? (
                        <div className="py-8 text-center text-xs text-muted-foreground flex flex-col items-center justify-center gap-2">
                          <Activity size={18} className="animate-spin text-emerald-500" />
                          <span>Đang tải các dữ kiện bộ nhớ...</span>
                        </div>
                      ) : semanticMemories.length === 0 ? (
                        <div className="py-8 px-4 text-center border border-dashed border-border/80 rounded-xl bg-muted/20 flex flex-col items-center justify-center">
                          <div className="w-10 h-10 rounded-full bg-emerald-500/10 text-emerald-500 flex items-center justify-center mb-2.5">
                            <Database size={20} />
                          </div>
                          <p className="text-xs font-semibold text-foreground mb-1">Chưa có sự thật nào trong bộ nhớ</p>
                          <p className="text-[11px] text-muted-foreground max-w-sm mb-3">
                            Agent sẽ tự động trích xuất các dữ kiện thực tế khi bạn trò chuyện, hoặc bạn có thể bấm "Thêm sự thật" ở trên để lưu chủ động.
                          </p>
                        </div>
                      ) : (
                        semanticMemories.map((mem) => {
                          const isEditing = editingMemoryId === mem.id;
                          return (
                            <div
                              key={mem.id}
                              className="bg-card border border-border/70 hover:border-emerald-500/40 rounded-xl p-3.5 transition-all shadow-2xs space-y-2"
                            >
                              {isEditing ? (
                                <div className="space-y-2.5">
                                  <div>
                                    <label className="text-[10px] font-medium text-muted-foreground block mb-1">Chủ đề:</label>
                                    <input
                                      type="text"
                                      value={editSubject}
                                      onChange={(e) => setEditSubject(e.target.value)}
                                      className="w-full px-2.5 py-1 text-xs rounded-lg border border-border bg-background focus:ring-1 focus:ring-emerald-500 outline-none text-foreground"
                                    />
                                  </div>
                                  <div>
                                    <label className="text-[10px] font-medium text-muted-foreground block mb-1">Nội dung sự thật:</label>
                                    <textarea
                                      rows={2}
                                      value={editContent}
                                      onChange={(e) => setEditContent(e.target.value)}
                                      className="w-full px-2.5 py-1 text-xs rounded-lg border border-border bg-background focus:ring-1 focus:ring-emerald-500 outline-none text-foreground resize-none"
                                    />
                                  </div>
                                  <div className="flex items-center justify-end gap-2 pt-1">
                                    <button
                                      type="button"
                                      onClick={handleCancelEditMemory}
                                      className="px-2.5 py-1 text-xs rounded-lg border border-border text-muted-foreground hover:bg-muted cursor-pointer"
                                    >
                                      Hủy
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => handleSaveEditMemory(mem.id)}
                                      className="px-3 py-1 text-xs rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-medium shadow-xs cursor-pointer"
                                    >
                                      Lưu thay đổi
                                    </button>
                                  </div>
                                </div>
                              ) : (
                                <div>
                                  <div className="flex items-center justify-between gap-2 mb-1.5">
                                    <div className="flex items-center gap-2 flex-wrap">
                                      <span className="px-2 py-0.5 rounded-md text-[11px] font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20">
                                        {mem.subject || 'Sự thật nông trại'}
                                      </span>
                                      <span className="text-[10px] text-muted-foreground font-mono">
                                        {Math.round((mem.confidence || 1) * 100)}% tin cậy
                                      </span>
                                    </div>
                                    <div className="flex items-center gap-1">
                                      <button
                                        type="button"
                                        onClick={() => handleStartEditMemory(mem)}
                                        className="p-1.5 rounded-md text-muted-foreground hover:text-emerald-600 hover:bg-emerald-500/10 transition cursor-pointer"
                                        title="Sửa sự thật này"
                                      >
                                        <Pencil size={13} />
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => handleDeleteMemory(mem.id)}
                                        className="p-1.5 rounded-md text-muted-foreground hover:text-rose-600 hover:bg-rose-500/10 transition cursor-pointer"
                                        title="Xóa sự thật này"
                                      >
                                        <Trash2 size={13} />
                                      </button>
                                    </div>
                                  </div>
                                  <p className="text-xs text-foreground leading-relaxed pl-0.5 font-normal">
                                    {mem.content}
                                  </p>
                                  {mem.created_at && (
                                    <p className="text-[10px] text-muted-foreground/70 mt-1 pl-0.5">
                                      Ghi nhận: {new Date(mem.created_at).toLocaleString('vi-VN')}
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>

                    {/* Toggles điều khiển */}
                    <div className="border-t border-border/60 pt-3 mt-4 space-y-2">
                      <span className="font-semibold text-xs text-foreground block">Tùy chọn trích xuất & Tóm tắt bộ nhớ:</span>
                      <div className="space-y-2 bg-muted/30 border border-border/60 rounded-xl p-3">
                        <label className="flex items-start justify-between gap-3 cursor-pointer">
                          <div className="space-y-0.5">
                            <span className="font-medium text-xs text-foreground block">Tóm tắt tiến trình hội thoại (Chat Summary)</span>
                            <span className="text-[11px] text-muted-foreground block">Tự động tóm tắt các điểm quan trọng để duy trì mạch hội thoại dài.</span>
                          </div>
                          <input
                            type="checkbox"
                            checked={memorySettings.chat_summary_enabled}
                            onChange={(e) => setMemorySettings(prev => ({ ...prev, chat_summary_enabled: e.target.checked }))}
                            className="w-4 h-4 rounded border-border text-primary focus:ring-primary mt-1 cursor-pointer"
                          />
                        </label>
                        <div className="border-t border-border/40 my-1" />
                        <label className="flex items-start justify-between gap-3 cursor-pointer">
                          <div className="space-y-0.5">
                            <span className="font-medium text-xs text-foreground block">Hồ sơ người dùng & Thói quen canh tác (User Profile Memory)</span>
                            <span className="text-[11px] text-muted-foreground block">Ghi nhớ sở thích, diện tích trang trại và thói quen chăm sóc của bạn.</span>
                          </div>
                          <input
                            type="checkbox"
                            checked={memorySettings.user_profile_memory_enabled}
                            onChange={(e) => setMemorySettings(prev => ({ ...prev, user_profile_memory_enabled: e.target.checked }))}
                            className="w-4 h-4 rounded border-border text-primary focus:ring-primary mt-1 cursor-pointer"
                          />
                        </label>
                        <div className="border-t border-border/40 my-1" />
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
                  </div>
                )}

                {/* TAB 2: CHỐT AN TOÀN IOT & NÔNG HỌC */}
                {assistantSettingsTab === 'guardrails' && (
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
                )}

                {/* TAB 3: GIỌNG ĐỌC & ÂM THANH (TTS) */}
                {assistantSettingsTab === 'voice' && (
                  <div className="space-y-4">
                    <div className="flex items-center gap-2 text-foreground font-semibold">
                      <Volume2 size={16} className="text-amber-500" />
                      <span>Giọng nói & Tùy chọn đọc to (Speech / TTS)</span>
                    </div>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      Lựa chọn giọng đọc AI cho Chế độ Giọng nói trực tiếp (VieNeu-TTS) và chức năng Đọc to (Web Speech API).
                    </p>

                    {/* Danh sách nhân vật giọng đọc */}
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <label className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                          <Radio size={13} className="text-amber-500" />
                          <span>Nhân vật giọng đọc ({NANO_VOICES.length} giọng)</span>
                        </label>
                        <span className="text-[11px] text-muted-foreground">
                          Đang chọn: <strong className="text-amber-500">{voiceSettings.voice || 'Minh Quân'}</strong>
                        </span>
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 max-h-60 overflow-y-auto p-1.5 border border-border/60 rounded-xl bg-muted/20">
                        {NANO_VOICES.map((v) => {
                          const isSelected = (voiceSettings.voice || 'Minh Quân') === v.id;
                          return (
                            <div
                              key={v.id}
                              onClick={() => setVoiceSettings(prev => ({ ...prev, voice: v.id }))}
                              className={cn(
                                "group relative p-2.5 rounded-xl border text-left cursor-pointer transition-all flex flex-col justify-between gap-2 select-none",
                                isSelected
                                  ? "bg-amber-500/10 border-amber-500/70 shadow-xs ring-1 ring-amber-500/30"
                                  : "bg-card hover:bg-muted/50 border-border/60"
                              )}
                            >
                              <div className="flex items-start justify-between gap-1">
                                <div className="min-w-0">
                                  <div className="flex items-center gap-1.5">
                                    <span className="font-semibold text-xs text-foreground truncate">{v.name}</span>
                                    {isSelected && <Check size={13} className="text-amber-500 shrink-0" />}
                                  </div>
                                  <span className="text-[10px] text-muted-foreground block line-clamp-1">{v.desc}</span>
                                </div>
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handlePreviewVoice(v);
                                  }}
                                  className={cn(
                                    "p-1.5 rounded-md transition-colors shrink-0 flex items-center gap-1 text-[10px] font-medium",
                                    previewingVoiceId === v.id
                                      ? "bg-amber-500 text-white shadow-xs"
                                      : "text-muted-foreground hover:text-amber-500 hover:bg-amber-500/10"
                                  )}
                                  title={previewingVoiceId === v.id ? "Dừng nghe thử" : "Nghe thử giọng VieNeu-TTS"}
                                >
                                  {previewingVoiceId === v.id ? (
                                    isLoadingVoiceTts ? (
                                      <RefreshCw size={12} className="animate-spin" />
                                    ) : (
                                      <Square size={11} fill="currentColor" />
                                    )
                                  ) : (
                                    <Play size={12} fill="currentColor" />
                                  )}
                                </button>
                              </div>

                              <div className="flex items-center gap-1.5 text-[10px]">
                                <span className={cn(
                                  "px-1.5 py-0.5 rounded-md font-medium",
                                  v.gender === 'Nữ'
                                    ? "bg-rose-500/15 text-rose-600 dark:text-rose-400 border border-rose-500/20"
                                    : "bg-blue-500/15 text-blue-600 dark:text-blue-400 border border-blue-500/20"
                                )}>
                                  {v.gender}
                                </span>
                                <span className="px-1.5 py-0.5 rounded-md bg-muted text-muted-foreground border border-border/40">
                                  {v.region}
                                </span>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>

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
                )}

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
          setSelectedCitationPage(null);
          setSelectedCitationChunkId(null);
          setSelectedCitationMeta(null);
          setSelectedCitationInitialTab('chunks');
        }}
        documentId={selectedCitationDocId || selectedCitationDoc?.id}
        documentTitle={selectedCitationDocTitle || selectedCitationDoc?.title}
        initialDoc={selectedCitationDoc}
        initialSnippet={selectedCitationSnippet}
        initialTab={selectedCitationInitialTab}
        initialPage={selectedCitationPage}
        initialChunkId={selectedCitationChunkId}
        citationMeta={selectedCitationMeta}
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
          minimized={voiceMinimized}
          onMinimize={() => setVoiceMinimized(true)}
          onStatusChange={setVoiceConnectionStatus}
          onClose={() => setIsVoiceModalOpen(false)}
          initialVoice={voiceSettings?.voice || 'Minh Quân'}
          onVoiceChange={(v) => setVoiceSettings(prev => ({ ...prev, voice: v }))}
          onActionExecuted={(res) => {
            toast.success(res?.reply_text || "Đã thực thi lệnh từ Chế độ Giọng nói!");
          }}
        />
      )}
    </div>
  );
}
