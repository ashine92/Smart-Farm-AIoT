import { mergeReceiptSources, safeSourceUrl } from './sourceProvenance.js';

const systemLabel = /^(bản ghi|table|record)\s|^(src[_-]|[a-f0-9]{24,}$)/i;
const friendlyRecords = { Farm: 'Thông tin nông trại', Telemetry: 'Dữ liệu cảm biến', Alarm: 'Cảnh báo nông trại', Device: 'Thông tin thiết bị', FarmLog: 'Nhật ký canh tác', User: 'Thông tin tài khoản' };

export function presentSource(source, key, reference = false) {
  const type = source.source_type || '';
  const document = Boolean(source.document_id || type === 'rag_document');
  const weather = /weather|forecast/.test(type);
  const sensor = /telemetry|sensor|iot/.test(type);
  const url = safeSourceUrl(source.url);
  let title = source.title || source.label || '';
  if (systemLabel.test(title)) {
    const record = title.replace(/^(bản ghi|table|record)\s+/i, '');
    title = friendlyRecords[record] || 'Dữ liệu hệ thống';
  }
  if (!title) title = document ? 'Tài liệu tham khảo' : weather ? 'Dự báo thời tiết' : sensor ? 'Dữ liệu cảm biến' : url ? new URL(url, 'http://localhost').hostname : 'Dữ liệu nông trại';
  const kind = document ? 'Tài liệu' : weather ? 'Thời tiết' : sensor ? 'Cảm biến' : reference ? 'Tham khảo' : url ? 'Trang web' : 'Dữ liệu';
  return { key, title, kind, url, document, source, citationIndex: source.citation_index, declared: source.verification === 'declared', snippet: source.snippet || source.excerpt || '', page: source.physical_page || source.printed_page || null, dataTime: source.data_time || source.observed_at || source.recorded_at || null };
}

export function sourceRows(citations = [], provenance = []) {
  const rows = [], identities = new Map();
  const add = (source, reference, key) => {
    if (!source || typeof source !== 'object') return;
    const identity = source.document_id ? `doc:${source.document_id}:${source.version || ''}:${source.content_hash || ''}:${source.physical_page || source.printed_page || ''}`
      : source.url ? `url:${source.url}:${source.version || ''}` : source.source_id ? `source:${source.source_id}:${source.version || ''}:${source.content_hash || ''}:${source.data_time || ''}` : key;
    const existing = identities.get(identity);
    if (existing) {
      if (source.citation_index && !existing.citationIndices.includes(source.citation_index)) existing.citationIndices.push(source.citation_index);
      return;
    }
    const row = presentSource(source, key, reference);
    row.citationIndices = source.citation_index ? [source.citation_index] : [];
    identities.set(identity, row);
    rows.push(row);
  };
  (Array.isArray(citations) ? citations : []).forEach((item, index) => {
    const source = typeof item === 'string' ? { title: item, source_type: /^https?:\/\//i.test(item) ? 'web_search' : 'rag_document', url: /^https?:\/\//i.test(item) ? item : undefined } : item;
    if (source) add({ ...source, citation_index: source.citation_index || index + 1 }, false, `citation-${index}`);
  });
  const merged = mergeReceiptSources(Array.isArray(provenance) ? provenance : []);
  merged.sources.forEach((source, index) => add(source, false, `data-${index}`));
  merged.references.forEach((source, index) => add(source, true, `reference-${index}`));
  return rows;
}

export function sourceDate(value) {
  if (!value) return null;
  if (!/(Z|[+-]\d{2}:?\d{2})$/i.test(value)) return String(value);
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric' });
}
