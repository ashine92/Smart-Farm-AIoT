"""
Central Orchestrator for RAG Evaluation.
Runs the evaluation pipeline in either 'retrieval' or 'agent' mode.
"""

import json
import logging
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Set, Tuple

# Import evaluation models and components
from tests.rag_eval.eval_models import (
    ContextRelevance,
    ContextSufficiency,
    DatasetEvalResult,
    ErrorClass,
    EvalDataset,
    EvalTestCase,
    QueryEvalResult,
    RAGDiagnostic,
    RAGStatus,
    RetrievedChunkEval,
    RetrievalSnapshot,
)
from tests.rag_eval.retrieval.retrieval_metrics import compute_all_retrieval_metrics, match_ground_truth, K_VALUES
from tests.rag_eval.retrieval.similarity_analyzer import SimilarityAnalyzer
from tests.rag_eval.retrieval.hybrid_analyzer import HybridAnalyzer
from tests.rag_eval.context.context_evaluator import ContextEvaluator
from tests.rag_eval.context.contradiction_detector import ContradictionDetector
from tests.rag_eval.chunking.chunk_analyzer import ChunkAnalyzer
from tests.rag_eval.agent.error_classifier import ErrorClassifier
from tests.rag_eval.agent.agentic_boundary import AgenticBoundaryChecker
from tests.rag_eval.generation.answer_evaluator import AnswerEvaluator


logger = logging.getLogger(__name__)


