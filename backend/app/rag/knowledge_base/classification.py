import json
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

class TaxonomyValidator:
    def __init__(self, taxonomy_file: Path):
        self.taxonomy_file = taxonomy_file
        self.valid_domains, self.valid_doc_types, self.valid_crops, self.valid_diseases, self.valid_pests, self.valid_source_types = self._load_and_flatten_taxonomy()
        
    def _load_and_flatten_taxonomy(self) -> Tuple[set, set, set, set, set, set]:
        valid_domains, valid_doc_types, valid_crops, valid_diseases, valid_pests, valid_source_types = set(), set(), set(), set(), set(), set()
        if not self.taxonomy_file.exists():
            return valid_domains, valid_doc_types, valid_crops, valid_diseases, valid_pests, valid_source_types
            
        with open(self.taxonomy_file, 'r', encoding='utf-8') as f:
            try:
                data = yaml.safe_load(f)
            except Exception:
                return valid_domains, valid_doc_types, valid_crops, valid_diseases, valid_pests, valid_source_types
                
        if not data:
            return valid_domains, valid_doc_types, valid_crops, valid_diseases, valid_pests, valid_source_types
            
        def _flatten(node, valid_set, current_path=""):
            if not isinstance(node, dict):
                return
            for key, value in node.items():
                if key in ["name", "description"]:
                    continue
                new_path = f"{current_path}.{key}" if current_path else key
                valid_set.add(new_path)
                if isinstance(value, dict):
                    _flatten(value, valid_set, new_path)
                    
        _flatten(data.get('domain', {}), valid_domains)
        _flatten(data.get('document_type', {}), valid_doc_types)
        _flatten(data.get('crop', {}), valid_crops)
        _flatten(data.get('disease', {}), valid_diseases)
        _flatten(data.get('pest', {}), valid_pests)
        _flatten(data.get('source_type', {}), valid_source_types)
        
        return valid_domains, valid_doc_types, valid_crops, valid_diseases, valid_pests, valid_source_types
        
    def validate_paths(self, paths: List[str], valid_set: set) -> Tuple[List[str], List[str]]:
        """Returns (valid_paths, invalid_paths) for a specific set"""
        valid = []
        invalid = []
        for path in paths:
            if path in valid_set:
                valid.append(path)
            else:
                invalid.append(path)
        return valid, invalid


class TagCanonicalizer:
    def __init__(self, tags_file: Path):
        self.tags_file = tags_file
        self.canonical_tags, self.alias_map = self._load_tags()
        
    def _load_tags(self) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
        if not self.tags_file.exists():
            return {}, {}
        with open(self.tags_file, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)
                tags_dict = data.get("tags", {})
                if isinstance(tags_dict, list):
                    # Fallback for old list schema if any leftover
                    tags_dict = {t: [] for t in tags_dict}
                
                # Build alias map mapping lowercased alias to canonical tag
                alias_map = {}
                for canonical, aliases in tags_dict.items():
                    alias_map[canonical.lower()] = canonical
                    for alias in aliases:
                        alias_map[alias.lower()] = canonical
                        
                return tags_dict, alias_map
            except Exception:
                return {}, {}
                
    def _save_tags(self):
        with open(self.tags_file, 'w', encoding='utf-8') as f:
            json.dump({"tags": self.canonical_tags}, f, ensure_ascii=False, indent=2)

    def canonicalize(self, tag: str) -> str:
        norm_tag = tag.strip().lower()
        # Lookup in alias map (O(1))
        return self.alias_map.get(norm_tag, tag.strip())

    def add_tags(self, new_tags: List[str]) -> bool:
        """Auto-harvests new tags. Returns True if any new tags were added."""
        added = False
        for tag in new_tags:
            clean_tag = tag.strip()
            if not clean_tag:
                continue
            norm = clean_tag.lower()
            if norm not in self.alias_map:
                # Add as a new canonical tag
                self.canonical_tags[clean_tag] = []
                self.alias_map[norm] = clean_tag
                added = True
        
        if added:
            self._save_tags()
        return added


class ClassificationValidator:
    def __init__(self, taxonomy_file: Path, tags_file: Path):
        self.tax_validator = TaxonomyValidator(taxonomy_file)
        self.tag_canonicalizer = TagCanonicalizer(tags_file)
        
    def validate(self, llm_output: Dict[str, Any]) -> Dict[str, Any]:
        """Validates LLM output against strict rules."""
        
        def _extract_paths(raw_data) -> List[str]:
            paths = []
            if isinstance(raw_data, dict):
                paths = [item["path"] for item in raw_data if isinstance(item, dict) and "path" in item]
            elif isinstance(raw_data, list):
                for item in raw_data:
                    if isinstance(item, dict) and "path" in item:
                        paths.append(item["path"])
                    elif isinstance(item, str):
                        paths.append(item)
            return paths
            
        raw_domain = llm_output.get("domain", [])
        raw_crop = llm_output.get("crop", [])
        raw_disease = llm_output.get("disease", [])
        raw_pest = llm_output.get("pest", [])
        raw_doc_type = llm_output.get("document_type", [])
        raw_source_type = llm_output.get("source_type", [])
        
        domain_paths = _extract_paths(raw_domain)
        crop_paths = _extract_paths(raw_crop)
        disease_paths = _extract_paths(raw_disease)
        pest_paths = _extract_paths(raw_pest)
        doc_type_paths = _extract_paths(raw_doc_type)
        source_type_paths = _extract_paths(raw_source_type)
        
        valid_domains, invalid_domains = self.tax_validator.validate_paths(domain_paths, self.tax_validator.valid_domains)
        valid_crops, invalid_crops = self.tax_validator.validate_paths(crop_paths, self.tax_validator.valid_crops)
        valid_diseases, invalid_diseases = self.tax_validator.validate_paths(disease_paths, self.tax_validator.valid_diseases)
        valid_pests, invalid_pests = self.tax_validator.validate_paths(pest_paths, self.tax_validator.valid_pests)
        valid_doc_types, invalid_doc_types = self.tax_validator.validate_paths(doc_type_paths, self.tax_validator.valid_doc_types)
        valid_source_types, invalid_source_types = self.tax_validator.validate_paths(source_type_paths, self.tax_validator.valid_source_types)
        
        raw_tags = llm_output.get("tags", [])
        canonical_tags = []
        if isinstance(raw_tags, list):
            for tag in raw_tags:
                if isinstance(tag, str):
                    canonical_tags.append(self.tag_canonicalizer.canonicalize(tag))
                    
        # Remove duplicates
        canonical_tags = list(set(canonical_tags))
        valid_domains = list(set(valid_domains))
        valid_crops = list(set(valid_crops))
        valid_diseases = list(set(valid_diseases))
        valid_pests = list(set(valid_pests))
        valid_doc_types = list(set(valid_doc_types))
        valid_source_types = list(set(valid_source_types))
        
        invalid_all = invalid_domains + invalid_crops + invalid_diseases + invalid_pests + invalid_doc_types + invalid_source_types
        
        return {
            "is_valid": len(invalid_all) == 0,
            "validated_domain": valid_domains,
            "validated_crop": valid_crops,
            "validated_disease": valid_diseases,
            "validated_pest": valid_pests,
            "validated_doc_type": valid_doc_types,
            "validated_source_type": valid_source_types,
            "invalid_taxonomy": invalid_all,
            "validated_tags": canonical_tags,
            "original_tags": raw_tags if isinstance(raw_tags, list) else []
        }
