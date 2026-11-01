import json
import hashlib
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timezone


# Canonical mapping of known approved document UUIDs in knowledge_base/documents/
# to stable DOC-XXX IDs and rich metadata so syncs are deterministic and idempotent.
CANONICAL_UUID_METADATA: Dict[str, Dict[str, Any]] = {
    "efca1f11-fa54-4c9f-aa65-5a84245e9e0a": {
        "document_id": "DOC-001",
        "title": "Quy trình kỹ thuật trồng và chăm sóc cây dứa",
        "language": "vi",
        "domain": ["cultivation", "pest_disease", "fertilization"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot", "mealybug_wilt_associated_virus"],
        "pest": ["dysmicoccus_brevipes"],
        "document_type": ["technical_guideline"],
        "source_type": ["government"],
        "tags": ["pineapple", "cultivation", "lam_dong", "planting_density", "ethephon"],
        "authority": {"authority_type": "local_government", "organization": "UBND tỉnh Lâm Đồng"},
    },
    "9e58b966-f161-4fc7-895b-ccbee0c0cc59": {
        "document_id": "DOC-002",
        "title": "Quy trình kỹ thuật phòng chống bệnh thối nõn và thối rễ cây dứa (Quy trình tạm thời)",
        "language": "vi",
        "domain": ["pest_disease"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot"],
        "pest": ["dysmicoccus_brevipes", "pratylenchus_brachyurus"],
        "document_type": ["legal_document", "technical_guideline"],
        "source_type": ["government"],
        "tags": ["pineapple", "phytophthora", "heart_rot", "root_rot", "fosetyl_aluminium", "metalaxyl"],
        "authority": {
            "authority_type": "national_government",
            "organization": "Cục Trồng trọt và Bảo vệ thực vật - Bộ Nông nghiệp và Môi trường",
        },
    },
    "f3dadfd9-53f9-4058-ba38-e07550ecc552": {
        "document_id": "DOC-003",
        "title": "Tài liệu mô hình nông nghiệp: Kỹ thuật chăm sóc dứa MD2",
        "language": "vi",
        "domain": ["cultivation", "fertilization", "pest_disease"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot", "mealybug_wilt_associated_virus"],
        "pest": ["dysmicoccus_brevipes"],
        "document_type": ["technical_guideline"],
        "source_type": ["extension"],
        "tags": ["pineapple", "md2", "npk_12_6_18", "soil_ph", "flowering_induction"],
        "authority": {"authority_type": "extension_agency", "organization": "Trung tâm Khuyến nông TP.HCM"},
    },
    "f1b77d79-251d-4812-b9b8-437bfd0192c7": {
        "document_id": "DOC-004",
        "title": "Sổ tay Hướng dẫn kỹ thuật canh tác cây dứa theo VietGAP",
        "language": "vi",
        "domain": ["cultivation", "fertilization", "pest_disease", "standards", "postharvest"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot", "mealybug_wilt_associated_virus"],
        "pest": ["dysmicoccus_brevipes"],
        "document_type": ["manual", "standard"],
        "source_type": ["government", "research"],
        "tags": ["pineapple", "vietgap", "4_dung", "brix", "post_harvest", "npk_2_1_3"],
        "authority": {"authority_type": "national_government", "organization": "Bộ Nông nghiệp và PTNT"},
    },
    "a056fa05-6000-4000-8000-fa0560000005": {
        "document_id": "DOC-005",
        "title": "Cẩm Nang Khoa Học Tưới Tiêu FAO-56 Cho Cây Dứa MD2",
        "language": "vi",
        "domain": ["irrigation", "cultivation"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot"],
        "pest": [],
        "document_type": ["technical_guideline", "scientific_manual"],
        "source_type": ["fao", "research"],
        "tags": ["pineapple", "md2", "fao56", "cam_photosynthesis", "kc", "taw", "raw", "irrigation_decision_support"],
        "authority": {"authority_type": "international_organization", "organization": "FAO Irrigation and Drainage Paper 56"},
    },
    "1e08aea0-7567-4f5d-8d92-25ef51743139": {
        "document_id": "DOC-006",
        "title": "Adapting to climate change in the tropical fruit industry: A technical guide for pineapple producers and exporters (HimalDoc / FAO)",
        "language": "en",
        "domain": ["cultivation", "irrigation", "postharvest"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot"],
        "pest": ["dysmicoccus_brevipes"],
        "document_type": ["technical_guideline"],
        "source_type": ["fao", "international"],
        "tags": ["pineapple", "climate_change", "fao_2024", "himaldoc", "sustainable_production"],
        "authority": {"authority_type": "international_organization", "organization": "Food and Agriculture Organization of the United Nations (FAO)"},
    },
    "60c23667-94fd-4e87-bc63-bdc4179d9d5e": {
        "document_id": "DOC-007",
        "title": "PINEAPPLE: Post-harvest Operations (Post Harvest Compendium - FAO/ITVER)",
        "language": "en",
        "domain": ["postharvest", "standards"],
        "crop": ["pineapple"],
        "disease": ["black_rot"],
        "pest": [],
        "document_type": ["technical_guideline", "compendium"],
        "source_type": ["fao", "research"],
        "tags": ["pineapple", "post_harvest", "cooling", "storage", "packinghouse", "export_quality"],
        "authority": {"authority_type": "international_organization", "organization": "FAO / Instituto Tecnologico de Veracruz"},
    },
    "940e76dd-a7c3-4618-86a4-1a3c14e04dc0": {
        "document_id": "DOC-008",
        "title": "Thông tư 75/2025/TT-BNNMT ban hành Danh mục thuốc bảo vệ thực vật được phép sử dụng và cấm sử dụng tại Việt Nam",
        "language": "vi",
        "domain": ["pesticide_regulation", "pest_disease", "standards"],
        "crop": ["pineapple"],
        "disease": [],
        "pest": [],
        "document_type": ["legal_document", "regulation"],
        "source_type": ["government"],
        "tags": ["pesticide_list", "75_2025_tt_bnnmt", "approved_pesticides", "banned_pesticides", "bnnmt"],
        "authority": {"authority_type": "national_government", "organization": "Bộ Nông nghiệp và Môi trường (BNNMT)"},
    },
    "a4eeee8e-d6af-4016-9b0e-d53e638a07c0": {
        "document_id": "DOC-009",
        "title": "TCVN 5002:2007 (ISO 1838:1993) - Dứa tươi: Bảo quản và vận chuyển",
        "language": "vi",
        "domain": ["postharvest", "standards"],
        "crop": ["pineapple"],
        "disease": [],
        "pest": [],
        "document_type": ["standard", "legal_document"],
        "source_type": ["national_standard"],
        "tags": ["pineapple", "tcvn_5002_2007", "iso_1838", "cold_storage", "transport", "post_harvest"],
        "authority": {"authority_type": "national_standard", "organization": "Bộ Khoa học và Công nghệ (TCVN)"},
    },
    "a957e407-6842-4f69-85b5-fc0438ff5a14": {
        "document_id": "DOC-010",
        "title": "TCVN 1871:2014 (CODEX STAN 182-1993) - Dứa quả tươi (Fresh Pineapples)",
        "language": "vi",
        "domain": ["standards", "postharvest"],
        "crop": ["pineapple"],
        "disease": [],
        "pest": [],
        "document_type": ["standard", "legal_document"],
        "source_type": ["national_standard"],
        "tags": ["pineapple", "tcvn_1871_2014", "codex_stan_182", "quality_grading", "brix_12"],
        "authority": {"authority_type": "national_standard", "organization": "Bộ Khoa học và Công nghệ (TCVN)"},
    },
    "c1e24cd5-bab2-4061-bf38-6c907d57a95e": {
        "document_id": "DOC-011",
        "title": "Caribbean Pineapple Production and Post Harvest Manual (FAO / CARDI)",
        "language": "en",
        "domain": ["cultivation", "postharvest", "pest_disease"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot", "mealybug_wilt_associated_virus"],
        "pest": ["dysmicoccus_brevipes"],
        "document_type": ["technical_guideline", "manual"],
        "source_type": ["fao", "research"],
        "tags": ["pineapple", "cardi", "fao", "production_manual", "post_harvest", "plastic_mulch"],
        "authority": {"authority_type": "international_organization", "organization": "FAO / CARDI"},
    },
    "ef4bb0cd-6e8d-4f8e-a6ee-ac53bfd8c92b": {
        "document_id": "DOC-012",
        "title": "TCVN 9062:2013 - Chồi giống dứa: Yêu cầu kỹ thuật (Sucker of pineapple - Technical requirements)",
        "language": "vi",
        "domain": ["cultivation", "standards"],
        "crop": ["pineapple"],
        "disease": ["phytophthora_heart_rot", "mealybug_wilt_associated_virus"],
        "pest": ["dysmicoccus_brevipes"],
        "document_type": ["standard", "legal_document"],
        "source_type": ["national_standard"],
        "tags": ["pineapple", "tcvn_9062_2013", "sucker_requirements", "planting_material", "queen", "cayenne"],
        "authority": {"authority_type": "national_standard", "organization": "Bộ Khoa học và Công nghệ / Viện Nghiên cứu Rau quả"},
    },
}


class DocumentRegistry:
    def __init__(self, registry_file: Path):
        self.registry_file = registry_file
        self.documents: Dict[str, Dict[str, Any]] = {}
        self._load()

    def _load(self):
        self.documents = {}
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
        # Sort by document_id (DOC-001, DOC-002, ...) for deterministic output
        sorted_docs = sorted(
            self.documents.values(),
            key=lambda d: (
                int(re.search(r"(\d+)$", str(d.get("document_id", "0"))).group(1))
                if re.search(r"(\d+)$", str(d.get("document_id", "0")))
                else 999999,
                str(d.get("document_id", "")),
            ),
        )
        with open(self.registry_file, 'w', encoding='utf-8') as f:
            for doc in sorted_docs:
                f.write(json.dumps(doc, ensure_ascii=False) + '\n')

    @staticmethod
    def calculate_sha256(file_path: Path) -> str:
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)
        return sha256_hash.hexdigest()

    @staticmethod
    def parse_markdown_frontmatter(md_path: Path) -> Dict[str, str]:
        """Extracts YAML-like frontmatter key-values from a content.md file."""
        meta: Dict[str, str] = {}
        if not md_path.exists():
            return meta
        try:
            text = md_path.read_text(encoding="utf-8", errors="replace")
            if text.startswith("---"):
                end_idx = text.find("\n---", 3)
                if end_idx != -1:
                    fm_block = text[3:end_idx].strip()
                    for line in fm_block.splitlines():
                        if ":" in line:
                            k, v = line.split(":", 1)
                            meta[k.strip()] = v.strip()
        except Exception:
            pass
        return meta

    def _next_document_id(self) -> str:
        """Generates the next sequential DOC-XXX identifier without collisions."""
        max_num = 0
        for doc_id in self.documents.keys():
            m = re.match(r"^DOC-(\d+)$", str(doc_id))
            if m:
                max_num = max(max_num, int(m.group(1)))
        # Also reserve canonical IDs (DOC-001..DOC-012) so dynamic uploads start after them if needed
        for c_meta in CANONICAL_UUID_METADATA.values():
            m = re.match(r"^DOC-(\d+)$", str(c_meta.get("document_id", "")))
            if m and c_meta["document_id"] in self.documents:
                max_num = max(max_num, int(m.group(1)))
        candidate_num = max_num + 1
        while f"DOC-{candidate_num:03d}" in self.documents:
            candidate_num += 1
        return f"DOC-{candidate_num:03d}"

    def find_by_hash(self, sha256: str) -> Optional[Dict[str, Any]]:
        for doc in self.documents.values():
            if doc.get("sha256") == sha256:
                return doc
        return None

    def find_by_uuid(self, doc_uuid: str) -> Optional[Dict[str, Any]]:
        """Finds a registered document by its folder/database UUID."""
        if not doc_uuid:
            return None
        target = str(doc_uuid).strip().lower()
        for doc in self.documents.values():
            if str(doc.get("uuid", "")).strip().lower() == target:
                return doc
            prov = doc.get("provenance") or {}
            if str(prov.get("document_uuid", "")).strip().lower() == target:
                return doc
            if target in str(doc.get("source_file", "")).lower():
                return doc
        return None

    def get_document(self, document_id: str) -> Optional[Dict[str, Any]]:
        return self.documents.get(document_id) or self.find_by_uuid(document_id)

    def upsert_approved_document(
        self,
        doc_uuid: str,
        title: Optional[str] = None,
        shared_dir: Optional[Path] = None,
        author: Optional[str] = None,
        publication_date: Optional[str] = None,
        document_type: Optional[str] = None,
        language: Optional[str] = None,
        domain: Optional[List[str]] = None,
        crop: Optional[List[str]] = None,
        disease: Optional[List[str]] = None,
        pest: Optional[List[str]] = None,
        tags: Optional[List[str]] = None,
        reviewer: Optional[str] = None,
        review_note: Optional[str] = None,
        chunk_count: Optional[int] = None,
        status: str = "INDEXED",
    ) -> Dict[str, Any]:
        """
        Automatically registers or updates an Expert-approved document in `documents.jsonl`.
        Called when an Expert approves a document (`publish_approved_document`), edits metadata,
        or during disk synchronization (`sync_with_documents_directory`).
        """
        self._load()
        uuid_str = str(doc_uuid).strip()
        canonical_preset = CANONICAL_UUID_METADATA.get(uuid_str, {})

        # Inspect physical folder in knowledge_base/documents/<uuid> if available
        fm_meta: Dict[str, str] = {}
        source_file_rel = f"knowledge_base/documents/{uuid_str}/content.md"
        source_format = "markdown"
        sha256_val = ""
        has_tables = False
        has_toc = False
        has_figures = False
        asset_count = 0

        if shared_dir and shared_dir.exists():
            content_md = shared_dir / "content.md"
            if content_md.exists():
                fm_meta = self.parse_markdown_frontmatter(content_md)
            orig_candidates = list(shared_dir.glob("original.*"))
            if orig_candidates:
                orig_file = orig_candidates[0]
                sha256_val = self.calculate_sha256(orig_file)
                source_format = orig_file.suffix.lower().lstrip(".") or "pdf"
                source_file_rel = f"knowledge_base/documents/{uuid_str}/{orig_file.name}"
            elif content_md.exists():
                sha256_val = self.calculate_sha256(content_md)
                source_format = "md"
                source_file_rel = f"knowledge_base/documents/{uuid_str}/content.md"

            has_tables = (shared_dir / "tables.json").exists()
            has_toc = (shared_dir / "toc.json").exists()
            has_figures = (shared_dir / "figures.json").exists()
            assets_dir = shared_dir / "assets"
            if assets_dir.exists() and assets_dir.is_dir():
                asset_count = sum(1 for _ in assets_dir.iterdir() if _.is_file())

        existing = self.find_by_uuid(uuid_str)
        if not existing and sha256_val:
            existing = self.find_by_hash(sha256_val)

        if existing:
            document_id = existing["document_id"]
            created_at = existing.get("created_at") or (datetime.now(timezone.utc).isoformat())
            version = int(existing.get("version", 1))
        else:
            document_id = canonical_preset.get("document_id")
            if not document_id or document_id in self.documents:
                document_id = self._next_document_id()
            created_at = datetime.now(timezone.utc).isoformat()
            version = 1

        now = datetime.now(timezone.utc).isoformat()

        resolved_title = (
            title
            or canonical_preset.get("title")
            or fm_meta.get("title")
            or (existing.get("title") if existing else None)
            or uuid_str
        )
        resolved_author = (
            author
            or fm_meta.get("author")
            or canonical_preset.get("authority", {}).get("organization")
            or (existing.get("publication", {}).get("author") if existing else None)
            or "Unknown"
        )
        resolved_pub_date = (
            publication_date
            or fm_meta.get("publication_date")
            or (existing.get("publication", {}).get("publication_date") if existing else None)
            or ""
        )
        raw_doc_type = (
            document_type
            or fm_meta.get("document_type")
            or ""
        )
        resolved_doc_types = (
            canonical_preset.get("document_type")
            or ([raw_doc_type.lower()] if raw_doc_type else [])
            or (existing.get("document_type") if existing else ["technical_guideline"])
        )
        resolved_lang = (
            language
            or canonical_preset.get("language")
            or (existing.get("language") if existing else "vi")
        )
        resolved_domain = (
            domain
            or canonical_preset.get("domain")
            or (existing.get("domain") if existing else ["cultivation"])
        )
        resolved_crop = (
            crop
            or canonical_preset.get("crop")
            or (existing.get("crop") if existing else ["pineapple"])
        )
        resolved_disease = (
            disease
            if disease is not None
            else (canonical_preset.get("disease") if "disease" in canonical_preset else (existing.get("disease", []) if existing else []))
        )
        resolved_pest = (
            pest
            if pest is not None
            else (canonical_preset.get("pest") if "pest" in canonical_preset else (existing.get("pest", []) if existing else []))
        )
        resolved_tags = (
            tags
            or canonical_preset.get("tags")
            or (existing.get("tags") if existing else ["pineapple"])
        )
        resolved_authority = (
            canonical_preset.get("authority")
            or (existing.get("authority") if existing else {"authority_type": "expert_verified", "organization": resolved_author})
        )

        record: Dict[str, Any] = {
            "document_id": document_id,
            "uuid": uuid_str,
            "title": resolved_title,
            "source_file": source_file_rel,
            "normalized_markdown": f"knowledge_base/documents/{uuid_str}/content.md",
            "source_format": source_format,
            "sha256": sha256_val or (existing.get("sha256", "") if existing else ""),
            "language": resolved_lang,
            "status": status,
            "domain": resolved_domain,
            "crop": resolved_crop,
            "disease": resolved_disease,
            "pest": resolved_pest,
            "document_type": resolved_doc_types,
            "source_type": canonical_preset.get("source_type", existing.get("source_type", ["government"]) if existing else ["government"]),
            "tags": resolved_tags,
            "authority": resolved_authority,
            "publication": {
                "author": resolved_author,
                "publication_date": resolved_pub_date,
                "document_type": raw_doc_type or (resolved_doc_types[0].upper() if resolved_doc_types else "TECHNICAL_GUIDELINE"),
            },
            "artifacts": {
                "has_original": bool(shared_dir and list(shared_dir.glob("original.*"))),
                "has_content_md": bool(shared_dir and (shared_dir / "content.md").exists()),
                "has_tables_json": has_tables,
                "has_toc_json": has_toc,
                "has_figures_json": has_figures,
                "asset_count": asset_count,
                "chunk_count": chunk_count if chunk_count is not None else (existing.get("artifacts", {}).get("chunk_count") if existing else None),
            },
            "provenance": {
                "document_uuid": uuid_str,
                "source_file": Path(source_file_rel).name,
                "source_sha256": sha256_val or (existing.get("sha256", "") if existing else ""),
                "storage_zone": f"knowledge_base/documents/{uuid_str}",
            },
            "review": {
                "status": "approved",
                "reviewed_at": now,
                "reviewer": reviewer or (existing.get("review", {}).get("reviewer") if existing else "agricultural_expert"),
                "note": review_note,
            },
            "version": version,
            "previous_version": existing.get("previous_version") if existing else None,
            "created_at": created_at,
            "updated_at": now,
        }

        self.documents[document_id] = record
        self._save()
        return record

    def remove_document_by_uuid_or_id(self, identifier: str) -> Optional[Dict[str, Any]]:
        """
        Removes a document from `documents.jsonl` by either its `DOC-XXX` ID or its folder/DB `UUID`.
        Called automatically when an Expert or Admin deletes or unpublishes a document.
        """
        self._load()
        if not identifier:
            return None
        ident = str(identifier).strip()
        if ident in self.documents:
            removed = self.documents.pop(ident)
            self._save()
            return removed

        found = self.find_by_uuid(ident)
        if found and found.get("document_id") in self.documents:
            doc_id = found["document_id"]
            removed = self.documents.pop(doc_id)
            self._save()
            return removed
        return None

    def sync_with_documents_directory(self, documents_dir: Path) -> Dict[str, Any]:
        """
        Synchronizes `knowledge_base/metadata/documents.jsonl` with the actual folders
        present in `knowledge_base/documents/`:
        1. Removes stale records in `documents.jsonl` whose folder no longer exists on disk.
        2. Upserts every valid folder (`content.md` present) in `knowledge_base/documents/`.
        Returns a summary of added, updated, removed, and total documents.
        """
        self._load()
        if not documents_dir.exists():
            return {"added": [], "updated": [], "removed": [], "total": len(self.documents)}

        disk_uuids: Dict[str, Path] = {}
        for d in sorted(documents_dir.iterdir()):
            if d.is_dir() and (d / "content.md").exists():
                disk_uuids[d.name] = d

        removed_ids: List[str] = []
        # 1. Remove any entry in documents.jsonl that is not in disk_uuids
        to_delete: List[str] = []
        for doc_id, rec in list(self.documents.items()):
            rec_uuid = rec.get("uuid") or (rec.get("provenance") or {}).get("document_uuid")
            if not rec_uuid or rec_uuid not in disk_uuids:
                to_delete.append(doc_id)

        for doc_id in to_delete:
            self.documents.pop(doc_id, None)
            removed_ids.append(doc_id)
        if to_delete:
            self._save()

        added_ids: List[str] = []
        updated_ids: List[str] = []

        # Order canonical UUIDs first (DOC-001..DOC-012), then any newer UUIDs alphabetically
        ordered_uuids = [u for u in CANONICAL_UUID_METADATA.keys() if u in disk_uuids] + [
            u for u in sorted(disk_uuids.keys()) if u not in CANONICAL_UUID_METADATA
        ]

        for u in ordered_uuids:
            existed_before = self.find_by_uuid(u) is not None
            rec = self.upsert_approved_document(
                doc_uuid=u,
                shared_dir=disk_uuids[u],
                status="INDEXED",
            )
            if existed_before:
                updated_ids.append(rec["document_id"])
            else:
                added_ids.append(rec["document_id"])

        return {
            "added": added_ids,
            "updated": updated_ids,
            "removed": removed_ids,
            "total": len(self.documents),
            "documents": self.get_all_documents(),
        }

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
        
        now = datetime.now(timezone.utc).isoformat()
        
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
            self.documents[document_id]["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._save()
            
    def update_provenance(self, document_id: str, updates: Dict[str, Any]):
        if document_id in self.documents:
            prov = self.documents[document_id].get("provenance", {})
            prov.update(updates)
            self.documents[document_id]["provenance"] = prov
            self.documents[document_id]["updated_at"] = datetime.now(timezone.utc).isoformat()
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
            self.documents[document_id]["updated_at"] = datetime.now(timezone.utc).isoformat()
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
        
        now = datetime.now(timezone.utc).isoformat()
        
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

