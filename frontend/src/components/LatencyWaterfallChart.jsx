import React, { useState, useMemo, useEffect, useId, useRef } from 'react';
import {
  AlertCircle,
  Check,
  ChevronRight,
  Copy,
  RefreshCw,
} from 'lucide-react';
import { TOOL_DOCS } from '../lib/toolDocs';
import './LatencyWaterfallChart.css';

const CATEGORY_LABELS = {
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
  const name = toolName.toLowerCase();
  if (name.includes('knowledge') || name.includes('rag') || name.includes('search_doc') || name.includes('vector') || name.includes('toc') || name.includes('document')) return 'knowledge';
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

function formatMs(ms) {
  if (ms === undefined || ms === null || Number.isNaN(ms)) return '0ms';
  if (ms >= 1000) {
    return `${(ms / 1000).toFixed(2)}s`;
  }
  return `${Math.round(ms)}ms`;
}

export default function LatencyWaterfallChart({
  traceData = [],
  totalDurationMs = null,
  title = 'Tiến trình thực thi công cụ MCP',
  subtitle = 'Độ trễ và dữ liệu trao đổi từng bước gọi công cụ',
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

  const { normalizedSteps, calculatedTotalMs, slowestStep, avgStepMs } = useMemo(() => {
    if (!traceData || !Array.isArray(traceData) || traceData.length === 0) {
      return { normalizedSteps: [], calculatedTotalMs: 0, slowestStep: null, avgStepMs: 0 };
    }

    let runningOffsetMs = 0;
    const hasTimestamps = traceData.some((t) => t.started_at);
    let minTimestampMs = Infinity;

    if (hasTimestamps) {
      traceData.forEach((t) => {
        if (t.started_at) {
          const ts = t.started_at > 1e11 ? t.started_at : t.started_at * 1000;
          if (ts < minTimestampMs) minTimestampMs = ts;
        }
      });
    }

    const steps = traceData.map((item, idx) => {
      const name = item.tool || item.tool_name || item.name || `step_${idx + 1}`;

      let durMs = 0;
      if (item.duration_ms !== undefined && item.duration_ms !== null) {
        durMs = Number(item.duration_ms);
      } else if (typeof item.duration === 'number') {
        durMs = item.duration < 15 ? item.duration * 1000 : item.duration;
      } else if (typeof item.duration === 'string') {
        durMs = parseFloat(item.duration) || 0;
      }

      let startOffsetMs = 0;
      if (item.start_offset_ms !== undefined) {
        startOffsetMs = Number(item.start_offset_ms);
      } else if (hasTimestamps && item.started_at && Number.isFinite(minTimestampMs)) {
        const ts = item.started_at > 1e11 ? item.started_at : item.started_at * 1000;
        startOffsetMs = Math.max(0, ts - minTimestampMs);
      } else {
        startOffsetMs = runningOffsetMs;
        runningOffsetMs += durMs;
      }

      const categoryKey = getToolCategory(name);
      const categoryLabel = CATEGORY_LABELS[categoryKey] || CATEGORY_LABELS.default;
      const statusUpper = String(item.status || 'success').toUpperCase();
      const isError =
        Boolean(item.is_error) ||
        Boolean(item.error) ||
        Boolean(item.error_message) ||
        statusUpper === 'ERROR' ||
        statusUpper === 'FAIL' ||
        statusUpper === 'FAILED' ||
        statusUpper === 'TIMEOUT';

      const doc = TOOL_DOCS[name];
      const rawFriendly = doc?.name ? stripLeadingEmoji(doc.name) : name;
      const friendlyName = rawFriendly || name;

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
            // Preserve raw string if non-JSON
          }
        }
      }

      return {
        id: item.id || item.execution_id || `step-${idx}`,
        index: idx + 1,
        stepCode: String(idx + 1).padStart(2, '0'),
        name,
        friendlyName,
        dataSource: item.data_source || 'Smart Farm Core',
        durationMs: Math.max(0, durMs),
        startOffsetMs: Math.max(0, startOffsetMs),
        endOffsetMs: Math.max(0, startOffsetMs + durMs),
        status: isError ? 'error' : 'success',
        statusLabel: isError ? 'Lỗi thực thi' : 'Hoàn tất',
        categoryKey,
        categoryLabel,
        args: rawArgs,
        result: rawResult,
        errorMessage: item.error_message || item.error || null,
        raw: item,
      };
    });

    const maxEndMs = steps.reduce((max, s) => Math.max(max, s.endOffsetMs), 0);
    const finalTotalMs =
      totalDurationMs && totalDurationMs > maxEndMs
        ? totalDurationMs
        : maxEndMs > 0
        ? maxEndMs
        : 100;

    let slowest = null;
    if (steps.length > 1) {
      steps.forEach((s) => {
        if (!slowest || s.durationMs > slowest.durationMs) {
          slowest = s;
        }
      });
    }

    const totalCalculated = steps.reduce((acc, s) => acc + s.durationMs, 0);
    const avgMs = steps.length > 0 ? totalCalculated / steps.length : 0;

    return {
      normalizedSteps: steps,
      calculatedTotalMs: finalTotalMs,
      slowestStep: slowest,
      avgStepMs: avgMs,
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
        Chưa ghi nhận bước gọi công cụ MCP trong lượt phản hồi này.
      </div>
    );
  }

  const ticks = [0, 0.25, 0.5, 0.75, 1.0].map((ratio) => ({
    ratio,
    label: formatMs(calculatedTotalMs * ratio),
    pct: ratio * 100,
  }));

  const gridLines = [25, 50, 75];
  const waterfallTabId = `${instanceId}-tab-waterfall`;
  const listTabId = `${instanceId}-tab-list`;
  const panelId = `${instanceId}-panel`;

  const renderInspector = (step, idx) => {
    const ratioPct =
      calculatedTotalMs > 0 ? ((step.durationMs / calculatedTotalMs) * 100).toFixed(1) : '0.0';
    const isArgsCopied = copiedIndex === `args-${idx}`;
    const isArgsErr = copyErrorIndex === `args-${idx}`;
    const isResCopied = copiedIndex === `res-${idx}`;
    const isResErr = copyErrorIndex === `res-${idx}`;

    return (
      <div
        id={`${instanceId}-detail-${idx}`}
        className="wf-inspector"
        role="region"
        aria-label={`Chi tiết bước ${step.index}: ${step.name}`}
      >
        <dl className="wf-meta-dl">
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
            <dd className="is-mono">+{formatMs(step.startOffsetMs)}</dd>
          </div>
          <div className="wf-meta-pair">
            <dt>Thời lượng:</dt>
            <dd className="is-mono">{formatMs(step.durationMs)}</dd>
          </div>
          {normalizedSteps.length > 1 && (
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
              <dd className="wf-stat__value">{formatMs(calculatedTotalMs)}</dd>
            </div>

            <div className="wf-stat">
              <dt className="wf-stat__label">Số bước:</dt>
              <dd className="wf-stat__value">{normalizedSteps.length}</dd>
            </div>

            {normalizedSteps.length > 1 && (
              <div className="wf-stat">
                <dt className="wf-stat__label">Trung bình:</dt>
                <dd className="wf-stat__value">{formatMs(avgStepMs)}</dd>
              </div>
            )}

            {slowestStep && slowestStep.durationMs > 0 && (
              <div className="wf-stat">
                <dt className="wf-stat__label">Chậm nhất:</dt>
                <dd className="wf-stat__value">
                  <span className="wf-stat__code" title={slowestStep.name}>
                    {slowestStep.name}
                  </span>{' '}
                  ({formatMs(slowestStep.durationMs)})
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
                    slowestStep?.id === step.id &&
                    step.durationMs >= calculatedTotalMs * 0.55 &&
                    step.durationMs > 250;

                  const leftPercent = Math.min(
                    98,
                    Math.max(0, (step.startOffsetMs / calculatedTotalMs) * 100)
                  );
                  const widthPercent = Math.min(
                    100 - leftPercent,
                    Math.max(1.5, (step.durationMs / calculatedTotalMs) * 100)
                  );

                  let barVariant = '';
                  if (step.status === 'error') {
                    barVariant = 'wf-bar--error';
                  } else if (isDominantSlow) {
                    barVariant = 'wf-bar--slow';
                  } else if (idx % 3 === 1) {
                    barVariant = 'wf-bar--tone-2';
                  } else if (idx % 3 === 2) {
                    barVariant = 'wf-bar--tone-3';
                  }

                  return (
                    <div key={step.id} className="wf-item">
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
                          aria-label={`Bước ${step.index} ${step.name}: bắt đầu tại +${formatMs(
                            step.startOffsetMs
                          )}, kéo dài ${formatMs(step.durationMs)}`}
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
                          <span className="wf-readout__dur">{formatMs(step.durationMs)}</span>
                          {step.status === 'error' ? (
                            <span className="wf-readout__err">
                              <AlertCircle size={11} aria-hidden="true" />
                              <span>Lỗi</span>
                            </span>
                          ) : (
                            <span className="wf-readout__offset">
                              +{formatMs(step.startOffsetMs)}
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
                  return (
                    <React.Fragment key={step.id}>
                      <tr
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
                          +{formatMs(step.startOffsetMs)}
                        </td>
                        <td className="is-num wf-num-cell">{formatMs(step.durationMs)}</td>
                        <td className="is-num">
                          <span
                            className={`wf-state-chip ${
                              step.status === 'error' ? 'wf-state-chip--err' : 'wf-state-chip--ok'
                            }`}
                          >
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
