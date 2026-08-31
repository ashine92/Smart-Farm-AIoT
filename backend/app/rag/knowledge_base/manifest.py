import json
from pathlib import Path
from datetime import datetime
from typing import Dict, Any

from .registry import DocumentRegistry, ImageRegistry

class ManifestGenerator:
    def __init__(self, registry: DocumentRegistry, manifests_dir: Path, image_registry: ImageRegistry = None):
        self.registry = registry
        self.image_registry = image_registry
        self.manifests_dir = manifests_dir
        self.document_manifest = manifests_dir / "document_manifest.json"
        self.pipeline_manifest = manifests_dir / "pipeline_manifest.json"
        self.image_manifest = manifests_dir / "image_manifest.json"
        
    def generate_document_manifest(self) -> Dict[str, Any]:
        docs = self.registry.get_all_documents()
        
        status_counts = {
            "INGESTED": 0,
            "EXTRACTED": 0,
            "NORMALIZED": 0,
            "VALIDATED": 0,
            "CURATED": 0,
            "CHUNKED": 0,
            "INDEXED": 0,
            "REVIEW_REQUIRED": 0,
            "FAILED": 0
        }
        
        for doc in docs:
            status = doc.get("status", "FAILED")
            if status in status_counts:
                status_counts[status] += 1
            else:
                status_counts[status] = 1
                
        manifest = {
            "total_documents": len(docs),
            "by_status": status_counts,
            "last_updated": datetime.utcnow().isoformat() + "Z"
        }
        
        self.manifests_dir.mkdir(parents=True, exist_ok=True)
        with open(self.document_manifest, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
            
        return manifest
        
    def generate_pipeline_manifest(self) -> Dict[str, Any]:
        manifest = {
            "pipeline_version": "1.0.0",
            "extraction_tool": "docling",
            "normalization_version": "1.0.0",
            "chunker_version": "1.0.0",
            "embedding_model": "BAAI/bge-m3",
            "vector_database": "qdrant",
            "last_updated": datetime.utcnow().isoformat() + "Z"
        }
        
        self.manifests_dir.mkdir(parents=True, exist_ok=True)
        with open(self.pipeline_manifest, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
            
        return manifest

    def generate_image_manifest(self) -> Dict[str, Any]:
        if not self.image_registry:
            return {}
            
        images = self.image_registry.get_all_images()
        
        manifest = {
            "total_images": len(images),
            "reference_images": 0,
            "field_images": 0,
            "verified_labels": 0,
            "unverified_labels": 0,
            "disease_classes": {},
            "last_updated": datetime.utcnow().isoformat() + "Z"
        }
        
        for img in images:
            img_type = img.get("image_type", "")
            if img_type.startswith("field"):
                manifest["field_images"] += 1
            else:
                manifest["reference_images"] += 1
                
            label = img.get("label", {})
            status = label.get("status", "unverified")
            if status == "verified":
                manifest["verified_labels"] += 1
            else:
                manifest["unverified_labels"] += 1
                
            diseases = img.get("disease", [])
            for disease in diseases:
                if disease not in manifest["disease_classes"]:
                    manifest["disease_classes"][disease] = 0
                manifest["disease_classes"][disease] += 1
                
        self.manifests_dir.mkdir(parents=True, exist_ok=True)
        with open(self.image_manifest, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
            
        return manifest
