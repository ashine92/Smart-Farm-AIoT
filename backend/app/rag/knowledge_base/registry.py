import json
import hashlib
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

class DocumentRegistry:
    def __init__(self, registry_file: Path):
        self.registry_file = registry_file
        self.documents: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self):
        if not self.registry_file.exists():
            return
            
        with open(self.registry_file, 'r', encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    doc = json.loads(line)
                    if "document_id" in doc:
                        self.documents[doc["document_id"]] = doc
                except json.JSONDecodeError:
                    continue

    def _save(self):
        self.registry_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.registry_file, 'w', encoding='utf-8') as f:
            for doc in self.documents.values():
                f.write(json.dumps(doc, ensure_ascii=False) + '\n')

    @staticmethod
    def calculate_sha256(file_path: Path) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def find_by_hash(self, sha256: str) -> Optional[Dict[str, Any]]:
        for doc in self.documents.values():
            if doc.get("sha256") == sha256:
                return doc
        return None

    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        return self.documents.get(document_id)

    def register_document(self, 
                          source_file: Path, 
                          title: str,
                          domain: List[str] = None,
                          crop: List[str] = None,
                          disease: List[str] = None,
                          pest: List[str] = None,
                          document_type: List[str] = None,
                          source_type: List[str] = None,
                          tags: List[str] = None,
                          ai_classification: Dict[str, Any] = None,
                          authority: Dict[str, Any] = None,
                          agriculture: Dict[str, Any] = None,
                          regulatory: Dict[str, Any] = None,
                          publication: Dict[str, Any] = None) -> Dict[str, Any]:
        """Registers a new document or returns the existing one if duplicate."""
        
        sha256 = self.calculate_sha256(source_file)
        
        existing = self.find_by_hash(sha256)
        if existing:
            return existing

        # Generate a stable document ID like DOC-001
        doc_count = len(self.documents)
        document_id = f"DOC-{(doc_count + 1):03d}"
        
        now = datetime.utcnow().isoformat() + "Z"
        
        doc = {
            "document_id": document_id,
            "title": title,
            "source_file": str(source_file.as_posix()),
            "source_format": source_file.suffix.lower().lstrip('.'),
            "sha256": sha256,
            "language": "vi",
            "status": "INGESTED",
            "domain": domain or [],
            "crop": crop or [],
            "disease": disease or [],
            "pest": pest or [],
            "document_type": document_type or [],
            "source_type": source_type or [],
            "tags": tags or [],
            "ai_classification": ai_classification or {"suggested": None, "approved": None, "audit_log": []},
            "authority": authority or {"authority_type": "unknown"},
            "agriculture": agriculture or {},
            "regulatory": regulatory or {},
            "publication": publication or {},
            "provenance": {
                "source_file": source_file.name,
                "source_sha256": sha256
            },
            "review": {
                "status": "not_reviewed",
                "reviewed_at": None,
                "reviewer": None
            },
            "evidence": {
                "source_type": authority.get("authority_type", "unknown") if authority else "unknown",
                "authority": authority.get("organization", "unknown") if authority else "unknown",
                "evidence_level": "unassessed",
                "applicability": {
                    "crop": agriculture.get("crop", []) if agriculture else [],
                    "variety": agriculture.get("variety", []) if agriculture else [],
                    "region": []
                }
            },
            "version": 1,
            "previous_version": None,
            "created_at": now,
            "updated_at": now
        }
        
        self.documents[document_id] = doc
        self._save()
        
        return doc

    def update_status(self, document_id: str, new_status: str):
        if document_id in self.documents:
            self.documents[document_id]["status"] = new_status
            self.documents[document_id]["updated_at"] = datetime.utcnow().isoformat() + "Z"
            self._save()
            
    def update_provenance(self, document_id: str, updates: Dict[str, Any]):
        if document_id in self.documents:
            prov = self.documents[document_id].get("provenance", {})
            prov.update(updates)
            self.documents[document_id]["provenance"] = prov
            self.documents[document_id]["updated_at"] = datetime.utcnow().isoformat() + "Z"
            self._save()
            
    def get_all_documents(self) -> List[Dict[str, Any]]:
        return list(self.documents.values())

    def update_ai_classification(self, document_id: str, suggested: Dict[str, Any] = None, approved: Dict[str, Any] = None, audit_log: List[Dict[str, Any]] = None):
        if document_id in self.documents:
            if "ai_classification" not in self.documents[document_id]:
                self.documents[document_id]["ai_classification"] = {"suggested": None, "approved": None, "audit_log": []}
            if suggested is not None:
                self.documents[document_id]["ai_classification"]["suggested"] = suggested
            if approved is not None:
                self.documents[document_id]["ai_classification"]["approved"] = approved
            if audit_log is not None:
                if "audit_log" not in self.documents[document_id]["ai_classification"]:
                    self.documents[document_id]["ai_classification"]["audit_log"] = []
                self.documents[document_id]["ai_classification"]["audit_log"].extend(audit_log)
            self.documents[document_id]["updated_at"] = datetime.utcnow().isoformat() + "Z"
            self._save()
            
    def delete_document(self, document_id: str) -> bool:
        if document_id in self.documents:
            del self.documents[document_id]
            self._save()
            return True
        return False

