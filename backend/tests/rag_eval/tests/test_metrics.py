"""
Unit tests for the deterministic retrieval metrics.
Ensures that metrics like Recall, Precision, MRR, and nDCG are computed correctly,
handling all edge cases as specified.
"""

import pytest

from tests.rag_eval.retrieval.retrieval_metrics import (
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


class TestRecallAtK:
    def test_perfect_recall_at_1(self):
        assert recall_at_k({"c1"}, ["c1", "c2", "c3"], 1) == 1.0

    def test_no_relevant_documents(self):
        assert recall_at_k(set(), ["c1", "c2"], 5) == 0.0

    def test_relevant_at_rank_10(self):
        retrieved = [f"c{i}" for i in range(1, 11)]
        assert recall_at_k({"c10"}, retrieved, 5) == 0.0
        assert recall_at_k({"c10"}, retrieved, 10) == 1.0

    def test_multiple_relevant_chunks(self):
        assert recall_at_k({"c1", "c3"}, ["c1", "c2", "c3", "c4"], 3) == 1.0
        assert recall_at_k({"c1", "c4"}, ["c1", "c2", "c3", "c4"], 3) == 0.5

    def test_empty_retrieved(self):
        assert recall_at_k({"c1"}, [], 5) == 0.0


class TestPrecisionAtK:
    def test_all_relevant(self):
        assert precision_at_k({"c1", "c2", "c3"}, ["c1", "c2", "c3"], 3) == 1.0

    def test_no_relevant(self):
        assert precision_at_k({"c99"}, ["c1", "c2", "c3"], 3) == 0.0

    def test_k_larger_than_results(self):
        assert precision_at_k({"c1", "c2"}, ["c1", "c2"], 5) == 0.4  # 2/5 = 0.4

    def test_zero_k(self):
        assert precision_at_k({"c1"}, ["c1"], 0) == 0.0


class TestReciprocalRank:
    def test_first_position(self):
        assert reciprocal_rank({"c1"}, ["c1", "c2", "c3"]) == 1.0

    def test_last_position(self):
        assert reciprocal_rank({"c3"}, ["c1", "c2", "c3"]) == 1.0 / 3.0

    def test_no_relevant(self):
        assert reciprocal_rank({"c99"}, ["c1", "c2", "c3"]) == 0.0


class TestNDCG:
    def test_perfect_ranking(self):
        # Retrieved 3 items, all highly relevant
        # Grades: 3, 2, 1 -> ideal is 3, 2, 1
        assert ndcg_at_k([3, 2, 1], 3) == 1.0

    def test_inverse_ranking(self):
        # Grades: 1, 2, 3 -> ideal is 3, 2, 1
        val = ndcg_at_k([1, 2, 3], 3)
        assert 0.0 < val < 1.0

    def test_zero_relevance(self):
        assert ndcg_at_k([0, 0, 0], 3) == 0.0

    def test_missing_grades(self):
        assert ndcg_at_k([], 5) == 0.0


class TestMRR:
    def test_mrr_calculation(self):
        rrs = [1.0, 0.5, 0.0]
        assert mrr(rrs) == 0.5

    def test_empty_mrr(self):
        assert mrr([]) == 0.0
