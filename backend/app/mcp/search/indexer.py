"""
Dynamic Tool Search Indexer (Microsoft Foundry Inspired).
Implements BM25 sparse index over MCP tool catalog with Vietnamese normalization.
"""

import math
import re
import unicodedata
from typing import Dict, List, Set, Any, Optional

from app.mcp.core.types import MCPTool


def normalize_search_text(text: str) -> str:
    """Standardizes Vietnamese text, handles diacritics and symbols."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text.strip().lower())
    text = text.replace(".", " ").replace("_", " ").replace("-", " ")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def remove_vietnamese_accents(text: str) -> str:
    """Converts Vietnamese accented characters to plain ASCII for diacritic-free queries."""
    s1 = "àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ"
    s0 = "aaaaaaaaaaaaaaaaaeeeeeeeeeeeiiiiiooooooooooooooooouuuuuuuuuuuyyyyyd"
    result = []
    for ch in text:
        idx = s1.find(ch)
        if idx >= 0:
            result.append(s0[idx])
        else:
            result.append(ch)
    return "".join(result)


def tokenize(text: str) -> List[str]:
    """Tokenizes text into words and generates non-accented variants."""
    norm = normalize_search_text(text)
    tokens = norm.split()
    expanded: List[str] = []
    for t in tokens:
        expanded.append(t)
        no_acc = remove_vietnamese_accents(t)
        if no_acc != t:
            expanded.append(no_acc)
    return expanded


class ToolCatalogIndexer:
    """In-memory BM25 index over registered MCP tools."""

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        self.k1 = k1
        self.b = b
        self.docs: Dict[str, MCPTool] = {}
        self.doc_tokens: Dict[str, List[str]] = {}
        self.doc_lengths: Dict[str, int] = {}
        self.avg_doc_length: float = 0.0
        self.inverted_index: Dict[str, Dict[str, int]] = {}  # term -> {doc_id: freq}
        self.idf: Dict[str, float] = {}

    def build_index(self, tools: List[MCPTool]) -> None:
        """Indexes all active MCP tools with metadata expansion."""
        self.docs = {t.name: t for t in tools}
        self.doc_tokens = {}
        self.doc_lengths = {}
        self.inverted_index = {}
        total_len = 0

        for tool in tools:
            # Aggregate search fields
            search_corpus = [
                tool.name,
                tool.description,
                tool.category,
                " ".join(tool.aliases),
                " ".join(tool.tags),
                tool.additional_search_text or "",
            ]
            full_text = " ".join(filter(None, search_corpus))
            tokens = tokenize(full_text)
            self.doc_tokens[tool.name] = tokens
            doc_len = len(tokens)
            self.doc_lengths[tool.name] = doc_len
            total_len += doc_len

            # Inverted index
            term_freq: Dict[str, int] = {}
            for t in tokens:
                term_freq[t] = term_freq.get(t, 0) + 1
            for t, freq in term_freq.items():
                if t not in self.inverted_index:
                    self.inverted_index[t] = {}
                self.inverted_index[t][tool.name] = freq

        n_docs = len(tools)
        self.avg_doc_length = (total_len / n_docs) if n_docs > 0 else 1.0

        # Compute IDF for all terms
        self.idf = {}
        for term, posting in self.inverted_index.items():
            df = len(posting)
            # Standard Robertson-Spärck Jones IDF with smoothing
            self.idf[term] = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))

    def score(self, query_tokens: List[str], doc_name: str) -> float:
        """Computes BM25 score for a document given tokenized query."""
        if doc_name not in self.doc_lengths:
            return 0.0

        score = 0.0
        doc_len = self.doc_lengths[doc_name]
        len_norm = 1.0 - self.b + self.b * (doc_len / self.avg_doc_length)

        for q in query_tokens:
            if q not in self.inverted_index or doc_name not in self.inverted_index[q]:
                continue
            tf = self.inverted_index[q][doc_name]
            idf = self.idf.get(q, 0.0)
            term_score = idf * (tf * (self.k1 + 1.0)) / (tf + self.k1 * len_norm)
            score += term_score

        return score

