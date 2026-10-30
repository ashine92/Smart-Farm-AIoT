"""
Fast Standalone Test Runner for Document Intelligence.
Executes all test functions without heavy framework discovery.
"""

import sys
import time
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parents[2]
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from tests.document_intelligence.test_document_intelligence import (
    test_numeric_parser_vietnamese_comma,
    test_numeric_parser_thousands_separator,
    test_numeric_parser_percentage,
    test_numeric_parser_ranges,
    test_numeric_parser_missing_values,
    test_segmentation_excludes_words_inside_tables,
    test_multipage_table_stitching_with_repeated_header,
    test_false_stitching_prevention_on_independent_tables,
    test_dual_output_consistency,
    test_table_qa_lookup,
    test_table_qa_cross_page_sum,
    test_table_qa_avg,
    test_table_qa_max_and_argmax,
    test_table_qa_compare,
    test_table_qa_filter_and_count,
    test_citation_manager_validation,
    get_sample_table_json,
)
from tests.document_intelligence.test_paragraph_reconstruction import (
    test_paragraph_reconstruction_two_lines_same_paragraph,
    test_paragraph_reconstruction_independent_paragraphs,
    test_heading_vs_ordered_list_classification,
    test_soft_hyphen_joining_and_range_preservation,
    test_cross_page_paragraph_continuation,
    test_dual_output_markdown_serialization,
)
from tests.document_intelligence.test_toc_reconstruction import (
    test_real_pdf_toc_reconstruction,
    test_single_page_toc_detection,
    test_multi_page_toc_continuation_and_stop,
    test_dot_leader_removal_preserves_page_numbers,
    test_multi_line_entry_merging,
    test_flattened_multi_entry_splitting,
    test_hierarchy_levels_and_parent_relationships,
    test_distinguish_three_page_types_and_resolution,
    test_markdown_rendering_nested_list,
    test_structure_aware_chunking_marks_toc_chunk,
    test_non_toc_document_safety,
)
from tests.document_intelligence.test_cover_page_reconstruction import (
    test_cover_page_detector_signals,
    test_font_relative_character_spacing,
    test_rotated_decorative_text_segregation,
    test_extended_markdown_document_ordering,
    test_real_pdf_cover_page_and_toc_regression,
)
from tests.document_intelligence.test_ordered_list_reconstruction import (
    test_single_and_multiline_ordered_list_reconstruction,
    test_heading_vs_ordered_list_disambiguation,
    test_markdown_ast_for_sequential_ordered_list,
    test_real_pdf_page_9_ordered_list,
)
from tests.document_intelligence.test_figure_extraction import (
    test_figure_caption_classification,
    test_figure_caption_not_merged_into_body_paragraph,
    test_multi_line_figure_caption,
    test_figure_words_excluded_from_body_text,
    test_canonical_figure_block_and_markdown,
    test_reading_order_interleaving_figures,
    test_dual_output_figures_json_and_chunks,
    test_real_pdf_figure_1_regression,
)

