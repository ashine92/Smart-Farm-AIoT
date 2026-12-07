# Knowledge-to-web fallback

Qwen and Azure native/generic MCP execution share `maybe_fallback_to_web`.
After `knowledge.search`, the backend calls `web.search` once when:

- status is `no_results`, `below_threshold`, or `retrieval_error`;
- `has_sufficient_evidence` is explicitly false; or
- status is `success` but both `documents` and `evidence` are empty.

Successful sufficient RAG results are retained. Error-flagged tool results
(including permission failures), malformed RAG output, missing queries and stopped
requests do not trigger fallback. Web execution retains registry permissions,
timeouts and controlled-search policy. Both tool executions retain their own trace
entries; web evidence is never relabeled as an internal approved document.

Only HTTP(S) search-result URLs with a hostname, no credentials/whitespace and
nonempty snippets are accepted as web evidence. Citation validation removes
model-invented links. Used web citations append clickable source URLs to the final
response even if the model omitted the links. These are provider-returned source
links, not a claim that the backend downloaded or independently fact-checked the
full page. Empty, blocked or failed web search produces no web citations.
