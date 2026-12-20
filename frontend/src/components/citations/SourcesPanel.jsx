import React, { useState, useEffect } from 'react';
import {
  BookOpen,
  Cpu,
  CloudSun,
  Globe,
  Database,
  ChevronDown,
  ExternalLink,
  FileText,
  Copy,
  Check,
  ShieldCheck,
  Clock,
  Layers,
} from 'lucide-react';
import './SourcesPanel.css';
import { mergeReceiptSources, safeSourceUrl } from '../../lib/sourceProvenance';

function sourceTime(value) {
  if (!value) return 'Chưa có thời điểm đo; không dùng thời điểm truy xuất thay thế.';
  if (!/(Z|[+-]\d{2}:?\d{2})$/i.test(value)) return `${value} (theo múi giờ nguồn; chưa có UTC offset)`;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : `${date.toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })} (GMT+7)`;
}

function ReceiptSourceCard({ source }) {
  const [expanded, setExpanded] = useState(false);
  const link = safeSourceUrl(source.url);
  const fields = (source.fields || []).filter(field => field.value != null);
  return <article className="ag-source-card">
    <button type="button" className="ag-source-card__trigger" aria-expanded={expanded} onClick={() => setExpanded(value => !value)}>
      <Database size={14} aria-hidden="true" />
      <span className="ag-source-card__summary"><span className="ag-source-card__title">{source.title || source.label || source.source_id}</span>
        <span className="ag-source-card__subtitle">{source.verification === 'declared' ? 'Chỉ khai báo tham chiếu' : 'Nguồn được ghi nhận trong kết quả thực thi'}</span></span>
      <ChevronDown size={14} aria-hidden="true" />
    </button>
    <div className="px-3 pb-3 text-xs space-y-1">
      <p>{sourceTime(source.data_time)}</p>
      {fields.map((field, index) => <p key={index}>{field.label || field.parameter}: {Array.isArray(field.value) ? field.value.join(', ') : String(field.value)}{field.unit ? ` ${field.unit}` : ''}</p>)}
      {expanded && <div className="space-y-1">
        {source.provider && <p>Nguồn cung cấp: {source.provider}</p>}
        {source.supports && <p>{source.supports}</p>}
        {link && <a href={link} target="_blank" rel="noopener noreferrer" className="ag-source-action-btn">Mở nguồn gốc <ExternalLink size={12} /></a>}
      </div>}
    </div>
  </article>;
}

const GROUP_META = {
  rag: {
    label: 'Cơ sở tri thức RAG',
    icon: BookOpen,
    tone: 'emerald',
  },
  iot: {
    label: 'Dữ liệu cảm biến IoT',
    icon: Cpu,
    tone: 'teal',
  },
  weather: {
    label: 'Dữ liệu thời tiết',
    icon: CloudSun,
    tone: 'teal',
  },
  web: {
    label: 'Nguồn thông tin trực tuyến',
    icon: Globe,
    tone: 'amber',
  },
  other: {
    label: 'Mô hình & Dữ liệu nghiệp vụ',
    icon: Database,
    tone: 'neutral',
  },
};

function getSourceIcon(sourceType, groupKey) {
  if (sourceType === 'rag_document' || groupKey === 'rag') return BookOpen;
  if (sourceType === 'iot_telemetry') return Cpu;
  if (sourceType === 'weather' || groupKey === 'weather') return CloudSun;
  if (sourceType === 'web_search' || groupKey === 'web') return Globe;
  return Database;
}

function normalizeLegacyCitation(rawItem, idx) {
  if (!rawItem) return null;
  if (typeof rawItem === 'object' && rawItem.source_type) {
    return {
      ...rawItem,
      citation_index: rawItem.citation_index || idx + 1,
      group_key: rawItem.group_key || 'other',
    };
  }
  if (typeof rawItem === 'string' && rawItem.trim()) {
    const s = rawItem.trim();
    const isUrl = /^https?:\/\//i.test(s);
    return {
      citation_index: idx + 1,
      evidence_id: `LEGACY_${idx + 1}`,
      source_type: isUrl ? 'web_search' : 'rag_document',
      group_key: isUrl ? 'web' : 'rag',
      group_label: isUrl ? GROUP_META.web.label : GROUP_META.rag.label,
      title: s,
      url: isUrl ? s : undefined,
      snippet: '',
    };
  }
  return null;
}