class RAGEvaluator:
    """Orchestrates the evaluation pipeline."""

    def __init__(self, mode: str, dataset_path: Path, top_k: int = 10, offline: bool = False, snapshot_path: Path = None):
        self.mode = mode
        self.dataset_path = dataset_path
        self.top_k = top_k
        self.offline = offline
        self.snapshot_path = snapshot_path

        # Sub-components
        self.similarity_analyzer = SimilarityAnalyzer()
        self.hybrid_analyzer = HybridAnalyzer()
        self.context_evaluator = ContextEvaluator()
        self.contradiction_detector = ContradictionDetector()
        self.chunk_analyzer = ChunkAnalyzer()
        self.error_classifier = ErrorClassifier()
        self.boundary_checker = AgenticBoundaryChecker()
        self.answer_evaluator = AnswerEvaluator()

        self.retriever = None
        if not self.offline:
            self._init_live_dependencies()
            
        self.offline_snapshots = {}
        if self.offline and self.snapshot_path:
            self._load_snapshots()

    def _init_live_dependencies(self):
        """Initialize production retriever (Qdrant, BGE-M3)."""
        import asyncio
        from app.rag.retrieval.retriever import KnowledgeRetriever
        # Only initialize if running in an event loop environment (handled by runner)
        self.retriever = KnowledgeRetriever()

    def _load_snapshots(self):
        """Load offline retrieval snapshots."""
        with open(self.snapshot_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            for item in data:
                snap = RetrievalSnapshot(**item)
                self.offline_snapshots[snap.query_id] = snap

    def save_snapshots(self, snapshots: List[RetrievalSnapshot], output_path: Path):
        """Save captured snapshots for offline evaluation."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump([s.model_dump(mode='json') for s in snapshots], f, ensure_ascii=False, indent=2)
            
    async def _run_live_retrieval(self, query: str) -> RetrievalSnapshot:
        """Run actual production retrieval and capture dense/sparse/hybrid."""
        from app.rag.stores.qdrant_store import qdrant_store
        
        t0 = time.time()
        # Full retrieval (hybrid + rerank)
        chunks = await self.retriever.retrieve(query, top_k=self.top_k)
        
        # To get separate dense/sparse without modifying vector_store, we run them separately
        # (In a true production setup, we'd hook into the middle of hybrid_search)
        query_vector = await self.retriever.embedding_service.encode_hybrid(query)
        dense_hits = await qdrant_store.search_dense(query_vector.dense, limit=self.top_k)
        sparse_hits = await qdrant_store.search_sparse(query_vector.sparse, limit=self.top_k)
        
        latency = (time.time() - t0) * 1000

        def _map_hits(hits, method) -> List[RetrievedChunkEval]:
            res = []
            for i, h in enumerate(hits):
                # Handle both dicts (from retriever) and Qdrant ScoredPoint objects
                if isinstance(h, dict):
                    cid = h.get("chunk_id", h.get("id", ""))
                    score = h.get("score", 0.0)
                    text = h.get("text", "")
                else:
                    cid = h.payload.get("chunk_id", "") if h.payload else ""
                    score = h.score
                    text = h.payload.get("text", "") if h.payload else ""
                    
                res.append(RetrievedChunkEval(
                    chunk_id=cid, rank=i+1, retrieval_score=score, 
                    retrieval_method=method, text_preview=text[:200]
                ))
            return res

        return RetrievalSnapshot(
            query_id="",  # Set later
            query=query,
            dense_results=_map_hits(dense_hits, "dense"),
            sparse_results=_map_hits(sparse_hits, "sparse"),
            hybrid_results=_map_hits(chunks, "hybrid"),
            latency_ms=latency
        )

    async def _run_agent(self, query: str) -> Tuple[str, float]:
        """Run the full FarmAgent."""
        from app.agents.farm_agent import FarmAgent
        import asyncio
        
        agent = FarmAgent()
        t0 = time.time()
        
        # We need to capture the generated response
        response = ""
        stop_event = asyncio.Event()
        
        # Use an ephemeral session
        session_id = f"eval_{int(time.time())}"
        
        # This calls the agent exactly as the API does
        async for chunk in agent.chat(query, session_id, "eval_user", "eval_farm"):
            # Clean agent trace injections out of the actual response text
            if "[AGENT_TRACE]" not in chunk and not chunk.startswith("\n\n🔀") and not chunk.startswith("\n⚙️"):
                 response += chunk
                 
        latency = (time.time() - t0) * 1000
        return response, latency

    async def run(self) -> DatasetEvalResult:
        """Execute the full evaluation pipeline."""
        # 1. Load dataset
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            dataset_data = json.load(f)
            dataset = EvalDataset(**dataset_data)

        results: List[QueryEvalResult] = []
        snapshots: List[RetrievalSnapshot] = []

        logger.info(f"Starting evaluation of {len(dataset.queries)} queries (Mode: {self.mode})")

        # 2. Per-query evaluation loop
        for tc in dataset.queries:
            logger.info(f"Evaluating: {tc.id} - {tc.query[:50]}...")
            
            # Boundary Check
            boundary = self.boundary_checker.check(tc)
            
            # A. Retrieval Phase
            if self.offline:
                snap = self.offline_snapshots.get(tc.id)
                if not snap:
                    logger.warning(f"No snapshot found for {tc.id}")
                    continue
            else:
                snap = await self._run_live_retrieval(tc.query)
                snap.query_id = tc.id
                snapshots.append(snap)
                
            # Annotate hybrid results with ground truth
            retrieved_chunks = snap.hybrid_results[:self.top_k]
            relevance_grades = []
            
            for chunk in retrieved_chunks:
                rel, match_type = match_ground_truth(chunk.chunk_id, chunk.document_id, tc.ground_truth_chunks)
                chunk.ground_truth_relevance = rel
                chunk.match_type = match_type
                relevance_grades.append(rel or 0)
                
            retrieved_ids = [c.chunk_id for c in retrieved_chunks]
            
            # B. Metrics Computation (Deterministic)
            metrics = compute_all_retrieval_metrics(
                tc.relevant_chunk_ids, retrieved_ids, relevance_grades
            )
            
            # C. Context Evaluation
            context_texts = [c.text_preview for c in retrieved_chunks]
            context_report = self.context_evaluator.evaluate(
                tc.query, retrieved_chunks, tc.expected_information, tc.reference_answer
            )
            
            # Conflict detection
            contradictions = self.contradiction_detector.detect(context_texts)
            if contradictions:
                context_report.contradictions = contradictions
                context_report.sufficiency = ContextSufficiency.CONTRADICTORY
                
            # Chunk Analysis
            anomalies = self.chunk_analyzer.analyze(retrieved_chunks)
            for chunk in retrieved_chunks:
                chunk.chunk_quality_flags = [a.anomaly_type for a in anomalies if a.chunk_id == chunk.chunk_id]

            # D. Agent Phase (Generation)
            gen_latency = 0.0
            generated_answer = None
            ans_report = None
            
            if self.mode == "agent" and not tc.is_negative:
                if not self.offline:
                    generated_answer, gen_latency = await self._run_agent(tc.query)
                else:
                    # In offline mode without agent snapshots, we mock it
                    generated_answer = tc.reference_answer
                    gen_latency = 100.0
                    
                ans_report = self.answer_evaluator.evaluate(
                    tc.query, generated_answer, context_texts, tc.expected_information
                )
                
            # Assemble query result
            qr = QueryEvalResult(
                test_case=tc,
                retrieved_chunks=retrieved_chunks,
                recall=metrics["recall"],
                precision=metrics["precision"],
                reciprocal_rank=metrics["reciprocal_rank"],
                ndcg=metrics["ndcg"],
                context_report=context_report,
                chunk_anomalies=anomalies,
                generated_answer=generated_answer,
                answer_report=ans_report,
                retrieval_latency_ms=snap.latency_ms,
                generation_latency_ms=gen_latency,
                total_latency_ms=snap.latency_ms + gen_latency
            )
            
            # Classify error
            qr.error_class = self.error_classifier.classify(qr)
            results.append(qr)

        # 3. Aggregate Dataset-Level Metrics
        return self._aggregate_results(dataset, results, snapshots)

    def _aggregate_results(self, dataset: EvalDataset, results: List[QueryEvalResult], snapshots: List[RetrievalSnapshot]) -> DatasetEvalResult:
        """Compute summary statistics across the dataset."""
        in_domain = [r for r in results if not r.test_case.is_negative]
        
        # Means
        def _mean(key, d_func): return sum(d_func(r).get(key, 0) for r in in_domain) / len(in_domain) if in_domain else 0.0
        
        mean_recall = {k: _mean(k, lambda r: r.recall) for k in K_VALUES}
        mean_prec = {k: _mean(k, lambda r: r.precision) for k in K_VALUES}
        mean_ndcg = {k: _mean(k, lambda r: r.ndcg) for k in K_VALUES}
        mrr = sum(r.reciprocal_rank for r in in_domain) / len(in_domain) if in_domain else 0.0
        
        # Distributions
        ctx_dist = defaultdict(int)
        err_dist = defaultdict(int)
        for r in in_domain:
            ctx_dist[r.context_report.sufficiency.value] += 1
            err_dist[r.error_class.value] += 1
            
        # Negatives
        negatives = [r for r in results if r.test_case.is_negative]
        neg_rate = sum(1 for r in negatives if r.retrieved_chunks) / len(negatives) if negatives else 0.0
        
        # Hybrid Analysis
        hybrid_report = None
        if snapshots or self.offline_snapshots:
            gt_map = {r.test_case.id: r.test_case.highly_relevant_chunk_ids for r in in_domain}
            rel_map = {r.test_case.id: {c.chunk_id: c.relevance for c in r.test_case.ground_truth_chunks} for r in in_domain}
            snaps = snapshots if snapshots else list(self.offline_snapshots.values())
            hybrid_report = self.hybrid_analyzer.compare(snaps, gt_map, rel_map)
            
        # Similarity Analysis
        sim_report = self.similarity_analyzer.analyze(results)
        
        # Diagnostics Heuristic
        status = RAGStatus.GOOD
        bottleneck = "None"
        evidence = []
        recommendations = []
        
        if mean_recall.get(5, 0) < 0.6:
            status = RAGStatus.POOR
            bottleneck = "Retrieval Recall"
            evidence.append(f"Recall@5 is critically low ({mean_recall.get(5,0):.2f})")
            recommendations.append("Adjust hybrid search weights (dense/sparse fusion).")
        elif err_dist[ErrorClass.GENERATION_ERROR.value] > len(in_domain) * 0.2:
            status = RAGStatus.NEEDS_IMPROVEMENT
            bottleneck = "LLM Generation"
            evidence.append("High rate of generation errors despite good context.")
            recommendations.append("Update Qwen system prompt to force stricter adherence to context.")
            
        if err_dist[ErrorClass.RETRIEVAL_ERROR.value] > 0:
            evidence.append(f"Found {err_dist[ErrorClass.RETRIEVAL_ERROR.value]} hard retrieval failures.")
            
        return DatasetEvalResult(
            total_queries=len(results),
            in_domain_queries=len(in_domain),
            negative_queries=len(negatives),
            tool_required_queries=len(dataset.tool_required_queries),
            mean_recall=mean_recall,
            mean_precision=mean_prec,
            mrr=mrr,
            mean_ndcg=mean_ndcg,
            context_sufficiency_dist=dict(ctx_dist),
            error_dist=dict(err_dist),
            negative_retrieval_rate=neg_rate,
            hybrid_comparison=hybrid_report,
            similarity_report=sim_report,
            per_query_results=results,
            diagnostic=RAGDiagnostic(status=status, primary_bottleneck=bottleneck, evidence=evidence, recommended_actions=recommendations)
        )
