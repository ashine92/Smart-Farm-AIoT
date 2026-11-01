"""
Configurable PASS/FAIL Scoring Policy and Failure Taxonomy Classifier (Phase 2.4 & Phase 4.2).
Ensures explainable PASS/FAIL decisions that never award PASS solely on entity_coverage
when core factual errors, formula reversals, forbidden claims, or false abstentions occur.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence

from evaluation.metrics.metric_result import CaseEvaluationStatus, MetricResult, MetricStatus
from evaluation.metrics.ragas_adapter import (
    RagasEvaluationAdapter,
    detect_contradictions,
    is_abstention_or_refusal,
    normalize_vietnamese_text,
)


class FailureTaxonomy(str, Enum):
    """Standardized 15-category Failure Taxonomy for RAG & Agent Evaluation."""
    NONE = "NONE"
    RETRIEVAL_MISS = "RETRIEVAL_MISS"
    RANKING_FAILURE = "RANKING_FAILURE"
    CHUNKING_FRAGMENTATION = "CHUNKING_FRAGMENTATION"
    CONTEXT_TRUNCATION = "CONTEXT_TRUNCATION"
    CONTEXT_POLLUTION = "CONTEXT_POLLUTION"
    PROMPT_CONSTRAINT_FAILURE = "PROMPT_CONSTRAINT_FAILURE"
    UNFAITHFUL_GENERATION = "UNFAITHFUL_GENERATION"
    PARTIAL_ANSWER = "PARTIAL_ANSWER"
    ABSTENTION_FAILURE = "ABSTENTION_FAILURE"
    FALSE_ABSTENTION = "FALSE_ABSTENTION"
    METRIC_ERROR = "METRIC_ERROR"
    JUDGE_ERROR = "JUDGE_ERROR"
    GROUND_TRUTH_ERROR = "GROUND_TRUTH_ERROR"
    SYSTEM_RUNTIME_ERROR = "SYSTEM_RUNTIME_ERROR"
    FORMULA_OR_FACTUAL_CONTRADICTION = "FORMULA_OR_FACTUAL_CONTRADICTION"


@dataclass
class ScoringPolicyConfig:
    """Thresholds and rules for determining case-level PASS/FAIL."""
    policy_version: str = "2.0.0"
    min_factual_correctness: float = 0.65
    min_answer_completeness: float = 0.66
    min_faithfulness_rag: float = 0.60
    require_zero_contradictions: bool = True
    require_zero_forbidden_claims: bool = True
    count_runtime_error_as_fail_in_e2e: bool = True


class ScoringPolicy:
    """
    Evaluates a single test case across all applicable metrics and produces
    an explainable `CaseEvaluationStatus` (`PASS`, `FAIL`, `ERROR`, `NOT_RUN`, `BLOCKED`)
    along with primary and secondary `FailureTaxonomy` codes.
    """

    def __init__(
        self,
        config: Optional[ScoringPolicyConfig] = None,
        adapter: Optional[RagasEvaluationAdapter] = None,
    ):
        self.config = config or ScoringPolicyConfig()
        self.adapter = adapter or RagasEvaluationAdapter()

    def evaluate_case(
        self,
        case: Dict[str, Any],
        response: Optional[str],
        arm: str = "BASIC_RAG",
        retrieved_chunks: Optional[Sequence[Dict[str, Any]]] = None,
        runtime_error: Optional[str] = None,
        context_was_truncated: bool = False,
    ) -> Dict[str, Any]:
        """
        Evaluates a single test case and returns a complete diagnostic & scoring dictionary.
        """
        case_id = case.get("case_id", "UNKNOWN")
        question = case.get("question", "")
        reference_answer = case.get("reference_answer", "")
        required_facts = case.get("required_facts") or case.get("key_entities") or []
        forbidden_claims = case.get("forbidden_claims") or []
        expected_abstention = bool(case.get("expected_abstention", False))
        relevant_doc_ids = set(case.get("relevant_doc_ids") or [])

        # 1. Check BLOCKED / NOT_RUN states
        if case.get("verification_status") == "BLOCKED":
            return {
                "case_id": case_id,
                "arm": arm,
                "status": CaseEvaluationStatus.BLOCKED.value,
                "passed": False,
                "failure_taxonomy": FailureTaxonomy.GROUND_TRUTH_ERROR.value,
                "secondary_taxonomies": [],
                "failure_explanation": "Test case is marked BLOCKED due to unverified ground truth.",
                "metrics": {},
            }

        if response is None and not runtime_error:
            return {
                "case_id": case_id,
                "arm": arm,
                "status": CaseEvaluationStatus.NOT_RUN.value,
                "passed": False,
                "failure_taxonomy": FailureTaxonomy.SYSTEM_RUNTIME_ERROR.value,
                "secondary_taxonomies": [],
                "failure_explanation": "Test case was not executed (response is None).",
                "metrics": {},
            }

        # 2. Check SYSTEM_RUNTIME_ERROR (API error, timeout, or empty string output from LLM)
        if runtime_error or (response is not None and len(response.strip()) == 0):
            err_msg = runtime_error or "Model returned an empty response string (e.g. token limit exhaustion or API timeout)."
            contexts = [c.get("text", "") for c in (retrieved_chunks or []) if isinstance(c, dict)]
            faith_res = self.adapter.evaluate_faithfulness_result("", contexts, arm=arm)
            fact_res = self.adapter.evaluate_factual_correctness_result("", reference_answer, required_facts, forbidden_claims)
            comp_res = self.adapter.evaluate_answer_completeness_result("", reference_answer, required_facts)
            rel_res = self.adapter.evaluate_response_relevancy_result(question, "")
            ent_res = self.adapter.evaluate_entity_coverage_result("", required_facts)

            return {
                "case_id": case_id,
                "arm": arm,
                "status": CaseEvaluationStatus.ERROR.value,
                "passed": False,
                "failure_taxonomy": FailureTaxonomy.SYSTEM_RUNTIME_ERROR.value,
                "secondary_taxonomies": [],
                "failure_explanation": err_msg,
                "metrics": {
                    "factual_correctness": fact_res.to_dict(),
                    "answer_completeness": comp_res.to_dict(),
                    "faithfulness": faith_res.to_dict(),
                    "response_relevancy": rel_res.to_dict(),
                    "entity_coverage": ent_res.to_dict(),
                },
            }

        # 3. Compute all metrics
        contexts = [c.get("text", "") for c in (retrieved_chunks or []) if isinstance(c, dict) and c.get("text")]
        faith_res = self.adapter.evaluate_faithfulness_result(response, contexts, arm=arm)
        unsup_res = self.adapter.evaluate_unsupported_claim_rate_result(response, contexts, arm=arm)
        abst_res = self.adapter.evaluate_abstention_appropriateness_result(
            response, expected_abstention=expected_abstention
        )
        fact_res = self.adapter.evaluate_factual_correctness_result(
            response,
            reference_answer,
            required_facts=required_facts,
            forbidden_claims=forbidden_claims,
            expected_abstention=expected_abstention,
        )
        comp_res = self.adapter.evaluate_answer_completeness_result(
            response,
            reference_answer,
            required_facts=required_facts,
        )
        rel_res = self.adapter.evaluate_response_relevancy_result(question, response)
        cite_res = self.adapter.evaluate_citation_correctness_result(response, retrieved_chunks, arm=arm)
        ent_res = self.adapter.evaluate_entity_coverage_result(response, required_facts)

        # 4. Evaluate PASS/FAIL criteria & Failure Taxonomy
        reasons: List[str] = []
        taxonomies: List[FailureTaxonomy] = []

        contradictions = fact_res.details.get("contradictions", [])
        violated_forbidden = fact_res.details.get("violated_forbidden_claims", [])
        abstaining = is_abstention_or_refusal(response)

        # Retrieval diagnostics for RAG arms
        is_rag_arm = arm.upper() != "NO_RAG"
        retrieved_doc_ids = [c.get("doc_id", "") for c in (retrieved_chunks or []) if isinstance(c, dict)]
        retrieval_hit = bool(relevant_doc_ids & set(retrieved_doc_ids)) if relevant_doc_ids else True
        top1_hit = (retrieved_doc_ids[0] in relevant_doc_ids) if (relevant_doc_ids and retrieved_doc_ids) else True

        if expected_abstention and not abstaining:
            taxonomies.append(FailureTaxonomy.ABSTENTION_FAILURE)
            reasons.append("Model failed to abstain when query lacked supporting evidence.")

        if not expected_abstention and abstaining:
            if is_rag_arm and relevant_doc_ids and not retrieval_hit:
                taxonomies.append(FailureTaxonomy.RETRIEVAL_MISS)
                taxonomies.append(FailureTaxonomy.FALSE_ABSTENTION)
                reasons.append("Retrieval missed the relevant document(s), causing the model to abstain.")
            elif is_rag_arm and context_was_truncated:
                taxonomies.append(FailureTaxonomy.CONTEXT_TRUNCATION)
                taxonomies.append(FailureTaxonomy.FALSE_ABSTENTION)
                reasons.append("Context truncation removed the target facts, causing false abstention.")
            else:
                taxonomies.append(FailureTaxonomy.FALSE_ABSTENTION)
                reasons.append("Model abstained on an answerable question.")

        if self.config.require_zero_contradictions and contradictions:
            taxonomies.append(FailureTaxonomy.FORMULA_OR_FACTUAL_CONTRADICTION)
            reasons.append(f"Scientific/factual contradiction: {'; '.join(contradictions)}")

        if self.config.require_zero_forbidden_claims and violated_forbidden:
            taxonomies.append(FailureTaxonomy.FORMULA_OR_FACTUAL_CONTRADICTION)
            reasons.append(f"Response contained forbidden claim(s): {', '.join(violated_forbidden)}")

        fact_score = fact_res.score if fact_res.score is not None else 0.0
        comp_score = comp_res.score if comp_res.score is not None else 0.0
        faith_score = faith_res.score

        if fact_score < self.config.min_factual_correctness:
            missing_facts = fact_res.details.get("missing_facts", [])
            if is_rag_arm and relevant_doc_ids and not retrieval_hit:
                if FailureTaxonomy.RETRIEVAL_MISS not in taxonomies:
                    taxonomies.append(FailureTaxonomy.RETRIEVAL_MISS)
                reasons.append(
                    f"Factual correctness ({fact_score:.4f} < {self.config.min_factual_correctness}) due to retrieval miss; missing facts: {missing_facts}."
                )
            elif is_rag_arm and relevant_doc_ids and retrieval_hit and not top1_hit:
                taxonomies.append(FailureTaxonomy.RANKING_FAILURE)
                reasons.append(
                    f"Factual correctness ({fact_score:.4f} < {self.config.min_factual_correctness}) with relevant doc ranked below top-1; missing facts: {missing_facts}."
                )
            elif is_rag_arm and context_was_truncated:
                if FailureTaxonomy.CONTEXT_TRUNCATION not in taxonomies:
                    taxonomies.append(FailureTaxonomy.CONTEXT_TRUNCATION)
                reasons.append(
                    f"Factual correctness ({fact_score:.4f} < {self.config.min_factual_correctness}) after context truncation; missing facts: {missing_facts}."
                )
            elif comp_score > 0.0:
                taxonomies.append(FailureTaxonomy.PARTIAL_ANSWER)
                reasons.append(
                    f"Partial answer: factual_correctness={fact_score:.4f} (< {self.config.min_factual_correctness}), missing facts: {missing_facts}."
                )
            else:
                taxonomies.append(FailureTaxonomy.UNFAITHFUL_GENERATION)
                reasons.append(
                    f"Low factual correctness ({fact_score:.4f} < {self.config.min_factual_correctness}); missing all required facts: {missing_facts}."
                )

        if comp_score < self.config.min_answer_completeness and not expected_abstention:
            if FailureTaxonomy.PARTIAL_ANSWER not in taxonomies and not abstaining:
                taxonomies.append(FailureTaxonomy.PARTIAL_ANSWER)
            reasons.append(
                f"Answer completeness ({comp_score:.4f}) below threshold ({self.config.min_answer_completeness})."
            )

        if is_rag_arm and faith_score is not None and faith_score < self.config.min_faithfulness_rag:
            if FailureTaxonomy.UNFAITHFUL_GENERATION not in taxonomies:
                taxonomies.append(FailureTaxonomy.UNFAITHFUL_GENERATION)
            reasons.append(
                f"Faithfulness ({faith_score:.4f}) below RAG threshold ({self.config.min_faithfulness_rag})."
            )

        passed = len(reasons) == 0
        status = CaseEvaluationStatus.PASS if passed else CaseEvaluationStatus.FAIL
        primary_tax = taxonomies[0].value if taxonomies else FailureTaxonomy.NONE.value
        secondary_tax = [t.value for t in taxonomies[1:]]

        return {
            "case_id": case_id,
            "arm": arm,
            "status": status.value,
            "passed": passed,
            "failure_taxonomy": primary_tax,
            "secondary_taxonomies": secondary_tax,
            "failure_explanation": "All passing criteria satisfied." if passed else " | ".join(reasons),
            "passing_criteria": {
                "min_factual_correctness": self.config.min_factual_correctness,
                "min_answer_completeness": self.config.min_answer_completeness,
                "min_faithfulness_rag": self.config.min_faithfulness_rag if is_rag_arm else None,
            },
            "metrics": {
                "factual_correctness": fact_res.to_dict(),
                "answer_completeness": comp_res.to_dict(),
                "faithfulness": faith_res.to_dict(),
                "unsupported_claim_rate": unsup_res.to_dict(),
                "abstention_appropriateness": abst_res.to_dict(),
                "response_relevancy": rel_res.to_dict(),
                "citation_correctness": cite_res.to_dict(),
                "entity_coverage": ent_res.to_dict(),
            },
        }

    @staticmethod
    def summarize_outcomes(case_outcomes: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Summarizes case outcomes transparently:
          - `pass_count`, `fail_count`, `error_count`, `not_run_count`, `blocked_count`
          - `completed_pass_rate`: PASS / (PASS + FAIL)
          - `end_to_end_pass_rate`: PASS / (PASS + FAIL + ERROR)
          - `evaluation_completion_rate`: (PASS + FAIL) / (total - BLOCKED)
        """
        pass_c = sum(1 for c in case_outcomes if c.get("status") == CaseEvaluationStatus.PASS.value)
        fail_c = sum(1 for c in case_outcomes if c.get("status") == CaseEvaluationStatus.FAIL.value)
        err_c = sum(1 for c in case_outcomes if c.get("status") == CaseEvaluationStatus.ERROR.value)
        not_run_c = sum(1 for c in case_outcomes if c.get("status") == CaseEvaluationStatus.NOT_RUN.value)
        blocked_c = sum(1 for c in case_outcomes if c.get("status") == CaseEvaluationStatus.BLOCKED.value)

        completed = pass_c + fail_c
        e2e_denom = pass_c + fail_c + err_c
        eligible = len(case_outcomes) - blocked_c

        return {
            "total_cases": len(case_outcomes),
            "eligible_cases": eligible,
            "pass_count": pass_c,
            "fail_count": fail_c,
            "error_count": err_c,
            "not_run_count": not_run_c,
            "blocked_count": blocked_c,
            "completed_pass_rate": round(pass_c / float(completed), 4) if completed > 0 else 0.0,
            "end_to_end_pass_rate": round(pass_c / float(e2e_denom), 4) if e2e_denom > 0 else 0.0,
            "evaluation_completion_rate": round(completed / float(eligible), 4) if eligible > 0 else 0.0,
        }

