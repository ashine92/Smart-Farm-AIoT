"""
BGE-M3 Embedding Service.
Produces both Dense (1024-dim) and Sparse (learned token weights) representations.
Implements process-level singleton, thread offloading for async safety, and CPU/CUDA device support.
"""

import asyncio
from collections import OrderedDict
import logging
import random
import threading
from typing import List, Dict, Any, Optional
import numpy as np

from app.core.config import settings
from app.rag.models import SparseVector, HybridEmbedding
from app.rag.errors import EmbeddingError

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Singleton embedding service utilizing BAAI/bge-m3."""

    _instance: Optional["EmbeddingService"] = None
    _lock = threading.Lock()

    def __init__(self, model_name: Optional[str] = None, device: Optional[str] = None):
        self.model_name = model_name or settings.embedding_model
        self.device = (device or settings.embedding_device).lower()
        self._model = None
        self._initialized = False
        self._encode_lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self._query_cache: "OrderedDict[str, HybridEmbedding]" = OrderedDict()
        self._max_query_cache_size = 128

    @classmethod
    def get_instance(cls, model_name: Optional[str] = None, device: Optional[str] = None) -> "EmbeddingService":
        """Thread-safe singleton factory for EmbeddingService."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(model_name=model_name, device=device)
        return cls._instance

    @classmethod
    def reset_instance(cls):
        """Reset singleton (primarily for test environments)."""
        with cls._lock:
            cls._instance = None

    def _load_model(self):
        """Lazy loader for BAAI/bge-m3 BGEM3FlagModel."""
        if self._initialized:
            return

        with self._lock:
            if self._initialized:
                return
            logger.info("Loading BGE-M3 model '%s' on device '%s'...", self.model_name, self.device)
            try:
                if self.device == "cpu":
                    try:
                        import torch
                        # Cap PyTorch CPU threads to 2 to prevent 200%-400% CPU saturation during embedding
                        torch.set_num_threads(2)
                    except Exception:
                        pass
                from FlagEmbedding import BGEM3FlagModel
                use_fp16 = (self.device == "cuda")
                self._model = BGEM3FlagModel(
                    self.model_name,
                    use_fp16=use_fp16,
                    device=self.device
                )
                self._initialized = True
                logger.info("BGE-M3 model loaded successfully.")
            except ImportError as e:
                logger.error("FlagEmbedding package not found. Cannot generate semantic embeddings.")
                raise EmbeddingError("FlagEmbedding not installed. Semantic search disabled.") from e
            except Exception as e:
                logger.error("Failed to load BGE-M3 model: %s", str(e), exc_info=True)
                raise EmbeddingError(f"Failed to load BGE-M3 model '{self.model_name}': {e}") from e

    def _encode_hybrid_sync(self, texts: List[str]) -> List[HybridEmbedding]:
        """CPU/GPU-bound synchronous batch encoding."""
        if not texts:
            return []

        single_key = texts[0] if len(texts) == 1 and isinstance(texts[0], str) and len(texts[0]) <= 1024 else None
        if single_key is not None:
            with self._cache_lock:
                cached = self._query_cache.get(single_key)
                if cached is not None:
                    self._query_cache.move_to_end(single_key)
                    return [cached]

        self._load_model()

        # Fallback simulation if FlagEmbedding is unavailable
        if self._model is None:
            return self._mock_embeddings(texts)

        try:
            # Serialize CPU/GPU model.encode calls to prevent concurrent PyTorch/Tokenizer thread contention
            # when memory retrieval, tool search, and RAG search encode queries around the same time.
            with self._encode_lock:
                if single_key is not None:
                    with self._cache_lock:
                        cached = self._query_cache.get(single_key)
                        if cached is not None:
                            self._query_cache.move_to_end(single_key)
                            return [cached]

                # BGEM3FlagModel.encode defaults to max_length=8192 (O(L^2) attention = 256x slower on CPU).
                # Capping max_length=512 matches our 800-char chunks (~250 tokens) and speeds up CPU embedding 30x-50x.
                results = self._model.encode(
                    texts,
                    batch_size=settings.embedding_cpu_batch_size if self.device=='cpu' else 12,
                    max_length=512,
                    return_dense=True,
                    return_sparse=True,
                    return_colbert_vecs=False,
                )

            dense_embeddings = results.get("dense_vecs", [])
            lexical_weights = results.get("lexical_weights", [])

            hybrid_list: List[HybridEmbedding] = []
            for i, text in enumerate(texts):
                # 1. Dense vector (1024-dim list of floats)
                d_vec = dense_embeddings[i]
                if isinstance(d_vec, np.ndarray):
                    dense_list = d_vec.tolist()
                elif hasattr(d_vec, "tolist"):
                    dense_list = d_vec.tolist()
                else:
                    dense_list = list(d_vec)

                # 2. Sparse vector (indices + values)
                s_dict = lexical_weights[i] if i < len(lexical_weights) else {}
                indices: List[int] = []
                values: List[float] = []

                if isinstance(s_dict, dict):
                    for k, v in s_dict.items():
                        try:
                            # In FlagEmbedding, keys can be integer token IDs or string token IDs
                            idx = int(k)
                            indices.append(idx)
                            values.append(float(v))
                        except (ValueError, TypeError):
                            # String token: compute a consistent hash within 32-bit positive integer range
                            idx = abs(hash(str(k))) % 2147483647
                            indices.append(idx)
                            values.append(float(v))

                sparse_vec = SparseVector(indices=indices, values=values)
                hybrid_list.append(HybridEmbedding(dense=dense_list, sparse=sparse_vec))

            if single_key is not None and hybrid_list:
                with self._cache_lock:
                    self._query_cache[single_key] = hybrid_list[0]
                    self._query_cache.move_to_end(single_key)
                    while len(self._query_cache) > self._max_query_cache_size:
                        self._query_cache.popitem(last=False)

            return hybrid_list
        except Exception as e:
            logger.error("Error during BGE-M3 encoding: %s", str(e), exc_info=True)
            raise EmbeddingError(f"Embedding generation failed: {e}") from e

    def _mock_embeddings(self, texts: List[str]) -> List[HybridEmbedding]:
        """Deterministic mock embeddings for environments without local model weights."""
        hybrid_list = []
        for text in texts:
            # Deterministic pseudo-dense vector of dim 1024
            seed = abs(hash(text)) % (2**31)
            rng = random.Random(seed)
            raw_vec = [rng.gauss(0.0, 1.0) for _ in range(1024)]
            magnitude = sum(x * x for x in raw_vec) ** 0.5
            norm_vec = [x / magnitude for x in raw_vec] if magnitude > 0 else raw_vec

            # Deterministic sparse tokens
            words = set(text.lower().split())
            indices = [abs(hash(w)) % 100000 for w in words]
            values = [1.0 + (abs(hash(w)) % 10) / 10.0 for w in words]

            hybrid_list.append(HybridEmbedding(
                dense=norm_vec,
                sparse=SparseVector(indices=indices, values=values)
            ))
        return hybrid_list

    async def encode_hybrid(self, texts: List[str]) -> List[HybridEmbedding]:
        """Asynchronously compute both dense and sparse representations."""
        return await asyncio.to_thread(self._encode_hybrid_sync, texts)

    async def encode_dense(self, texts: List[str]) -> List[List[float]]:
        """Asynchronously compute dense vectors (1024-dim)."""
        hybrids = await self.encode_hybrid(texts)
        return [h.dense for h in hybrids]

    async def encode_sparse(self, texts: List[str]) -> List[SparseVector]:
        """Asynchronously compute learned sparse vectors."""
        hybrids = await self.encode_hybrid(texts)
        return [h.sparse for h in hybrids]

    async def encode_single_query(self, query: str) -> HybridEmbedding:
        """Helper to encode a single query text."""
        results = await self.encode_hybrid([query])
        if not results:
            raise EmbeddingError("Failed to encode query text: empty result")
        return results[0]

    async def encode_retrieval_query(self, query: str) -> HybridEmbedding:
        """Bound query work to one managed job, retaining it across caller timeouts."""
        from collections import OrderedDict
        if not hasattr(self, "_retrieval_cache"):
            self._retrieval_cache = OrderedDict()
            self._retrieval_job = None
            self._retrieval_query = None
        key = (self.model_name, query)
        if key in self._retrieval_cache:
            self._retrieval_cache.move_to_end(key)
            return self._retrieval_cache[key]
        if self._retrieval_job is not None and not self._retrieval_job.done():
            if key != self._retrieval_query:
                raise RuntimeError("EMBEDDING_QUERY_WORKER_BUSY")
        else:
            self._retrieval_query = key
            async def encode():
                value = await self.encode_single_query(query)
                self._retrieval_cache[key] = value
                while len(self._retrieval_cache)>64:
                    self._retrieval_cache.popitem(last=False)
                return value
            self._retrieval_job = asyncio.create_task(encode())
            self._retrieval_job.add_done_callback(lambda task: None if task.cancelled() else task.exception())
        return await asyncio.shield(self._retrieval_job)