async function openAuthenticatedPdfAtPage(pdfUrl, physicalPage = null) {
  if (!pdfUrl) return false;
  try {
    const token =
      localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken');
    const res = await fetch(pdfUrl, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) return false;
    const blob = await res.blob();
    const pdfBlob = new Blob([blob], { type: 'application/pdf' });
    const blobUrl = URL.createObjectURL(pdfBlob);
    const targetUrl = physicalPage ? `${blobUrl}#page=${physicalPage}` : blobUrl;
    window.open(targetUrl, '_blank', 'noopener,noreferrer');
    window.setTimeout(() => URL.revokeObjectURL(blobUrl), 120000);
    return true;
  } catch {
    return false;
  }
}

function SourceItemCard({
  citation,
  isExpanded,
  isHighlighted,
  onToggle,
  onOpenDocument,
  cardDomId,
}) {
  const [copiedChunk, setCopiedChunk] = useState(false);
  const [openingPdf, setOpeningPdf] = useState(false);

  const IconComp = getSourceIcon(citation.source_type, citation.group_key);
  const idx = citation.citation_index;

  const handleCopySnippet = async (e) => {
    e.stopPropagation();
    if (!citation.snippet) return;
    try {
      await navigator.clipboard.writeText(citation.snippet);
      setCopiedChunk(true);
      window.setTimeout(() => setCopiedChunk(false), 1600);
    } catch {
      // ignore clipboard restriction
    }
  };

  const handleOpenPdfNewTab = async (e) => {
    e.stopPropagation();
    const basePdf =
      citation.pdf_url ||
      (citation.document_id && citation.has_original_pdf
        ? `/api/v1/knowledge/documents/${citation.document_id}/pdf`
        : null);
    if (!basePdf) return;
    setOpeningPdf(true);
    const ok = await openAuthenticatedPdfAtPage(basePdf, citation.physical_page);
    setOpeningPdf(false);
    if (!ok && onOpenDocument) {
      onOpenDocument(citation, 'pdf');
    }
  };

  // Build concise header badges per source type without fabricating missing metadata
  const headerPills = [];
  if (citation.source_type === 'rag_document') {
    if (citation.printed_page && citation.physical_page) {
      headerPills.push(`Trang in ${citation.printed_page} · PDF tr. ${citation.physical_page}`);
    } else if (citation.physical_page) {
      headerPills.push(`Trang ${citation.physical_page}`);
    } else if (citation.printed_page) {
      headerPills.push(`Trang ${citation.printed_page}`);
    }
    if (citation.publication_year) {
      headerPills.push(`${citation.publication_year}`);
    }
  } else if (citation.source_type === 'iot_telemetry') {
    if (citation.data_source) headerPills.push(citation.data_source);
    if (citation.freshness_label_vi) headerPills.push(citation.freshness_label_vi);
    if (citation.aggregation_method && citation.aggregation_method !== 'LATEST') {
      headerPills.push(citation.aggregation_method);
    }
  } else if (citation.source_type === 'web_search') {
    if (citation.domain) headerPills.push(citation.domain);
    if (citation.is_trusted_source) headerPills.push('Nguồn tin cậy');
  } else if (citation.data_source) {
    headerPills.push(citation.data_source);
  }

  return (
    <article
      id={cardDomId}
      className={`ag-source-card ${isExpanded ? 'is-expanded' : ''} ${
        isHighlighted ? 'is-highlighted' : ''
      }`}
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={isExpanded}
        className="ag-source-card__trigger"
      >
        <span className="ag-source-card__index" aria-label={`Nguồn số ${idx}`}>
          [{idx}]
        </span>

        <span className="ag-source-card__icon" aria-hidden="true">
          <IconComp size={14} strokeWidth={2} />
        </span>

        <span className="ag-source-card__summary">
          <span className="ag-source-card__title">{citation.title}</span>
          {citation.subtitle && (
            <span className="ag-source-card__subtitle">{citation.subtitle}</span>
          )}
        </span>

        {headerPills.length > 0 && (
          <span className="ag-source-card__pills">
            {headerPills.slice(0, 2).map((p, pIdx) => (
              <span key={pIdx} className="ag-source-pill">
                {p}
              </span>
            ))}
          </span>
        )}

        <ChevronDown
          size={15}
          aria-hidden="true"
          className={`ag-source-card__chevron ${isExpanded ? 'is-open' : ''}`}
        />
      </button>

      {isExpanded && (
        <div className="ag-source-card__details">
          {/* 1. Retrieved Chunk / Evidence Excerpt */}
          {citation.snippet && (
            <div className="ag-source-card__excerpt-block">
              <div className="ag-source-card__excerpt-header">
                <span>
                  {citation.source_type === 'rag_document'
                    ? 'Đoạn văn bản gốc đã truy xuất (Retrieved Chunk)'
                    : citation.source_type === 'iot_telemetry'
                      ? 'Bản ghi cảm biến đối chứng'
                      : 'Nội dung bằng chứng trích xuất'}
                </span>
                <button
                  type="button"
                  onClick={handleCopySnippet}
                  className="ag-source-copy-btn"
                  aria-label="Sao chép đoạn bằng chứng"
                >
                  {copiedChunk ? (
                    <>
                      <Check size={11} aria-hidden="true" />
                      <span>Đã chép</span>
                    </>
                  ) : (
                    <>
                      <Copy size={11} aria-hidden="true" />
                      <span>Sao chép</span>
                    </>
                  )}
                </button>
              </div>
              <blockquote className="ag-source-card__excerpt">
                {citation.snippet}
              </blockquote>
            </div>
          )}

          {/* 2. Source-Specific Technical Metadata */}
          {citation.source_type === 'rag_document' && (
            <dl className="ag-source-meta-grid">
              {citation.author && (
                <div className="ag-source-meta-item">
                  <dt>Tác giả / Cơ quan ban hành</dt>
                  <dd>{citation.author}</dd>
                </div>
              )}
              {(citation.publication_year || citation.publication_date) && (
                <div className="ag-source-meta-item">
                  <dt>Năm / Ngày xuất bản</dt>
                  <dd>
                    {citation.publication_date || citation.publication_year}
                  </dd>
                </div>
              )}
              {(citation.physical_page || citation.printed_page) && (
                <div className="ag-source-meta-item">
                  <dt>Vị trí trang</dt>
                  <dd>
                    {citation.printed_page && citation.physical_page
                      ? `Trang in ${citation.printed_page} (Tệp PDF trang ${citation.physical_page})`
                      : citation.physical_page
                        ? `Trang ${citation.physical_page} (PDF)`
                        : `Trang ${citation.printed_page}`}
                  </dd>
                </div>
              )}
              {citation.section && (
                <div className="ag-source-meta-item">
                  <dt>Chương / Mục</dt>
                  <dd>{citation.section}</dd>
                </div>
              )}
              {(citation.document_code || citation.document_id) && (
                <div className="ag-source-meta-item">
                  <dt>Mã tài liệu</dt>
                  <dd className="is-mono">
                    {citation.document_code
                      ? `${citation.document_code} (${String(citation.document_id || '').slice(0, 8)}…)`
                      : citation.document_id}
                  </dd>
                </div>
              )}
              {citation.chunk_id && (
                <div className="ag-source-meta-item">
                  <dt>Chunk ID</dt>
                  <dd className="is-mono">{citation.chunk_id}</dd>
                </div>
              )}
              {typeof citation.score === 'number' && (
                <div className="ag-source-meta-item">
                  <dt>
                    {citation.score_type === 'cross_encoder_rerank'
                      ? 'Điểm Reranking'
                      : 'Điểm tương đồng (Hybrid RRF)'}
                  </dt>
                  <dd className="is-mono">{citation.score.toFixed(4)}</dd>
                </div>
              )}
            </dl>
          )}

          {citation.source_type === 'iot_telemetry' && (
            <dl className="ag-source-meta-grid">
              {citation.data_source && (
                <div className="ag-source-meta-item">
                  <dt>Nguồn dữ liệu thực tế</dt>
                  <dd>{citation.data_source}</dd>
                </div>
              )}
              {citation.station_name && (
                <div className="ag-source-meta-item">
                  <dt>Trạm quan trắc</dt>
                  <dd>{citation.station_name}</dd>
                </div>
              )}
              {citation.device_id && (
                <div className="ag-source-meta-item">
                  <dt>Mã thiết bị</dt>
                  <dd className="is-mono">{citation.device_id}</dd>
                </div>
              )}
              {citation.metric_label && (
                <div className="ag-source-meta-item">
                  <dt>Thông số cảm biến</dt>
                  <dd>{citation.metric_label}</dd>
                </div>
              )}
              {citation.formatted_value && (
                <div className="ag-source-meta-item">
                  <dt>Giá trị & Đơn vị</dt>
                  <dd className="is-mono">{citation.formatted_value}</dd>
                </div>
              )}
              {citation.aggregation_method && (
                <div className="ag-source-meta-item">
                  <dt>Phương pháp tổng hợp</dt>
                  <dd className="is-mono">
                    {citation.aggregation_method}
                    {citation.sample_count && citation.sample_count > 1
                      ? ` (${citation.sample_count} bản ghi)`
                      : ''}
                  </dd>
                </div>
              )}
              {citation.recorded_at && (
                <div className="ag-source-meta-item">
                  <dt>Thời điểm cảm biến ghi nhận</dt>
                  <dd className="is-mono">
                    {citation.input_time_span || `${citation.recorded_at} (GMT+7)`}
                  </dd>
                </div>
              )}
              {citation.query_timestamp && (
                <div className="ag-source-meta-item">
                  <dt>Thời điểm thực hiện truy vấn</dt>
                  <dd className="is-mono">{citation.query_timestamp} (GMT+7)</dd>
                </div>
              )}
              {citation.query_window && (
                <div className="ag-source-meta-item">
                  <dt>Khoảng thời gian truy vấn</dt>
                  <dd className="is-mono">{citation.query_window}</dd>
                </div>
              )}
              {citation.freshness_label_vi && (
                <div className="ag-source-meta-item">
                  <dt>Độ tươi dữ liệu</dt>
                  <dd>{citation.freshness_label_vi}</dd>
                </div>
              )}
            </dl>
          )}

          {citation.source_type === 'web_search' && (
            <dl className="ag-source-meta-grid">
              {citation.domain && (
                <div className="ag-source-meta-item">
                  <dt>Website / Tổ chức phát hành</dt>
                  <dd>{citation.domain}</dd>
                </div>
              )}
              {citation.published_date && (
                <div className="ag-source-meta-item">
                  <dt>Ngày xuất bản / Cập nhật</dt>
                  <dd className="is-mono">{citation.published_date}</dd>
                </div>
              )}
              {citation.retrieved_at && (
                <div className="ag-source-meta-item">
                  <dt>Thời điểm truy xuất</dt>
                  <dd className="is-mono">{citation.retrieved_at} (GMT+7)</dd>
                </div>
              )}
              {citation.url && (
                <div className="ag-source-meta-item ag-source-meta-item--wide">
                  <dt>URL gốc</dt>
                  <dd className="is-mono ag-source-url-text">{citation.url}</dd>
                </div>
              )}
            </dl>
          )}

          {(citation.source_type === 'weather' ||
            citation.source_type === 'agronomic_model' ||
            citation.source_type === 'farm_database') && (
            <dl className="ag-source-meta-grid">
              {citation.data_source && (
                <div className="ag-source-meta-item">
                  <dt>Nguồn dữ liệu / Mô hình</dt>
                  <dd>{citation.data_source}</dd>
                </div>
              )}
              {citation.location && (
                <div className="ag-source-meta-item">
                  <dt>Khu vực áp dụng</dt>
                  <dd>{citation.location}</dd>
                </div>
              )}
              {citation.observed_at && (
                <div className="ag-source-meta-item">
                  <dt>Thời điểm quan trắc</dt>
                  <dd className="is-mono">{citation.observed_at}</dd>
                </div>
              )}
              {citation.query_timestamp && (
                <div className="ag-source-meta-item">
                  <dt>Thời điểm truy vấn</dt>
                  <dd className="is-mono">{citation.query_timestamp} (GMT+7)</dd>
                </div>
              )}
            </dl>
          )}

          {/* 3. Action Buttons (Open RAG Modal / Open PDF at Cited Page / Open Web URL) */}
          <div className="ag-source-card__actions">
            {citation.source_type === 'rag_document' && onOpenDocument && (
              <button
                type="button"
                onClick={() => onOpenDocument(citation, 'snippet')}
                className="ag-source-action-btn ag-source-action-btn--primary"
              >
                <FileText size={13} aria-hidden="true" />
                <span>Xem ngữ cảnh & Toàn văn</span>
              </button>
            )}

            {citation.source_type === 'rag_document' &&
              (citation.has_original_pdf || citation.pdf_url) && (
                <>
                  {onOpenDocument && (
                    <button
                      type="button"
                      onClick={() => onOpenDocument(citation, 'pdf')}
                      className="ag-source-action-btn"
                    >
                      <BookOpen size={13} aria-hidden="true" />
                      <span>
                        {citation.physical_page
                          ? `Xem PDF tại trang ${citation.physical_page}`
                          : 'Xem tệp PDF gốc'}
                      </span>
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={openingPdf}
                    onClick={handleOpenPdfNewTab}
                    className="ag-source-action-btn"
                  >
                    <ExternalLink size={13} aria-hidden="true" />
                    <span>
                      {openingPdf
                        ? 'Đang mở PDF…'
                        : citation.physical_page
                          ? `Mở tab PDF (Trang ${citation.physical_page})`
                          : 'Mở tab PDF gốc'}
                    </span>
                  </button>
                </>
              )}

            {citation.source_type === 'web_search' && citation.url && (
              <a
                href={citation.url}
                target="_blank"
                rel="noopener noreferrer"
                className="ag-source-action-btn ag-source-action-btn--primary"
              >
                <ExternalLink size={13} aria-hidden="true" />
                <span>Mở trang nguồn gốc</span>
              </a>
            )}
          </div>
        </div>
      )}
    </article>
  );
}

export default function SourcesPanel({
  citations = [],
  provenance = [],
  messageId = 'msg',
  activeCitationIndex = null,
  onOpenDocument = null,
}) {
  const [expandedSet, setExpandedSet] = useState(() => new Set());
  const [highlightedIdx, setHighlightedIdx] = useState(null);
  const [panelCollapsed, setPanelCollapsed] = useState(false);

  const normalizedCitations = Array.isArray(citations)
    ? citations.map(normalizeLegacyCitation).filter(Boolean)
    : [];
  const receipts = Array.isArray(provenance) ? provenance : [];
  const receiptSources = mergeReceiptSources(receipts);
  const receiptCount = receiptSources.sources.length + receiptSources.references.length;
  const missing = [...new Set(receipts.flatMap(receipt => receipt.missing || []))];

  // Expand & highlight when user clicks an inline [1], [2] citation in the message body
  useEffect(() => {
    if (!activeCitationIndex) return;
    const idxNum = Number(activeCitationIndex.index ?? activeCitationIndex);
    if (!idxNum) return;

    setPanelCollapsed(false);
    setExpandedSet((prev) => {
      const next = new Set(prev);
      next.add(idxNum);
      return next;
    });
    setHighlightedIdx(idxNum);

    const domId = `ag-cite-${messageId}-${idxNum}`;
    window.requestAnimationFrame(() => {
      const el = document.getElementById(domId);
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      }
    });

    const timer = window.setTimeout(() => setHighlightedIdx(null), 2400);
    return () => window.clearTimeout(timer);
  }, [activeCitationIndex, messageId]);

  if (normalizedCitations.length === 0 && receiptCount === 0 && missing.length === 0) {
    return null;
  }

  // Group sources by category while preserving canonical order (RAG -> IoT -> Weather -> Web -> Other)
  const orderedGroupKeys = ['rag', 'iot', 'weather', 'web', 'other'];
  const grouped = {};
  for (const c of normalizedCitations) {
    const gk = orderedGroupKeys.includes(c.group_key) ? c.group_key : 'other';
    if (!grouped[gk]) grouped[gk] = [];
    grouped[gk].push(c);
  }
  const activeGroupKeys = orderedGroupKeys.filter((k) => grouped[k]?.length > 0);
  const showCategoryHeaders = activeGroupKeys.length > 1;

  const toggleItem = (idx) => {
    setExpandedSet((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  return (
    <section
      className="ag-sources not-prose"
      aria-label="Nguồn dữ liệu và tài liệu tham chiếu"
    >
      <div className="ag-sources__header">
        <button
          type="button"
          onClick={() => setPanelCollapsed((v) => !v)}
          aria-expanded={!panelCollapsed}
          className="ag-sources__header-btn"
        >
          <ShieldCheck size={15} className="ag-sources__shield" aria-hidden="true" />
          <span className="ag-sources__heading">
            Nguồn dữ liệu & Tài liệu tham chiếu
          </span>
          <span className="ag-sources__count">
            {normalizedCitations.length + receiptCount} nguồn và tham chiếu
          </span>
          <ChevronDown
            size={14}
            aria-hidden="true"
            className={`ag-sources__chevron ${!panelCollapsed ? 'is-open' : ''}`}
          />
        </button>
      </div>

      {!panelCollapsed && (
        <div className="ag-sources__body">
          {receipts.some(receipt => receipt.data_mode) && <p className="text-xs">Chế độ dữ liệu: {[...new Set(receipts.map(receipt => receipt.data_mode).filter(Boolean))].join(', ')}</p>}
          {missing.map(message => <p key={message} className="text-xs text-muted-foreground">{message}</p>)}
          {receiptSources.sources.map(source => <ReceiptSourceCard key={`data:${source.source_id}:${source.data_time || ''}:${source.version || ''}`} source={source} />)}
          {receiptSources.references.map(source => <ReceiptSourceCard key={`reference:${source.source_id}:${source.version || ''}`} source={source} />)}
          {receipts.length > 0 && !receiptSources.references.length && <p className="text-xs text-muted-foreground">Kết quả chưa cung cấp tài liệu tham chiếu.</p>}
          {receipts.length > 0 && <details className="text-xs">
            <summary className="cursor-pointer">Chi tiết thực thi và phạm vi truy vấn</summary>
            {receipts.map((receipt, index) => <div key={receipt.execution_id || index} className="py-2">
              <p>{receipt.tool} · {receipt.execution_id}</p>
              {Object.entries(receipt.scope || {}).filter(([key]) => ['farm_id', 'device_id', 'zone_id', 'batch_id'].includes(key)).map(([key, value]) => <p key={key}>{key}: {String(value)}</p>)}
            </div>)}
          </details>}
          {activeGroupKeys.map((gk) => {
            const gMeta = GROUP_META[gk] || GROUP_META.other;
            const GroupIcon = gMeta.icon;
            const items = grouped[gk];
            return (
              <div key={gk} className="ag-sources__group">
                {showCategoryHeaders && (
                  <div className="ag-sources__group-title">
                    <GroupIcon size={13} aria-hidden="true" />
                    <span>{gMeta.label}</span>
                    <span className="ag-sources__group-badge">{items.length}</span>
                  </div>
                )}

                <div className="ag-sources__list">
                  {items.map((cite) => {
                    const idx = cite.citation_index;
                    return (
                      <SourceItemCard
                        key={`${cite.evidence_id || idx}-${idx}`}
                        citation={cite}
                        cardDomId={`ag-cite-${messageId}-${idx}`}
                        isExpanded={expandedSet.has(idx)}
                        isHighlighted={highlightedIdx === idx}
                        onToggle={() => toggleItem(idx)}
                        onOpenDocument={onOpenDocument}
                      />
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
