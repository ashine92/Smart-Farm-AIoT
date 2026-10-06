import argparse
import json
import sys
import shutil
from pathlib import Path

# Enforce UTF-8 stdout for Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# ANSI color codes
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
RESET = "\033[0m"
BRIGHT = "\033[1m"

sys.path.append(str(Path(__file__).parent))

from app.rag.knowledge_base.registry import DocumentRegistry, ImageRegistry
from app.rag.knowledge_base.lifecycle import KnowledgeBaseLifecycle
from app.rag.knowledge_base.manifest import ManifestGenerator
from app.rag.normalization.pipeline import DocumentNormalizationPipeline
from app.rag.validation.report import ValidationReportGenerator
from app.rag.ingestion.document_processor import DocumentProcessor
from app.rag.stores.qdrant_store import QdrantVectorStore
from app.rag.knowledge_base.sampling import DocumentSampler
from app.rag.knowledge_base.classification import ClassificationValidator, TagCanonicalizer
from app.rag.knowledge_base.classifier import LLMClassifier
import asyncio
from app.rag.models import ChunkPayload
from app.rag.embeddings.bge_m3 import EmbeddingService
from datetime import datetime

KB_ROOT = Path(__file__).parent.parent / "knowledge_base"

def get_registry():
    registry_file = KB_ROOT / "metadata" / "documents.jsonl"
    return DocumentRegistry(registry_file)

def get_image_registry():
    registry_file = KB_ROOT / "metadata" / "images.jsonl"
    return ImageRegistry(registry_file)

