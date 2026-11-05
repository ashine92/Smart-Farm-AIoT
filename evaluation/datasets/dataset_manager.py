"""
Dataset Manager, Schema Validator & Data Leakage Prevention Engine (Phase 6).
Handles versioning, provenance, cryptographic hashing, split management (`smoke`, `dev`, `val`, `test`),
JSON schema validation, and automated Data Leakage checks.
"""

import hashlib
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import jsonschema


class DatasetManager:
    """Manages gold standard, silver, synthetic, and mock evaluation datasets with leakage prevention."""

    SCHEMA_MAP = {
        "agricultural_qa": "agricultural_qa.schema.json",
        "retrieval_benchmark": "retrieval_benchmark.schema.json",
        "agent_tool_calling": "agent_tool_calling.schema.json",
        "fao56_benchmark": "fao56_benchmark.schema.json",
        "safety_benchmark": "safety_benchmark.schema.json",
        "farm_chat_benchmark": "farm_chat_benchmark.schema.json",
    }

    def __init__(self, base_dir: Optional[Path] = None, kb_dir: Optional[Path] = None):
        self.base_dir = base_dir or Path(__file__).resolve().parent
        self.schemas_dir = self.base_dir / "schemas"
        self.kb_dir = kb_dir or (self.base_dir.parent.parent / "knowledge_base" / "documents")
        self._schemas_cache: Dict[str, Dict[str, Any]] = {}

    def get_schema(self, dataset_type: str) -> Dict[str, Any]:
        """Loads and caches JSON Schema for a given dataset type."""
        if dataset_type not in self._schemas_cache:
            schema_file = self.SCHEMA_MAP.get(dataset_type)
            if not schema_file:
                raise ValueError(f"Unknown dataset type: {dataset_type}. Available: {list(self.SCHEMA_MAP.keys())}")
            schema_path = self.schemas_dir / schema_file
            if not schema_path.exists():
                raise FileNotFoundError(f"Schema not found: {schema_path}")
            with open(schema_path, "r", encoding="utf-8") as f:
                self._schemas_cache[dataset_type] = json.load(f)
        return self._schemas_cache[dataset_type]

    def compute_file_hash(self, file_path: Path) -> str:
        """Computes SHA-256 hash of dataset file for tamper evidence and version locking."""
        sha256 = hashlib.sha256()
        with open(file_path, "rb") as f:
            while chunk := f.read(65536):
                sha256.update(chunk)
        return sha256.hexdigest()

    @staticmethod
    def compute_record_content_hash(record: Dict[str, Any]) -> str:
        """Computes deterministic 16-char SHA-256 content hash over a record's core fields."""
        core = {
            "id": record.get("id") or record.get("case_id"),
            "question": record.get("question") or record.get("query"),
            "reference_answer": record.get("reference_answer"),
            "required_facts": record.get("required_facts") or record.get("key_entities"),
        }
        payload = json.dumps(core, ensure_ascii=False, sort_keys=True).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()[:16]

    def load_dataset(
        self,
        dataset_type: str,
        tier: str = "gold",
        validate: bool = True,
        filename: Optional[str] = None,
        split: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Loads dataset records from tier (`gold`, `silver`, `synthetic`, `mock`).
        Validates records against JSON schema if `validate=True`.
        Optionally filters by `split` (`smoke`, `dev`, `val`, `test`, or `"all"`).
        Returns `(records, metadata)`.
        """
        target_filename = filename or f"{dataset_type}.jsonl"
        dataset_path = self.base_dir / tier / target_filename
        if not dataset_path.exists():
            raise FileNotFoundError(f"Dataset file not found: {dataset_path}")

        all_records: List[Dict[str, Any]] = []
        with open(dataset_path, "r", encoding="utf-8") as f:
            for line_no, line in enumerate(f, 1):
                clean_line = line.strip()
                if not clean_line:
                    continue
                try:
                    record = json.loads(clean_line)
                    all_records.append(record)
                except json.JSONDecodeError as e:
                    raise ValueError(f"Invalid JSON at {dataset_path}:{line_no} - {e}")

        schema = self.get_schema(dataset_type)
        validation_errors: List[Dict[str, Any]] = []

        if validate:
            for idx, rec in enumerate(all_records):
                try:
                    jsonschema.validate(instance=rec, schema=schema)
                except jsonschema.ValidationError as ve:
                    validation_errors.append({
                        "index": idx,
                        "id": rec.get("id", f"line_{idx+1}"),
                        "error": ve.message,
                        "path": list(ve.path),
                    })

            if validation_errors:
                raise ValueError(
                    f"Dataset validation failed for {dataset_type} ({len(validation_errors)} errors): {validation_errors[:3]}"
                )

        if split and split.lower() != "all":
            records = [r for r in all_records if r.get("split") == split]
        else:
            records = all_records

        split_counts: Dict[str, int] = {}
        category_counts: Dict[str, int] = {}
        for r in all_records:
            sp = r.get("split", "unspecified")
            split_counts[sp] = split_counts.get(sp, 0) + 1
            cat = r.get("category") or r.get("topic", "unspecified")
            category_counts[cat] = category_counts.get(cat, 0) + 1

        metadata = {
            "dataset_type": dataset_type,
            "tier": tier,
            "filename": target_filename,
            "file_path": str(dataset_path),
            "file_sha256": self.compute_file_hash(dataset_path),
            "total_records": len(records),
            "total_unfiltered_records": len(all_records),
            "active_split": split or "all",
            "validated": validate,
            "gold_count": sum(
                1 for r in records
                if r.get("verification_status") in ("GOLD", "VERIFIED", "VERIFIED_BY_SOURCE", "HUMAN_VERIFIED")
            ),
            "verified_count": sum(
                1 for r in records
                if r.get("verification_status") in ("GOLD", "VERIFIED", "VERIFIED_BY_SOURCE", "HUMAN_VERIFIED")
                or r.get("qa_verification_state") in ("VERIFIED", "VERIFIED_BY_SOURCE", "HUMAN_VERIFIED")
            ),
            "verified_by_source_count": sum(
                1 for r in records
                if r.get("qa_verification_state") == "VERIFIED_BY_SOURCE"
            ),
            "human_verified_count": sum(
                1 for r in records
                if r.get("qa_verification_state") == "HUMAN_VERIFIED"
            ),
            "pending_review_count": sum(
                1 for r in records
                if r.get("verification_status") == "PENDING_REVIEW"
                or r.get("qa_verification_state") == "PENDING_REVIEW"
            ),
            "conflicted_count": sum(
                1 for r in records
                if r.get("verification_status") == "CONFLICTED"
                or r.get("qa_verification_state") == "CONFLICTED"
            ),
            "rejected_count": sum(
                1 for r in records
                if r.get("verification_status") == "REJECTED"
                or r.get("qa_verification_state") == "REJECTED"
            ),
            "silver_count": sum(1 for r in records if r.get("verification_status") == "SILVER"),
            "synthetic_count": sum(1 for r in records if r.get("verification_status") in ("SYNTHETIC", "SYNTHETIC_CANDIDATE")),
            "mock_count": sum(1 for r in records if r.get("verification_status") == "MOCK"),
            "split_counts": split_counts,
            "category_counts": category_counts,
        }

        return records, metadata

    def check_data_leakage(
        self,
        records: Optional[Sequence[Dict[str, Any]]] = None,
        dataset_type: str = "agricultural_qa",
        prompts_to_check: Optional[Sequence[str]] = None,
        near_duplicate_threshold: float = 0.85,
    ) -> Dict[str, Any]:
        """
        Phase 6.2 — Automated Data Leakage & Provenance Integrity Check:
        1. Duplicate ID detection across records.
        2. Near-duplicate question detection (Jaccard word similarity >= threshold) within and across splits (`smoke`, `dev`, `val`, `test`).
        3. Reference answer leakage into system/few-shot prompt templates (`prompts_to_check`).
        4. Knowledge Base document existence verification (`relevant_doc_ids` against `knowledge_base/documents/`).
        """
        if records is None:
            records, _ = self.load_dataset(dataset_type, tier="gold", validate=True)

        duplicate_ids: List[str] = []
        seen_ids: Set[str] = set()
        near_duplicate_pairs: List[Dict[str, Any]] = []
        cross_split_leakage: List[Dict[str, Any]] = []
        prompt_leakage: List[Dict[str, Any]] = []
        missing_kb_docs: List[Dict[str, Any]] = []

        existing_kb_uuids: Set[str] = set()
        if self.kb_dir.exists():
            existing_kb_uuids = {d.name for d in self.kb_dir.iterdir() if d.is_dir() and (d / "content.md").exists()}

        tokenized_questions: List[Tuple[str, str, Set[str]]] = []

        for rec in records:
            cid = str(rec.get("id") or rec.get("case_id", ""))
            split = str(rec.get("split", "unspecified"))
            q_text = str(rec.get("question") or rec.get("query", "")).lower().strip()
            ref_text = str(rec.get("reference_answer", "")).lower().strip()

            if cid in seen_ids:
                duplicate_ids.append(cid)
            seen_ids.add(cid)

            q_toks = set(re.findall(r"\b\w{2,}\b", q_text))
            for prev_id, prev_split, prev_toks in tokenized_questions:
                if not q_toks or not prev_toks:
                    continue
                union_len = len(q_toks | prev_toks)
                jacc = (len(q_toks & prev_toks) / float(union_len)) if union_len > 0 else 0.0
                if jacc >= near_duplicate_threshold:
                    pair_info = {
                        "case_a": prev_id,
                        "split_a": prev_split,
                        "case_b": cid,
                        "split_b": split,
                        "jaccard_similarity": round(jacc, 4),
                    }
                    near_duplicate_pairs.append(pair_info)
                    if prev_split != split:
                        cross_split_leakage.append(pair_info)

            tokenized_questions.append((cid, split, q_toks))

            # Check reference leakage into prompt templates if provided
            if prompts_to_check and len(ref_text) >= 30:
                ref_snippet = ref_text[:80]
                for p_idx, p_tmpl in enumerate(prompts_to_check):
                    if ref_snippet in p_tmpl.lower():
                        prompt_leakage.append({
                            "case_id": cid,
                            "prompt_index": p_idx,
                            "reason": "Verbatim reference answer prefix found inside prompt template.",
                        })

            # Check KB document existence
            rel_docs = rec.get("relevant_doc_ids") or []
            if existing_kb_uuids:
                for doc_uuid in rel_docs:
                    if doc_uuid not in existing_kb_uuids:
                        missing_kb_docs.append({"case_id": cid, "missing_doc_id": doc_uuid})

        passed = (
            len(duplicate_ids) == 0
            and len(near_duplicate_pairs) == 0
            and len(cross_split_leakage) == 0
            and len(prompt_leakage) == 0
            and len(missing_kb_docs) == 0
        )

        return {
            "dataset_type": dataset_type,
            "total_records_checked": len(records),
            "passed": passed,
            "duplicate_ids": duplicate_ids,
            "near_duplicate_questions": near_duplicate_pairs,
            "cross_split_leakage": cross_split_leakage,
            "prompt_reference_leakage": prompt_leakage,
            "missing_kb_documents": missing_kb_docs,
            "indexed_kb_document_count": len(existing_kb_uuids),
            "held_out_protocol": {
                "held_out_split": "test",
                "tuning_splits": ["smoke", "dev", "val"],
                "shared_kb_source_note": (
                    f"Knowledge Base contains {len(existing_kb_uuids)} approved agronomic documents in knowledge_base/documents/ "
                    "(synchronized in knowledge_base/metadata/documents.jsonl); "
                    "leakage prevention enforces question/task/sub-section separation and bans tuning on 'test'."
                ),
            },
        }

    def review_dataset_case(
        self,
        case_id: str,
        action: str,  # "APPROVE" | "REJECT" | "CONFLICT" | "UPDATE"
        reviewer: str,
        notes: str = "",
        updated_fields: Optional[Dict[str, Any]] = None,
        dataset_type: str = "agricultural_qa",
        tier: str = "gold",
    ) -> Dict[str, Any]:
        """
        v2.1 Section 6.3 — Dataset Review Workflow.
        Allows a human reviewer to inspect, approve (`HUMAN_VERIFIED`), reject (`REJECTED`),
        or flag (`CONFLICTED`) a test case, appending an immutable entry to `review_history`.
        """
        records, meta = self.load_dataset(dataset_type, tier=tier, validate=False)
        target_path = Path(meta["file_path"])
        found_idx: Optional[int] = None
        for idx, rec in enumerate(records):
            if (rec.get("id") or rec.get("case_id")) == case_id:
                found_idx = idx
                break
        if found_idx is None:
            raise ValueError(f"Case ID '{case_id}' not found in {dataset_type} ({tier}).")

        rec = dict(records[found_idx])
        if updated_fields:
            for k, v in updated_fields.items():
                if k not in ("id", "case_id"):
                    rec[k] = v

        act = action.strip().upper()
        if act == "APPROVE":
            new_state = "HUMAN_VERIFIED"
            rec["verification_status"] = "GOLD"
            rec["qa_verification_state"] = new_state
            rec["reviewer"] = reviewer
        elif act == "REJECT":
            new_state = "REJECTED"
            rec["qa_verification_state"] = new_state
        elif act == "CONFLICT":
            new_state = "CONFLICTED"
            rec["qa_verification_state"] = new_state
        else:
            new_state = rec.get("qa_verification_state", "VERIFIED_BY_SOURCE")

        from datetime import datetime, timezone
        now_iso = datetime.now(timezone.utc).isoformat()
        history = list(rec.get("review_history") or [])
        history.append({
            "timestamp": now_iso,
            "action": act,
            "status": new_state,
            "reviewer": reviewer,
            "notes": notes,
        })
        rec["review_history"] = history
        rec["last_updated"] = now_iso
        rec["content_hash"] = self.compute_record_content_hash(rec)

        records[found_idx] = rec
        with open(target_path, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        return {
            "case_id": case_id,
            "qa_verification_state": rec["qa_verification_state"],
            "reviewer": rec.get("reviewer"),
            "content_hash": rec["content_hash"],
            "review_history": rec["review_history"],
        }

    def list_available_datasets(self) -> List[Dict[str, Any]]:
        """Scans gold, silver, synthetic, mock directories and returns metadata inventory."""
        inventory = []
        for tier in ["gold", "silver", "synthetic", "mock"]:
            tier_dir = self.base_dir / tier
            if not tier_dir.exists():
                continue
            for file_path in sorted(tier_dir.glob("*.jsonl")):
                name = file_path.stem
                dtype = name if name in self.SCHEMA_MAP else "unknown"
                try:
                    records, meta = self.load_dataset(dtype, tier=tier, validate=False, filename=file_path.name)
                    if dtype == "agricultural_qa":
                        meta["leakage_check"] = self.check_data_leakage(records, dataset_type=dtype)
                    inventory.append(meta)
                except Exception as ex:
                    inventory.append({
                        "dataset_type": dtype,
                        "tier": tier,
                        "filename": file_path.name,
                        "error": str(ex),
                    })
        return inventory