class ImageRegistry:
    """Registry for managing images and visual evidence."""
    
    def __init__(self, registry_file: Path):
        self.registry_file = registry_file
        self.images: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self):
        if not self.registry_file.exists():
            return
            
        with open(self.registry_file, 'r', encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    img = json.loads(line)
                    self.images[img["image_id"]] = img

    def _save(self):
        with open(self.registry_file, 'w', encoding='utf-8') as f:
            for img in self.images.values():
                f.write(json.dumps(img, ensure_ascii=False) + '\n')

    @staticmethod
    def calculate_sha256(file_path: Path) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    def find_by_hash(self, sha256: str) -> Optional[Dict[str, Any]]:
        for img in self.images.values():
            if img.get("sha256") == sha256:
                return img
        return None

    def get_image(self, image_id: str) -> Optional[Dict[str, Any]]:
        return self.images.get(image_id)

    def register_image(self, 
                       source_file: Path,
                       image_type: str = "reference",
                       crop: List[str] = None,
                       variety: List[str] = None,
                       disease: List[str] = None,
                       taxonomy: List[str] = None,
                       tags: List[str] = None,
                       source_info: Dict[str, Any] = None,
                       label: Dict[str, Any] = None) -> Dict[str, Any]:
        """Registers a new image or returns existing one."""
        
        sha256 = self.calculate_sha256(source_file)
        
        existing = self.find_by_hash(sha256)
        if existing:
            return existing

        is_field = image_type.startswith("field")
        prefix = "IMG-FIELD" if is_field else "IMG"
        
        img_count = sum(1 for k in self.images.keys() if k.startswith(prefix))
        image_id = f"{prefix}-{(img_count + 1):06d}"
        
        now = datetime.utcnow().isoformat() + "Z"
        
        img = {
            "image_id": image_id,
            "source_filename": source_file.name,
            "sha256": sha256,
            "image_type": image_type,
            "crop": crop or [],
            "variety": variety or [],
            "disease": disease or [],
            "taxonomy": taxonomy or [],
            "tags": tags or [],
            "source": source_info or {
                "source_type": "unknown",
                "document_id": None,
                "page": None
            },
            "label": label or {
                "class": "unknown",
                "status": "unverified"
            },
            "created_at": now,
            "updated_at": now
        }
        
        self.images[image_id] = img
        self._save()
        
        return img

    def get_all_images(self) -> List[Dict[str, Any]]:
        return list(self.images.values())

    def delete_image(self, image_id: str) -> bool:
        if image_id in self.images:
            del self.images[image_id]
            self._save()
            return True
        return False

