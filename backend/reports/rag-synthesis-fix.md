# RAG synthesis verification — 2026-12-13

The stored query was: “các lần bón diễn ra khi nào và phân đạm, kali được chia thế nào?”

The original trace contained three retrieved source chunks, then `SYNTHESIS_DECISION_BUDGET`.
The synthesizer compared total model calls with the acquisition decision limit and never
read the retrieved evidence. Its fallback displayed two short excerpts and incorrectly
presented both questions as unverified.

The updated synthesizer has bounded generation/repair and one bounded targeted reread,
sharing the existing turn deadline independently of acquisition decisions. It retains
source bodies, titles, sections, and document groups. Unsupported claims are rejected
individually; supported parts survive malformed output, wrong numbers, or repair failure.
An empty model answer can trigger rereading the same evidence, without acquiring new
sources. Generation failure is distinguished from genuinely missing source content.

Numeric checks retain cultivar, stage, table row, quantity/unit, fertilizer/share, and
document boundaries. PDF line wraps are joined within the same logical entry. An explicit
cross-reference such as “lượng bón tương tự lần 2” is retained rather than converted into
new numeric assertions. The ambiguous OCR fragment “toàn bộ lượng lần còn lại” is omitted
when clear fertilizer shares follow; the original source remains unchanged.

For a single schedule, the timing and fertilizer shares must come from the same document.
Comparisons remain separated and attributed to their respective documents. A narrow reread
handles the case where the model mentions fertilizer shares under timing but leaves the
separate fertilizer question empty.

## Verification

- 145 targeted tests passed, including Qwen and Azure orchestration, partial answers,
  source attribution, malformed JSON parts, budget exhaustion, OCR, PDF line wraps,
  alternate cultivars, swapped fertilizers, units, fractions, and table rows.
- The real local Ollama replay used the original stored tool outputs without new retrieval,
  tool execution, paid providers, or chat-history writes.
- Replay outcome: `validated`, both requested parts answered, no missing parts.
- The final cited source was the MD2 manual (2019), physical PDF page 8. Shares from the
  unrelated production-stage protocol were not incorporated.
- Full replay inputs, model JSON outputs, answer, citations, and validation events are in
  [rag-synthesis-replay.json](rag-synthesis-replay.json).

These checks reject identifiable scope/number errors; they are not a general semantic
entailment proof. Model failures retain explicit generation-error status instead of
publishing unverified prose or raw chunk excerpts as the answer.
