from typing import Dict, Any, List
import json
from pathlib import Path

from .integrity import IntegrityValidator
from .data_loss import DataLossValidator
from .structure_validator import StructureValidator
from .text_validator import TextValidator

class ValidationReportGenerator:
    @staticmethod
    def generate(
        document_id: str,
        input_file: str,
        output_file: str,
        raw_text: str,
        normalized_text: str,
        tracker_logs: List[Dict[str, Any]],
        tracker_stats: Dict[str, Any]
    ) -> Dict[str, Any]:
        
        integrity_res = IntegrityValidator.validate(raw_text, normalized_text)
        data_loss_res = DataLossValidator.validate(raw_text, normalized_text)
        structure_res = StructureValidator.validate(raw_text, normalized_text)
        text_res = TextValidator.validate(tracker_logs)
        
        # Merge unexpected data loss
        integrity_res["unexpected_data_loss"] = data_loss_res["unexpected_data_loss"]
        
        # Collect all warnings
        all_warnings = structure_res["structure_warnings"] + text_res["tracker_warnings"]
        
        # Determine status
        status = "PASS"
        if integrity_res["unexpected_data_loss"]:
            status = "REVIEW_REQUIRED"
        elif any(w.get("severity") in ["ERROR", "CRITICAL"] for w in all_warnings):
            status = "REVIEW_REQUIRED"
        elif len(all_warnings) > 0:
            status = "PASS_WITH_WARNINGS"
            
        report = {
            "document_id": document_id,
            "status": status,
            "input": {
                "file": input_file
            },
            "output": {
                "file": output_file
            },
            "integrity": integrity_res,
            "statistics": data_loss_res["statistics"],
            "normalization": tracker_stats,
            "provenance": structure_res["provenance"],
            "warnings": all_warnings,
            "changes_file": f"{document_id}.changes.json"
        }
        
        return report

    @staticmethod
    def save_report(report: Dict[str, Any], output_path: Path):
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
