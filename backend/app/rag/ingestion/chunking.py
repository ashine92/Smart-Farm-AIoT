"""
Document Structure-Aware and Parent-Child Chunking Strategies.
Specialized for Markdown agricultural protocols, standard operating procedures, and scientific manuals.
"""

import re
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional

from app.rag.models import ChunkType


@dataclass
class ChunkResult:
    """Represents a chunk extracted by a chunking strategy."""
    text: str
    chunk_type: str = ChunkType.SECTION.value
    heading: Optional[str] = None
    heading_level: Optional[int] = None
    section_path: List[str] = field(default_factory=list)
    parent_id: Optional[str] = None
    chunk_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseChunker(ABC):
    """Abstract base class for all chunking strategies."""

    @abstractmethod
    def chunk(self, text: str, doc_metadata: Optional[Dict[str, Any]] = None) -> List[ChunkResult]:
        """Split document text into a list of ChunkResult objects."""
        pass


class NaturalChunker(BaseChunker):
    """Fallback chunker using natural text boundaries (sentences, paragraphs)."""

    def __init__(self, chunk_size: int = 500, chunk_overlap: int = 100):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk(self, text: str, doc_metadata: Optional[Dict[str, Any]] = None) -> List[ChunkResult]:
        if not text or not text.strip():
            return []

        chunks: List[ChunkResult] = []
        paragraphs = text.split("\n\n")
        current_chunk = ""

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            if len(current_chunk) + len(para) + 2 <= self.chunk_size:
                current_chunk = f"{current_chunk}\n\n{para}".strip() if current_chunk else para
            else:
                if current_chunk:
                    chunks.append(ChunkResult(
                        text=current_chunk,
                        chunk_type=ChunkType.SECTION.value,
                        metadata=doc_metadata or {}
                    ))
                current_chunk = para

        if current_chunk:
            chunks.append(ChunkResult(
                text=current_chunk,
                chunk_type=ChunkType.SECTION.value,
                metadata=doc_metadata or {}
            ))

        return chunks


