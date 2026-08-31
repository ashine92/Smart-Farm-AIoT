import json
import requests
from datetime import datetime
from typing import Dict, Any, List
from app.core.config import settings

class LLMClassifier:
    def __init__(self):
        self.provider = settings.default_llm_provider
        self.model = settings.ollama_model
        self.host = settings.ollama_host
        self.timeout = settings.ollama_timeout
        
    def check_ollama_health(self) -> tuple[bool, str]:
        """Checks if Ollama is running and the required model is pulled."""
        if self.provider != "ollama":
            return True, "Not using Ollama"
            
        try:
            resp = requests.get(f"{self.host}/api/tags", timeout=3)
            resp.raise_for_status()
            models = resp.json().get("models", [])
            model_names = [m["name"] for m in models]
            
            # Check if exactly matching or matching with :latest
            if self.model not in model_names and f"{self.model}:latest" not in model_names:
                return False, f"Ollama is running, but model '{self.model}' is not pulled. Available: {model_names}"
            return True, "OK"
        except requests.exceptions.ConnectionError:
            return False, f"Ollama service is NOT running or accessible at {self.host}"
        except Exception as e:
            return False, f"Ollama health check failed: {e}"
            
    def classify(self, text_sample: str, valid_domains: List[str], valid_crops: List[str], valid_diseases: List[str], valid_pests: List[str], valid_doc_types: List[str], valid_source_types: List[str]) -> Dict[str, Any]:
        prompt = f"""You are an expert agricultural classification AI.
Analyze the following document sample and extract the most relevant paths for domain, crop, disease, pest, document_type, and source_type, as well as specific tags.

Rules:
1. 'domain': MUST be a list of strings chosen ONLY from this valid list: {valid_domains}. Do NOT invent new paths.
2. 'crop': MUST be a list of strings chosen ONLY from this valid list: {valid_crops}. Do NOT invent new paths.
3. 'disease': MUST be a list of strings chosen ONLY from this valid list: {valid_diseases}. Do NOT invent new paths.
4. 'pest': MUST be a list of strings chosen ONLY from this valid list: {valid_pests}. Do NOT invent new paths.
5. 'document_type': MUST be a list of strings chosen ONLY from this valid list: {valid_doc_types}. Do NOT invent new paths.
6. 'source_type': MUST be a list of strings chosen ONLY from this valid list: {valid_source_types}. Do NOT invent new paths.
7. 'tags': MUST be a list of 3-5 specific keywords (e.g., specific fertilizers, locations) found in the text.
8. Return ONLY a valid JSON object matching this schema: {{"domain": [], "crop": [], "disease": [], "pest": [], "document_type": [], "source_type": [], "tags": [], "confidence": 0.95}}
9. 'confidence' MUST be a float between 0.0 and 1.0 indicating how certain you are of these classifications. If you find no relevant tags, return 0.0.

Document Sample:
{text_sample}
"""
        
        start_time = datetime.utcnow()
        result = {
            "domain": [],
            "crop": [],
            "disease": [],
            "pest": [],
            "document_type": [],
            "source_type": [],
            "tags": [],
            "provenance": {
                "model": self.model,
                "provider": self.provider,
                "timestamp": start_time.isoformat() + "Z",
                "confidence": 0.0
            }
        }
        
        if self.provider == "ollama":
            is_healthy, health_msg = self.check_ollama_health()
            if not is_healthy:
                result["provenance"]["error"] = f"Pre-flight Check Failed: {health_msg}"
                result["provenance"]["confidence"] = 0.0
                return result
                
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "format": "json"
            }
            try:
                resp = requests.post(f"{self.host}/api/generate", json=payload, timeout=self.timeout)
                resp.raise_for_status()
                data = resp.json()
                
                # Extract output
                output_str = data.get("response", "{}")
                output_json = json.loads(output_str)
                
                result["domain"] = output_json.get("domain", [])
                result["crop"] = output_json.get("crop", [])
                result["disease"] = output_json.get("disease", [])
                result["pest"] = output_json.get("pest", [])
                result["document_type"] = output_json.get("document_type", [])
                result["source_type"] = output_json.get("source_type", [])
                result["tags"] = output_json.get("tags", [])
                
                # Use model's self-reported confidence if available
                # If model returned empty arrays but high confidence, penalize it to 0.0
                model_conf = float(output_json.get("confidence", 0.90))
                if not result["domain"] and not result["crop"] and not result["disease"] and not result["pest"] and not result["document_type"] and not result["source_type"] and not result["tags"]:
                    model_conf = 0.0
                    
                result["provenance"]["confidence"] = model_conf
                
            except Exception as e:
                result["provenance"]["error"] = f"Error: {str(e)} | Raw Output: {output_str if 'output_str' in locals() else 'None'}"
                result["provenance"]["confidence"] = 0.0
        else:
            # Azure not implemented in CLI for now
            result["provenance"]["error"] = "Provider not supported in CLI auto-tagging."
            result["provenance"]["confidence"] = 0.0
            
        return result
