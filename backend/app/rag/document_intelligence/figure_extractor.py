"""
Figure Extraction, Image Preservation, and Caption Association (Phase 5).
Detects embedded raster images, vector diagrams, charts, and technical illustrations,
renders crisp figure assets, associates figure captions, and outputs LogicalFigure models.
"""

import hashlib
import logging
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

import pdfplumber
from pdfplumber.page import Page

from .models import (
    BoundingBox,
    LogicalFigure,
    BlockType,
)

logger = logging.getLogger(__name__)


class FigureExtractor:
    """
    Figure and Image Intelligence Extractor.
    Extracts embedded raster images and renders multi-component vector diagrams
    preserving exact visual fidelity, captions, geometry, and reading order.
    """

    FIGURE_CAPTION_REGEX = re.compile(
        r"^\s*(hình|figure|fig\.|sơ đồ|biểu đồ)\s+(\d+(?:\.\d+)*)[\.:\-–—]?\s*(.*)$",
        re.IGNORECASE
    )

    def __init__(
        self,
        min_image_dimension: float = 35.0,
        min_image_area: float = 1200.0,
        header_margin_pt: float = 50.0,
        footer_margin_pt: float = 50.0,
        render_dpi: int = 150,
        crop_padding_pt: float = 2.0,
    ):
        self.min_image_dimension = min_image_dimension
        self.min_image_area = min_image_area
        self.header_margin_pt = header_margin_pt
        self.footer_margin_pt = footer_margin_pt
        self.render_dpi = render_dpi
        self.crop_padding_pt = crop_padding_pt

    def is_figure_caption(self, text: str) -> bool:
        """Checks if text matches standard figure/diagram caption pattern."""
        return bool(self.FIGURE_CAPTION_REGEX.match(text.strip()))

    def extract_figures_from_page(
        self,
        page: Page,
        page_number: int,
        document_id: str,
        assets_dir: Path,
        table_bboxes: Optional[List[BoundingBox]] = None,
        is_toc_page: bool = False,
        is_cover_page: bool = False,
    ) -> Tuple[List[LogicalFigure], List[BoundingBox]]:
        """
        Detects figure regions, associates captions, crops and renders figure assets,
        and returns constructed LogicalFigure models alongside figure bounding boxes.
        """
        if is_toc_page or is_cover_page:
            # Figures on TOC or Cover pages are decorative icons, logos, or background images
            return [], []

        page_w = float(page.width)
        page_h = float(page.height)
        t_boxes = table_bboxes or []

        # 1. Detect candidate figure captions from text words
        # Extract physical lines using simple vertical grouping
        words = page.extract_words(x_tolerance=3, y_tolerance=3)
        caption_candidates = self._find_caption_lines(words, page_number)

        # 2. Extract valid embedded images
        raw_images = getattr(page, "images", []) or []
        valid_images = []
        for img in raw_images:
            x0 = float(img.get("x0", 0.0))
            top = float(img.get("top", 0.0))
            x1 = float(img.get("x1", 0.0))
            bottom = float(img.get("bottom", 0.0))
            w = max(0.0, x1 - x0)
            h = max(0.0, bottom - top)

            # Filter tiny icons, line-like artifacts, and header/footer regions
            if w < self.min_image_dimension or h < self.min_image_dimension:
                continue
            if (w * h) < self.min_image_area:
                continue
            if top < self.header_margin_pt or bottom > (page_h - self.footer_margin_pt):
                continue
            if is_cover_page and (top < 150.0 or w < 60.0):
                # Filter small logos on cover page
                continue

            bbox = BoundingBox(x0=x0, top=top, x1=x1, bottom=bottom, page_number=page_number)

            # Check if inside an already confirmed table
            inside_table = any(t.overlap_ratio(bbox) > 0.5 for t in t_boxes)
            if inside_table:
                continue

            valid_images.append({
                "bbox": bbox,
                "name": img.get("name", "img"),
                "obj": img,
            })

        # 3. Detect vector diagrams when no embedded image is present near a caption
        figures: List[LogicalFigure] = []
        figure_bboxes: List[BoundingBox] = []

        # Ensure assets directory exists
        assets_dir.mkdir(parents=True, exist_ok=True)

        assigned_images = set()

        # Step 3a: Match captions with embedded images or vector regions
        for cap in caption_candidates:
            cap_bbox = cap["bbox"]
            cap_text = cap["text"]

            # Look for an image directly above or below this caption
            matched_img_idx = None
            min_dist = float("inf")

            for idx, v_img in enumerate(valid_images):
                if idx in assigned_images:
                    continue
                i_bbox = v_img["bbox"]

                # Horizontal alignment overlap
                x_overlap = min(cap_bbox.x1, i_bbox.x1) - max(cap_bbox.x0, i_bbox.x0)
                if x_overlap < -20.0:  # Allow slight misalignment
                    continue

                # Caption directly below image: i_bbox.bottom <= cap_bbox.top
                if 0.0 <= (cap_bbox.top - i_bbox.bottom) <= 75.0:
                    dist = cap_bbox.top - i_bbox.bottom
                    if dist < min_dist:
                        min_dist = dist
                        matched_img_idx = idx
                # Caption directly above image: cap_bbox.bottom <= i_bbox.top
                elif 0.0 <= (i_bbox.top - cap_bbox.bottom) <= 50.0:
                    dist = i_bbox.top - cap_bbox.bottom
                    if dist < min_dist:
                        min_dist = dist
                        matched_img_idx = idx

            if matched_img_idx is not None:
                assigned_images.add(matched_img_idx)
                target_img = valid_images[matched_img_idx]
                f_bbox = target_img["bbox"]
                method = "embedded_image"
            else:
                # Mode B: Vector diagram detection near caption
                # Check for curves/rects above caption
                v_bbox = self._find_vector_region_near_caption(page, cap_bbox, page_number)
                if v_bbox is not None:
                    f_bbox = v_bbox
                    method = "region_render"
                else:
                    continue

            # Render and save figure asset
            fig_num = len(figures) + 1
            figure_id = f"fig_{document_id}_p{page_number}_{fig_num}"
            asset_filename = f"{figure_id}.png"
            asset_path = assets_dir / asset_filename
            rel_asset_path = f"assets/{asset_filename}"

            success = self._render_crop(page, f_bbox, asset_path)
            if not success:
                continue

            # Collect text words belonging inside the figure region
            fig_words = [
                w["text"] for w in words
                if f_bbox.contains_point((w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2)
            ]

            fig_obj = LogicalFigure(
                figure_id=figure_id,
                document_id=document_id,
                page_number=page_number,
                bbox=f_bbox,
                caption=cap_text,
                caption_block_id=cap.get("block_id"),
                caption_bbox=cap_bbox,
                image_path=rel_asset_path,
                asset_id=f"asset_{figure_id}",
                format="png",
                extraction_method=method,
                reading_order=0,
                figure_text=fig_words,
                figure_type="diagram" if method == "region_render" else "photo",
                width_pt=f_bbox.width,
                height_pt=f_bbox.height,
                source_spans=[{
                    "page": page_number,
                    "bbox": f_bbox.to_list(),
                    "type": "figure_region"
                }]
            )

            figures.append(fig_obj)
            figure_bboxes.append(f_bbox)

        # Step 3b: Handle remaining uncaptioned standalone images (photos/diagrams without explicit "Hình X" caption)
        for idx, v_img in enumerate(valid_images):
            if idx in assigned_images:
                continue
            f_bbox = v_img["bbox"]

            fig_num = len(figures) + 1
            figure_id = f"fig_{document_id}_p{page_number}_{fig_num}"
            asset_filename = f"{figure_id}.png"
            asset_path = assets_dir / asset_filename
            rel_asset_path = f"assets/{asset_filename}"

            success = self._render_crop(page, f_bbox, asset_path)
            if not success:
                continue

            fig_words = [
                w["text"] for w in words
                if f_bbox.contains_point((w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2)
            ]

            fig_obj = LogicalFigure(
                figure_id=figure_id,
                document_id=document_id,
                page_number=page_number,
                bbox=f_bbox,
                caption=None,
                image_path=rel_asset_path,
                asset_id=f"asset_{figure_id}",
                format="png",
                extraction_method="embedded_image",
                reading_order=0,
                figure_text=fig_words,
                figure_type="photo",
                width_pt=f_bbox.width,
                height_pt=f_bbox.height,
                source_spans=[{
                    "page": page_number,
                    "bbox": f_bbox.to_list(),
                    "type": "figure_region"
                }]
            )
            figures.append(fig_obj)
            figure_bboxes.append(f_bbox)

        return figures, figure_bboxes

    def extract_document_figures(
        self,
        file_path: Path,
        document_id: str,
        assets_dir: Path,
        table_bboxes_by_page: Optional[Dict[int, List[BoundingBox]]] = None,
        toc_pages: Optional[Set[int]] = None,
        cover_pages: Optional[Set[int]] = None,
    ) -> Tuple[List[LogicalFigure], Dict[int, List[BoundingBox]]]:
        """
        Processes entire PDF to extract figures across all pages.
        Returns:
            - all_figures: list of all constructed LogicalFigure blocks
            - figure_bboxes_by_page: map of page_number -> list of BoundingBoxes for word exclusion
        """
        all_figures: List[LogicalFigure] = []
        figure_bboxes_by_page: Dict[int, List[BoundingBox]] = {}

        t_map = table_bboxes_by_page or {}
        toc_set = toc_pages or set()
        cover_set = cover_pages or set()

        try:
            with pdfplumber.open(file_path) as pdf:
                for page_idx, page in enumerate(pdf.pages, start=1):
                    p_tables = t_map.get(page_idx, [])
                    is_toc = page_idx in toc_set
                    is_cover = page_idx in cover_set

                    figs, f_bboxes = self.extract_figures_from_page(
                        page=page,
                        page_number=page_idx,
                        document_id=document_id,
                        assets_dir=assets_dir,
                        table_bboxes=p_tables,
                        is_toc_page=is_toc,
                        is_cover_page=is_cover,
                    )
                    if figs:
                        all_figures.extend(figs)
                    if f_bboxes:
                        figure_bboxes_by_page[page_idx] = f_bboxes
        except Exception as e:
            logger.warning("Error during document figure extraction on %s: %s", file_path, e)

        return all_figures, figure_bboxes_by_page

    def _render_crop(self, page: Page, bbox: BoundingBox, output_path: Path) -> bool:
        """Crops page region with padding and renders to crisp PNG image."""
        try:
            if output_path.exists() and output_path.stat().st_size > 500:
                return True

            p_w = float(page.width)
            p_h = float(page.height)

            pad = self.crop_padding_pt
            c_x0 = max(0.0, bbox.x0 - pad)
            c_top = max(0.0, bbox.top - pad)
            c_x1 = min(p_w, bbox.x1 + pad)
            c_bottom = min(p_h, bbox.bottom + pad)

            if (c_x1 - c_x0) <= 5.0 or (c_bottom - c_top) <= 5.0:
                return False

            cropped = page.crop((c_x0, c_top, c_x1, c_bottom))
            img = cropped.to_image(resolution=self.render_dpi)
            img.save(output_path, format="PNG")
            return True
        except Exception as e:
            logger.warning("Failed to render figure crop at %s on page %d: %s", bbox, bbox.page_number, e)
            return False

    def _find_caption_lines(self, words: List[Dict[str, Any]], page_number: int) -> List[Dict[str, Any]]:
        """Groups words into physical lines and detects figure captions."""
        if not words:
            return []

        # Group words by similar top coordinate
        sorted_words = sorted(words, key=lambda w: (w["top"], w["x0"]))
        lines: List[List[Dict[str, Any]]] = []
        cur_line: List[Dict[str, Any]] = []
        cur_top: Optional[float] = None

        for w in sorted_words:
            if cur_top is None:
                cur_line.append(w)
                cur_top = w["top"]
            elif abs(w["top"] - cur_top) <= 4.0:
                cur_line.append(w)
            else:
                lines.append(cur_line)
                cur_line = [w]
                cur_top = w["top"]
        if cur_line:
            lines.append(cur_line)

        captions = []
        for line_words in lines:
            text = " ".join(w["text"] for w in line_words).strip()
            if self.FIGURE_CAPTION_REGEX.match(text):
                # Exclude TOC entries with dot leaders
                if "...." in text or ". . ." in text:
                    continue

                x0 = min(w["x0"] for w in line_words)
                top = min(w["top"] for w in line_words)
                x1 = max(w["x1"] for w in line_words)
                bottom = max(w["bottom"] for w in line_words)

                captions.append({
                    "text": text,
                    "bbox": BoundingBox(x0=x0, top=top, x1=x1, bottom=bottom, page_number=page_number),
                    "block_id": f"fig_cap_p{page_number}_{len(captions)}"
                })

        return captions

    def _find_vector_region_near_caption(
        self,
        page: Page,
        cap_bbox: BoundingBox,
        page_number: int,
    ) -> Optional[BoundingBox]:
        """Detects vector graphic bounding box directly above caption for diagrams."""
        curves = getattr(page, "curves", []) or []
        rects = getattr(page, "rects", []) or []
        v_objs = curves + rects
        if not v_objs:
            return None

        # Look for vector objects above caption within 300pt
        nearby = [
            o for o in v_objs
            if o.get("bottom", 0.0) <= cap_bbox.top + 5.0 and o.get("top", 0.0) >= cap_bbox.top - 320.0
        ]
        if not nearby:
            return None

        x0 = min(o.get("x0", 0.0) for o in nearby)
        top = min(o.get("top", 0.0) for o in nearby)
        x1 = max(o.get("x1", 0.0) for o in nearby)
        bottom = max(o.get("bottom", 0.0) for o in nearby)

        w = x1 - x0
        h = bottom - top
        if w >= 50.0 and h >= 40.0:
            return BoundingBox(x0=x0, top=top, x1=x1, bottom=bottom, page_number=page_number)
        return None
