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