def cmd_ingest(args):
    source_file = Path(args.input)
    if not source_file.exists():
        print(RED + f"Input file not found: {source_file}" + RESET)
        sys.exit(1)
        
    registry = get_registry()
    
    # Calculate sha256 to check duplicates
    sha256 = registry.calculate_sha256(source_file)
    existing = registry.find_by_hash(sha256)
    
    if existing:
        print(YELLOW + f"DUPLICATE_SOURCE: File already ingested as {existing['document_id']}" + RESET)
        return
        
    # Copy file to 00_sources
    ext = source_file.suffix.lower().lstrip('.')
    dest_dir = KB_ROOT / "00_sources" / ext
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    # Ingest baseline
    title = args.title or source_file.stem
    doc = registry.register_document(
        source_file=source_file,
        title=title,
        domain=args.domain.split(',') if args.domain else [],
        crop=args.crop.split(',') if args.crop else [],
        disease=args.disease.split(',') if args.disease else [],
        pest=args.pest.split(',') if args.pest else [],
        document_type=args.doc_type.split(',') if args.doc_type else [],
        source_type=args.source_type.split(',') if getattr(args, 'source_type', None) else [],
        tags=args.tags.split(',') if args.tags else []
    )
    
    dest_file = dest_dir / source_file.name
    shutil.copy2(source_file, dest_file)
    
    doc_id = doc['document_id']
    
    # Auto-Tagging Flow
    if getattr(args, 'auto_tag', False):
        print(YELLOW + f"Running AI Auto-Tagging for {doc_id}..." + RESET)
        
        # 1. Parse file on the fly
        processor = DocumentProcessor()
        try:
            parsed_doc = processor.parse_file(dest_file)
            text = parsed_doc.text
        except Exception as e:
            print(RED + f"Failed to extract text for auto-tagging: {e}" + RESET)
            text = ""
            
        if text:
            # 2. Sample text
            sampler = DocumentSampler()
            sample_data = sampler.sample(text)
            
            # 3. Classify
            validator = ClassificationValidator(KB_ROOT / "taxonomy" / "taxonomy.yaml", KB_ROOT / "metadata" / "tags.json")
            classifier = LLMClassifier()
            llm_out = classifier.classify(sample_data["sample"], list(validator.tax_validator.valid_domains), list(validator.tax_validator.valid_crops), list(validator.tax_validator.valid_diseases), list(validator.tax_validator.valid_pests), list(validator.tax_validator.valid_doc_types), list(validator.tax_validator.valid_source_types))
            
            # 4. Validate
            val_result = validator.validate(llm_out)
            
            suggested_metadata = {
                "domain": val_result["validated_domain"],
                "crop": val_result["validated_crop"],
                "disease": val_result["validated_disease"],
                "pest": val_result["validated_pest"],
                "document_type": val_result["validated_doc_type"],
                "source_type": val_result["validated_source_type"],
                "tags": val_result["validated_tags"],
                "invalid_taxonomy": val_result["invalid_taxonomy"],
                "provenance": llm_out.get("provenance", {}),
                "sampling_strategy": sample_data["strategy"],
                "sample_hash": sample_data["hash"]
            }
            
            confidence = suggested_metadata["provenance"].get("confidence", 0.0)
            
            # Handle audit log for invalid taxonomy
            audit_log = []
            if suggested_metadata["invalid_taxonomy"]:
                audit_log.append({
                    "timestamp": datetime.utcnow().isoformat() + "Z",
                    "level": "warning",
                    "message": f"Stripped invalid paths: {suggested_metadata['invalid_taxonomy']}"
                })
            
            is_interactive = not getattr(args, 'non_interactive', False)
            
            if is_interactive:
                print(f"\n{BRIGHT}AI Classification Suggestions:{RESET}")
                
                if "error" in suggested_metadata["provenance"]:
                    print(RED + f"LLM Error: {suggested_metadata['provenance']['error']}" + RESET)
                    
                print(f"Domain: {suggested_metadata['domain']}")
                print(f"Crop: {suggested_metadata['crop']}")
                print(f"Disease: {suggested_metadata['disease']}")
                print(f"Pest: {suggested_metadata['pest']}")
                print(f"Document Type: {suggested_metadata['document_type']}")
                print(f"Source Type: {suggested_metadata['source_type']}")
                print(f"Tags: {suggested_metadata['tags']}")
                print(f"Confidence: {confidence:.2f}")
                if suggested_metadata["invalid_taxonomy"]:
                    print(RED + f"Warnings (Invalid Taxonomy Removed): {suggested_metadata['invalid_taxonomy']}" + RESET)
                    
                choice = input("\nAccept these suggestions? [Y/n/edit]: ").strip().lower()
                if choice in ['y', 'yes', '']:
                    approved_metadata = {
                        "domain": suggested_metadata['domain'],
                        "crop": suggested_metadata['crop'],
                        "disease": suggested_metadata['disease'],
                        "pest": suggested_metadata['pest'],
                        "document_type": suggested_metadata['document_type'],
                        "source_type": suggested_metadata['source_type'],
                        "tags": suggested_metadata['tags'],
                        "approval_status": "human_approved",
                        "approved_at": datetime.utcnow().isoformat() + "Z",
                        "method": "human"
                    }
                    registry.update_ai_classification(doc_id, suggested=suggested_metadata, approved=approved_metadata)
                    print(GREEN + "Suggestions approved." + RESET)
                elif choice in ['e', 'edit']:
                    dom_input = input(f"Enter domain (comma-separated, default: {','.join(suggested_metadata['domain'])}): ").strip()
                    crp_input = input(f"Enter crop (comma-separated, default: {','.join(suggested_metadata['crop'])}): ").strip()
                    dis_input = input(f"Enter disease (comma-separated, default: {','.join(suggested_metadata['disease'])}): ").strip()
                    pst_input = input(f"Enter pest (comma-separated, default: {','.join(suggested_metadata['pest'])}): ").strip()
                    dt_input = input(f"Enter document type (comma-separated, default: {','.join(suggested_metadata['document_type'])}): ").strip()
                    st_input = input(f"Enter source type (comma-separated, default: {','.join(suggested_metadata['source_type'])}): ").strip()
                    tag_input = input(f"Enter tags (comma-separated, default: {','.join(suggested_metadata['tags'])}): ").strip()
                    
                    final_dom = [t.strip() for t in dom_input.split(',')] if dom_input else suggested_metadata['domain']
                    final_crp = [t.strip() for t in crp_input.split(',')] if crp_input else suggested_metadata['crop']
                    final_dis = [t.strip() for t in dis_input.split(',')] if dis_input else suggested_metadata['disease']
                    final_pst = [t.strip() for t in pst_input.split(',')] if pst_input else suggested_metadata['pest']
                    final_dt = [t.strip() for t in dt_input.split(',')] if dt_input else suggested_metadata['document_type']
                    final_st = [t.strip() for t in st_input.split(',')] if st_input else suggested_metadata['source_type']
                    final_tags = [t.strip() for t in tag_input.split(',')] if tag_input else suggested_metadata['tags']
                    
                    approved_metadata = {
                        "domain": final_dom,
                        "crop": final_crp,
                        "disease": final_dis,
                        "pest": final_pst,
                        "document_type": final_dt,
                        "source_type": final_st,
                        "tags": final_tags,
                        "approval_status": "human_edited",
                        "approved_at": datetime.utcnow().isoformat() + "Z",
                        "method": "human"
                    }
                    registry.update_ai_classification(doc_id, suggested=suggested_metadata, approved=approved_metadata, audit_log=audit_log)
                    print(GREEN + "Edits saved." + RESET)
                else:
                    # Rejected
                    registry.update_ai_classification(doc_id, suggested=suggested_metadata, approved=None, audit_log=audit_log)
                    print(YELLOW + "Suggestions rejected. Classification saved as 'suggested' only." + RESET)
            else:
                # Batch mode policy
                if confidence >= 0.95 and not suggested_metadata["invalid_taxonomy"]:
                    approved_metadata = {
                        "domain": suggested_metadata['domain'],
                        "crop": suggested_metadata['crop'],
                        "disease": suggested_metadata['disease'],
                        "pest": suggested_metadata['pest'],
                        "document_type": suggested_metadata['document_type'],
                        "source_type": suggested_metadata['source_type'],
                        "tags": suggested_metadata['tags'],
                        "approval_status": "auto_approved",
                        "approved_at": datetime.utcnow().isoformat() + "Z",
                        "method": "auto_policy"
                    }
                    registry.update_ai_classification(doc_id, suggested=suggested_metadata, approved=approved_metadata, audit_log=audit_log)
                    print(GREEN + f"Auto-approved suggestions for {doc_id} (Confidence: {confidence:.2f})" + RESET)
                else:
                    registry.update_ai_classification(doc_id, suggested=suggested_metadata, approved=None, audit_log=audit_log)
                    registry.update_status(doc_id, "REVIEW_REQUIRED")
                    print(YELLOW + f"Flagged {doc_id} for review. Confidence: {confidence:.2f}, Valid: {val_result['is_valid']}" + RESET)
    
    # Final step: Harvest newly approved tags
    doc_after = registry.get_document(doc_id)
    if doc_after:
        final_tags = []
        if getattr(args, 'auto_tag', False):
            ai_class = doc_after.get("ai_classification", {})
            if ai_class and ai_class.get("approved"):
                final_tags = ai_class["approved"].get("tags", [])
        else:
            final_tags = doc_after.get("tags", [])
            
        if final_tags:
            tag_canonicalizer = TagCanonicalizer(KB_ROOT / "metadata" / "tags.json")
            if tag_canonicalizer.add_tags(final_tags):
                print(GREEN + "Harvested new tags into dictionary." + RESET)

    print(GREEN + f"Successfully ingested {source_file.name} -> {doc_id}" + RESET)
    
