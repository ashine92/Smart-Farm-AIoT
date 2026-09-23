"""
Report generation for RAG evaluation.
Produces Console, Markdown, JSON, and CSV formats.
"""

import csv
import json
from pathlib import Path

from tests.rag_eval.eval_models import DatasetEvalResult


class ReportGenerator:
    """Generates evaluation reports in multiple formats."""

    def generate_console(self, result: DatasetEvalResult) -> str:
        """Generate human-readable console report."""
        lines = [
            "============================================================",
            "                RAG EVALUATION REPORT",
            "============================================================",
            f"Timestamp: {result.eval_timestamp}",
            f"Total Queries: {result.total_queries} "
            f"(In-domain: {result.in_domain_queries}, Negative: {result.negative_queries}, "
            f"Tool: {result.tool_required_queries})",
            "",
            "--- RETRIEVAL METRICS (In-domain) ---",
        ]
        
        for k in [1, 3, 5, 10]:
            r = result.mean_recall.get(k, 0.0)
            p = result.mean_precision.get(k, 0.0)
            n = result.mean_ndcg.get(k, 0.0)
            lines.append(f"  @ {k:<2} | Recall: {r:.4f} | Precision: {p:.4f} | nDCG: {n:.4f}")
        
        lines.append(f"  MRR : {result.mrr:.4f}")
        lines.append("")
        
        lines.append("--- CONTEXT QUALITY ---")
        for status, count in result.context_sufficiency_dist.items():
            lines.append(f"  {status}: {count}")
        lines.append("")
        
        lines.append("--- ERROR DISTRIBUTION ---")
        for err, count in result.error_dist.items():
            lines.append(f"  {err}: {count}")
        lines.append("")
        
        lines.append("--- DIAGNOSTIC ---")
        lines.append(f"  Status: {result.diagnostic.status.value}")
        lines.append(f"  Primary Bottleneck: {result.diagnostic.primary_bottleneck}")
        
        if result.diagnostic.evidence:
            lines.append("  Evidence:")
            for ev in result.diagnostic.evidence:
                lines.append(f"   - {ev}")
        
        if result.diagnostic.recommended_actions:
            lines.append("  Recommendations:")
            for act in result.diagnostic.recommended_actions:
                lines.append(f"   - {act}")
                
        lines.append("============================================================")
        return "\n".join(lines)

    def generate_json(self, result: DatasetEvalResult, output_path: Path) -> Path:
        """Export full result to JSON."""
        # Convert Pydantic model to dict, then save
        data = result.model_dump(mode='json')
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return output_path

    def generate_csv(self, result: DatasetEvalResult, output_path: Path) -> Path:
        """Export per-query results to CSV."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            
            # Header
            writer.writerow([
                "query_id", "category", "query_type", "query",
                "recall_1", "recall_3", "recall_5", "recall_10",
                "precision_5", "mrr", "ndcg_5",
                "context_sufficiency", "context_relevance", "noise_ratio",
                "error_class", "retrieval_latency_ms"
            ])
            
            for qr in result.per_query_results:
                writer.writerow([
                    qr.test_case.id,
                    qr.test_case.category,
                    qr.test_case.query_type.value,
                    qr.test_case.query,
                    qr.recall.get(1, 0.0),
                    qr.recall.get(3, 0.0),
                    qr.recall.get(5, 0.0),
                    qr.recall.get(10, 0.0),
                    qr.precision.get(5, 0.0),
                    qr.reciprocal_rank,
                    qr.ndcg.get(5, 0.0),
                    qr.context_report.sufficiency.value,
                    qr.context_report.relevance.value,
                    qr.context_report.noise_ratio,
                    qr.error_class.value,
                    qr.retrieval_latency_ms,
                ])
                
        return output_path

    def generate_markdown(self, result: DatasetEvalResult, output_path: Path) -> Path:
        """Generate a detailed Markdown report."""
        lines = [
            "# Farm AI Agent RAG Evaluation Report",
            f"**Generated:** `{result.eval_timestamp}`\n",
            "## 1. Executive Summary",
            f"- **Status:** `{result.diagnostic.status.value}`",
            f"- **Primary Bottleneck:** {result.diagnostic.primary_bottleneck}",
            f"- **Total Queries:** {result.total_queries} "
            f"({result.in_domain_queries} in-domain, {result.negative_queries} negative)\n",
            "### Diagnostics Evidence",
        ]
        
        for ev in result.diagnostic.evidence:
            lines.append(f"- {ev}")
            
        lines.append("\n### Recommendations")
        for rec in result.diagnostic.recommended_actions:
            lines.append(f"- {rec}")
            
        lines.append("\n## 2. Retrieval Metrics (In-domain)")
        lines.append("| k | Recall | Precision | nDCG |")
        lines.append("|---|---|---|---|")
        for k in [1, 3, 5, 10]:
            r = result.mean_recall.get(k, 0.0)
            p = result.mean_precision.get(k, 0.0)
            n = result.mean_ndcg.get(k, 0.0)
            lines.append(f"| {k} | {r:.4f} | {p:.4f} | {n:.4f} |")
            
        lines.append(f"\n**Mean Reciprocal Rank (MRR):** {result.mrr:.4f}\n")
        
        if result.hybrid_comparison:
            hc = result.hybrid_comparison
            lines.append("## 3. Hybrid Retrieval Ablation")
            lines.append("| Method | Recall@5 | MRR | nDCG@5 |")
            lines.append("|---|---|---|---|")
            lines.append(f"| Dense | {hc.dense.recall.get(5,0):.4f} | {hc.dense.mrr:.4f} | {hc.dense.ndcg.get(5,0):.4f} |")
            lines.append(f"| Sparse | {hc.sparse.recall.get(5,0):.4f} | {hc.sparse.mrr:.4f} | {hc.sparse.ndcg.get(5,0):.4f} |")
            lines.append(f"| Hybrid | {hc.hybrid.recall.get(5,0):.4f} | {hc.hybrid.mrr:.4f} | {hc.hybrid.ndcg.get(5,0):.4f} |")
            lines.append(f"\n**Δ (Hybrid - Dense):** Recall@5 = {hc.delta_recall.get(5,0):+.4f}, MRR = {hc.delta_mrr:+.4f}\n")
            
        lines.append("## 4. Context & Error Distribution")
        lines.append("\n**Context Sufficiency:**")
        for k, v in result.context_sufficiency_dist.items():
            lines.append(f"- {k}: {v}")
            
        lines.append("\n**Error Taxonomy:**")
        for k, v in result.error_dist.items():
            lines.append(f"- {k}: {v}")
            
        lines.append("\n## 5. Chunk Anomalies")
        anomaly_count = 0
        for qr in result.per_query_results:
            for anom in qr.chunk_anomalies:
                lines.append(f"- `[{anom.severity.value.upper()}]` **{anom.chunk_id}**: {anom.description}")
                anomaly_count += 1
        if anomaly_count == 0:
            lines.append("*No anomalies detected.*")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
            
        return output_path
