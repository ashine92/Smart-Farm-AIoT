import React, { useState, useMemo } from 'react';
import {
  Clock, Zap, CheckCircle2, AlertCircle, ChevronDown, ChevronRight,
  Flame, Copy, Check, Sparkles, Database, BookOpen, Eye, Wrench,
  Search, CloudRain, Activity, Layers, Maximize2, Minimize2, Info
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { TOOL_DOCS } from '../lib/toolDocs';

// Mapping color categories for MCP tools & pipeline spans
const CATEGORY_CONFIG = {
  knowledge: {
    label: 'RAG / Tri thức',
    color: 'emerald',
    barClass: 'bg-emerald-500 hover:bg-emerald-400 text-emerald-950',
    lightBg: 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-800/60',
    icon: BookOpen,
  },
  vision: {
    label: 'Thị giác máy tính AI',
    color: 'purple',
    barClass: 'bg-purple-500 hover:bg-purple-400 text-purple-950',
    lightBg: 'bg-purple-50 text-purple-700 border-purple-200 dark:bg-purple-950/40 dark:text-purple-300 dark:border-purple-800/60',
    icon: Eye,
  },
  irrigation: {
    label: 'Thủy lực & Thiết bị',
    color: 'amber',
    barClass: 'bg-amber-500 hover:bg-amber-400 text-amber-950',
    lightBg: 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:border-amber-800/60',
    icon: Wrench,
  },
  database: {
    label: 'IoT & Dữ liệu',
    color: 'blue',
    barClass: 'bg-blue-500 hover:bg-blue-400 text-blue-950',
    lightBg: 'bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/40 dark:text-blue-300 dark:border-blue-800/60',
    icon: Database,
  },
  weather: {
    label: 'Thời tiết',
    color: 'sky',
    barClass: 'bg-sky-500 hover:bg-sky-400 text-sky-950',
    lightBg: 'bg-sky-50 text-sky-700 border-sky-200 dark:bg-sky-950/40 dark:text-sky-300 dark:border-sky-800/60',
    icon: CloudRain,
  },
  forecast: {
    label: 'Dự báo ML',
    color: 'indigo',
    barClass: 'bg-indigo-500 hover:bg-indigo-400 text-indigo-950',
    lightBg: 'bg-indigo-50 text-indigo-700 border-indigo-200 dark:bg-indigo-950/40 dark:text-indigo-300 dark:border-indigo-800/60',
    icon: Activity,
  },
  web: {
    label: 'Tìm kiếm Web',
    color: 'teal',
    barClass: 'bg-teal-500 hover:bg-teal-400 text-teal-950',
    lightBg: 'bg-teal-50 text-teal-700 border-teal-200 dark:bg-teal-950/40 dark:text-teal-300 dark:border-teal-800/60',
    icon: Search,
  },
  llm: {
    label: 'Suy luận LLM',
    color: 'rose',
    barClass: 'bg-rose-500 hover:bg-rose-400 text-rose-950',
    lightBg: 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800/60',
    icon: Sparkles,
  },
  default: {
    label: 'Công cụ MCP',
    color: 'slate',
    barClass: 'bg-slate-500 hover:bg-slate-400 text-slate-950',
    lightBg: 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700',
    icon: Zap,
  }
};

function getToolCategory(toolName = '') {
  const name = toolName.toLowerCase();
  if (name.includes('knowledge') || name.includes('rag') || name.includes('search_doc') || name.includes('vector')) return 'knowledge';
  if (name.includes('classify') || name.includes('vision') || name.includes('disease') || name.includes('image')) return 'vision';
  if (name.includes('irrigation') || name.includes('device') || name.includes('pump') || name.includes('actuat')) return 'irrigation';
  if (name.includes('database') || name.includes('sensor') || name.includes('telemetry') || name.includes('alarm')) return 'database';
  if (name.includes('weather')) return 'weather';
  if (name.includes('forecast') || name.includes('predict') || name.includes('model')) return 'forecast';
  if (name.includes('web') || name.includes('google') || name.includes('internet')) return 'web';
  if (name.includes('llm') || name.includes('inference') || name.includes('reasoning') || name.includes('generation')) return 'llm';
  return 'default';
}

function formatMs(ms) {
  if (ms === undefined || ms === null || isNaN(ms)) return '0ms';
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)}s`;
  }
  return `${Math.round(ms)}ms`;
}

export default function LatencyWaterfallChart({
  traceData = [],
  totalDurationMs = null,
  title = 'Biểu đồ thời gian thực thi (Latency Waterfall)',
  subtitle = 'Trực quan hóa thời gian và tiến trình từng bước gọi MCP Server',
  className = '',
  compact = false,
  showControls = true
}) {
  const [expandedIndex, setExpandedIndex] = useState(null);
  const [copiedIndex, setCopiedIndex] = useState(null);
  const [viewMode, setViewMode] = useState('waterfall'); // 'waterfall' | 'list'

  // Normalize steps and timeline geometry
  const { normalizedSteps, calculatedTotalMs, bottleneckStep, avgStepMs } = useMemo(() => {
    if (!traceData || !Array.isArray(traceData) || traceData.length === 0) {
      return { normalizedSteps: [], calculatedTotalMs: 0, bottleneckStep: null, avgStepMs: 0 };
    }

    let runningOffsetMs = 0;
    const hasTimestamps = traceData.some(t => t.started_at);
    let minTimestampMs = Infinity;

    if (hasTimestamps) {
      traceData.forEach(t => {
        if (t.started_at) {
          const ts = t.started_at > 1e11 ? t.started_at : t.started_at * 1000;
          if (ts < minTimestampMs) minTimestampMs = ts;
        }
      });
    }

    const steps = traceData.map((item, idx) => {
      const name = item.tool || item.tool_name || item.name || `Bước ${idx + 1}`;
      
      // Normalize duration to milliseconds
      let durMs = 0;
      if (item.duration_ms !== undefined && item.duration_ms !== null) {
        durMs = Number(item.duration_ms);
      } else if (typeof item.duration === 'number') {
        // If duration is small (< 15), assume seconds (like in Chat.jsx), otherwise ms
        durMs = item.duration < 15 ? item.duration * 1000 : item.duration;
      } else if (typeof item.duration === 'string') {
        durMs = parseFloat(item.duration) || 0;
      }

      // Calculate start offset
      let startOffsetMs = 0;
      if (item.start_offset_ms !== undefined) {
        startOffsetMs = Number(item.start_offset_ms);
      } else if (hasTimestamps && item.started_at && isFinite(minTimestampMs)) {
        const ts = item.started_at > 1e11 ? item.started_at : item.started_at * 1000;
        startOffsetMs = Math.max(0, ts - minTimestampMs);
      } else {
        // Sequential cascading offset
        startOffsetMs = runningOffsetMs;
        runningOffsetMs += durMs;
      }

      const categoryKey = getToolCategory(name);
      const category = CATEGORY_CONFIG[categoryKey] || CATEGORY_CONFIG.default;
      const isError = item.status === 'error' || item.status === 'failed' || item.status === 'TIMEOUT';

      const doc = TOOL_DOCS[name];
      const friendlyName = doc?.name || name;
      const docDesc = doc?.description || null;

      const rawArgs = item.args || item.arguments || item.input_data || item.parameters || {};
      let rawResult =
        item.response !== undefined && item.response !== null
          ? item.response
          : item.output_data?.result !== undefined
          ? item.output_data.result
          : item.output_data !== undefined && item.output_data !== null
          ? item.output_data
          : item.result !== undefined && item.result !== null
          ? item.result
          : item.result_preview || null;

      if (typeof rawResult === 'string') {
        const trimmed = rawResult.trim();
        if ((trimmed.startsWith('{') && trimmed.endsWith('}')) || (trimmed.startsWith('[') && trimmed.endsWith(']'))) {
          try {
            rawResult = JSON.parse(trimmed);
          } catch {
            // keep string if partial
          }
        }
      }

      return {
        id: item.id || item.execution_id || `step-${idx}`,
        index: idx + 1,
        name,
        friendlyName,
        docDesc,
        iconEmoji: doc?.icon || null,
        durationMs: durMs,
        startOffsetMs,
        endOffsetMs: startOffsetMs + durMs,
        status: isError ? 'error' : (item.status || 'success'),
        categoryKey,
        category,
        args: rawArgs,
        result: rawResult,
        errorMessage: item.error_message || item.error || null,
        startedAt: item.started_at || null,
        raw: item
      };
    });

    const maxEndMs = steps.reduce((max, s) => Math.max(max, s.endOffsetMs), 0);
    const finalTotalMs = (totalDurationMs && totalDurationMs > maxEndMs) ? totalDurationMs : (maxEndMs > 0 ? maxEndMs : 100);

    // Identify bottleneck (longest duration)
    let maxDur = -1;
    let bottleneck = null;
    steps.forEach(s => {
      if (s.durationMs > maxDur) {
        maxDur = s.durationMs;
        bottleneck = s;
      }
    });

    const totalCalculated = steps.reduce((acc, s) => acc + s.durationMs, 0);
    const avgMs = steps.length > 0 ? totalCalculated / steps.length : 0;

    return {
      normalizedSteps: steps,
      calculatedTotalMs: finalTotalMs,
      bottleneckStep: bottleneck,
      avgStepMs: avgMs
    };
  }, [traceData, totalDurationMs]);

  const handleCopy = (text, index) => {
    navigator.clipboard.writeText(typeof text === 'string' ? text : JSON.stringify(text, null, 2));
    setCopiedIndex(index);
    setTimeout(() => setCopiedIndex(null), 2000);
  };

  if (!normalizedSteps || normalizedSteps.length === 0) {
    return (
      <div className={`p-4 border border-dashed border-border/60 rounded-xl bg-slate-50/50 dark:bg-slate-900/40 text-center text-xs text-muted-foreground ${className}`}>
        Không có dữ liệu thời gian thực thi của bước gọi công cụ.
      </div>
    );
  }

  // Generate 5 timeline ticks
  const ticks = [0, 0.25, 0.5, 0.75, 1.0].map(ratio => ({
    ratio,
    label: formatMs(calculatedTotalMs * ratio),
    pct: ratio * 100
  }));

  return (
    <div className={`border border-border/70 rounded-xl bg-white dark:bg-slate-900 shadow-xs overflow-hidden ${className}`}>
      {/* Header Info Bar */}
      <div className="p-3 border-b border-border/50 bg-slate-50/70 dark:bg-slate-800/40 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="p-1.5 rounded-lg bg-primary/10 text-primary">
            <Layers size={15} />
          </div>
          <div>
            <h4 className="text-xs font-bold text-foreground flex items-center gap-2">
              {title}
              <span className="px-1.5 py-0.5 rounded text-[10px] font-mono font-medium bg-slate-200 dark:bg-slate-700 text-muted-foreground">
                {normalizedSteps.length} bước gọi MCP
              </span>
            </h4>
            {!compact && <p className="text-[11px] text-muted-foreground">{subtitle}</p>}
          </div>
        </div>

        {/* Latency Summary Metrics */}
        <div className="flex items-center flex-wrap gap-2 text-xs">
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-border/50 shadow-2xs font-mono">
            <Clock size={12} className="text-muted-foreground" />
            <span className="text-muted-foreground text-[11px]">Tổng:</span>
            <span className="font-bold text-foreground">{formatMs(calculatedTotalMs)}</span>
          </div>

          <div className="hidden sm:flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white dark:bg-slate-900 border border-border/50 shadow-2xs font-mono">
            <span className="text-muted-foreground text-[11px]">Trung bình:</span>
            <span className="font-semibold text-foreground">{formatMs(avgStepMs)}/bước</span>
          </div>

          {/* Bottleneck Badge */}
          {bottleneckStep && bottleneckStep.durationMs > 0 && (
            <div className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-600 dark:text-amber-400 font-mono text-[11px]">
              <Flame size={12} className="text-amber-500 animate-pulse" />
              <span className="font-semibold">Điểm nghẽn:</span>
              <span className="max-w-[120px] truncate font-bold">{bottleneckStep.name}</span>
              <span>({formatMs(bottleneckStep.durationMs)})</span>
            </div>
          )}

          {/* View Mode Toggle */}
          {showControls && (
            <div className="flex items-center bg-slate-200/60 dark:bg-slate-800 p-0.5 rounded-lg border border-border/40 text-[11px]">
              <button
                onClick={() => setViewMode('waterfall')}
                className={`px-2 py-0.5 rounded font-medium transition ${
                  viewMode === 'waterfall'
                    ? 'bg-white dark:bg-slate-900 text-primary font-bold shadow-2xs'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                Gantt
              </button>
              <button
                onClick={() => setViewMode('list')}
                className={`px-2 py-0.5 rounded font-medium transition ${
                  viewMode === 'list'
                    ? 'bg-white dark:bg-slate-900 text-primary font-bold shadow-2xs'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                Danh sách
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Main Content: Waterfall / Gantt Chart View */}
      {viewMode === 'waterfall' ? (
        <div className="p-3 overflow-x-auto">
          <div className="min-w-[560px]">
            {/* Timeline Ruler Header */}
            <div className="grid grid-cols-12 gap-2 pb-2 border-b border-border/40 text-[10px] font-mono text-muted-foreground select-none">
              <div className="col-span-4 sm:col-span-3 font-semibold text-foreground">Công cụ & Bước gọi</div>
              <div className="col-span-8 sm:col-span-9 relative h-4">
                {ticks.map((t, i) => (
                  <div
                    key={i}
                    className="absolute -translate-x-1/2 flex flex-col items-center"
                    style={{ left: `${t.pct}%` }}
                  >
                    <span>{t.label}</span>
                    <div className="h-1 w-px bg-border/80 mt-0.5" />
                  </div>
                ))}
              </div>
            </div>

            {/* Waterfall Gantt Rows */}
            <div className="divide-y divide-border/30 relative">
              {/* Background vertical grid guidelines */}
              <div className="absolute inset-y-0 left-[33.33%] sm:left-[25%] right-0 pointer-events-none flex justify-between z-0">
                {ticks.map((t, i) => (
                  <div
                    key={i}
                    className="h-full border-r border-dashed border-border/30"
                    style={{ left: `${t.pct}%` }}
                  />
                ))}
              </div>

              {normalizedSteps.map((step, idx) => {
                const isExpanded = expandedIndex === idx;
                const isBottleneck = bottleneckStep && bottleneckStep.id === step.id && step.durationMs > 200;
                const CategoryIcon = step.category.icon;

                // Calculate geometry
                const leftPercent = Math.min(98, Math.max(0, (step.startOffsetMs / calculatedTotalMs) * 100));
                const widthPercent = Math.min(
                  100 - leftPercent,
                  Math.max(1.8, (step.durationMs / calculatedTotalMs) * 100)
                );

                return (
                  <div key={step.id} className="relative z-10 py-1.5 transition hover:bg-slate-50/70 dark:hover:bg-slate-800/40 rounded-lg group">
                    <div
                      onClick={() => setExpandedIndex(isExpanded ? null : idx)}
                      className="grid grid-cols-12 gap-2 items-center cursor-pointer select-none"
                    >
                      {/* Left: Tool Name and Category */}
                      <div className="col-span-4 sm:col-span-3 flex items-center gap-1.5 pr-2">
                        <button
                          type="button"
                          className="text-muted-foreground hover:text-foreground p-0.5 rounded transition"
                        >
                          {isExpanded ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                        </button>

                        <div className={`p-1 rounded-md border ${step.category.lightBg} shrink-0`}>
                          <CategoryIcon size={12} />
                        </div>

                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1">
                            <span className="text-xs font-semibold text-foreground truncate block" title={`${step.friendlyName} (${step.name})`}>
                              {step.iconEmoji && <span className="mr-1">{step.iconEmoji}</span>}
                              {step.friendlyName !== step.name ? step.friendlyName : step.name}
                            </span>
                            {isBottleneck && (
                              <span title="Bước tốn nhiều thời gian nhất">
                                <Flame size={12} className="text-amber-500 shrink-0" />
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1 text-[10px] text-muted-foreground">
                            <span className="font-mono text-[9px] text-primary/80 truncate max-w-[100px]">{step.name}</span>
                            <span>•</span>
                            <span>+{formatMs(step.startOffsetMs)}</span>
                            <span>•</span>
                            <span className="font-mono font-semibold text-foreground">{formatMs(step.durationMs)}</span>
                          </div>
                        </div>
                      </div>

                      {/* Right: Gantt Bar Track */}
                      <div className="col-span-8 sm:col-span-9 relative h-7 bg-slate-100/50 dark:bg-slate-800/30 rounded-md overflow-hidden flex items-center px-1">
                        {/* Bar */}
                        <div
                          className={`absolute top-1 bottom-1 rounded-md transition-all duration-300 shadow-2xs flex items-center justify-between px-1.5 text-[10px] font-mono font-semibold ${
                            step.status === 'error'
                              ? 'bg-rose-500 text-white'
                              : isBottleneck
                              ? 'bg-gradient-to-r from-amber-500 to-rose-500 text-white shadow-amber-500/20'
                              : step.category.barClass
                          }`}
                          style={{
                            left: `${leftPercent}%`,
                            width: `${widthPercent}%`,
                            minWidth: '28px'
                          }}
                          title={`${step.name}: ${formatMs(step.durationMs)} (Bắt đầu: ${formatMs(step.startOffsetMs)})`}
                        >
                          <span className="truncate pr-1">{formatMs(step.durationMs)}</span>
                          {step.status === 'error' ? (
                            <AlertCircle size={10} className="shrink-0" />
                          ) : (
                            <CheckCircle2 size={10} className="shrink-0 opacity-80" />
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Expandable Step Details */}
                    <AnimatePresence>
                      {isExpanded && (
                        <motion.div
                          initial={{ opacity: 0, height: 0 }}
                          animate={{ opacity: 1, height: 'auto' }}
                          exit={{ opacity: 0, height: 0 }}
                          className="mt-2 pl-6 pr-2 space-y-2 text-xs border-t border-border/40 pt-2"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-50 dark:bg-slate-800/60 p-2 rounded-lg text-[11px]">
                            <div className="flex items-center gap-3">
                              <span className="text-muted-foreground">
                                Bắt đầu: <b className="text-foreground font-mono">+{formatMs(step.startOffsetMs)}</b>
                              </span>
                              <span className="text-muted-foreground">
                                Thực thi: <b className="text-foreground font-mono">{formatMs(step.durationMs)}</b>
                              </span>
                              <span className="text-muted-foreground">
                                Tỉ lệ tổng: <b className="text-foreground font-mono">{((step.durationMs / calculatedTotalMs) * 100).toFixed(1)}%</b>
                              </span>
                            </div>
                            <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${step.category.lightBg}`}>
                              {step.category.label}
                            </span>
                          </div>

                          {/* Arguments JSON */}
                          <div className="space-y-1">
                            <div className="flex items-center justify-between text-[11px] text-muted-foreground font-semibold">
                              <span>JSON Tham số đầu vào (Input Arguments):</span>
                              <button
                                type="button"
                                onClick={() => handleCopy(step.args || {}, `args-${idx}`)}
                                className="text-[10px] text-primary hover:underline flex items-center gap-1"
                              >
                                {copiedIndex === `args-${idx}` ? <Check size={11} /> : <Copy size={11} />}
                                Sao chép
                              </button>
                            </div>
                            <pre className="p-2 rounded bg-slate-900 text-slate-100 font-mono text-[10px] overflow-x-auto max-h-36">
                              {JSON.stringify(step.args || {}, null, 2)}
                            </pre>
                          </div>

                          {/* Result / Error JSON */}
                          {step.errorMessage ? (
                            <div className="p-2 rounded bg-rose-500/10 border border-rose-500/20 text-rose-600 dark:text-rose-400 font-mono text-[11px]">
                              <b>Lỗi thực thi:</b> {step.errorMessage}
                            </div>
                          ) : step.result !== null && step.result !== undefined && step.result !== '' ? (
                            <div className="space-y-1">
                              <div className="flex items-center justify-between text-[11px] text-muted-foreground font-semibold">
                                <span>JSON Response đầu ra (Output Response):</span>
                                <button
                                  type="button"
                                  onClick={() => handleCopy(step.result, `res-${idx}`)}
                                  className="text-[10px] text-primary hover:underline flex items-center gap-1"
                                >
                                  {copiedIndex === `res-${idx}` ? <Check size={11} /> : <Copy size={11} />}
                                  Sao chép
                                </button>
                              </div>
                              <pre className="p-2 rounded bg-slate-900 text-emerald-400 font-mono text-[10px] overflow-x-auto max-h-48">
                                {typeof step.result === 'object' ? JSON.stringify(step.result, null, 2) : String(step.result)}
                              </pre>
                            </div>
                          ) : null}
                        </motion.div>
                      )}
                    </AnimatePresence>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      ) : (
        /* List View */
        <div className="divide-y divide-border/40">
          {normalizedSteps.map((step, idx) => (
            <div key={step.id} className="p-3 text-xs flex items-center justify-between hover:bg-slate-50 dark:hover:bg-slate-800/40">
              <div className="flex items-center gap-2.5">
                <span className="w-5 h-5 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center font-bold text-[10px] font-mono text-muted-foreground">
                  {idx + 1}
                </span>
                <div>
                  <div className="font-semibold text-foreground flex items-center gap-1.5">
                    {step.iconEmoji && <span>{step.iconEmoji}</span>}
                    <span>{step.friendlyName !== step.name ? step.friendlyName : step.name}</span>
                    <span className="font-mono text-[10px] text-muted-foreground bg-slate-100 dark:bg-slate-800 px-1 py-0.2 rounded font-normal">
                      {step.name}
                    </span>
                  </div>
                  <div className="text-[10px] text-muted-foreground flex items-center gap-2">
                    <span>+{formatMs(step.startOffsetMs)}</span>
                    <span>•</span>
                    <span className="text-primary font-medium">{step.category.label}</span>
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 font-mono">
                <span className="bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded text-[11px] font-bold text-foreground">
                  {formatMs(step.durationMs)}
                </span>
                {step.status === 'error' ? (
                  <span className="px-1.5 py-0.5 rounded bg-rose-500/10 text-rose-500 text-[10px] font-bold">Lỗi</span>
                ) : (
                  <span className="px-1.5 py-0.5 rounded bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 text-[10px] font-bold">Hoàn tất</span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Footer Legend */}
      <div className="px-3 py-2 border-t border-border/40 bg-slate-50/50 dark:bg-slate-800/20 flex flex-wrap items-center justify-between gap-2 text-[10px] text-muted-foreground">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-medium text-foreground">Chú giải phân nhóm:</span>
          {Object.entries(CATEGORY_CONFIG).slice(0, 5).map(([key, cfg]) => {
            const Icon = cfg.icon;
            return (
              <span key={key} className="flex items-center gap-1">
                <span className={`w-2 h-2 rounded-full ${cfg.barClass}`} />
                <span>{cfg.label}</span>
              </span>
            );
          })}
        </div>
        <div className="italic text-[10px]">Nhấp vào từng dòng để xem tham số & kết quả trả về</div>
      </div>
    </div>
  );
}
