from typing import Dict, Any, List

class TextValidator:
    @staticmethod
    def validate(tracker_logs: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validates text quality by reviewing the tracker logs for warnings 
        (like NOT_APPLIED changes or unverified changes).
        """
        warnings = []
        
        for change in tracker_logs:
            if change.get("severity") in ["WARNING", "ERROR", "CRITICAL"]:
                # Expose this to the final report
                warnings.append({
                    "type": f"TRACKER_{change['change_type']}",
                    "page": change.get("page"),
                    "before": change.get("before"),
                    "after": change.get("after") if change.get("action") == "APPLIED" else None,
                    "suggested_after": change.get("after") if change.get("action") == "NOT_APPLIED" else None,
                    "confidence": change.get("confidence"),
                    "action": change.get("action"),
                    "severity": change.get("severity")
                })
                
        return {
            "tracker_warnings": warnings
        }