def _get_eligible_docs(registry: DocumentRegistry, target_status: list):
    docs = []
    for doc in registry.get_all_documents():
        if doc["status"] in target_status:
            docs.append(doc["document_id"])
    return docs

def cmd_extract(args):
    registry = get_registry()
    doc_ids = [args.doc_id] if args.doc_id != "all" else _get_eligible_docs(registry, ["INGESTED", "FAILED"])
    
    if not doc_ids:
        print(YELLOW + "No eligible documents found for extraction." + RESET)
        return
        
    for d_id in doc_ids:
        doc = registry.get_document(d_id)
        if not doc:
            print(RED + f"Document {d_id} not found." + RESET)
            continue
        
        if not KnowledgeBaseLifecycle.can_transition(doc["status"], "EXTRACTED"):
            print(YELLOW + f"Skipping {d_id}: Invalid transition from {doc['status']}" + RESET)
            continue
            
        source_ext = doc["source_format"]
        original_filename = doc.get("provenance", {}).get("source_file") or f"{d_id}.{source_ext}"
        source_path = KB_ROOT / "00_sources" / source_ext / original_filename
    
        if not source_path.exists():
            print(RED + f"Source file {source_path} missing!" + RESET)
            continue
            
        processor = DocumentProcessor()
        
        print(f"Extracting {d_id}...")
        try:
            if source_ext == "pdf":
                text = processor._extract_pdf(source_path)
            elif source_ext in ["docx", "doc"]:
                text = processor._extract_docx(source_path)
            else:
                with open(source_path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
                    
            dest_dir = KB_ROOT / "01_extracted" / "markdown"
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_file = dest_dir / f"{d_id}.raw.md"
            
            dest_file.write_text(text, encoding='utf-8')
            
            registry.update_status(d_id, "EXTRACTED")
            registry.update_provenance(d_id, {"extraction_method": "docling" if source_ext in ["pdf", "docx"] else "raw"})
            print(GREEN + f"Successfully extracted {d_id}" + RESET)
            
        except Exception as e:
            registry.update_status(d_id, "FAILED")
            print(RED + f"Extraction failed for {d_id}: {e}" + RESET)

def _print_diff(raw_text: str, norm_text: str):
    import difflib
    raw_lines = raw_text.splitlines()
    norm_lines = norm_text.splitlines()
    diff = difflib.unified_diff(raw_lines, norm_lines, lineterm='', n=0)
    for line in diff:
        if line.startswith('---') or line.startswith('+++') or line.startswith('@@'):
            continue
        if line.startswith('-'):
            print(RED + line + RESET)
        elif line.startswith('+'):
            print(GREEN + line + RESET)

def cmd_normalize(args):
    registry = get_registry()
    doc_ids = [args.doc_id] if args.doc_id != "all" else _get_eligible_docs(registry, ["EXTRACTED", "FAILED"])
    
    if not doc_ids:
        print(YELLOW + "No eligible documents found for normalization." + RESET)
        return
        
    for d_id in doc_ids:
        doc = registry.get_document(d_id)
        if not doc:
            print(RED + f"Document {d_id} not found." + RESET)
            continue
        
        if not KnowledgeBaseLifecycle.can_transition(doc["status"], "NORMALIZED"):
            print(YELLOW + f"Skipping {d_id}: Invalid transition from {doc['status']}" + RESET)
            continue
            
        raw_path = KB_ROOT / "01_extracted" / "markdown" / f"{d_id}.raw.md"
    
        if not raw_path.exists():
            print(RED + f"Extracted file {raw_path} missing!" + RESET)
            continue
            
        raw_text = raw_path.read_text(encoding='utf-8')
        print(f"Normalizing {d_id}...")
    
        pipeline = DocumentNormalizationPipeline()
        normalized_text, tracker = pipeline.run(raw_text, min_confidence=args.min_confidence)
        
        report = ValidationReportGenerator.generate(
            document_id=d_id,
            input_file=raw_path.name,
            output_file=f"{d_id}.md",
            raw_text=raw_text,
            normalized_text=normalized_text,
            tracker_logs=tracker.get_logs(),
            tracker_stats=tracker.get_statistics()
        )
    
        if args.dry_run or args.show_diff:
            print(f"\n{BRIGHT}--- DIFF for {d_id} ---{RESET}")
            _print_diff(raw_text, normalized_text)
            print("--------------------------\n")
            
        if not args.dry_run:
            norm_dir = KB_ROOT / "02_normalized" / "markdown"
            changes_dir = KB_ROOT / "02_normalized" / "changes"
            valid_dir = KB_ROOT / "02_normalized" / "validation"
        
            norm_dir.mkdir(parents=True, exist_ok=True)
            changes_dir.mkdir(parents=True, exist_ok=True)
            valid_dir.mkdir(parents=True, exist_ok=True)
            
            (norm_dir / f"{d_id}.md").write_text(normalized_text, encoding='utf-8')
            
            with open(changes_dir / f"{d_id}.changes.json", 'w', encoding='utf-8') as f:
                json.dump(tracker.get_logs(), f, ensure_ascii=False, indent=2)
                
            ValidationReportGenerator.save_report(report, valid_dir / f"{d_id}.validation.json")
            
            new_status = "VALIDATED" if report["status"] == "PASS" else ("REVIEW_REQUIRED" if report["status"] == "REVIEW_REQUIRED" else "VALIDATED")
            
            # In our state machine: NORMALIZED -> VALIDATED or REVIEW_REQUIRED
            registry.update_status(d_id, new_status)
            
            color = GREEN if new_status == "VALIDATED" else YELLOW
            print(color + f"Normalization complete for {d_id}. Status: {new_status}" + RESET)

def cmd_curate(args):
    registry = get_registry()
    doc_ids = [args.doc_id] if args.doc_id != "all" else _get_eligible_docs(registry, ["VALIDATED", "REVIEW_REQUIRED"])
    
    if not doc_ids:
        print(YELLOW + "No eligible documents found for curation." + RESET)
        return
        
    for d_id in doc_ids:
        doc = registry.get_document(d_id)
        if not doc:
            print(RED + f"Document {d_id} not found." + RESET)
            continue
        
        if args.approve:
            if not KnowledgeBaseLifecycle.can_transition(doc["status"], "CURATED"):
                print(YELLOW + f"Skipping {d_id}: Invalid transition from {doc['status']}" + RESET)
                continue
            
            norm_path = KB_ROOT / "02_normalized" / "markdown" / f"{d_id}.md"
            curated_dir = KB_ROOT / "03_curated" / "markdown"
            curated_dir.mkdir(parents=True, exist_ok=True)
            
            if norm_path.exists():
                shutil.copy2(norm_path, curated_dir / f"{d_id}.md")
            
            registry.update_status(d_id, "CURATED")
            doc["review"]["status"] = "approved"
            doc["review"]["reviewed_at"] = ManifestGenerator(registry, KB_ROOT / "manifests").generate_document_manifest()["last_updated"]
            registry._save()
            print(GREEN + f"Document {d_id} has been curated and approved." + RESET)
        else:
            print(YELLOW + f"Pass --approve to mark {d_id} as CURATED." + RESET)

def cmd_chunk(args):
    registry = get_registry()
    doc_ids = [args.doc_id] if args.doc_id != "all" else _get_eligible_docs(registry, ["CURATED", "FAILED"])
    
    if not doc_ids:
        print(YELLOW + "No eligible documents found for chunking." + RESET)
        return
        
    for d_id in doc_ids:
        doc = registry.get_document(d_id)
        if not doc:
            print(RED + f"Document {d_id} not found." + RESET)
            continue
        
        if not KnowledgeBaseLifecycle.can_transition(doc["status"], "CHUNKED"):
            print(YELLOW + f"Skipping {d_id}: Invalid transition from {doc['status']}" + RESET)
            continue
        
        curated_path = KB_ROOT / "03_curated" / "markdown" / f"{d_id}.md"
        if not curated_path.exists():
            print(RED + f"Curated file {curated_path} missing!" + RESET)
            continue
            
        text = curated_path.read_text(encoding='utf-8')
        print(f"Chunking {d_id}...")
        
        # We use the existing StructureAwareChunker
        from app.rag.ingestion.chunking import StructureAwareChunker
        chunker = StructureAwareChunker()
        chunks = chunker.chunk(text)
        
        import dataclasses
        
        # Enrich chunks with provenance and evidence metadata
        enriched_chunks = []
        for i, c in enumerate(chunks):
            c_dict = dataclasses.asdict(c)
            c_dict["chunk_id"] = f"{d_id}-c{i:04d}"
            c_dict["document_id"] = d_id
            
            # Inherit taxonomy and tags
            c_dict["domain"] = doc.get("domain", [])
            c_dict["crop"] = doc.get("crop", [])
            c_dict["disease"] = doc.get("disease", [])
            c_dict["pest"] = doc.get("pest", [])
            c_dict["document_type"] = doc.get("document_type", [])
            c_dict["source_type"] = doc.get("source_type", [])
            c_dict["tags"] = doc.get("tags", [])
            
            # Merge provenance
            c_dict["provenance"] = doc.get("provenance", {})
            
            c_dict["evidence"] = doc.get("evidence", {})
            
            enriched_chunks.append(c_dict)
            
        chunks_dir = KB_ROOT / "04_chunks" / "json"
        chunks_dir.mkdir(parents=True, exist_ok=True)
        
        with open(chunks_dir / f"{d_id}.chunks.json", 'w', encoding='utf-8') as f:
            json.dump(enriched_chunks, f, ensure_ascii=False, indent=2)
            
        registry.update_status(d_id, "CHUNKED")
        print(GREEN + f"Generated {len(enriched_chunks)} chunks for {d_id}." + RESET)

async def _async_index(doc_id, payloads):
    embedding_service = EmbeddingService.get_instance()
    vector_store = QdrantVectorStore()
    
    try:
        await vector_store.delete_by_doc_id(doc_id)
    except Exception as e:
        print(YELLOW + f"Warning: Qdrant cleanup failed for {doc_id} (Qdrant may be offline): {e}" + RESET)
        
    texts = [p.text for p in payloads]
    hybrid_embeddings = await embedding_service.encode_hybrid(texts)
    
    dense_vectors = [h.dense for h in hybrid_embeddings]
    sparse_vectors = [h.sparse for h in hybrid_embeddings]
    
    await vector_store.upsert_chunks(payloads, dense_vectors, sparse_vectors)

def cmd_index(args):
    registry = get_registry()
    doc_ids = [args.doc_id] if args.doc_id != "all" else _get_eligible_docs(registry, ["CHUNKED", "FAILED"])
    
    if not doc_ids:
        print(YELLOW + "No eligible documents found for indexing." + RESET)
        return
        
    for d_id in doc_ids:
        doc = registry.get_document(d_id)
        if not doc:
            print(RED + f"Document {d_id} not found." + RESET)
            continue
            
        if not KnowledgeBaseLifecycle.can_transition(doc["status"], "INDEXED"):
            print(YELLOW + f"Skipping {d_id}: Invalid transition from {doc['status']}" + RESET)
            continue
            
        chunks_file = KB_ROOT / "04_chunks" / "json" / f"{d_id}.chunks.json"
        if not chunks_file.exists():
            print(RED + f"Chunks file {chunks_file} missing!" + RESET)
            continue
            
        print(f"Indexing {d_id}...")
        
        with open(chunks_file, 'r', encoding='utf-8') as f:
            chunks_data = json.load(f)
            
        payloads = []
        for i, chunk_dict in enumerate(chunks_data):
            if "chunk_index" not in chunk_dict:
                chunk_dict["chunk_index"] = i
            
            # Fix field mapping from chunks.json to ChunkPayload
            if "document_id" in chunk_dict and "doc_id" not in chunk_dict:
                chunk_dict["doc_id"] = chunk_dict.pop("document_id")
                
            for field in ["crop", "source_type", "document_type", "cultivar", "topic"]:
                val = chunk_dict.get(field)
                if isinstance(val, list):
                    chunk_dict[field] = val[0] if len(val) > 0 else None
                    
            payloads.append(ChunkPayload(**chunk_dict))
            
        try:
            asyncio.run(_async_index(d_id, payloads))
            registry.update_status(d_id, "INDEXED")
            print(GREEN + f"Successfully indexed {d_id} into Qdrant." + RESET)
        except Exception as e:
            registry.update_status(d_id, "FAILED")
            print(RED + f"Indexing failed for {d_id}: {e}" + RESET)

def cmd_status(args):
    registry = get_registry()
    manifest_gen = ManifestGenerator(registry, KB_ROOT / "manifests")
    doc_manifest = manifest_gen.generate_document_manifest()
    manifest_gen.generate_pipeline_manifest()
    
    print(f"\n{BRIGHT}Knowledge Base Status{RESET}")
    print(f"Total Documents: {doc_manifest['total_documents']}")
    for status, count in doc_manifest['by_status'].items():
        if count > 0:
            color = GREEN if status in ["CURATED", "INDEXED"] else YELLOW if status == "REVIEW_REQUIRED" else RESET
            print(f"  {status}: {color}{count}{RESET}")
    print(f"\nLast Updated: {doc_manifest['last_updated']}")

def cmd_ingest_image(args):
    source_file = Path(args.input)
    if not source_file.exists():
        print(RED + f"Input file not found: {source_file}" + RESET)
        sys.exit(1)
        
    registry = get_image_registry()
    sha256 = registry.calculate_sha256(source_file)
    existing = registry.find_by_hash(sha256)
    
    if existing:
        print(YELLOW + f"DUPLICATE_SOURCE: Image already ingested as {existing['image_id']}" + RESET)
        return
        
    image_type = args.type
    is_field = image_type.startswith('field')
    dest_dir = KB_ROOT / '00_sources' / 'images' / ('field' if is_field else 'reference')
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    img = registry.register_image(
        source_file=source_file,
        image_type=image_type,
        disease=args.disease.split(',') if args.disease else []
    )
    
    dest_file = dest_dir / source_file.name
    shutil.copy2(source_file, dest_file)
    
    print(GREEN + f"Successfully ingested {source_file.name} -> {img['image_id']}" + RESET)

def cmd_ingest_image_batch(args):
    source_dir = Path(args.dir)
    if not source_dir.exists() or not source_dir.is_dir():
        print(RED + f"Input directory not found: {source_dir}" + RESET)
        sys.exit(1)
        
    registry = get_image_registry()
    image_type = args.type
    is_field = image_type.startswith('field')
    dest_dir = KB_ROOT / '00_sources' / 'images' / ('field' if is_field else 'reference')
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    success_count = 0
    for ext in ['.jpg', '.jpeg', '.png', '.webp']:
        for source_file in source_dir.rglob(f"*{ext}"):
            sha256 = registry.calculate_sha256(source_file)
            existing = registry.find_by_hash(sha256)
            if existing:
                print(YELLOW + f"Skipping {source_file.name}: Duplicate of {existing['image_id']}" + RESET)
                continue
                
            img = registry.register_image(
                source_file=source_file,
                image_type=image_type,
                disease=args.disease.split(',') if args.disease else []
            )
            dest_file = dest_dir / source_file.name
            shutil.copy2(source_file, dest_file)
            success_count += 1
            print(GREEN + f"Ingested {source_file.name} -> {img['image_id']}" + RESET)
            
    print(BRIGHT + f"Batch ingest complete. {success_count} images added." + RESET)

def cmd_validate_image(args):
    registry = get_image_registry()
    images = registry.get_all_images()
    
    # Check for ML dataset leakage
    ml_dataset_dir = KB_ROOT.parent / "ai_training" / "wilt_disease_detection" / "dataset" / "Pineapple Leaf Disease Dataset for Deep Learning-B"
    ml_hashes = set()
    
    if ml_dataset_dir.exists():
        print(f"Building ML dataset hash index from {ml_dataset_dir}...")
        for ext in ['.jpg', '.jpeg', '.png']:
            for f in ml_dataset_dir.rglob(f"*{ext}"):
                ml_hashes.add(registry.calculate_sha256(f))
    else:
        print(YELLOW + "ML dataset directory not found, skipping leakage check." + RESET)
        
    leak_count = 0
    missing_count = 0
    
    for img in images:
        is_field = img['image_type'].startswith('field')
        dest_dir = KB_ROOT / '00_sources' / 'images' / ('field' if is_field else 'reference')
        file_path = dest_dir / img['source_filename']
        
        if not file_path.exists():
            print(RED + f"MISSING_FILE: {img['image_id']} ({img['source_filename']})" + RESET)
            missing_count += 1
            continue
            
        if img['sha256'] in ml_hashes:
            print(RED + f"DATA_LEAKAGE: {img['image_id']} is present in the ML training dataset!" + RESET)
            leak_count += 1
            
    if missing_count == 0 and leak_count == 0:
        print(GREEN + "Image validation passed! No missing files or ML dataset leaks found." + RESET)
    else:
        print(BRIGHT + f"Validation complete. Missing: {missing_count}, Leaks: {leak_count}" + RESET)

def cmd_image_status(args):
    registry = get_registry()
    image_registry = get_image_registry()
    manifest_gen = ManifestGenerator(registry, KB_ROOT / "manifests", image_registry)
    img_manifest = manifest_gen.generate_image_manifest()
    
    print(f"\n{BRIGHT}Visual Evidence Status{RESET}")
    print(f"Total Images: {img_manifest.get('total_images', 0)}")
    print(f"  Reference Images: {img_manifest.get('reference_images', 0)}")
    print(f"  Field Images: {img_manifest.get('field_images', 0)}")
    print(f"Labels: {GREEN}{img_manifest.get('verified_labels', 0)} verified{RESET}, {YELLOW}{img_manifest.get('unverified_labels', 0)} unverified{RESET}")
    print("Classes:")
    for disease, count in img_manifest.get('disease_classes', {}).items():
        print(f"  {disease}: {count}")

def cmd_delete(args):
    registry = get_registry()
    doc = registry.get_document(args.doc_id)
    if not doc:
        print(RED + f"Document {args.doc_id} not found in registry." + RESET)
        sys.exit(1)
        
    print(YELLOW + f"Starting cleanup for {args.doc_id}..." + RESET)
    
    # 1. Clean Qdrant
    if doc.get("status") in ["CHUNKED", "INDEXED"]:
        try:
            vs = QdrantVectorStore()
            asyncio.run(vs.delete_by_doc_id(args.doc_id))
            print(GREEN + f"Deleted vectors from Qdrant for {args.doc_id}" + RESET)
        except Exception as e:
            print(RED + f"Failed to delete vectors from Qdrant: {e}" + RESET)
            
    # 2. Clean physical files
    files_to_delete = [
        KB_ROOT / "00_sources" / doc["source_format"] / doc["provenance"]["source_file"],
        KB_ROOT / "01_extracted" / "markdown" / f"{args.doc_id}.raw.md",
        KB_ROOT / "02_normalized" / "markdown" / f"{args.doc_id}.md",
        KB_ROOT / "02_normalized" / "changes" / f"{args.doc_id}.changes.json",
        KB_ROOT / "02_normalized" / "validation" / f"{args.doc_id}.validation.json",
        KB_ROOT / "03_curated" / "markdown" / f"{args.doc_id}.md",
        KB_ROOT / "04_chunks" / "json" / f"{args.doc_id}.chunks.json"
    ]
    
    deleted_count = 0
    for file_path in files_to_delete:
        if file_path.exists():
            file_path.unlink()
            print(f"Deleted file: {file_path}")
            deleted_count += 1
            
    # 3. Clean registry
    registry.delete_document(args.doc_id)
    print(BRIGHT + GREEN + f"Successfully deleted {args.doc_id} (Removed {deleted_count} files)." + RESET)

def cmd_delete_image(args):
    registry = get_image_registry()
    img = registry.get_image(args.image_id)
    if not img:
        print(RED + f"Image {args.image_id} not found in registry." + RESET)
        sys.exit(1)
        
    print(YELLOW + f"Starting cleanup for image {args.image_id}..." + RESET)
    
    # 1. Clean physical file
    is_field = img['image_type'].startswith('field')
    dest_dir = KB_ROOT / '00_sources' / 'images' / ('field' if is_field else 'reference')
    file_path = dest_dir / img['source_filename']
    
    if file_path.exists():
        file_path.unlink()
        print(f"Deleted file: {file_path}")
    else:
        print(YELLOW + f"Physical file {file_path} was already missing." + RESET)
        
    # 2. Clean registry
    registry.delete_image(args.image_id)
    print(BRIGHT + GREEN + f"Successfully deleted image {args.image_id}." + RESET)

def main():
    parser = argparse.ArgumentParser(description="Knowledge Base Management CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)
    
    p_ingest = subparsers.add_parser("ingest")
    p_ingest.add_argument("--input", required=True)
    p_ingest.add_argument("--title")
    p_ingest.add_argument("--domain", help="Comma-separated domains")
    p_ingest.add_argument("--crop", help="Comma-separated crops")
    p_ingest.add_argument("--disease", help="Comma-separated diseases")
    p_ingest.add_argument("--pest", help="Comma-separated pests")
    p_ingest.add_argument("--doc-type", help="Comma-separated document types")
    p_ingest.add_argument("--source-type", help="Comma-separated source types")
    p_ingest.add_argument("--tags", help="Comma-separated tags")
    p_ingest.add_argument("--auto-tag", action="store_true")
    p_ingest.add_argument("--non-interactive", action="store_true")
    
    p_extract = subparsers.add_parser("extract")
    p_extract.add_argument("--doc-id", required=True)
    
    p_norm = subparsers.add_parser("normalize")
    p_norm.add_argument("--doc-id", required=True)
    p_norm.add_argument("--dry-run", action="store_true")
    p_norm.add_argument("--show-diff", action="store_true")
    p_norm.add_argument("--min-confidence", type=float, default=0.90)
    
    p_curate = subparsers.add_parser("curate")
    p_curate.add_argument("--doc-id", required=True)
    p_curate.add_argument("--approve", action="store_true")
    
    p_chunk = subparsers.add_parser("chunk")
    p_chunk.add_argument("--doc-id", required=True)
    
    p_index = subparsers.add_parser("index")
    p_index.add_argument("--doc-id", required=True)
    
    p_status = subparsers.add_parser("status")
    
    p_ingest_img = subparsers.add_parser("ingest-image")
    p_ingest_img.add_argument("--input", required=True)
    p_ingest_img.add_argument("--type", default="reference")
    p_ingest_img.add_argument("--disease")
    
    p_ingest_batch = subparsers.add_parser("ingest-image-batch")
    p_ingest_batch.add_argument("--dir", required=True)
    p_ingest_batch.add_argument("--type", default="reference")
    p_ingest_batch.add_argument("--disease")
    
    subparsers.add_parser("validate-image")
    subparsers.add_parser("image-status")
    
    p_delete = subparsers.add_parser("delete")
    p_delete.add_argument("--doc-id", required=True)
    
    p_delete_img = subparsers.add_parser("delete-image")
    p_delete_img.add_argument("--image-id", required=True)
    
    args = parser.parse_args()
    
    if args.command == "ingest":
        cmd_ingest(args)
    elif args.command == "extract":
        cmd_extract(args)
    elif args.command == "normalize":
        cmd_normalize(args)
    elif args.command == "curate":
        cmd_curate(args)
    elif args.command == "chunk":
        cmd_chunk(args)
    elif args.command == "index":
        cmd_index(args)
    elif args.command == "status":
        cmd_status(args)
    elif args.command == "ingest-image":
        cmd_ingest_image(args)
    elif args.command == "ingest-image-batch":
        cmd_ingest_image_batch(args)
    elif args.command == "validate-image":
        cmd_validate_image(args)
    elif args.command == "image-status":
        cmd_image_status(args)
    elif args.command == "delete":
        cmd_delete(args)
    elif args.command == "delete-image":
        cmd_delete_image(args)

if __name__ == "__main__":
    main()
