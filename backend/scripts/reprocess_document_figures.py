"""
Safe Document Reprocessing Script for Figure Extraction & Multimodal RAG (Phase 12).
Reprocesses document 5e680ee3-2037-4927-8797-9ab39cfc92ef to generate:
- content.md (with Figure 1 and all figures properly rendered)
- tables.json
- toc.json
- figures.json
- assets/ (PNG images for all diagrams/figures)
"""

import json
import logging
from pathlib import Path
import sys

# Ensure backend root is in sys.path
backend_dir = Path(__file__).resolve().parents[1]
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline
from app.services import knowledge_storage as storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("reprocess")


def reprocess(document_id: str = "5e680ee3-2037-4927-8797-9ab39cfc92ef"):
    doc_dir = Path(f"/app/storage/knowledge/review/{document_id}")
    if not doc_dir.exists():
        doc_dir = Path(f"backend/storage/knowledge/review/{document_id}")
    if not doc_dir.exists():
        print(f"Error: directory {doc_dir} not found!")
        sys.exit(1)

    pdf_file = doc_dir / "original.pdf"
    if not pdf_file.exists():
        print(f"Error: PDF file {pdf_file} not found!")
        sys.exit(1)

    print(f"=== REPROCESSING DOCUMENT {document_id} ===")
    print(f"Source PDF: {pdf_file}")

    pipeline = PDFDocumentIntelligencePipeline()
    result = pipeline.process_pdf(
        file_path=pdf_file,
        document_id=document_id,
    )

    print(f"Reprocessing completed:")
    print(f"  - Pages: {result.page_count}")
    print(f"  - Figures extracted: {result.figure_count}")
    print(f"  - Tables extracted: {result.table_count}")
    print(f"  - TOC entries: {result.toc_entry_count}")

    # 1. Save normalized markdown
    content_md_path = doc_dir / "content.md"
    content_md_path.write_text(result.extended_markdown, encoding="utf-8")
    print(f"Saved content.md: {content_md_path.stat().st_size} bytes")

    # 2. Save structured tables
    tables_json_path = doc_dir / "tables.json"
    tables_json_path.write_text(json.dumps(result.structured_tables, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved tables.json: {tables_json_path.stat().st_size} bytes")

    # 3. Save structured TOC
    if result.structured_toc:
        toc_json_path = doc_dir / "toc.json"
        toc_json_path.write_text(json.dumps(result.structured_toc, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved toc.json: {toc_json_path.stat().st_size} bytes")

    # 4. Save structured figures
    if result.structured_figures:
        figures_json_path = doc_dir / "figures.json"
        figures_json_path.write_text(json.dumps(result.structured_figures, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Saved figures.json: {figures_json_path.stat().st_size} bytes")

    # 5. Verify assets directory
    assets_dir = doc_dir / "assets"
    asset_files = list(assets_dir.glob("*.png"))
    print(f"Assets in {assets_dir}: {len(asset_files)} PNG files")

    # 6. Verify Section 2.1 Figure 1 reconstruction
    md_content = result.extended_markdown
    fig1_target = "![Hình 1. Các yếu tố ảnh hưởng trong GAP]"
    cap1_target = "*Hình 1. Các yếu tố ảnh hưởng trong GAP*"
    wto_target = "Đối với các nước tham gia trong Tổ chức thương mại thế giới"

    assert fig1_target in md_content, f"Figure 1 markdown missing from content.md!"
    assert cap1_target in md_content, f"Caption 1 missing from content.md!"
    assert wto_target in md_content, f"WTO paragraph missing from content.md!"

    idx_fig = md_content.find(fig1_target)
    idx_cap = md_content.find(cap1_target)
    idx_wto = md_content.find(wto_target)

    assert idx_fig < idx_cap < idx_wto, f"Incorrect reading order for Figure 1!"
    print("SUCCESS: Figure 1 is placed in correct reading order and caption is cleanly separated from WTO paragraph!")

    # Snippet around Figure 1
    snippet = md_content[max(0, idx_fig - 150): min(len(md_content), idx_wto + 250)]
    print("\n--- Snippet around Figure 1 ---")
    print(snippet)
    print("--------------------------------\n")


if __name__ == "__main__":
    doc_id = sys.argv[1] if len(sys.argv) > 1 else "5e680ee3-2037-4927-8797-9ab39cfc92ef"
    reprocess(doc_id)
