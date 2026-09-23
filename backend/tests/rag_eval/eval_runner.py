"""
CLI Runner for the RAG Evaluation Framework.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from tests.rag_eval.rag_evaluator import RAGEvaluator
from tests.rag_eval.reporting.report_generator import ReportGenerator


def parse_args():
    parser = argparse.ArgumentParser(description="Farm AI Agent RAG Evaluation Framework")
    parser.add_argument(
        "--mode",
        choices=["retrieval", "agent"],
        default="retrieval",
        help="Evaluation mode: 'retrieval' (RAG only) or 'agent' (full pipeline)",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default="tests/rag_eval/datasets/rag_eval_dataset.json",
        help="Path to evaluation dataset JSON",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Number of chunks to retrieve for evaluation",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Run offline using a pre-saved retrieval snapshot",
    )
    parser.add_argument(
        "--snapshot",
        type=str,
        help="Path to snapshot JSON (required if --offline is used)",
    )
    parser.add_argument(
        "--save-snapshot",
        type=str,
        help="Path to save the retrieval snapshot (live mode only)",
    )
    parser.add_argument(
        "--output-format",
        nargs="+",
        choices=["console", "markdown", "json", "csv"],
        default=["console"],
        help="Output formats to generate",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default="tests/rag_eval/reports",
        help="Directory to save generated reports",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print verbose per-chunk analysis to console",
    )
    return parser.parse_args()


async def main():
    args = parse_args()
    
    dataset_path = Path(args.dataset)
    if not dataset_path.exists():
        print(f"Error: Dataset {args.dataset} not found.")
        sys.exit(1)
        
    if args.offline and not args.snapshot:
        print("Error: --snapshot is required when --offline is used.")
        sys.exit(1)
        
    snapshot_path = Path(args.snapshot) if args.snapshot else None
    
    # Run evaluation
    evaluator = RAGEvaluator(
        mode=args.mode,
        dataset_path=dataset_path,
        top_k=args.top_k,
        offline=args.offline,
        snapshot_path=snapshot_path,
    )
    
    try:
        result = await evaluator.run()
    except Exception as e:
        print(f"Evaluation failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
        
    # Generate reports
    reporter = ReportGenerator()
    out_dir = Path(args.output_dir)
    
    for fmt in args.output_format:
        if fmt == "console":
            print(reporter.generate_console(result))
            if args.verbose:
                print("\n--- VERBOSE PER-QUERY ANALYSIS ---")
                for qr in result.per_query_results:
                    print(f"\nQ: {qr.test_case.query}")
                    print(f"Metrics - R@5: {qr.recall.get(5,0):.2f}, nDCG@5: {qr.ndcg.get(5,0):.2f}, Error: {qr.error_class.value}")
                    if qr.chunk_anomalies:
                        print("  Anomalies:")
                        for a in qr.chunk_anomalies:
                            print(f"   - {a.anomaly_type}: {a.description}")
        elif fmt == "markdown":
            p = reporter.generate_markdown(result, out_dir / "report.md")
            print(f"Saved Markdown report to {p}")
        elif fmt == "json":
            p = reporter.generate_json(result, out_dir / "report.json")
            print(f"Saved JSON report to {p}")
        elif fmt == "csv":
            p = reporter.generate_csv(result, out_dir / "report.csv")
            print(f"Saved CSV report to {p}")
            

if __name__ == "__main__":
    asyncio.run(main())
