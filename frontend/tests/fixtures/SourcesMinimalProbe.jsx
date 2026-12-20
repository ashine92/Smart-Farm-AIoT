import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import SourcesPanel from '../../src/components/citations/SourcesPanel';
import '../../src/index.css';

const doc = { source_type: 'rag_document', document_id: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', citation_index: 1, title: 'Sổ tay canh tác dứa MD2', physical_page: 12, version: 'v1', content_hash: 'fixture-hash', snippet: 'Theo dõi độ ẩm đất và đối chiếu điều kiện thời tiết trước khi quyết định tưới.' };
const receipt = { execution_id: 'exec-private', tool: 'farm.get', data_mode: 'SIMULATED', scope: { farm_id: 'farm-private' }, data_sources: [
  { source_id: 'internal', source_type: 'database', label: 'Bản ghi McpTool', fields: [{ parameter: 'operation', value: 'SELECT' }] },
  { source_id: 'weather', source_type: 'weather', title: 'Dự báo thời tiết Open-Meteo', url: 'https://open-meteo.example.invalid/', data_time: '2026-12-19T02:00:00Z' },
  { source_id: 'sensor', source_type: 'iot_telemetry', label: 'Trạm cảm biến khu 1', data_time: '2026-12-19T02:00:00Z', fields: [{ parameter: 'moisture', value: 0, unit: '%' }] },
], references: [{ ...doc, source_id: 'document' }, { source_id: 'declared', title: 'FAO-56', verification: 'declared' }] };
function Probe() {
  const [active, setActive] = useState(null);
  window.probeDocumentCalls ||= [];
  return <main className="mx-auto max-w-3xl p-6">
    <p className="mb-4">SIMULATED — kiểm tra phần nguồn tham khảo.</p>
    <p>Kiểm tra độ ẩm tại vùng rễ và dự báo mưa trước khi lập lịch tưới.</p>
    <button type="button" className="ag-inline-cite" onClick={() => setActive({ index: 1, at: Date.now() })}>[1]</button>
    <button type="button" className="ag-inline-cite" onClick={() => setActive({ index: 2, at: Date.now() })}>[2]</button>
    <SourcesPanel messageId="probe" citations={[doc, { ...doc, citation_index: 2 }]} provenance={[receipt]} activeCitationIndex={active} onOpenDocument={(source, mode) => window.probeDocumentCalls.push({ source, mode })} />
  </main>;
}
createRoot(document.getElementById('root')).render(<Probe />);
