import React, { useEffect, useState } from 'react';
import { BookOpen, ChevronDown, ExternalLink, FileText, Database, CloudSun, Cpu } from 'lucide-react';
import { sourceRows, sourceDate } from '../../lib/sourcePresentation';
import './SourcesPanel.css';
import './SourcesPanelMinimal.css';

const icons = { 'Tài liệu': FileText, 'Thời tiết': CloudSun, 'Cảm biến': Cpu };
const previewText = text => text.length > 280 ? `${text.slice(0, 280).trim()}…` : text;

function SourceRow({ row, messageId, active, onOpenDocument }) {
  const [expanded, setExpanded] = useState(false);
  useEffect(() => { if (active) setExpanded(true); }, [active]);
  const Icon = icons[row.kind] || Database;
  const canOpenDocument = Boolean(onOpenDocument && row.document && !row.declared);
  const hasDetail = Boolean(row.snippet || row.declared || row.dataTime || row.page || canOpenDocument || row.url);
  const heading = <><Icon size={16} aria-hidden="true" /><span className="sf-source__name">{row.title}</span><span className="sf-source__kind">{row.kind}</span>{hasDetail && <ChevronDown size={14} aria-hidden="true" className="sf-source__chevron" />}</>;
  const id = row.citationIndex ? `ag-cite-${messageId}-${row.citationIndex}` : undefined;
  if (!hasDetail) return <li className="sf-source" id={id}><div className="sf-source__heading">{heading}</div></li>;
  return <li className="sf-source" id={id}>
    <details open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary className="sf-source__heading">{heading}</summary>
      <div className="sf-source__detail">
        {row.declared && <p className="sf-source__note">Tài liệu tham khảo được khai báo, chưa đối chiếu trực tiếp.</p>}
        {row.page && <p className="sf-source__note">Trang {row.page}</p>}
        {sourceDate(row.dataTime) && <p className="sf-source__note">Ghi nhận: {sourceDate(row.dataTime)}</p>}
        {row.snippet && <p className="sf-source__excerpt">{previewText(row.snippet)}</p>}
        <div className="sf-source__actions">
          {canOpenDocument && <button type="button" className="sf-source__link" onClick={() => onOpenDocument(row.source, 'snippet')}><BookOpen size={14} aria-hidden="true" />Xem tài liệu</button>}
          {row.url && !canOpenDocument && <a className="sf-source__link" href={row.url} target="_blank" rel="noopener noreferrer">Mở nguồn<ExternalLink size={13} aria-hidden="true" /></a>}
        </div>
      </div>
    </details>
  </li>;
}

export default function SourcesPanel({ citations = [], provenance = [], messageId = 'msg', activeCitationIndex = null, onOpenDocument = null }) {
  const [expanded, setExpanded] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const rows = sourceRows(citations, provenance);
  const activeIndex = Number(activeCitationIndex?.index ?? activeCitationIndex) || null;
  const targetIndex = rows.find(row => row.citationIndices.includes(activeIndex))?.citationIndex;
  useEffect(() => {
    if (!activeIndex) return;
    setExpanded(true); setShowAll(true);
    const frame = window.requestAnimationFrame(() => document.getElementById(`ag-cite-${messageId}-${targetIndex}`)?.scrollIntoView({ behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'nearest' }));
    return () => window.cancelAnimationFrame(frame);
  }, [activeCitationIndex, messageId, activeIndex, targetIndex]);
  const receipts = Array.isArray(provenance) ? provenance : [];
  const legacyMissing = receipts.some(receipt => receipt.missing?.length);
  if (!rows.length && !legacyMissing) return null;
  const simulated = receipts.some(receipt => receipt.data_mode === 'SIMULATED');
  const visibleRows = showAll ? rows : rows.slice(0, 3);
  return <section className="sf-sources not-prose" aria-label="Nguồn dữ liệu và tài liệu tham chiếu">
    <details open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
      <summary className="sf-sources__summary">
        <BookOpen size={16} aria-hidden="true" /><span>Nguồn tham khảo</span>
        {rows.length > 0 && <span className="sf-sources__count">{rows.length}</span>}
        {simulated && <span className="sf-sources__notice">Mô phỏng</span>}
        <ChevronDown size={14} className="sf-sources__chevron" aria-hidden="true" />
      </summary>
      {rows.length ? <ul className="sf-sources__list">{visibleRows.map(row => <SourceRow key={row.key} row={row} messageId={messageId} active={row.citationIndices.includes(activeIndex) ? activeCitationIndex : null} onOpenDocument={onOpenDocument} />)}</ul> : <p className="sf-sources__empty">Câu trả lời này chưa lưu thông tin nguồn.</p>}
      {rows.length > 3 && <button type="button" className="sf-sources__more" aria-expanded={showAll} onClick={() => setShowAll(value => !value)}>{showAll ? 'Thu gọn danh sách' : `Xem thêm ${rows.length - 3} nguồn`}</button>}
    </details>
  </section>;
}
