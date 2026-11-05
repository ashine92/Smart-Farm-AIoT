import React, { useState, useEffect } from 'react';
import { Activity, Clock, ShieldAlert, Cpu, Zap, RefreshCw, ChevronDown, ChevronRight, Server, FileText } from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import LatencyWaterfallChart from '../components/LatencyWaterfallChart';

export default function AIObservability() {
  const [stats, setStats] = useState(null);
  const [traces, setTraces] = useState([]);
  const [loading, setLoading] = useState(true);
  const [expandedTraceId, setExpandedTraceId] = useState(null);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [statsRes, tracesRes] = await Promise.all([
        api.get('/observability/stats').catch(() => null),
        api.get('/observability/traces?limit=30').catch(() => []),
      ]);
      setStats(statsRes || {});
      setTraces(Array.isArray(tracesRes) ? tracesRes : []);
    } catch (err) {
      toast.error('Không thể tải dữ liệu giám sát AI Observability');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
    const timer = setInterval(fetchData, 15000);
    return () => clearInterval(timer);
  }, []);

  const toggleExpand = (traceId) => {
    setExpandedTraceId(prev => (prev === traceId ? null : traceId));
  };

  return (
    <div className="space-y-6">
      {/* Top Banner & Refresh */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-bold text-slate-800 dark:text-slate-100 flex items-center gap-2">
            <Activity className="w-5 h-5 text-emerald-500" />
            Giám sát Runtime AI & Phân tích Độ trễ (AI Observability)
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Theo dõi phân tán thời gian thực, số lượng token, độ trễ p50/p95 và các chốt chặn an toàn Guardrails
          </p>
        </div>
        <button
          onClick={fetchData}
          disabled={loading}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs font-medium hover:bg-slate-50 dark:hover:bg-slate-700 transition"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Làm mới
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs mb-2">
            <span>Tổng số Request</span>
            <Server className="w-4 h-4 text-blue-500" />
          </div>
          <div className="text-2xl font-bold text-slate-800 dark:text-slate-100">
            {stats?.total_requests ?? 0}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">Lượt tương tác Agent</div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs mb-2">
            <span>Độ trễ Trung bình / p50</span>
            <Clock className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="text-2xl font-bold text-slate-800 dark:text-slate-100">
            {stats?.p50_latency_ms ? `${(stats.p50_latency_ms / 1000).toFixed(2)}s` : '0.00s'}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            p95: {stats?.p95_latency_ms ? `${(stats.p95_latency_ms / 1000).toFixed(2)}s` : '0.00s'}
          </div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs mb-2">
            <span>Tỷ lệ Fallback</span>
            <Zap className="w-4 h-4 text-amber-500" />
          </div>
          <div className="text-2xl font-bold text-slate-800 dark:text-slate-100">
            {stats?.fallback_rate_pct ?? 0}%
          </div>
          <div className="text-[11px] text-slate-400 mt-1">Chuyển giao SLA an toàn</div>
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-4 shadow-sm">
          <div className="flex items-center justify-between text-slate-500 text-xs mb-2">
            <span>Vi phạm Guardrails</span>
            <ShieldAlert className="w-4 h-4 text-rose-500" />
          </div>
          <div className="text-2xl font-bold text-slate-800 dark:text-slate-100">
            {stats?.guardrail_violation_count ?? 0}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">Chặn tự động (Fail-closed)</div>
        </div>
      </div>

      {/* Traces Explorer */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 shadow-sm space-y-4">
        <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">
          Lịch sử Truy vết Phân tán (Distributed Traces Explorer)
        </h3>

        {traces.length === 0 ? (
          <p className="text-xs text-slate-400 py-6 text-center">Chưa có trace nào được ghi nhận</p>
        ) : (
          <div className="space-y-2">
            {traces.map((tr) => {
              const isExpanded = expandedTraceId === tr.trace_id;
              return (
                <div
                  key={tr.trace_id}
                  className="border border-slate-100 dark:border-slate-800 rounded-lg p-3 bg-slate-50/50 dark:bg-slate-800/30 text-xs space-y-2 transition"
                >
                  <div
                    onClick={() => toggleExpand(tr.trace_id)}
                    className="flex items-center justify-between cursor-pointer"
                  >
                    <div className="flex items-center gap-2">
                      {isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                      <span className="font-mono text-slate-500 font-bold">{tr.trace_id.slice(0, 8)}</span>
                      <span className="px-2 py-0.5 rounded bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 font-semibold">
                        {tr.model}
                      </span>
                      {tr.fallback_triggered && (
                        <span className="px-2 py-0.5 rounded bg-amber-100 text-amber-700 font-semibold">
                          FALLBACK
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-4 text-slate-500">
                      <span>TTFT: {tr.ttft_ms ? `${(tr.ttft_ms / 1000).toFixed(2)}s` : 'N/A'}</span>
                      <span className="font-semibold text-slate-700 dark:text-slate-300">
                        Tổng: {(tr.total_duration_ms / 1000).toFixed(2)}s
                      </span>
                    </div>
                  </div>

                  {/* Expanded Spans Details */}
                  {isExpanded && (
                    <div className="pt-2 border-t border-slate-200 dark:border-slate-700 mt-2 space-y-2 pl-2">
                      <div className="grid grid-cols-2 gap-2 text-[11px] text-slate-500">
                        <div>Tool Search Latency: {tr.latency_breakdown?.tool_search_ms ?? 0} ms</div>
                        <div>Tool Execution Latency: {tr.latency_breakdown?.tool_execution_ms ?? 0} ms</div>
                        <div>LLM Inference Latency: {tr.latency_breakdown?.llm_inference_ms ?? 0} ms</div>
                        <div>Total Tokens: {tr.tokens?.total_tokens ?? 0} ({tr.tokens?.provenance})</div>
                      </div>

                      {/* Latency Waterfall / Gantt Chart */}
                      <LatencyWaterfallChart
                        traceData={
                          tr.spans && tr.spans.length > 0
                            ? tr.spans
                            : [
                                { name: 'knowledge.search (RAG)', duration_ms: tr.latency_breakdown?.tool_search_ms || 15, status: 'success' },
                                { name: 'mcp.tool_execution', duration_ms: tr.latency_breakdown?.tool_execution_ms || 45, status: 'success' },
                                { name: 'llm.inference_generation', duration_ms: tr.latency_breakdown?.llm_inference_ms || tr.total_duration_ms || 350, status: 'success' },
                              ]
                        }
                        totalDurationMs={tr.total_duration_ms}
                        title={`Dòng thời gian Gantt Trace: ${tr.trace_id.slice(0, 8)}`}
                        subtitle="Trực quan hóa thời gian thực thi từng span trong pipeline"
                        compact={true}
                        className="mt-2"
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