class StructureAwareChunker(BaseChunker):
    """
    Structure-Aware Chunker for Markdown files.
    
    Features:
    - Parses heading hierarchy (# H1, ## H2, ### H3, #### H4) to build breadcrumb section_paths.
    - Preserves entire markdown tables as single semantic units.
    - Preserves Action + Condition + Dose agricultural rule blocks.
    - Splits oversized sections at semantic boundaries (paragraphs/lists) without losing heading context.
    """

    HEADING_REGEX = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)
    TABLE_ROW_REGEX = re.compile(r'^\s*\|.*\|\s*$', re.MULTILINE)
    PAGE_MARKER_REGEX = re.compile(r'<!--\s*page:\s*(\d+)(?:\s*\|\s*printed_page:\s*([^\s>-]+))?\s*-->', re.IGNORECASE)
    PRINTED_PAGE_LINE_REGEX = re.compile(r'^(?:trang|page)\s+(\d{1,4}|[ivxlcdm]{1,6})\s*$|^\-\s*(\d{1,4})\s*\-$', re.IGNORECASE)

    def __init__(self, max_chunk_size: int = 800, min_chunk_size: int = 150):
        self.max_chunk_size = max_chunk_size
        self.min_chunk_size = min_chunk_size

    def chunk(self, text: str, doc_metadata: Optional[Dict[str, Any]] = None) -> List[ChunkResult]:
        if not text or not text.strip():
            return []

        # 1. Parse document into hierarchical sections
        sections = self._parse_markdown_hierarchy(text)
        
        # 2. Convert sections into structural chunks, splitting if too large
        chunks: List[ChunkResult] = []
        for sec in sections:
            sec_chunks = self._process_section(sec, doc_metadata)
            chunks.extend(sec_chunks)

        return chunks

    def _parse_markdown_hierarchy(self, text: str) -> List[Dict[str, Any]]:
        """Splits markdown into blocks labeled with heading level, heading title, path, and page provenance."""
        lines = text.split("\n")
        sections: List[Dict[str, Any]] = []
        
        current_heading_stack: List[str] = []
        current_level_stack: List[int] = []
        current_lines: List[str] = []
        current_heading = "Giới thiệu chung"
        current_level = 1
        current_physical_page: Optional[int] = None
        section_start_page: Optional[int] = None
        section_printed_page: Optional[str] = None

        for line in lines:
            page_match = self.PAGE_MARKER_REGEX.search(line)
            if page_match:
                current_physical_page = int(page_match.group(1))
                if section_start_page is None:
                    section_start_page = current_physical_page
                if page_match.group(2) and not section_printed_page:
                    section_printed_page = page_match.group(2).strip()
                cleaned_line = self.PAGE_MARKER_REGEX.sub("", line).strip()
                if not cleaned_line:
                    continue
                line = cleaned_line

            printed_match = self.PRINTED_PAGE_LINE_REGEX.match(line.strip())
            if printed_match and not section_printed_page:
                cand_printed = (printed_match.group(1) or printed_match.group(2) or "").strip()
                if cand_printed:
                    section_printed_page = cand_printed

            match = re.match(r'^(#{1,6})\s+(.+)$', line.strip())
            if match:
                # Flush previous section
                if current_lines:
                    content = "\n".join(current_lines).strip()
                    if content:
                        sections.append({
                            "heading": current_heading,
                            "level": current_level,
                            "section_path": list(current_heading_stack),
                            "content": content,
                            "physical_page": section_start_page if section_start_page is not None else current_physical_page,
                            "printed_page": section_printed_page,
                        })
                    current_lines = []

                level = len(match.group(1))
                title = match.group(2).strip()

                # Adjust heading stack according to level
                while current_level_stack and current_level_stack[-1] >= level:
                    current_level_stack.pop()
                    if current_heading_stack:
                        current_heading_stack.pop()

                current_level_stack.append(level)
                current_heading_stack.append(title)
                current_heading = title
                current_level = level
                section_start_page = current_physical_page
                section_printed_page = None
            else:
                if line.strip() and section_start_page is None and current_physical_page is not None:
                    section_start_page = current_physical_page
                current_lines.append(line)

        # Flush final section
        if current_lines:
            content = "\n".join(current_lines).strip()
            if content:
                sections.append({
                    "heading": current_heading,
                    "level": current_level,
                    "section_path": list(current_heading_stack),
                    "content": content,
                    "physical_page": section_start_page if section_start_page is not None else current_physical_page,
                    "printed_page": section_printed_page,
                })

        return sections

    def _process_section(self, section: Dict[str, Any], doc_metadata: Optional[Dict[str, Any]]) -> List[ChunkResult]:
        """Converts a section into one or more chunks, preserving tables, rules, and page provenance."""
        heading = section["heading"]
        level = section["level"]
        path = section["section_path"]
        content = section["content"]

        meta = dict(doc_metadata or {})
        phys_page = section.get("physical_page")
        prt_page = section.get("printed_page")
        if phys_page is not None:
            meta["page"] = phys_page
            meta["physical_page"] = phys_page
        if prt_page and (phys_page is None or str(prt_page) != str(phys_page)):
            meta["printed_page"] = str(prt_page)

        # Check if this section belongs to Table of Contents
        is_toc = any(
            re.search(r"^(mục lục|table of contents|contents)\b", p.strip(), re.IGNORECASE)
            for p in (path + [heading])
        )
        sec_chunk_type = ChunkType.TOC.value if is_toc else ChunkType.SECTION.value
        if is_toc:
            meta["is_toc"] = True

        # If content fits in a single chunk
        if len(content) <= self.max_chunk_size:
            full_text = f"### {' > '.join(path)}\n\n{content}" if path else content
            return [ChunkResult(
                text=full_text,
                chunk_type=sec_chunk_type,
                heading=heading,
                heading_level=level,
                section_path=path,
                metadata=meta
            )]

        # If oversized, break down into atomic semantic blocks (tables, rule blocks, paragraphs)
        blocks = self._split_into_semantic_blocks(content)
        sub_chunks: List[ChunkResult] = []
        accumulated_text = ""

        breadcrumb = f"### {' > '.join(path)}\n\n" if path else ""

        for block in blocks:
            # If adding this block exceeds limit and we already have accumulated text
            if len(accumulated_text) + len(block) > self.max_chunk_size and accumulated_text:
                sub_chunks.append(ChunkResult(
                    text=f"{breadcrumb}{accumulated_text.strip()}",
                    chunk_type=sec_chunk_type,
                    heading=heading,
                    heading_level=level,
                    section_path=path,
                    metadata=meta
                ))
                accumulated_text = block + "\n\n"
            else:
                accumulated_text += block + "\n\n"

        if accumulated_text.strip():
            sub_chunks.append(ChunkResult(
                text=f"{breadcrumb}{accumulated_text.strip()}",
                chunk_type=sec_chunk_type,
                heading=heading,
                heading_level=level,
                section_path=path,
                metadata=meta
            ))

        return sub_chunks

    def _split_into_semantic_blocks(self, content: str) -> List[str]:
        """Splits content into atomic blocks (keeps tables & list groups intact)."""
        lines = content.split("\n")
        blocks: List[str] = []
        current_block: List[str] = []
        in_table = False

        for line in lines:
            is_table_line = bool(re.match(r'^\s*\|.*\|\s*$', line))
            
            if is_table_line:
                if not in_table and current_block:
                    blocks.append("\n".join(current_block).strip())
                    current_block = []
                in_table = True
                current_block.append(line)
            else:
                if in_table:
                    # End of table
                    blocks.append("\n".join(current_block).strip())
                    current_block = []
                    in_table = False
                
                # Check for paragraph boundary
                if not line.strip() and current_block:
                    blocks.append("\n".join(current_block).strip())
                    current_block = []
                elif line.strip():
                    current_block.append(line)

        if current_block:
            blocks.append("\n".join(current_block).strip())

        # Sub-split any oversized atomic block (e.g. a 100-row table or a long single-newline page)
        # so no single chunk ever exceeds max_chunk_size and triggers O(L^2) long-context slowdown
        bounded_blocks: List[str] = []
        for blk in blocks:
            if not blk:
                continue
            if len(blk) <= self.max_chunk_size:
                bounded_blocks.append(blk)
                continue

            blk_lines = blk.split("\n")
            is_tbl = len(blk_lines) >= 2 and bool(re.match(r'^\s*\|.*\|\s*$', blk_lines[0]))
            tbl_header = blk_lines[:2] if is_tbl else []
            body_lines = blk_lines[2:] if is_tbl else blk_lines

            cur_lines: List[str] = list(tbl_header)
            cur_len = sum(len(x) + 1 for x in cur_lines)

            for bl in body_lines:
                # If a single line is itself huge, slice it safely
                if len(bl) > self.max_chunk_size:
                    if len(cur_lines) > len(tbl_header):
                        bounded_blocks.append("\n".join(cur_lines).strip())
                        cur_lines = list(tbl_header)
                        cur_len = sum(len(x) + 1 for x in cur_lines)
                    for start_i in range(0, len(bl), self.max_chunk_size):
                        bounded_blocks.append(bl[start_i:start_i + self.max_chunk_size].strip())
                    continue

                if cur_len + len(bl) + 1 > self.max_chunk_size and len(cur_lines) > len(tbl_header):
                    bounded_blocks.append("\n".join(cur_lines).strip())
                    cur_lines = list(tbl_header) + [bl]
                    cur_len = sum(len(x) + 1 for x in cur_lines)
                else:
                    cur_lines.append(bl)
                    cur_len += len(bl) + 1

            if len(cur_lines) > len(tbl_header):
                bounded_blocks.append("\n".join(cur_lines).strip())

        return [b for b in bounded_blocks if b]


