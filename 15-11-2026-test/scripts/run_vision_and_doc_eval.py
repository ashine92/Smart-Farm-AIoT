"""
Edge Impulse Vision & Multimodal Artifact Benchmark (15/11/2026)
Tests real image classification against pineapple-disease-inference:1337
and inspects extracted tables/figures from Knowledge Base PDFs.
"""
import asyncio
import datetime
import json
import os
import statistics
import time
from pathlib import Path
from app.services.edge_impulse_client import EdgeImpulseInferenceClient

async def run_vision_and_doc_eval():
    client = EdgeImpulseInferenceClient()
    info = await client.get_model_info(force_refresh=True)

    # Find real images in /knowledge_base/documents
    img_paths = []
    for root, _, files in os.walk("/knowledge_base"):
        for f in sorted(files):
            if f.lower().endswith((".png", ".jpg", ".jpeg")):
                img_paths.append(os.path.join(root, f))

    latencies = []
    sample_classifications = []
    test_imgs = img_paths[:5]
    for p in test_imgs:
        with open(p, "rb") as fp:
            img_bytes = fp.read()
        t0 = time.perf_counter()
        res = await client.classify_image(img_bytes, filename=os.path.basename(p))
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms)
        sample_classifications.append({
            "image_path": p,
            "size_bytes": len(img_bytes),
            "predicted_class": res.predicted_class,
            "confidence": res.confidence,
            "scores": res.scores,
            "is_uncertain": res.is_uncertain,
            "uncertainty_reason": res.uncertainty_reason,
            "timing": res.timing,
            "wall_latency_ms": round(dt_ms, 2),
        })

    # Inspect extracted tables and figures across all documents
    doc_dirs = sorted(Path("/knowledge_base/documents").glob("*"))
    doc_artifacts = []
    total_tables = 0
    total_figures = 0
    total_toc_entries = 0
    for d in doc_dirs:
        if not d.is_dir():
            continue
        t_file = d / "tables.json"
        f_file = d / "figures.json"
        toc_file = d / "toc.json"
        t_count = 0
        f_count = 0
        toc_count = 0
        if t_file.exists():
            try:
                t_data = json.loads(t_file.read_text(encoding="utf-8"))
                t_count = len(t_data) if isinstance(t_data, list) else len(t_data.get("tables", []))
            except Exception:
                pass
        if f_file.exists():
            try:
                f_data = json.loads(f_file.read_text(encoding="utf-8"))
                f_count = len(f_data) if isinstance(f_data, list) else len(f_data.get("figures", []))
            except Exception:
                pass
        if toc_file.exists():
            try:
                toc_data = json.loads(toc_file.read_text(encoding="utf-8"))
                toc_count = len(toc_data) if isinstance(toc_data, list) else len(toc_data.get("entries", []))
            except Exception:
                pass
        total_tables += t_count
        total_figures += f_count
        total_toc_entries += toc_count
        doc_artifacts.append({
            "doc_folder": d.name,
            "tables_extracted": t_count,
            "figures_extracted": f_count,
            "toc_entries": toc_count,
        })

    out = {
        "executed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "edge_impulse_model": info.model_dump(),
        "total_images_in_kb": len(img_paths),
        "vision_inference_samples": sample_classifications,
        "vision_latency_stats": {
            "count": len(latencies),
            "min_ms": round(min(latencies), 2) if latencies else None,
            "max_ms": round(max(latencies), 2) if latencies else None,
            "mean_ms": round(statistics.mean(latencies), 2) if latencies else None,
            "median_ms": round(statistics.median(latencies), 2) if latencies else None,
        },
        "document_intelligence_summary": {
            "total_document_folders": len(doc_artifacts),
            "total_tables_extracted": total_tables,
            "total_figures_extracted": total_figures,
            "total_toc_entries": total_toc_entries,
            "per_document": doc_artifacts,
        }
    }
    with open("/tmp/vision_and_doc_eval.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    print("VISION_DOC_EVAL_SAVED")

if __name__ == "__main__":
    asyncio.run(run_vision_and_doc_eval())
