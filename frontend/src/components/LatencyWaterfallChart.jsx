import React, { useState, useMemo, useEffect, useId, useRef } from 'react';
import {
  AlertCircle,
  Check,
  ChevronRight,
  Copy,
  RefreshCw,
} from 'lucide-react';
import { TOOL_DOCS } from '../lib/toolDocs';
import {
  buildPhaseDisplayTitle,
  extractDurationMs,
  formatDurationMs,
  isErrorStatus,
  isRunningStatus,
  partitionTraceForDisplay,
} from '../lib/chatTrace';
import './LatencyWaterfallChart.css';

const CATEGORY_LABELS = {
  farm: 'Quản trị trang trại',
  knowledge: 'Tra cứu tri thức RAG',
  vision: 'Thị giác máy tính',
  irrigation: 'Thủy lực và thiết bị',
  database: 'Dữ liệu cảm biến IoT',
  weather: 'Khí tượng',
  forecast: 'Dự báo mô hình',
  web: 'Tra cứu trực tuyến',
  llm: 'Suy luận ngôn ngữ',
  default: 'Công cụ MCP',
};

function getToolCategory(toolName = '') {
  const name = String(toolName || '').toLowerCase();
  if (name.startsWith('farm.') || name.startsWith('farm_') || name.startsWith('user.')) return 'farm';
  if (name.includes('knowledge') || name.includes('rag') || name.includes('search_doc') || name.includes('vector') || name.includes('toc') || name.includes('document') || name.includes('table.query')) return 'knowledge';
  if (name.includes('classify') || name.includes('vision') || name.includes('disease') || name.includes('image')) return 'vision';
  if (name.includes('irrigation') || name.includes('device') || name.includes('pump') || name.includes('actuat')) return 'irrigation';
  if (name.includes('database') || name.includes('sensor') || name.includes('telemetry') || name.includes('alarm')) return 'database';
  if (name.includes('weather')) return 'weather';
  if (name.includes('forecast') || name.includes('predict') || name.includes('model')) return 'forecast';
  if (name.includes('web') || name.includes('google') || name.includes('internet')) return 'web';
  if (name.includes('llm') || name.includes('inference') || name.includes('reasoning') || name.includes('generation')) return 'llm';
  return 'default';
}

function stripLeadingEmoji(text = '') {
  return String(text)
    .replace(/^[\p{Extended_Pictographic}\p{Emoji_Presentation}\uFE0F\u200D\s]+/u, '')
    .trim();
}

