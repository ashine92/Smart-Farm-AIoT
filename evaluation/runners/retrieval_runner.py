"""
Retrieval Benchmark Runner.
Executes precision tests on KnowledgeRetriever (BGE-M3 + Qdrant)
against gold standard document relevance judgements and computes P@K, R@K, HitRate@K, MRR, nDCG@K.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.metrics.retrieval_metrics import (
    precision_at_k,
    recall_at_k,
    hit_rate_at_k,
    reciprocal_rank,
    mean_reciprocal_rank,
    ndcg_at_k,
)

logger = logging.getLogger("evaluation.runners.retrieval")


class RetrievalRunner:
    """Runner for retrieval benchmark using backend Docker container."""

    def __init__(self, dataset_path: Optional[Path] = None):
        self.dataset_path = dataset_path or (PROJECT_ROOT / "evaluation" / "datasets" / "gold" / "retrieval_benchmark.jsonl")

    def load_dataset(self) -> List[Dict[str, Any]]:
        records = []
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
        return records

    def run_docker_batch_retrieval(self, queries: List[str], top_k: int = 5) -> List[List[Dict[str, Any]]]:
        """Runs batch retrieval inside smartfarm-backend container for exact reproducibility."""
        script = f"""
import asyncio
import json
import sys
from app.rag.retrieval.retriever import KnowledgeRetriever

queries = {json.dumps(queries, ensure_ascii=False)}
top_k = {top_k}

async def run_batch():
    retriever = KnowledgeRetriever()
    all_results = []
    for q in queries:
        try:
            ctx = await retriever.retrieve(q, limit=top_k)
            items = []
            for ev in ctx.evidence:
                items.append({{
                    "doc_id": ev.doc_id,
                    "filename": ev.filename,
                    "title": ev.title,
                    "score": ev.score,
                    "snippet": ev.text[:200] if ev.text else ""
                }})
            all_results.append(items)
        except Exception as e:
            all_results.append([])
    print("BATCH_OUTPUT_JSON_START")
    print(json.dumps(all_results, ensure_ascii=False))
    print("BATCH_OUTPUT_JSON_END")

asyncio.run(run_batch())
"""
        cmd = ["docker", "exec", "smartfarm-backend", "python", "-c", script]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        out = proc.stdout
        if "BATCH_OUTPUT_JSON_START" not in out:
            raise RuntimeError(f"Docker batch retrieval failed: {proc.stderr}\nOutput: {out}")

        json_str = out.split("BATCH_OUTPUT_JSON_START")[1].split("BATCH_OUTPUT_JSON_END")[0].strip()
        return json.loads(json_str)

    def run(self, top_k: int = 5) -> Dict[str, Any]:
        cases = self.load_dataset()
        queries = [c["query"] for c in cases]
        batch_results = self.run_docker_batch_retrieval(queries, top_k=top_k)

        predictions = []
        all_rr = []
        p_at_1, p_at_3, p_at_5 = [], [], []
        r_at_1, r_at_3, r_at_5 = [], [], []
        hr_at_1, hr_at_3, hr_at_5 = [], [], []
        ndcg_at_3, ndcg_at_5 = [], []

        for case, retrieved_items in zip(cases, batch_results):
            cid = case["id"]
            query = case["query"]
            rel_docs = case["relevant_documents"]
            
            # Map doc_id to expected relevance grade
            relevance_map: Dict[str, int] = {d["doc_id"]: d.get("relevance", 1) for d in rel_docs}
            relevant_ids: Set[str] = set(relevance_map.keys())

            retrieved_ids = [item["doc_id"] for item in retrieved_items]
            retrieved_grades = [relevance_map.get(did, 0) for did in retrieved_ids]

            # Compute metrics
            rr = reciprocal_rank(relevant_ids, retrieved_ids)
            all_rr.append(rr)

            p1 = precision_at_k(relevant_ids, retrieved_ids, 1)
            p3 = precision_at_k(relevant_ids, retrieved_ids, 3)
            p5 = precision_at_k(relevant_ids, retrieved_ids, 5)
            p_at_1.append(p1)
            p_at_3.append(p3)
            p_at_5.append(p5)

            r1 = recall_at_k(relevant_ids, retrieved_ids, 1)
            r3 = recall_at_k(relevant_ids, retrieved_ids, 3)
            r5 = recall_at_k(relevant_ids, retrieved_ids, 5)
            r_at_1.append(r1)
            r_at_3.append(r3)
            r_at_5.append(r5)

            h1 = hit_rate_at_k(relevant_ids, retrieved_ids, 1)
            h3 = hit_rate_at_k(relevant_ids, retrieved_ids, 3)
            h5 = hit_rate_at_k(relevant_ids, retrieved_ids, 5)
            hr_at_1.append(h1)
            hr_at_3.append(h3)
            hr_at_5.append(h5)

            ndcg3 = ndcg_at_k(retrieved_grades, 3)
            ndcg5 = ndcg_at_k(retrieved_grades, 5)
            ndcg_at_3.append(ndcg3)
            ndcg_at_5.append(ndcg5)

            predictions.append({
                "id": cid,
                "query": query,
                "relevant_expected": [d["doc_id"] for d in rel_docs],
                "retrieved_doc_ids": retrieved_ids,
                "reciprocal_rank": round(rr, 4),
                "precision@3": round(p3, 4),
                "recall@3": round(r3, 4),
                "hit_rate@3": round(h3, 4),
                "ndcg@3": round(ndcg3, 4),
                "ndcg@5": round(ndcg5, 4),
                "passed": h3 > 0.0,
            })

        mrr = mean_reciprocal_rank(all_rr)
        avg = lambda lst: sum(lst) / float(len(lst)) if lst else 0.0

        return {
            "runner": "RetrievalRunner",
            "total_queries": len(cases),
            "mrr": round(mrr, 4),
            "precision@1": round(avg(p_at_1), 4),
            "precision@3": round(avg(p_at_3), 4),
            "precision@5": round(avg(p_at_5), 4),
            "recall@1": round(avg(r_at_1), 4),
            "recall@3": round(avg(r_at_3), 4),
            "recall@5": round(avg(r_at_5), 4),
            "hit_rate@1": round(avg(hr_at_1), 4),
            "hit_rate@3": round(avg(hr_at_3), 4),
            "hit_rate@5": round(avg(hr_at_5), 4),
            "ndcg@3": round(avg(ndcg_at_3), 4),
            "ndcg@5": round(avg(ndcg_at_5), 4),
            "predictions": predictions,
        }


if __name__ == "__main__":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    runner = RetrievalRunner()
    res = runner.run(top_k=5)
    print(json.dumps(res, indent=2, ensure_ascii=False))
