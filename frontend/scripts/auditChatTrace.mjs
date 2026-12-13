// Replay actual SSE and snapshots through the production reducer and React UI.
import { readFile, writeFile, mkdtemp, rm } from 'node:fs/promises';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { rolldown } from 'rolldown';

const entry = fileURLToPath(new URL('./__audit-trace.jsx', import.meta.url)).replaceAll('\\', '/');
const component = fileURLToPath(new URL('../src/components/ExecutionContextPanel.jsx', import.meta.url));
const reducer = fileURLToPath(new URL('../src/lib/chatTrace.js', import.meta.url));
const source = `import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {MessageExecutionDrawer} from ${JSON.stringify(component)};
export * from ${JSON.stringify(reducer)};
export const render = (trace,requestDurationMs) => renderToStaticMarkup(React.createElement(MessageExecutionDrawer,{trace,requestDurationMs}));`;
const bundle = await rolldown({input: entry, platform: 'node', plugins: [{
  name: 'audit-real-sse',
  resolveId(id) { if (id.replaceAll('\\', '/') === entry) return entry; if (id.endsWith('.css')) return '\0css'; },
  load(id) { if (id === entry) return source; if (id === '\0css') return 'export default {};'; },
}]});
const {output} = await bundle.generate({format: 'esm'});
const temporary = await mkdtemp(join(tmpdir(), 'farm-sse-audit-'));
try {
  const compiled = join(temporary, 'audit.mjs');
  await writeFile(compiled, output[0].code);
  const {render, upsertTraceEvent, reconcileTraceSnapshot, partitionTraceForDisplay} = await import(pathToFileURL(compiled).href);
  const reportPath = process.argv[2] || fileURLToPath(new URL('../../backend/reports/farm_chat_real_3_runs.json', import.meta.url));
  const report = JSON.parse(await readFile(reportPath, 'utf8'));
  for (const run of report.runs) {
    let state = [];
    let maxRows = 0;
    const ownership = [];
    for (const event of run.events) {
      const apply = () => {
        if (event.trace_event) state = upsertTraceEvent(state, event.trace_event, run.request_id);
        if (event.tool_event) state = upsertTraceEvent(state, event.tool_event, run.request_id);
        if (event.snapshot) state = reconcileTraceSnapshot(state, event.snapshot, run.request_id);
      };
      apply();
      apply(); // Explicit replay: must be idempotent, never hides real distinct calls.
      maxRows = Math.max(maxRows, partitionTraceForDisplay(state).mcpExecutions.length);
      if (event.tool_event || event.trace_event?.phase === 'execution') {
        const item = event.tool_event || event.trace_event;
        ownership.push({sse_id: event.sse_id, source_event_id: item.event_id,
          tool_call_id: item.tool_call_id, status: item.status});
      }
    }
    const partition = partitionTraceForDisplay(state);
    const html = render(state, run.http_total_ms);
    const rows = [...html.matchAll(/data-tool-call-id="([^"]+)"/g)].map(match => match[1]);
    run.frontend = {rendered_execution_rows: rows.length, tool_call_ids: rows,
      orchestration_rows: partition.orchestrationPhases.length,
      max_execution_rows_during_stream_and_replay: maxRows, execution_event_ownership: ownership,
      anonymous_steps: /step_\d+/.test(html), verification: 'production React SSR + actual SSE replay; no mocked trace'};
    run.passed &&= rows.length === run.counts.registry_execute && maxRows === 1 && !run.frontend.anonymous_steps;
    await writeFile(reportPath.replace('.json', `_run_${run.iteration}.html`), html);
    console.log(JSON.stringify({iteration: run.iteration, counts: run.counts, frontend: run.frontend, passed: run.passed}));
  }
  await writeFile(reportPath, JSON.stringify(report, null, 2));
  if (!report.runs.every(run => run.passed)) process.exitCode = 1;
} finally {
  await bundle.close();
  await rm(temporary, {recursive: true});
}