def run_all_tests():
    tests = [
        ("test_numeric_parser_vietnamese_comma", test_numeric_parser_vietnamese_comma, False),
        ("test_numeric_parser_thousands_separator", test_numeric_parser_thousands_separator, False),
        ("test_numeric_parser_percentage", test_numeric_parser_percentage, False),
        ("test_numeric_parser_ranges", test_numeric_parser_ranges, False),
        ("test_numeric_parser_missing_values", test_numeric_parser_missing_values, False),
        ("test_segmentation_excludes_words_inside_tables", test_segmentation_excludes_words_inside_tables, False),
        ("test_multipage_table_stitching_with_repeated_header", test_multipage_table_stitching_with_repeated_header, False),
        ("test_false_stitching_prevention_on_independent_tables", test_false_stitching_prevention_on_independent_tables, False),
        ("test_dual_output_consistency", test_dual_output_consistency, False),
        ("test_table_qa_lookup", test_table_qa_lookup, True),
        ("test_table_qa_cross_page_sum", test_table_qa_cross_page_sum, True),
        ("test_table_qa_avg", test_table_qa_avg, True),
        ("test_table_qa_max_and_argmax", test_table_qa_max_and_argmax, True),
        ("test_table_qa_compare", test_table_qa_compare, True),
        ("test_table_qa_filter_and_count", test_table_qa_filter_and_count, True),
        ("test_citation_manager_validation", test_citation_manager_validation, True),
        ("test_paragraph_reconstruction_two_lines_same_paragraph", test_paragraph_reconstruction_two_lines_same_paragraph, False),
        ("test_paragraph_reconstruction_independent_paragraphs", test_paragraph_reconstruction_independent_paragraphs, False),
        ("test_heading_vs_ordered_list_classification", test_heading_vs_ordered_list_classification, False),
        ("test_soft_hyphen_joining_and_range_preservation", test_soft_hyphen_joining_and_range_preservation, False),
        ("test_cross_page_paragraph_continuation", test_cross_page_paragraph_continuation, False),
        ("test_dual_output_markdown_serialization", test_dual_output_markdown_serialization, False),
        ("test_single_page_toc_detection", test_single_page_toc_detection, False),
        ("test_multi_page_toc_continuation_and_stop", test_multi_page_toc_continuation_and_stop, False),
        ("test_dot_leader_removal_preserves_page_numbers", test_dot_leader_removal_preserves_page_numbers, False),
        ("test_multi_line_entry_merging", test_multi_line_entry_merging, False),
        ("test_flattened_multi_entry_splitting", test_flattened_multi_entry_splitting, False),
        ("test_hierarchy_levels_and_parent_relationships", test_hierarchy_levels_and_parent_relationships, False),
        ("test_distinguish_three_page_types_and_resolution", test_distinguish_three_page_types_and_resolution, False),
        ("test_markdown_rendering_nested_list", test_markdown_rendering_nested_list, False),
        ("test_structure_aware_chunking_marks_toc_chunk", test_structure_aware_chunking_marks_toc_chunk, False),
        ("test_non_toc_document_safety", test_non_toc_document_safety, False),
        ("test_real_pdf_toc_reconstruction", test_real_pdf_toc_reconstruction, False),
        ("test_cover_page_detector_signals", test_cover_page_detector_signals, False),
        ("test_font_relative_character_spacing", test_font_relative_character_spacing, False),
        ("test_rotated_decorative_text_segregation", test_rotated_decorative_text_segregation, False),
        ("test_extended_markdown_document_ordering", test_extended_markdown_document_ordering, False),
        ("test_real_pdf_cover_page_and_toc_regression", test_real_pdf_cover_page_and_toc_regression, False),
        ("test_single_and_multiline_ordered_list_reconstruction", test_single_and_multiline_ordered_list_reconstruction, False),
        ("test_heading_vs_ordered_list_disambiguation", test_heading_vs_ordered_list_disambiguation, False),
        ("test_markdown_ast_for_sequential_ordered_list", test_markdown_ast_for_sequential_ordered_list, False),
        ("test_real_pdf_page_9_ordered_list", test_real_pdf_page_9_ordered_list, False),
        ("test_figure_caption_classification", test_figure_caption_classification, False),
        ("test_figure_caption_not_merged_into_body_paragraph", test_figure_caption_not_merged_into_body_paragraph, False),
        ("test_multi_line_figure_caption", test_multi_line_figure_caption, False),
        ("test_figure_words_excluded_from_body_text", test_figure_words_excluded_from_body_text, False),
        ("test_canonical_figure_block_and_markdown", test_canonical_figure_block_and_markdown, False),
        ("test_reading_order_interleaving_figures", test_reading_order_interleaving_figures, False),
        ("test_dual_output_figures_json_and_chunks", test_dual_output_figures_json_and_chunks, False),
        ("test_real_pdf_figure_1_regression", test_real_pdf_figure_1_regression, False),
    ]


    fixture_data = get_sample_table_json()
    passed = 0
    failed = 0

    print("=" * 70)
    print("RUNNING DOCUMENT INTELLIGENCE & TABLE-AWARE RAG TEST SUITE")
    print("=" * 70)

    for name, func, needs_fixture in tests:
        t0 = time.time()
        try:
            if needs_fixture:
                func(fixture_data)
            else:
                func()
            elapsed_ms = (time.time() - t0) * 1000
            print(f"  [PASS] {name:<60} ({elapsed_ms:.1f}ms)")
            passed += 1
        except Exception as e:
            elapsed_ms = (time.time() - t0) * 1000
            print(f"  [FAIL] {name:<60} ({elapsed_ms:.1f}ms): {e}")
            failed += 1

    print("=" * 70)
    print(f"TOTAL: {passed + failed} | PASSED: {passed} | FAILED: {failed}")
    print("=" * 70)

    if failed > 0:
        sys.exit(1)

if __name__ == "__main__":
    run_all_tests()
