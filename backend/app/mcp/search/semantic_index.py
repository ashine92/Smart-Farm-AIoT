"""Cached multilingual tool vectors; no vector database or extra model required."""

import asyncio
from collections import OrderedDict
import hashlib
import json
import logging
import math
from pathlib import Path
from typing import Optional

from app.mcp.core.types import MCPTool

logger = logging.getLogger(__name__)

def tool_search_text(tool: MCPTool) -> str:
    return "\n".join(filter(None, [
        tool.name, tool.description, tool.operation_kind,
        tool.category, " ".join(tool.aliases), " ".join(tool.tags), tool.additional_search_text,
        json.dumps(tool.inputSchema.model_dump(), sort_keys=True, ensure_ascii=False), tool.version,
    ]))


def unit_vector(values):
    vector = [float(v) for v in values]
    norm = math.sqrt(sum(v * v for v in vector))
    if not vector or not math.isfinite(norm) or norm == 0:
        raise ValueError("Invalid tool embedding")
    return [v / norm for v in vector]


class ToolSemanticIndex:
    """One embedding job at a time, persisted catalog, bounded in-memory query cache.

    Caller timeouts leave the current job running so repeated requests cannot start
    unbounded CPU workers. Until it completes callers can fall back to BM25.
    """

    def __init__(self, embedding_service=None, cache_path: Optional[Path] = None):
        self.embedding_service = embedding_service
        self.cache_path = cache_path
        self.fingerprint = None
        self.vectors = {}
        self.queries = OrderedDict()
        self._task = None
        self._task_key = None
        self.catalog_text = {}

    def _service(self):
        if self.embedding_service is None:
            from app.rag.embeddings.bge_m3 import EmbeddingService
            self.embedding_service = EmbeddingService.get_instance()
        return self.embedding_service

    async def rank(self, query: Optional[str], tools: list[MCPTool], *, ready_only=False):
        if not tools:
            return {}
        service = self._service()
        catalog = {t.name: tool_search_text(t) for t in tools}
        if ready_only:
            # Request path never builds a catalog. A filtered user/selection
            # subset reuses the process-wide startup catalog without reindexing.
            if not self.fingerprint or any(self.catalog_text.get(k) != v for k, v in catalog.items()):
                raise RuntimeError("Tool catalog warmup pending")
            catalog = self.catalog_text
        fingerprint = hashlib.sha256(json.dumps(
            [service.model_name, catalog], sort_keys=True, ensure_ascii=False,
        ).encode()).hexdigest()
        if ready_only and fingerprint != self.fingerprint:
            raise RuntimeError("Tool embedding model changed; warmup pending")
        key = (fingerprint, query)
        if self._task is not None and not self._task.done():
            if key != self._task_key:
                raise RuntimeError("Tool embedding worker busy")
        else:
            self._task_key = key
            self._task = asyncio.create_task(self._rank(query, catalog, fingerprint))
            # Retrieve failures even if the request already timed out.
            self._task.add_done_callback(lambda task: None if task.cancelled() else task.exception())
        return await asyncio.shield(self._task)

    async def _rank(self, query, catalog, fingerprint):
        if self.fingerprint != fingerprint:
            cached = None
            if self.cache_path and self.cache_path.exists():
                try:
                    cached = json.loads(await asyncio.to_thread(self.cache_path.read_text, encoding="utf-8"))
                    if (not isinstance(cached, dict)
                            or cached.get("fingerprint") != fingerprint
                            or not isinstance(cached.get("vectors"), dict)
                            or set(cached["vectors"]) != set(catalog)):
                        cached = None
                    if cached:
                        cached["vectors"] = {k: unit_vector(v) for k, v in cached["vectors"].items()}
                        if len({len(v) for v in cached["vectors"].values()}) != 1:
                            cached = None
                except (OSError, ValueError, KeyError, TypeError):
                    cached = None
            if cached:
                vectors = cached["vectors"]
            else:
                encoded = await self._service().encode_dense(list(catalog.values()))
                if len(encoded) != len(catalog):
                    raise ValueError("Incomplete tool embeddings")
                vectors = {name: unit_vector(v) for name, v in zip(catalog, encoded)}
                if len({len(v) for v in vectors.values()}) != 1:
                    raise ValueError("Inconsistent tool embedding dimensions")
                if self.cache_path:
                    try:
                        await asyncio.to_thread(self._save, fingerprint, vectors)
                    except OSError as exc:
                        logger.warning("Could not persist tool embeddings: %s", exc)
            self.vectors = vectors
            self.catalog_text = catalog
            self.fingerprint = fingerprint
            self.queries.clear()
            logger.info("Tool semantic catalog ready: %d tools (%s)", len(vectors), self._service().model_name)

        if query is None:
            return {}
        if query not in self.queries:
            encoded = await self._service().encode_dense([query])
            self.queries[query] = unit_vector(encoded[0])
            if len(self.queries) > 128:
                self.queries.popitem(last=False)
        self.queries.move_to_end(query)
        qvec = self.queries[query]
        if any(len(v) != len(qvec) for v in self.vectors.values()):
            raise ValueError("Query/catalog embedding dimension mismatch")
        return {name: sum(a * b for a, b in zip(qvec, vec)) for name, vec in self.vectors.items()}

    def _save(self, fingerprint, vectors):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.cache_path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"fingerprint": fingerprint, "vectors": vectors}), encoding="utf-8")
        temporary.replace(self.cache_path)
