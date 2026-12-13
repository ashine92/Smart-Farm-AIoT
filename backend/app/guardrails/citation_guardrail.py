"""
Citation Guardrail for RAG Evidence.
Verifies that all citations and source claims in the generated response exist in retrieved documents.
Prevents citation hallucinations in Qwen2.5 / GPT-5 responses.
"""

import re
from typing import Any, Dict, List, Set, Tuple


class CitationGuardrail:
    """Verifies and sanitizes citations against actual retrieved documents."""

    @staticmethod
    def extract_citations_from_text(text: str) -> List[str]:
        """Extract referenced document names, sections, or indices from text."""
        citations: Set[str] = set()

        # Match [Tài liệu X] or [Tài liệu 1, 2]
        doc_indices = re.findall(r'\[Tài liệu\s*(\d+)\]', text, re.IGNORECASE)
        for idx in doc_indices:
            citations.add(f"doc_{idx}")

        # Match file extensions commonly cited (pdf, docx, md, txt)
        file_matches = re.findall(r'([a-zA-Z0-9_\-\u00C0-\u1EF9]+\.(?:pdf|docx|md|txt))', text, re.IGNORECASE)
        for fm in file_matches:
            citations.add(fm.strip().lower())

        # Match FAO standards like FAO-56, FAO 56 Table X
        fao_matches = re.findall(r'(FAO[- ]56(?:\s*(?:Table|Bảng|Chapter|Chương)\s*\d+)?)', text, re.IGNORECASE)
        for fam in fao_matches:
            citations.add(fam.strip().lower())

        # Match Table citations like [Bảng 1, Dòng 2] or [Bảng tbl_001]
        table_matches = re.findall(r'\[(Bảng\s+[^\]]+)\]', text, re.IGNORECASE)
        for tm in table_matches:
            citations.add(tm.strip().lower())

        return list(citations)

    @classmethod
    def verify_citations(
        cls,
        generated_response: str,
        retrieved_documents: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Verify that all citations and factual claims in the generated response
        are grounded in the retrieved documents.
        """
        if not retrieved_documents:
            claimed_citations = cls.extract_citations_from_text(generated_response)
            has_factual_claims = bool(re.search(r'\d+|cần|khuyến nghị|chắc chắn|phải', generated_response, re.IGNORECASE))
            if claimed_citations or has_factual_claims:
                return {
                    "citation_validity_score": 0.0,
                    "is_grounded": False,
                    "verified_citations": [],
                    "hallucinated_citations": claimed_citations or ["unsupported_factual_claim"],
                    "available_sources": [],
                    "sanitized_response": generated_response,
                }
            return {
                "citation_validity_score": 1.0,
                "is_grounded": True,
                "verified_citations": [],
                "hallucinated_citations": [],
                "available_sources": [],
                "sanitized_response": generated_response,
            }

        doc_map: Dict[str, str] = {}
        all_doc_content = ""
        available_sources: Set[str] = set()

        for idx, doc in enumerate(retrieved_documents, 1):
            doc_key = f"doc_{idx}"
            content = doc.get("content", "")
            meta = doc.get("metadata", {}) if isinstance(doc, dict) else {}
            title = str(meta.get("title") or meta.get("filename") or doc.get("source") or "").strip().lower()
            doc_map[doc_key] = content
            if title:
                available_sources.add(title)
                doc_map[title] = content
            available_sources.add(doc_key)
            all_doc_content += " " + content

        all_doc_lower = all_doc_content.lower()
        claimed_citations = cls.extract_citations_from_text(generated_response)

        verified: List[str] = []
        hallucinated: List[str] = []

        sentences = [s.strip() for s in re.split(r'[\.\n;]+', generated_response) if s.strip()]

        for c in claimed_citations:
            c_low = c.lower()
            m_doc = re.search(r'doc_(\d+)', c_low)
            if m_doc:
                doc_num = m_doc.group(1)
                doc_key = f"doc_{doc_num}"
                target_content = doc_map.get(doc_key, "")
                surrounding_claim = ""
                for s in sentences:
                    if f"[{m_doc.group(0)}" in s.lower() or f"tài liệu {doc_num}" in s.lower() or f"tài liệu{doc_num}" in s.lower():
                        surrounding_claim = s
                        break

                # Citation ordinal is not an agronomic quantity.
                claim_text=re.sub(r'\[(?:Tài liệu\s*|doc_)[^\]]+\]','',surrounding_claim,flags=re.I)
                claim_numbers = re.findall(r'\b\d+(?:[\.,]\d+)?\b', claim_text)
                numbers_supported = all(num in target_content for num in claim_numbers)
                quantities=re.findall(r'\b\d+(?:[.,]\d+)?\s*(?:mg|kg|g|ml|l|%|ngày|giờ)(?!\w)',claim_text,flags=re.I)
                normalize_quantity=lambda text:re.sub(r'\s+','',text.casefold())
                numbers_supported=numbers_supported and all(normalize_quantity(q) in normalize_quantity(target_content) for q in quantities)

                claim_words = [w.lower() for w in re.findall(r'\b[a-zA-Z0-9_\u00C0-\u1EF9]{3,}\b', surrounding_claim)
                               if w.lower() not in ("tài", "liệu", "theo", "cho", "cần", "được", "trong")]
                overlap = sum(1 for w in claim_words if w in target_content.lower())

                if target_content and numbers_supported and (not claim_words or overlap >= 1):
                    verified.append(c)
                else:
                    hallucinated.append(c)
                continue

            m_fao_ch = re.search(r'fao[- ]56.*?(?:chapter|chương|table|bảng)\s*(\d+)', c_low)
            if m_fao_ch:
                ch_num = m_fao_ch.group(1)
                if ch_num in all_doc_content and "fao" in all_doc_lower:
                    verified.append(c)
                else:
                    hallucinated.append(c)
                continue

            matched = False
            for src in available_sources:
                if c_low in src or src in c_low:
                    matched = True
                    break
            if matched:
                verified.append(c)
            else:
                hallucinated.append(c)

        resp_numbers = set(re.findall(r'\b\d{2,}\b', generated_response))
        doc_numbers = set(re.findall(r'\b\d{2,}\b', all_doc_content))
        unsupported_numbers = resp_numbers - doc_numbers
        critical_unsupported = [n for n in unsupported_numbers if int(n) not in (2026, 24, 48, 1, 2)]

        is_grounded = (len(hallucinated) == 0) and (not critical_unsupported or (len(claimed_citations) > 0 and len(hallucinated) == 0))
        if critical_unsupported and not claimed_citations:
            is_grounded = False

        if claimed_citations:
            validity_score = len(verified) / max(len(claimed_citations), 1)
        else:
            validity_score = 1.0 if is_grounded else 0.0

        sanitized = generated_response
        if hallucinated:
            for bad_c in hallucinated:
                sanitized = sanitized.replace(bad_c, f"{bad_c} (⚠️ trích dẫn chưa kiểm chứng)")

        return {
            "citation_validity_score": round(validity_score, 2),
            "is_grounded": is_grounded,
            "verified_citations": verified,
            "hallucinated_citations": hallucinated,
            "available_sources": list(available_sources),
            "sanitized_response": sanitized,
        }