class ParentChildChunker(BaseChunker):
    """
    Hierarchical Parent-Child Chunker.
    
    Structure:
    - Parent chunks (512-1024 tokens): broader context units for LLM reasoning.
    - Child chunks (128-256 tokens): focused fragments for high-precision vector retrieval.
    - Each child contains parent_id referencing its parent chunk.
    """

    def __init__(self, parent_size: int = 900, child_size: int = 250):
        self.parent_chunker = StructureAwareChunker(max_chunk_size=parent_size, min_chunk_size=200)
        self.child_size = child_size

    def chunk(self, text: str, doc_metadata: Optional[Dict[str, Any]] = None) -> List[ChunkResult]:
        if not text or not text.strip():
            return []

        # 1. Create parent chunks using Structure-Aware rules
        parents = self.parent_chunker.chunk(text, doc_metadata)
        all_chunks: List[ChunkResult] = []

        for parent in parents:
            parent.chunk_type = ChunkType.PARENT.value
            all_chunks.append(parent)

            # 2. Decompose parent into granular child retrieval chunks
            child_chunks = self._generate_children(parent, doc_metadata)
            all_chunks.extend(child_chunks)

        return all_chunks

    def _generate_children(self, parent: ChunkResult, doc_metadata: Optional[Dict[str, Any]]) -> List[ChunkResult]:
        """Generates smaller child chunks referencing parent_id, preserving table headers."""
        lines = parent.text.split("\n")
        children: List[ChunkResult] = []
        current_child_lines: List[str] = []
        current_length = 0

        breadcrumb = f"[{' > '.join(parent.section_path)}] " if parent.section_path else ""
        
        in_table = False
        table_headers = []

        for line in lines:
            # Skip pure breadcrumb header line if already recorded
            if line.startswith("### ") and parent.section_path:
                continue

            is_table_line = bool(re.match(r'^\s*\|.*\|\s*$', line))
            
            if is_table_line:
                if not in_table:
                    in_table = True
                    table_headers = []
                if len(table_headers) < 2:
                    table_headers.append(line)
            else:
                in_table = False
                table_headers = []

            current_child_lines.append(line)
            current_length += len(line) + 1

            if current_length >= self.child_size:
                child_text = "\n".join(current_child_lines).strip()
                if child_text:
                    children.append(ChunkResult(
                        text=f"{breadcrumb}{child_text}",
                        chunk_type=ChunkType.CHILD.value,
                        heading=parent.heading,
                        heading_level=parent.heading_level,
                        section_path=parent.section_path,
                        parent_id=parent.chunk_id,
                        metadata=parent.metadata
                    ))
                
                # Reset for next child, carry over table headers if still in table
                current_child_lines = []
                current_length = 0
                if in_table and table_headers:
                    current_child_lines.extend(table_headers)
                    current_length = sum(len(h) + 1 for h in table_headers)

        if current_child_lines:
            child_text = "\n".join(current_child_lines).strip()
            if child_text:
                children.append(ChunkResult(
                    text=f"{breadcrumb}{child_text}",
                    chunk_type=ChunkType.CHILD.value,
                    heading=parent.heading,
                    heading_level=parent.heading_level,
                    section_path=parent.section_path,
                    parent_id=parent.chunk_id,
                    metadata=parent.metadata
                ))

        return children


def get_chunker(strategy: str = "structure_aware") -> BaseChunker:
    """Factory creating the appropriate chunker based on strategy name."""
    strategy_lower = (strategy or "structure_aware").lower()
    if strategy_lower == "parent_child":
        return ParentChildChunker()
    elif strategy_lower == "natural":
        return NaturalChunker()
    else:
        return StructureAwareChunker()
