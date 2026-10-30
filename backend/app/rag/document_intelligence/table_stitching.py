"""
Multi-Page Table Continuation Detection and Stitching Engine (Phase 4).
Detects multi-page table fragments, evaluates continuation confidence,
removes repeated headers, and preserves full cell provenance.
"""

from decimal import Decimal
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .models import (
    BoundingBox,
    TableCell,
    TableColumnMeta,
    TableFragment,
    LogicalTable,
    TextBlock,
    BlockType,
    DataType,
    RowType,
)
from .numeric_parser import NumericParser

logger = logging.getLogger(__name__)


class MultiPageTableStitcher:
    """
    Evaluates pairs of table fragments on consecutive pages.
    Consolidates verified continuations into unified LogicalTable objects.
    """

    CONTINUATION_TITLE_REGEX = re.compile(
        r"\((?:tiếp\s*theo|tiếp|cont(?:\.|\b)|continued)\)",
        re.IGNORECASE
    )

    # Threshold for continuation score (0.0 to 1.0)
    CONTINUATION_THRESHOLD = 0.65

    def __init__(self, continuation_threshold: float = CONTINUATION_THRESHOLD):
        self.continuation_threshold = continuation_threshold

    def stitch_tables(
        self,
        fragments: List[TableFragment],
        text_blocks: List[TextBlock],
        document_id: str,
    ) -> List[LogicalTable]:
        """
        Groups fragments across pages into single or multi-page LogicalTable objects.
        """
        if not fragments:
            return []

        # Sort fragments by page, then by top coordinate
        sorted_frags = sorted(fragments, key=lambda f: (f.page_number, f.bbox.top))

        # Track clusters of stitched fragments: list of lists
        clusters: List[List[TableFragment]] = []
        current_cluster = [sorted_frags[0]]

        for next_frag in sorted_frags[1:]:
            prev_frag = current_cluster[-1]

            is_cont, score, reasons = self.evaluate_continuation(
                prev_frag, next_frag, text_blocks
            )

            if is_cont:
                logger.info(
                    "Stitching table fragment on page %d with page %d (score: %.2f, reasons: %s)",
                    prev_frag.page_number, next_frag.page_number, score, reasons
                )
                current_cluster.append(next_frag)
            else:
                clusters.append(current_cluster)
                current_cluster = [next_frag]

        if current_cluster:
            clusters.append(current_cluster)

        # Build LogicalTable for each cluster
        logical_tables: List[LogicalTable] = []
        for c_idx, cluster in enumerate(clusters, start=1):
            table_obj = self._consolidate_cluster(cluster, text_blocks, document_id, c_idx)
            logical_tables.append(table_obj)

        return logical_tables

    def evaluate_continuation(
        self,
        f1: TableFragment,
        f2: TableFragment,
        text_blocks: List[TextBlock],
    ) -> Tuple[bool, float, List[str]]:
        """
        Evaluates multi-signal continuation between two table fragments.
        Returns: (is_continuation, total_score, matching_reasons)
        """
        reasons = []

        # Hard Rule 1: Must be on consecutive pages
        if f2.page_number != f1.page_number + 1:
            return False, 0.0, ["Not on consecutive pages"]

        # Hard Rule 2: Cannot stitch if an intervening Section/Heading exists between f1 and f2
        # Check text blocks at bottom of page 1 or top of page 2
        for blk in text_blocks:
            if blk.page_number == f1.page_number and blk.bbox.top > f1.bbox.bottom:
                if blk.block_type in (BlockType.HEADING_1, BlockType.HEADING_2, BlockType.HEADING_3):
                    return False, 0.0, [f"Intervening heading on page {f1.page_number}: '{blk.text}'"]
            elif blk.page_number == f2.page_number and blk.bbox.bottom < f2.bbox.top:
                if blk.block_type in (BlockType.HEADING_1, BlockType.HEADING_2, BlockType.HEADING_3):
                    return False, 0.0, [f"Intervening heading on page {f2.page_number}: '{blk.text}'"]

        score = 0.0

        # Signal 1: Column Count Compatibility (Weight: 0.30)
        col_count_1 = len(f1.column_headers)
        col_count_2 = len(f2.column_headers)
        if col_count_1 == col_count_2 and col_count_1 > 0:
            score += 0.30
            reasons.append(f"Identical column count ({col_count_1})")
        else:
            return False, 0.0, [f"Column count mismatch: {col_count_1} vs {col_count_2}"]

        # Signal 2: Header Similarity (Weight: 0.35)
        # Check if f2 has a repeated header or continuation header
        header_sim = self._calculate_header_similarity(f1.column_headers, f2.column_headers)
        if header_sim >= 0.8:
            score += 0.35
            reasons.append(f"High header similarity ({header_sim:.2f})")
        elif header_sim >= 0.5:
            score += 0.20
            reasons.append(f"Moderate header similarity ({header_sim:.2f})")

        # Signal 3: Continuation marker in title/caption (Weight: 0.25)
        caption_marker = False
        if f2.caption and self.CONTINUATION_TITLE_REGEX.search(f2.caption):
            caption_marker = True
        elif f2.raw_rows and len(f2.raw_rows) > 0:
            first_row_text = " ".join(f2.raw_rows[0])
            if self.CONTINUATION_TITLE_REGEX.search(first_row_text):
                caption_marker = True

        if caption_marker:
            score += 0.25
            reasons.append("Continuation marker '(tiếp theo)' detected")

        # Signal 4: Spatial Position (Weight: 0.10)
        # f1 near bottom of page (> 400 pt) and f2 near top of page (< 350 pt)
        if f1.bbox.bottom >= 400 and f2.bbox.top <= 350:
            score += 0.10
            reasons.append("Near page boundary (bottom-to-top transition)")

        # Signal 5: Data type compatibility across columns (Weight: 0.15)
        dtype_match_count = 0
        if len(f1.cells) > 1 and len(f2.cells) > 1:
            row_sample_1 = f1.cells[1]
            row_sample_2 = f2.cells[1]
            for c1, c2 in zip(row_sample_1, row_sample_2):
                if c1.data_type == c2.data_type:
                    dtype_match_count += 1
            if dtype_match_count / max(1, col_count_1) >= 0.7:
                score += 0.15
                reasons.append("High column data-type compatibility")

        # Check if f2 has a distinctly different caption indicating an independent table
        if f2.caption and f1.caption and f2.caption != f1.caption:
            if not self.CONTINUATION_TITLE_REGEX.search(f2.caption):
                # Distinct independent caption
                return False, 0.0, [f"Distinct independent caption on page {f2.page_number}: '{f2.caption}'"]

        is_cont = (score >= self.continuation_threshold)
        return is_cont, score, reasons

    def _calculate_header_similarity(self, h1: List[str], h2: List[str]) -> float:
        """Calculates normalized jaccard word overlap across column headers."""
        if not h1 or not h2:
            return 0.0

        matches = 0
        for s1, s2 in zip(h1, h2):
            w1 = set(s1.lower().split())
            w2 = set(s2.lower().split())
            if not w1 and not w2:
                matches += 1
            elif w1 and w2:
                iou = len(w1 & w2) / len(w1 | w2)
                if iou >= 0.5 or s1.lower() == s2.lower():
                    matches += 1

        return matches / max(len(h1), len(h2))

    def _consolidate_cluster(
        self,
        cluster: List[TableFragment],
        text_blocks: List[TextBlock],
        document_id: str,
        index: int,
    ) -> LogicalTable:
        """Consolidates a sequence of continuation fragments into one LogicalTable."""
        primary_frag = cluster[0]
        table_id = f"tbl_{document_id}_{index:03d}"
        
        # Determine title: use caption if available, otherwise look for preceding heading
        if primary_frag.caption:
            title = primary_frag.caption
        else:
            nearby_headings = [
                b for b in text_blocks
                if b.page_number == primary_frag.page_number
                and b.bbox.bottom <= primary_frag.bbox.top + 5.0
                and b.bbox.bottom >= primary_frag.bbox.top - 60.0
                and b.block_type in (
                    BlockType.HEADING_1, BlockType.HEADING_2, BlockType.HEADING_3,
                    BlockType.HEADING_4, BlockType.TABLE_CAPTION
                )
            ]
            if nearby_headings:
                title = nearby_headings[-1].text.strip()
            else:
                title = f"Bảng {index}"

        source_pages = [f.page_number for f in cluster]
        is_multipage = len(cluster) > 1

        # Use canonical headers from first fragment
        col_headers = primary_frag.column_headers
        all_units: Dict[str, str] = {}
        for h in col_headers:
            u = NumericParser.extract_unit_from_header(h)
            if u:
                all_units[h] = u

        # Build column metadata
        columns: List[TableColumnMeta] = []
        for c_idx, h in enumerate(col_headers):
            col_id = re.sub(r"[^\w]+", "_", h.strip().lower()).strip("_") or f"col_{c_idx + 1}"
            columns.append(
                TableColumnMeta(
                    column_id=col_id,
                    name=h,
                    data_type=DataType.STRING,  # refined below
                    unit=all_units.get(h)
                )
            )

        # Consolidate all rows, removing repeated header rows in continuation fragments
        consolidated_rows: List[List[TableCell]] = []
        consolidated_row_types: List[RowType] = []
        all_footnotes: List[str] = list(primary_frag.footnotes)
        fragment_ids: List[str] = [f.fragment_id for f in cluster]

        current_logical_row = 0

        for f_idx, frag in enumerate(cluster):
            if f_idx > 0:
                all_footnotes.extend(frag.footnotes)

            # In the first fragment, skip row 0 if it's the header
            # In continuation fragments, check if row 0 is a repeated header
            start_row = 1 if f_idx == 0 else 0

            # If continuation fragment repeats the header, skip it!
            if f_idx > 0 and len(frag.raw_rows) > 0:
                first_row = frag.raw_rows[0]
                first_row_sim = self._calculate_header_similarity(col_headers, first_row)
                if first_row_sim >= 0.7:
                    # Repeated header!
                    logger.debug("Removing repeated header row from continuation fragment %s", frag.fragment_id)
                    start_row = 1

            for r_idx in range(start_row, len(frag.cells)):
                row_cells = frag.cells[r_idx]
                r_type = frag.row_types[r_idx] if r_idx < len(frag.row_types) else RowType.DATA
                consolidated_row_types.append(r_type)
                updated_row_cells: List[TableCell] = []

                for c_idx, cell in enumerate(row_cells):
                    # Preserve all original cell provenance!
                    updated_cell = TableCell(
                        cell_id=f"{table_id}_r{current_logical_row + 1}_c{c_idx + 1}",
                        logical_row=current_logical_row,
                        logical_col=c_idx,
                        raw_text=cell.raw_text,
                        normalized_value=cell.normalized_value,
                        numeric_value=cell.numeric_value,
                        data_type=cell.data_type,
                        unit=cell.unit or all_units.get(col_headers[c_idx] if c_idx < len(col_headers) else ""),
                        source_page=cell.source_page,
                        source_bbox=cell.source_bbox,
                        source_fragment_id=cell.source_fragment_id,
                        is_header=False,
                        rowspan=cell.rowspan,
                        colspan=cell.colspan,
                        row_type=r_type,
                    )
                    updated_row_cells.append(updated_cell)

                consolidated_rows.append(updated_row_cells)
                current_logical_row += 1

        # Deduce column data types from majority vote of cell data types
        for c_idx, col_meta in enumerate(columns):
            type_counts: Dict[DataType, int] = {}
            for row in consolidated_rows:
                if c_idx < len(row):
                    cell = row[c_idx]
                    type_counts[cell.data_type] = type_counts.get(cell.data_type, 0) + 1
            if type_counts:
                dominant_type = max(type_counts.items(), key=lambda item: item[1])[0]
                if dominant_type != DataType.STRING:
                    col_meta.data_type = dominant_type

        return LogicalTable(
            table_id=table_id,
            document_id=document_id,
            title=title,
            source_pages=source_pages,
            is_multipage=is_multipage,
            column_headers=col_headers,
            columns=columns,
            rows=consolidated_rows,
            units=all_units,
            footnotes=list(set(all_footnotes)),
            caption=primary_frag.caption,
            source_fragments=fragment_ids,
            extraction_method="pdfplumber_stitched" if is_multipage else "pdfplumber_single",
            confidence=1.0,
            row_types=consolidated_row_types,
        )
