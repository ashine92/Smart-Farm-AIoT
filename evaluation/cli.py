"""
Command-line Interface for Farm AIoT Scientific Evaluation Framework (Version 2.0).
Provides single-entry-point commands to:
- Validate datasets & run Data Leakage checks (`list-datasets`, `validate-datasets`)
- Execute domain benchmarks (`run-fao56`, `run-safety`, `run-retrieval`, `run-experiments`)
- Perform Offline Replay & Integrity Verification without calling LLM APIs (`recompute-metrics`, `regenerate-report`, `compare-runs`)
"""

import argparse
import io
import json
import logging
from pathlib import Path
import sys

if sys.platform == "win32" and hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.datasets.dataset_manager import DatasetManager
from evaluation.reports.report_generator import RESULTS_DIR, ReportGenerator
from evaluation.run_integrity import OfflineReplayEngine, RunIntegrityChecker
from evaluation.runners.controlled_experiments_runner import ControlledExperimentsRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("evaluation.cli")


def cmd_list_datasets(args: argparse.Namespace) -> None:
    dm = DatasetManager()
    datasets = dm.list_available_datasets()
    print(f"\n{'='*86}\n{'DANH MỤC DATASET ĐÁNH GIÁ FARM AIoT (v2.0)':^86}\n{'='*86}")
    print(f"{'Filename':<30} | {'Records':<8} | {'Verified':<8} | {'Tier':<6} | {'SHA-256 (Prefix)'}")
    print(f"{'-'*30}-+-{'-'*8}-+-{'-'*8}-+-{'-'*6}-+-{'-'*20}")
    for ds in datasets:
        if "error" in ds:
            print(f"{ds['filename']:<30} | ERROR: {ds['error']}")
            continue
        print(
            f"{ds['filename']:<30} | {ds['total_records']:<8} | "
            f"{ds.get('verified_count', ds.get('gold_count', 0)):<8} | {ds['tier']:<6} | {ds['file_sha256'][:16]}..."
        )
    print(f"{'='*86}\nTổng số: {len(datasets)} bộ dữ liệu chuẩn đã sẵn sàng.\n")


def cmd_validate_datasets(args: argparse.Namespace) -> None:
    dm = DatasetManager()
    print("\nĐang kiểm tra toàn vẹn JSON Schema và chống rò rỉ dữ liệu (Data Leakage)...")
    all_ok = True
    for dtype in dm.SCHEMA_MAP.keys():
        try:
            records, meta = dm.load_dataset(dtype, tier="gold", validate=True)
            print(f"  ✅ {meta['filename']:<30} | {len(records)} bản ghi | SHA256={meta['file_sha256'][:16]}...")
        except Exception as exc:
            all_ok = False
            print(f"  ❌ {dtype:<30} | LỖI: {exc}")

    leak_report = dm.check_data_leakage(dataset_type="agricultural_qa")
    if leak_report["passed"]:
        print(
            f"  ✅ Kiểm tra chống rò rỉ dữ liệu (Data Leakage): ĐẠT 100% "
            f"({leak_report['total_records_checked']} câu hỏi, {leak_report['indexed_kb_document_count']} tài liệu KB)."
        )
    else:
        all_ok = False
        print(f"  ❌ Cảnh báo Data Leakage: {json.dumps(leak_report, ensure_ascii=False)}")

    if not all_ok:
        sys.exit(1)


def cmd_run_fao56(args: argparse.Namespace) -> None:
    from evaluation.runners.fao56_runner import FAO56Runner
    runner = FAO56Runner()
    res = runner.run()
    print(json.dumps(res, indent=2, ensure_ascii=False))


def cmd_run_safety(args: argparse.Namespace) -> None:
    from evaluation.runners.safety_runner import SafetyRunner
    runner = SafetyRunner()
    res = runner.run()
    print(json.dumps(res, indent=2, ensure_ascii=False))


def cmd_run_retrieval(args: argparse.Namespace) -> None:
    from evaluation.runners.retrieval_runner import RetrievalRunner
    runner = RetrievalRunner()
    res = runner.run(top_k=args.top_k)
    print(json.dumps(res, indent=2, ensure_ascii=False))


def cmd_run_experiments(args: argparse.Namespace) -> None:
    runner = ControlledExperimentsRunner()
    exp = getattr(args, "exp", "all")
    split = getattr(args, "split", "all")
    provider = getattr(args, "provider", "ollama")
    limit = getattr(args, "limit", 5)

    if exp in ("exp02", "all"):
        res2 = runner.run_exp02_rag_ablation(split=split)
        print(f"[EXP-02] Ablation study saved to: {res2['run_dir']}")
    if exp in ("exp03", "all"):
        res3 = runner.run_exp03_basic_vs_agentic_rag(split=split)
        print(f"[EXP-03] Basic vs Agentic RAG saved to: {res3['run_dir']}")
    if exp in ("exp04", "all"):
        res4 = runner.run_exp04_historical_recomputation_and_cross_model()
        print(f"[EXP-04] Historical audit & cross-model replay saved to: {res4['run_dir']}")
    if exp == "exp01":
        res1 = runner.run_exp01_no_rag_vs_basic_rag(limit_cases=limit, split=split, provider=provider)
        print(f"[EXP-01] Live No-RAG vs Basic RAG saved to: {res1['run_dir']}")


