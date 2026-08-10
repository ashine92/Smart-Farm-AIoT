"""
RAG Evaluation Benchmark Runner for Smart Farm AIoT.
Measures Retrieval Precision@K, Keyword Hit Rate, Specificity Accuracy, and Latency (ms).
"""

import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, Any, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.rag.retriever import KnowledgeRetriever
from app.rag.models import RAGContext

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("RAG_Eval")


async def run_evaluation(dataset_path: Optional[Path] = None):
    curr_dir = Path(__file__).resolve().parent
    dataset_file = dataset_path or (curr_dir / "test_queries.json")

    if not dataset_file.exists():
        logger.error("Evaluation dataset not found at %s", dataset_file)
        return

    with open(dataset_file, "r", encoding="utf-8") as f:
        queries = json.load(f)

    retriever = KnowledgeRetriever()

    logger.info("Starting RAG Evaluation Benchmark across %d test queries...\n", len(queries))

    total_queries = len(queries)
    keyword_hits_total = 0
    total_expected_keywords = 0
    total_latency_ms = 0.0
    specificity_matches = 0

    results_table = []

    for item in queries:
        qid = item["id"]
        q_text = item["query"]
        expected_kw = [k.lower() for k in item.get("expected_keywords", [])]
        expected_spec = item.get("expected_specificity")

        t0 = time.perf_counter()
        ctx: RAGContext = await retriever.retrieve(query=q_text, limit=3)
        latency = (time.perf_counter() - t0) * 1000
        total_latency_ms += latency

        # Concatenate retrieved text
        retrieved_text = " ".join([e.text.lower() for e in ctx.evidence])

        # Keyword recall
        hits = sum(1 for kw in expected_kw if kw in retrieved_text)
        keyword_hits_total += hits
        total_expected_keywords += len(expected_kw)
        kw_recall = (hits / len(expected_kw)) if expected_kw else 1.0

        # Specificity check
        top_spec = str(ctx.evidence[0].variety_specificity if ctx.evidence and ctx.evidence[0].variety_specificity else "GENERAL")
        spec_match = (top_spec == expected_spec) if expected_spec else True
        if spec_match:
            specificity_matches += 1

        results_table.append({
            "id": qid,
            "query": q_text[:40] + "...",
            "kw_recall": f"{kw_recall:.0%}",
            "top_specificity": top_spec,
            "latency_ms": f"{latency:.1f}ms",
            "fallback_used": ctx.retrieval_metadata.get("fallback_used", False)
        })

    avg_latency = total_latency_ms / total_queries if total_queries else 0.0
    overall_kw_recall = (keyword_hits_total / total_expected_keywords) if total_expected_keywords else 0.0
    spec_accuracy = (specificity_matches / total_queries) if total_queries else 0.0

    print("\n" + "="*80)
    print("                 SMART FARM AIoT RAG EVALUATION REPORT")
    print("="*80)
    for row in results_table:
        print(f"[{row['id']}] {row['query']:<45} | Recall: {row['kw_recall']:<5} | Spec: {row['top_specificity']:<16} | Time: {row['latency_ms']}")
    print("-" * 80)
    print(f"Overall Keyword Recall  : {overall_kw_recall:.2%}")
    print(f"Specificity Match Rate  : {spec_accuracy:.2%}")
    print(f"Average Retrieval Time  : {avg_latency:.2f} ms / query")
    print("="*80 + "\n")


if __name__ == "__main__":
    asyncio.run(run_evaluation())