export default function LatencyWaterfallChart({
  traceData = [],
  totalDurationMs = null,
  title = 'Thực thi công cụ MCP',
  subtitle = 'Độ trễ và dữ liệu trao đổi từng lần thực thi công cụ nghiệp vụ',
  className = '',
  compact = false,
  showControls = true,
  embedded = false,
  defaultExpandSingle = false,
  onRetryStep = null,
  onSkipStep = null,
  isActionDisabled = false,
}) {
  const instanceId = useId();
  const waterfallTabRef = useRef(null);
  const listTabRef = useRef(null);

  const [expandedIndex, setExpandedIndex] = useState(null);
  const [copiedIndex, setCopiedIndex] = useState(null);
  const [copyErrorIndex, setCopyErrorIndex] = useState(null);
  const [viewMode, setViewMode] = useState('waterfall'); // 'waterfall' | 'list'

  const {
    normalizedSteps,
    scaleMaxMs,
    displayTotalText,
    slowestStep,
    avgStepText,
  } = useMemo(() => {
    if (!traceData || !Array.isArray(traceData) || traceData.length === 0) {
      return {
        normalizedSteps: [],
        scaleMaxMs: 0,
        displayTotalText: 'Chưa có dữ liệu',
        slowestStep: null,
        avgStepText: 'Chưa có dữ liệu',
      };
    }

    // Extract & idempotently deduplicate business MCP executions by stable `tool_call_id`
    const { mcpExecutions } = partitionTraceForDisplay(traceData);
    if (!mcpExecutions || mcpExecutions.length === 0) {
      return {
        normalizedSteps: [],
        scaleMaxMs: 0,
        displayTotalText: 'Chưa có dữ liệu',
        slowestStep: null,
        avgStepText: 'Chưa có dữ liệu',
      };
    }

    let runningOffsetMs = 0;
    const hasTimestamps = mcpExecutions.some((t) => typeof t.started_at === 'number' && Number.isFinite(t.started_at));
    let minTimestampMs = Infinity;

    if (hasTimestamps) {
      mcpExecutions.forEach((t) => {
        if (typeof t.started_at === 'number' && Number.isFinite(t.started_at)) {
          const ts = t.started_at > 1e11 ? t.started_at : t.started_at * 1000;
          if (ts < minTimestampMs) minTimestampMs = ts;
        }
      });
    }

    const steps = mcpExecutions.map((item, idx) => {
      const canonicalTool = item.tool || item.tool_name || item.name || '';
      const name = canonicalTool || buildPhaseDisplayTitle(item, idx + 1);
      const durMs = extractDurationMs(item);
      const numericDurForLayout = durMs !== null ? durMs : 0;

      let startOffsetMs = 0;
      if (typeof item.start_offset_ms === 'number' && Number.isFinite(item.start_offset_ms)) {
        startOffsetMs = Math.max(0, item.start_offset_ms);
      } else if (typeof item.started_offset_ms === 'number' && Number.isFinite(item.started_offset_ms)) {
        startOffsetMs = Math.max(0, item.started_offset_ms);
      } else if (hasTimestamps && typeof item.started_at === 'number' && Number.isFinite(minTimestampMs)) {
        const ts = item.started_at > 1e11 ? item.started_at : item.started_at * 1000;
        startOffsetMs = Math.max(0, ts - minTimestampMs);
      } else {
        startOffsetMs = runningOffsetMs;
      }
      runningOffsetMs = Math.max(runningOffsetMs, startOffsetMs + numericDurForLayout);

      const categoryKey = getToolCategory(name);
      const categoryLabel = CATEGORY_LABELS[categoryKey] || CATEGORY_LABELS.default;

      const running = isRunningStatus(item.status);
      const isPendingConfirm = String(item.status || '').toLowerCase() === 'pending_confirmation';
      const isError = !running && !isPendingConfirm && isErrorStatus(item);

      const status = running
        ? 'running'
        : isError
        ? 'error'
        : isPendingConfirm
        ? 'pending_confirmation'
        : 'success';

      const statusLabel = String(item.status || '').toLowerCase() === 'blocked' ? 'Bị chặn' : running
        ? 'Đang xử lý'
        : isError
        ? 'Lỗi thực thi'
        : isPendingConfirm
        ? 'Chờ xác nhận'
        : 'Hoàn tất';

      const doc = TOOL_DOCS[name];
      const rawFriendly = doc?.name ? stripLeadingEmoji(doc.name) : name;
      const friendlyName = rawFriendly || name;

      const rawArgs = item.arguments || item.args || item.input_data || item.parameters || {};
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
        if (
          (trimmed.startsWith('{') && trimmed.endsWith('}')) ||
          (trimmed.startsWith('[') && trimmed.endsWith(']'))
        ) {
          try {
            rawResult = JSON.parse(trimmed);
          } catch {
            // Preserve raw string if non-JSON
          }
        }
      }

      const stableId = item.tool_call_id || item.execution_id || item.id || `exec-${idx + 1}`;

      return {
        id: String(stableId),
        toolCallId: item.tool_call_id || item.execution_id || null,
        evidenceId: item.evidence_id || null,
        retryAttempt: item.retry_attempt || null,
        retryReason: item.retry_reason || null,
        index: idx + 1,
        stepCode: String(idx + 1).padStart(2, '0'),
        name,
        friendlyName,
        dataSource: item.data_source || 'Smart Farm Core',
        durationMs: durMs, // `null` when unavailable/running, `0` when genuine 0ms, `>0` otherwise
        durationText: formatDurationMs(durMs, status),
        hasMeasuredDuration: durMs !== null,
        startOffsetMs: Math.max(0, startOffsetMs),
        endOffsetMs: Math.max(0, startOffsetMs + numericDurForLayout),
        status,
        statusLabel,
        categoryKey,
        categoryLabel,
        args: rawArgs,
        result: rawResult,
        errorMessage: item.error_message || item.error || null,
        raw: item,
      };
    });

    const measuredSteps = steps.filter((s) => s.hasMeasuredDuration);
    const anyRunning = steps.some((s) => s.status === 'running');
    const sumMeasuredMs = measuredSteps.reduce((acc, s) => acc + s.durationMs, 0);
    const maxEndMs = steps.reduce((max, s) => Math.max(max, s.endOffsetMs), 0);

    const hasExplicitTotal =
      typeof totalDurationMs === 'number' && Number.isFinite(totalDurationMs) && totalDurationMs >= 0;

    let effectiveTotalMs = null;
    if (hasExplicitTotal) {
      effectiveTotalMs = Math.max(totalDurationMs, sumMeasuredMs);
    } else if (measuredSteps.length > 0) {
      effectiveTotalMs = Math.max(maxEndMs, sumMeasuredMs);
    }

    const totalText =
      effectiveTotalMs !== null
        ? formatDurationMs(effectiveTotalMs, anyRunning ? 'running' : 'success')
        : anyRunning
        ? 'Đang xử lý'
        : 'Chưa có dữ liệu';

    const avgText =
      measuredSteps.length > 0
        ? formatDurationMs(sumMeasuredMs / measuredSteps.length, 'success')
        : anyRunning
        ? 'Đang xử lý'
        : 'Chưa có dữ liệu';

    let slowest = null;
    if (measuredSteps.length > 1) {
      measuredSteps.forEach((s) => {
        if (!slowest || s.durationMs > slowest.durationMs) {
          slowest = s;
        }
      });
    }

    const axisScaleMs =
      effectiveTotalMs !== null && effectiveTotalMs > 0 ? effectiveTotalMs : 0;

    return {
      normalizedSteps: steps,
      scaleMaxMs: axisScaleMs,
      displayTotalText: totalText,
      slowestStep: slowest,
      avgStepText: avgText,
    };
  }, [traceData, totalDurationMs]);

  useEffect(() => {
    const firstErrorIdx = normalizedSteps.findIndex((s) => s.status === 'error');
    if (firstErrorIdx >= 0) {
      setExpandedIndex(firstErrorIdx);
    } else if (defaultExpandSingle && normalizedSteps.length === 1) {
      setExpandedIndex(0);
    } else {
      setExpandedIndex(null);
    }
  }, [normalizedSteps, defaultExpandSingle]);

  const handleCopy = async (text, index) => {
    const serialized = typeof text === 'string' ? text : JSON.stringify(text, null, 2);
    try {
      await navigator.clipboard.writeText(serialized);
      setCopyErrorIndex(null);
      setCopiedIndex(index);
      setTimeout(() => setCopiedIndex(null), 1800);
    } catch {
      setCopyErrorIndex(index);
      setTimeout(() => setCopyErrorIndex(null), 2200);
    }
  };

  const handleTabKeyDown = (e) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault();
      if (viewMode === 'waterfall') {
        setViewMode('list');
        listTabRef.current?.focus();
      } else {
        setViewMode('waterfall');
        waterfallTabRef.current?.focus();
      }
    }
  };

  if (!normalizedSteps || normalizedSteps.length === 0) {
    return (
      <div className={`wf-empty not-prose ${className}`.trim()}>
        Chưa ghi nhận lần thực thi công cụ MCP nghiệp vụ trong lượt phản hồi này.
      </div>
    );
  }

  const ticks =
    scaleMaxMs > 0
      ? [0, 0.25, 0.5, 0.75, 1.0].map((ratio) => ({
          ratio,
          label: formatDurationMs(scaleMaxMs * ratio, 'success'),
          pct: ratio * 100,
        }))
      : [];

  const gridLines = [25, 50, 75];
  const waterfallTabId = `${instanceId}-tab-waterfall`;
  const listTabId = `${instanceId}-tab-list`;
  const panelId = `${instanceId}-panel`;

  const renderInspector = (step, idx) => {
    const ratioPct =
      step.hasMeasuredDuration && scaleMaxMs > 0
        ? ((step.durationMs / scaleMaxMs) * 100).toFixed(1)
        : null;
    const isArgsCopied = copiedIndex === `args-${idx}`;
    const isArgsErr = copyErrorIndex === `args-${idx}`;
    const isResCopied = copiedIndex === `res-${idx}`;
    const isResErr = copyErrorIndex === `res-${idx}`;

    return (
      <div
        id={`${instanceId}-detail-${idx}`}
        className="wf-inspector"
        role="region"
        aria-label={`Chi tiết thực thi ${step.index}: ${step.name}`}
      >
        <dl className="wf-meta-dl">
          {step.toolCallId && (
            <div className="wf-meta-pair">
              <dt>Mã thực thi:</dt>
              <dd className="is-mono">{step.toolCallId}</dd>
            </div>
          )}
          <div className="wf-meta-pair">
            <dt>Nguồn dữ liệu:</dt>
            <dd>{step.dataSource}</dd>
          </div>
          <div className="wf-meta-pair">
            <dt>Phân nhóm:</dt>
            <dd>{step.categoryLabel}</dd>
          </div>
          <div className="wf-meta-pair">
            <dt>Khởi chạy:</dt>
            <dd className="is-mono">+{formatDurationMs(step.startOffsetMs, 'success')}</dd>
          </div>
          <div className="wf-meta-pair">
            <dt>Thời lượng:</dt>
            <dd className="is-mono">{step.durationText}</dd>
          </div>
          {step.evidenceId && (
            <div className="wf-meta-pair">
              <dt>Bằng chứng:</dt>
              <dd className="is-mono">{step.evidenceId}</dd>
            </div>
          )}
          {step.retryAttempt && (
            <div className="wf-meta-pair">
              <dt>Thử lại:</dt>
              <dd className="is-mono">
                Lần #{step.retryAttempt}
                {step.retryReason ? ` (${step.retryReason})` : ''}
              </dd>
            </div>
          )}
          {normalizedSteps.length > 1 && ratioPct !== null && (
            <div className="wf-meta-pair">
              <dt>Tỷ trọng:</dt>
              <dd className="is-mono">{ratioPct}%</dd>
            </div>
          )}
        </dl>

        <div className="wf-payload-grid">
          <div className="wf-payload-col">
            <div className="wf-payload-head">
              <span className="wf-payload-title">Tham số đầu vào</span>
              <button
                type="button"
                onClick={() => handleCopy(step.args || {}, `args-${idx}`)}
                className={`wf-btn ${isArgsCopied ? 'is-success' : ''} ${isArgsErr ? 'is-error' : ''}`.trim()}
              >
                {isArgsCopied ? <Check size={12} aria-hidden="true" /> : <Copy size={12} aria-hidden="true" />}
                <span>{isArgsCopied ? 'Đã chép' : isArgsErr ? 'Không chép được' : 'Sao chép'}</span>
              </button>
            </div>
            <pre className="wf-code">{JSON.stringify(step.args || {}, null, 2)}</pre>
          </div>

          {step.result !== null && step.result !== undefined && step.result !== '' && (
            <div className="wf-payload-col">
              <div className="wf-payload-head">
                <span className="wf-payload-title">Kết quả trả về</span>
                <button
                  type="button"
                  onClick={() => handleCopy(step.result, `res-${idx}`)}
                  className={`wf-btn ${isResCopied ? 'is-success' : ''} ${isResErr ? 'is-error' : ''}`.trim()}
                >
                  {isResCopied ? <Check size={12} aria-hidden="true" /> : <Copy size={12} aria-hidden="true" />}
                  <span>{isResCopied ? 'Đã chép' : isResErr ? 'Không chép được' : 'Sao chép'}</span>
                </button>
              </div>
              <pre className="wf-code">
                {typeof step.result === 'object' ? JSON.stringify(step.result, null, 2) : String(step.result)}
              </pre>
            </div>
          )}
        </div>

        {step.errorMessage && (
          <div className="wf-error-box" role="alert">
            <div>
              <strong>Lỗi thực thi công cụ:</strong> {step.errorMessage}
            </div>
            {(onRetryStep || onSkipStep) && (
              <div className="wf-error-actions">
                {onRetryStep && (
                  <button
                    type="button"
                    disabled={isActionDisabled}
                    onClick={() => onRetryStep(step.raw, idx)}
                    className="wf-btn wf-btn--primary"
                  >
                    <RefreshCw size={12} aria-hidden="true" />
                    <span>Thử lại với gợi ý khác</span>
                  </button>
                )}
                {onSkipStep && (
                  <button
                    type="button"
                    disabled={isActionDisabled}
                    onClick={() => onSkipStep(step.raw, idx)}
                    className="wf-btn"
                  >
                    <span>Bỏ qua bước gọi công cụ</span>
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    );
  };

  return (
    <section
      className={`wf-trace not-prose ${embedded ? 'wf-trace--embedded' : ''} ${className}`.trim()}
      aria-label={title}
    >
      <header className="wf-header">
        <div className="wf-header__titles">
          <h4 className="wf-title">{title}</h4>
          {!compact && subtitle && <p className="wf-subtitle">{subtitle}</p>}
        </div>

        <div className="wf-header__controls">
          <dl className="wf-stats">
            <div className="wf-stat">
              <dt className="wf-stat__label">Tổng:</dt>
              <dd className="wf-stat__value">{displayTotalText}</dd>
            </div>

            <div className="wf-stat">
              <dt className="wf-stat__label">Lần thực thi:</dt>
              <dd className="wf-stat__value">{normalizedSteps.length}</dd>
            </div>

            {normalizedSteps.length > 1 && (
              <div className="wf-stat">
                <dt className="wf-stat__label">Trung bình:</dt>
                <dd className="wf-stat__value">{avgStepText}</dd>
              </div>
            )}

            {slowestStep && slowestStep.durationMs > 0 && (
              <div className="wf-stat">
                <dt className="wf-stat__label">Chậm nhất:</dt>
                <dd className="wf-stat__value">
                  <span className="wf-stat__code" title={slowestStep.name}>
                    {slowestStep.name}
                  </span>{' '}
                  ({slowestStep.durationText})
                </dd>
              </div>
            )}
          </dl>

          {showControls && (
            <div
              className="wf-tabs"
              role="tablist"
              aria-label="Chế độ xem tiến trình thực thi"
              onKeyDown={handleTabKeyDown}
            >
              <button
                ref={waterfallTabRef}
                id={waterfallTabId}
                type="button"
                role="tab"
                aria-selected={viewMode === 'waterfall'}
                aria-controls={panelId}
                tabIndex={viewMode === 'waterfall' ? 0 : -1}
                onClick={() => setViewMode('waterfall')}
                className="wf-tab"
              >
                Dòng thời gian
              </button>
              <button
                ref={listTabRef}
                id={listTabId}
                type="button"
                role="tab"
                aria-selected={viewMode === 'list'}
                aria-controls={panelId}
                tabIndex={viewMode === 'list' ? 0 : -1}
                onClick={() => setViewMode('list')}
                className="wf-tab"
              >
                Bảng số liệu
              </button>
            </div>
          )}
        </div>
      </header>

      <div
        id={panelId}
        role="tabpanel"
        aria-labelledby={viewMode === 'waterfall' ? waterfallTabId : listTabId}
      >
        {viewMode === 'waterfall' ? (
          <div className="wf-scroll">
            <div className="wf-matrix">
              <div className="wf-ruler">
                <div className="wf-ruler__col-head">Công cụ thực thi</div>
                <div className="wf-ruler__scale" aria-hidden="true">
                  {ticks.map((t, i) => {
                    const edgeClass =
                      i === 0 ? 'wf-tick--start' : i === ticks.length - 1 ? 'wf-tick--end' : '';
                    return (
                      <span
                        key={t.pct}
                        className={`wf-tick ${edgeClass}`.trim()}
                        style={{ left: `${t.pct}%` }}
                      >
                        {t.label}
                      </span>
                    );
                  })}
                </div>
                <div className="wf-ruler__col-head wf-ruler__col-head--end">Độ trễ</div>
              </div>

              <div className="wf-rows">
                {normalizedSteps.map((step, idx) => {
                  const isExpanded = expandedIndex === idx;
                  const isDominantSlow =
                    normalizedSteps.length > 1 &&
                    step.hasMeasuredDuration &&
                    scaleMaxMs > 0 &&
                    slowestStep?.id === step.id &&
                    step.durationMs >= scaleMaxMs * 0.55 &&
                    step.durationMs > 250;

                  const leftPercent =
                    scaleMaxMs > 0
                      ? Math.min(98, Math.max(0, (step.startOffsetMs / scaleMaxMs) * 100))
                      : 0;
                  const widthPercent = !step.hasMeasuredDuration
                    ? step.status === 'running'
                      ? Math.min(100 - leftPercent, 22)
                      : 2
                    : scaleMaxMs > 0
                    ? Math.min(
                        100 - leftPercent,
                        Math.max(1.5, (step.durationMs / scaleMaxMs) * 100)
                      )
                    : 2;

                  let barVariant = '';
                  if (step.status === 'error') {
                    barVariant = 'wf-bar--error';
                  } else if (step.status === 'running') {
                    barVariant = 'wf-bar--running';
                  } else if (!step.hasMeasuredDuration) {
                    barVariant = 'wf-bar--nodata';
                  } else if (isDominantSlow) {
                    barVariant = 'wf-bar--slow';
                  } else if (idx % 3 === 1) {
                    barVariant = 'wf-bar--tone-2';
                  } else if (idx % 3 === 2) {
                    barVariant = 'wf-bar--tone-3';
                  }

                  return (
                    <div key={step.id} className="wf-item" data-tool-call-id={step.id}>
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        aria-controls={`${instanceId}-detail-${idx}`}
                        onClick={() => setExpandedIndex(isExpanded ? null : idx)}
                        className={`wf-row-btn ${isExpanded ? 'wf-row-btn--expanded' : ''} ${
                          step.status === 'error' ? 'wf-row-btn--error' : ''
                        }`.trim()}
                      >
                        <div className="wf-step-id">
                          <ChevronRight size={14} aria-hidden="true" className="wf-step-chevron" />
                          <span className="wf-step-num">{step.stepCode}</span>
                          <div className="wf-step-text">
                            <span
                              className="wf-step-title"
                              title={`${step.friendlyName} (${step.name})`}
                            >
                              {step.friendlyName}
                            </span>
                            {step.friendlyName !== step.name && (
                              <span className="wf-step-code">{step.name}</span>
                            )}
                          </div>
                        </div>

                        <div
                          className="wf-lane"
                          role="img"
                          aria-label={`Thực thi ${step.index} ${step.name}: bắt đầu tại +${formatDurationMs(
                            step.startOffsetMs,
                            'success'
                          )}, thời lượng ${step.durationText}`}
                        >
                          <div className="wf-lane__grid" aria-hidden="true">
                            {gridLines.map((pct) => (
                              <span
                                key={pct}
                                className="wf-lane__line"
                                style={{ left: `${pct}%` }}
                              />
                            ))}
                          </div>
                          <div className="wf-lane__rail">
                            <div
                              className={`wf-bar ${barVariant}`.trim()}
                              style={{
                                left: `${leftPercent}%`,
                                width: `${widthPercent}%`,
                              }}
                            />
                          </div>
                        </div>

                        <div className="wf-readout">
                          <span className="wf-readout__dur">{step.durationText}</span>
                          {step.status === 'error' ? (
                            <span className="wf-readout__err">
                              <AlertCircle size={11} aria-hidden="true" />
                              <span>Lỗi</span>
                            </span>
                          ) : step.status === 'running' ? (
                            <span className="wf-readout__offset">Đang chạy</span>
                          ) : (
                            <span className="wf-readout__offset">
                              +{formatDurationMs(step.startOffsetMs, 'success')}
                            </span>
                          )}
                        </div>
                      </button>

                      {isExpanded && renderInspector(step, idx)}
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        ) : (
          <div className="wf-scroll">
            <table className="wf-table">
              <thead>
                <tr>
                  <th>Bước</th>
                  <th>Công cụ</th>
                  <th className="is-optional">Phân nhóm</th>
                  <th className="is-num is-optional">Khởi chạy</th>
                  <th className="is-num">Thời lượng</th>
                  <th className="is-num">Trạng thái</th>
                </tr>
              </thead>
              <tbody>
                {normalizedSteps.map((step, idx) => {
                  const isExpanded = expandedIndex === idx;
                  const chipClass =
                    step.status === 'error'
                      ? 'wf-state-chip--err'
                      : step.status === 'running'
                      ? 'wf-state-chip--running'
                      : 'wf-state-chip--ok';
                  return (
                    <React.Fragment key={step.id}>
                      <tr
                        data-tool-call-id={step.id}
                        tabIndex={0}
                        aria-expanded={isExpanded}
                        onClick={() => setExpandedIndex(isExpanded ? null : idx)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setExpandedIndex(isExpanded ? null : idx);
                          }
                        }}
                        className="wf-table__row"
                      >
                        <td className="wf-num-cell wf-num-cell--muted">{step.stepCode}</td>
                        <td>
                          <div className="wf-step-text">
                            <span className="wf-step-title">{step.friendlyName}</span>
                            {step.friendlyName !== step.name && (
                              <span className="wf-step-code">{step.name}</span>
                            )}
                          </div>
                        </td>
                        <td className="is-optional">{step.categoryLabel}</td>
                        <td className="is-num is-optional wf-num-cell wf-num-cell--muted">
                          +{formatDurationMs(step.startOffsetMs, 'success')}
                        </td>
                        <td className="is-num wf-num-cell">{step.durationText}</td>
                        <td className="is-num">
                          <span className={`wf-state-chip ${chipClass}`}>
                            {step.status === 'error' && <AlertCircle size={12} aria-hidden="true" />}
                            <span>{step.statusLabel}</span>
                          </span>
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr>
                          <td colSpan={6} style={{ padding: 0 }}>
                            {renderInspector(step, idx)}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