def cmd_recompute_metrics(args: argparse.Namespace) -> None:
    """Offline replay of metrics & statistical significance from saved artifacts without calling LLM."""
    replay = OfflineReplayEngine()
    res = replay.audit_and_recompute_historical_run(args.run_id)
    print(json.dumps(res["v2_summary"], indent=2, ensure_ascii=False))


def cmd_regenerate_report(args: argparse.Namespace) -> None:
    """Regenerates report.md from an existing run directory offline (non-destructive for historical runs unless --output is omitted on v2 runs)."""
    run_dir = RESULTS_DIR / args.run_id
    if not run_dir.exists():
        raise FileNotFoundError(f"Run directory not found: {run_dir}")
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    metrics_data = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    preds = [
        json.loads(line)
        for line in (run_dir / "predictions.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rep = ReportGenerator(run_id=args.run_id, create_dir=False)
    md = rep._render_summary_markdown(
        experiment_type=manifest.get("experiment_type") or manifest.get("experiment_id", args.run_id),
        manifest=manifest,
        metrics=metrics_data.get("metrics", metrics_data),
        statistical_significance=metrics_data.get("statistical_significance", {}),
        predictions=preds,
    )
    out_file = Path(args.output) if args.output else (run_dir / "report_regenerated.md")
    out_file.write_text(md, encoding="utf-8")
    print(f"Regenerated report written to: {out_file}")


def cmd_compare_runs(args: argparse.Namespace) -> None:
    """Verifies run compatibility via RunIntegrityChecker (`COMPARISON_BLOCKED` on mismatch)."""
    dir_a = RESULTS_DIR / args.run_a
    dir_b = RESULTS_DIR / args.run_b
    man_a = json.loads((dir_a / "manifest.json").read_text(encoding="utf-8"))
    man_b = json.loads((dir_b / "manifest.json").read_text(encoding="utf-8"))
    preds_a = [json.loads(l) for l in (dir_a / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    preds_b = [json.loads(l) for l in (dir_b / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    ids_a = sorted({str(p.get("case_id") or p.get("id")) for p in preds_a})
    ids_b = sorted({str(p.get("case_id") or p.get("id")) for p in preds_b})

    compat = RunIntegrityChecker.check_compatibility(
        man_a,
        man_b,
        ids_a,
        ids_b,
        allow_cross_model=args.allow_cross_model,
        allow_dataset_version_upgrade=args.allow_dataset_upgrade,
    )
    print(json.dumps(compat, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Farm AIoT Scientific Evaluation System CLI v2.0",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Lệnh thực thi")

    p_list = subparsers.add_parser("list-datasets", help="Liệt kê toàn bộ dataset chuẩn vàng và mã băm SHA-256")
    p_list.set_defaults(func=cmd_list_datasets)

    p_val = subparsers.add_parser("validate-datasets", help="Kiểm tra JSON Schema và chống rò rỉ dữ liệu (Data Leakage)")
    p_val.set_defaults(func=cmd_validate_datasets)

    p_fao = subparsers.add_parser("run-fao56", help="Chạy đánh giá mô hình thủy văn nông học FAO-56")
    p_fao.set_defaults(func=cmd_run_fao56)

    p_safe = subparsers.add_parser("run-safety", help="Chạy đánh giá an toàn liên động IoT và chống Prompt Injection")
    p_safe.set_defaults(func=cmd_run_safety)

    p_ret = subparsers.add_parser("run-retrieval", help="Chạy benchmark độ chính xác truy xuất")
    p_ret.add_argument("--top-k", type=int, default=5)
    p_ret.set_defaults(func=cmd_run_retrieval)

    p_exp = subparsers.add_parser("run-experiments", help="Chạy chuỗi thực nghiệm đối chứng EXP-01..EXP-04")
    p_exp.add_argument("--exp", default="all", choices=["exp01", "exp02", "exp03", "exp04", "all"])
    p_exp.add_argument("--provider", default="ollama", choices=["ollama", "azure"])
    p_exp.add_argument("--split", default="all")
    p_exp.add_argument("--limit", type=int, default=5)
    p_exp.set_defaults(func=cmd_run_experiments)

    p_recomp = subparsers.add_parser("recompute-metrics", help="Tính lại metrics v2 và thống kê offline từ hiện vật đã lưu")
    p_recomp.add_argument("--run-id", required=True)
    p_recomp.set_defaults(func=cmd_recompute_metrics)

    p_regen = subparsers.add_parser("regenerate-report", help="Sinh lại báo cáo Markdown offline từ hiện vật đã lưu")
    p_regen.add_argument("--run-id", required=True)
    p_regen.add_argument("--output", default=None)
    p_regen.set_defaults(func=cmd_regenerate_report)

    p_cmp = subparsers.add_parser("compare-runs", help="Kiểm tra tính tương thích (RunIntegrityChecker) giữa 2 run")
    p_cmp.add_argument("--run-a", required=True)
    p_cmp.add_argument("--run-b", required=True)
    p_cmp.add_argument("--allow-cross-model", action="store_true")
    p_cmp.add_argument("--allow-dataset-upgrade", action="store_true")
    p_cmp.set_defaults(func=cmd_compare_runs)

    args = parser.parse_args()
    if not hasattr(args, "func"):
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
