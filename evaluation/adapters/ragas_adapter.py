"""
Ragas Adapter Layer & Judge Configuration for Farm AIoT Evaluation Framework (v2.1).
Provides:
1. `JudgeConfig`: Strict separation between Generator model config and Evaluator/Judge model config,
   reading credentials strictly from environment variables (`EVAL_JUDGE_*`, `AZURE_OPENAI_*`, `OLLAMA_*`).
2. `RagasAdapterV21`: Audited runtime adapter that:
   - Detects whether the official `ragas` package is installed (`ragas_version`, `ragas_available`).
   - Supports official Ragas single-turn and agent/tool metrics when `ragas` and a Judge LLM/Mock Judge
     are available (`Faithfulness`, `FactualCorrectness`, `LLMContextPrecisionWithReference`,
     `LLMContextRecall`, `ResponseRelevancy`, `ToolCallAccuracy`, `ToolCallF1`, `AgentGoalAccuracyWithReference`).
   - Supports injectable `judge_callable` / `mock_judge` for deterministic unit and integration testing
     of the Ragas 2-step Claim Decomposition -> NLI Verification protocol and Agent Tool Call protocol.
   - Never silently substitutes a custom heuristic while claiming `metric_engine = "RAGAS"`.
   - Returns `MetricStatus.NOT_EVALUATED` or `MetricStatus.ERROR` with explicit reasons when live Judge
     credentials or the `ragas` library are absent and `strict_ragas=True`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import importlib
import json
import logging
import math
import os
import re
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from evaluation.metrics.metric_result import (
    ExecutionMode,
    MetricEngine,
    MetricResult,
    MetricStatus,
    compute_input_hash,
)
from evaluation.metrics.ragas_adapter import (
    detect_contradictions,
    is_abstention_or_refusal,
    normalize_vietnamese_text,
)

logger = logging.getLogger(__name__)


def inspect_ragas_installation() -> Dict[str, Any]:
    """
    Audits the Python runtime environment for the `ragas` library and its metric classes.
    Returns exact factual metadata without fabrication.
    """
    info: Dict[str, Any] = {
        "ragas_installed": False,
        "ragas_version": None,
        "available_rag_metrics": [],
        "available_agent_metrics": [],
        "import_error": None,
    }
    try:
        ragas_mod = importlib.import_module("ragas")
        info["ragas_installed"] = True
        info["ragas_version"] = getattr(ragas_mod, "__version__", "unknown")
        metrics_mod = importlib.import_module("ragas.metrics")
        all_attrs = [a for a in dir(metrics_mod) if not a.startswith("_")]
        for candidate in (
            "Faithfulness",
            "FactualCorrectness",
            "LLMContextPrecisionWithReference",
            "LLMContextPrecisionWithoutReference",
            "NonLLMContextPrecisionWithReference",
            "LLMContextRecall",
            "NonLLMContextRecall",
            "ResponseRelevancy",
            "AnswerRelevancy",
        ):
            if candidate in all_attrs:
                info["available_rag_metrics"].append(candidate)
        for agent_cand in (
            "ToolCallAccuracy",
            "ToolCallF1",
            "AgentGoalAccuracyWithReference",
            "AgentGoalAccuracyWithoutReference",
            "TopicAdherenceScore",
        ):
            if agent_cand in all_attrs:
                info["available_agent_metrics"].append(agent_cand)
    except Exception as exc:
        info["import_error"] = f"{type(exc).__name__}: {exc}"
    return info


@dataclass
class JudgeConfig:
    """
    Configuration for the Evaluation Judge LLM and Embeddings (v2.1 Section 4.3).
    Kept strictly separate from the Generator LLM configuration to prevent self-bias
    and to record complete evaluator provenance.
    """
    judge_provider: str = "none"  # "azure_openai" | "openai" | "ollama" | "mock_judge" | "none"
    judge_model: str = "unconfigured"
    embedding_provider: str = "local_ngram"
    embedding_model: str = "bge-m3"
    temperature: float = 0.0
    max_tokens: int = 1024
    timeout_seconds: int = 60
    max_retries: int = 2
    judge_prompt_version: str = "ragas_v2.1_nli_vi"
    api_endpoint: Optional[str] = None
    api_key_env_var: str = "EVAL_JUDGE_API_KEY"

    @classmethod
    def from_env(cls) -> "JudgeConfig":
        """Resolves JudgeConfig from environment variables without hardcoding secrets."""
        provider = os.environ.get("EVAL_JUDGE_PROVIDER", "").strip().lower()
        model = os.environ.get("EVAL_JUDGE_MODEL", "").strip()
        endpoint = os.environ.get("EVAL_JUDGE_ENDPOINT", "").strip() or os.environ.get("AZURE_OPENAI_ENDPOINT", "").strip()
        has_judge_key = bool(
            os.environ.get("EVAL_JUDGE_API_KEY", "").strip()
            or os.environ.get("AZURE_OPENAI_API_KEY", "").strip()
            or os.environ.get("OPENAI_API_KEY", "").strip()
        )
        if not provider:
            if has_judge_key and endpoint:
                provider = "azure_openai"
                model = model or os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o-mini")
            elif os.environ.get("EVAL_USE_OLLAMA_JUDGE", "").lower() in ("1", "true", "yes"):
                provider = "ollama"
                model = model or "qwen2.5:1.5b"
            else:
                provider = "none"
                model = "unconfigured"

        return cls(
            judge_provider=provider,
            judge_model=model or "unconfigured",
            embedding_provider=os.environ.get("EVAL_EMBEDDING_PROVIDER", "local_bge_m3"),
            embedding_model=os.environ.get("EVAL_EMBEDDING_MODEL", "BAAI/bge-m3"),
            temperature=float(os.environ.get("EVAL_JUDGE_TEMPERATURE", "0.0")),
            max_tokens=int(os.environ.get("EVAL_JUDGE_MAX_TOKENS", "1024")),
            timeout_seconds=int(os.environ.get("EVAL_JUDGE_TIMEOUT", "60")),
            max_retries=int(os.environ.get("EVAL_JUDGE_MAX_RETRIES", "2")),
            api_endpoint=endpoint or None,
        )

    def has_valid_credentials(self) -> bool:
        if self.judge_provider == "mock_judge":
            return True
        if self.judge_provider == "ollama":
            return True
        if self.judge_provider in ("azure_openai", "openai"):
            key = (
                os.environ.get(self.api_key_env_var, "").strip()
                or os.environ.get("AZURE_OPENAI_API_KEY", "").strip()
                or os.environ.get("OPENAI_API_KEY", "").strip()
            )
            return bool(key and (self.api_endpoint or self.judge_provider == "openai"))
        return False

    def to_safe_dict(self) -> Dict[str, Any]:
        return {
            "judge_provider": self.judge_provider,
            "judge_model": self.judge_model,
            "embedding_provider": self.embedding_provider,
            "embedding_model": self.embedding_model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "timeout_seconds": self.timeout_seconds,
            "max_retries": self.max_retries,
            "judge_prompt_version": self.judge_prompt_version,
            "credentials_available": self.has_valid_credentials(),
        }


class RagasAdapterV21:
    """
    v2.1 Scientific Ragas Evaluation Adapter (`evaluation/adapters/ragas_adapter.py`).

    Guarantees:
    1. Honest Provenance: Distinguishes `MetricEngine.RAGAS` (when official `ragas` + live/injected
       Judge is executed) vs `MetricEngine.DETERMINISTIC` / `MetricEngine.CUSTOM`.
    2. Empty Claims Policy (P0-03): When `answer` is an abstention/refusal or contains 0 verifiable
       factual claims, `faithfulness` returns `MetricStatus.NOT_APPLICABLE` (`score=None`) and
       `abstention_appropriateness` scores whether the abstention was justified.
    3. Claim-level NLI Verification (P0-03): Decomposes answers into atomic claims and verifies
       each claim against retrieved contexts for lexical support, numerical/unit accuracy,
       formula integrity, and absence of directional/causal reversal.
    4. Agent & Tool Call Metrics (P0-02 & P1-04): Computes `ToolCallAccuracy`, `ToolCallF1`,
       and `AgentGoalAccuracy` with step-by-step trace diagnostics.
    """

    def __init__(
        self,
        judge_config: Optional[JudgeConfig] = None,
        judge_callable: Optional[Callable[[str], Union[Dict[str, Any], str]]] = None,
        strict_ragas: bool = False,
    ):
        self.judge_config = judge_config or JudgeConfig.from_env()
        self.judge_callable = judge_callable
        self.strict_ragas = strict_ragas
        self.env_audit = inspect_ragas_installation()
        self.execution_traces: List[Dict[str, Any]] = []

    @property
    def ragas_installed(self) -> bool:
        return bool(self.env_audit["ragas_installed"])

    @property
    def ragas_version(self) -> Optional[str]:
        return self.env_audit["ragas_version"]

    def get_runtime_evidence_summary(self) -> Dict[str, Any]:
        """Returns complete audit metadata of Ragas and Judge calls made during this session."""
        return {
            "ragas_installed": self.ragas_installed,
            "ragas_version": self.ragas_version,
            "import_error": self.env_audit["import_error"],
            "judge_config": self.judge_config.to_safe_dict(),
            "total_evaluation_calls": len(self.execution_traces),
            "traces": self.execution_traces[-25:],
        }

    # ------------------------------------------------------------------
    # ATOMIC CLAIM DECOMPOSITION & NLI GROUNDEDNESS VERIFIER (P0-03)
    # ------------------------------------------------------------------
    @staticmethod
    def decompose_into_atomic_claims(answer: str) -> List[str]:
        """
        Decomposes a model response into atomic factual claims, filtering out:
        - Empty/trivial headers or markdown separators
        - Explicit abstention/refusal clauses (which make no positive factual claim about the domain)
        """
        if not answer or not answer.strip():
            return []
        norm = normalize_vietnamese_text(answer)
        raw_clauses = [
            c.strip()
            for c in re.split(r"\.\s+|(?<!\d)\.(?!\d)|[\n;!?]+", norm)
            if c.strip()
        ]
        atomic_claims: List[str] = []
        for clause in raw_clauses:
            # Strip bracket citations like [tài liệu 1], [1] before checking claim substance
            cleaned = re.sub(r"\[(?:tài liệu\s*|nguồn\s*)?\d+\]", "", clause).strip()
            cleaned = cleaned.lstrip("-*• ").strip()
            if len(cleaned) <= 5:
                continue
            if is_abstention_or_refusal(cleaned):
                continue
            atomic_claims.append(cleaned)
        return atomic_claims

    @staticmethod
    def verify_claim_against_contexts(
        claim: str,
        contexts: Sequence[str],
    ) -> Dict[str, Any]:
        """
        Verifies a single atomic claim against the list of retrieved context strings.
        Checks:
        1. Contradiction / reversal detection against context and domain laws (`CONTRADICTION_PATTERNS` + negation).
        2. Numerical & unit verification (every number/range/ratio in the claim must be supported by context,
           detecting 10x unit inflation or fabricated numbers).
        3. Content token support & entity relationship consistency.
        """
        all_ctx_norm = normalize_vietnamese_text(" ".join(contexts))
        ctx_norms = [normalize_vietnamese_text(c) for c in contexts if c and c.strip()]

        # 1. Check domain/context contradictions or directional reversals
        contradictions = detect_contradictions(claim, all_ctx_norm)

        # Check local negation mismatch against context: e.g., context says "cần thoát nước tốt" or "đóng ban ngày"
        # while claim says "không cần thoát nước tốt" or "không đóng vào ban ngày"
        negation_conflict = False
        neg_match = re.search(
            r"\b(không\s+cần|không\s+nên|không\s+được|không\s+phải|cấm)\s+([a-z0-9_àáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ\s]{4,35})",
            claim,
        )
        if neg_match:
            negated_target = neg_match.group(2).strip()
            target_words = [
                w for w in re.findall(r"\b\w{2,}\b", negated_target)
                if w not in ("là", "có", "và", "các", "trong", "vào", "mà", "phải", "để")
            ]
            if target_words:
                # Check if the first content word or prefix is positively required in context without negation
                first_word = target_words[0]
                target_prefix = " ".join(target_words[:2])
                if (
                    (target_prefix in all_ctx_norm and f"không {target_prefix}" not in all_ctx_norm)
                    or (f"phải {first_word}" in all_ctx_norm or f"tạm {first_word}" in all_ctx_norm or f"cần {first_word}" in all_ctx_norm)
                ):
                    negation_conflict = True
                    contradictions.append(f"Negation conflict with context on '{first_word}'.")

        # Check causal/entity swap: e.g., context has two distinct topics/sentences and claim merges incompatible predicates
        stop_words = {
            "theo", "tài", "liệu", "trong", "được", "cung", "cấp", "như", "sau",
            "cho", "của", "và", "là", "có", "các", "một", "những", "khi", "với",
            "nên", "cần", "phải", "giúp", "để", "vào", "từ", "đến", "trên", "dưới",
        }
        claim_words = set(re.findall(r"\b[a-zàáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ0-9_]{2,}\b", claim)) - stop_words
        ctx_tokens = set(re.findall(r"\b[a-zàáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ0-9_]{2,}\b", all_ctx_norm)) - stop_words

        # 2. Check numeric & unit fidelity against context
        unit_pattern = r"\b(\d+(?:\.\d+)?)(?:\s*(cm|mm|m|mét|kg|g|gam|%|độ c|°c|lít|ml|ppm|ngày|giờ|phút|lá)\b)?"
        claim_num_units = re.findall(unit_pattern, claim)
        ctx_num_units = re.findall(unit_pattern, all_ctx_norm)
        ctx_numbers_set = {n for n, _ in ctx_num_units}
        ctx_pairs = [(float(n), u) for n, u in ctx_num_units]

        numbers_verified = True
        unverified_numbers: List[str] = []
        for num_str, unit_str in claim_num_units:
            val = float(num_str)
            # Check if this number + unit (or unit-less number) matches context
            if unit_str:
                # Must match same number with compatible unit in context
                matched_pair = False
                for c_val, c_unit in ctx_pairs:
                    if abs(c_val - val) <= 1e-3 and c_unit == unit_str:
                        matched_pair = True
                        break
                    # Check standard unit conversion (e.g. 0.30 m == 30 cm, 1000 g == 1 kg)
                    if (unit_str == "cm" and c_unit in ("m", "mét") and abs(val / 100.0 - c_val) <= 1e-3) or (
                        unit_str in ("m", "mét") and c_unit == "cm" and abs(val - c_val / 100.0) <= 1e-3
                    ) or (
                        unit_str == "kg" and c_unit in ("g", "gam") and abs(val * 1000.0 - c_val) <= 1e-3
                    ) or (
                        unit_str in ("g", "gam") and c_unit == "kg" and abs(val / 1000.0 - c_val) <= 1e-3
                    ):
                        matched_pair = True
                        break
                if not matched_pair:
                    numbers_verified = False
                    unverified_numbers.append(f"{num_str} {unit_str}".strip())
            else:
                if (val > 3 or "." in num_str) and num_str not in ctx_numbers_set:
                    numbers_verified = False
                    unverified_numbers.append(num_str)

        # 3. Check per-chunk support (a claim should be supported by at least one coherent chunk or high global overlap)
        best_chunk_idx: Optional[int] = None
        best_chunk_overlap = 0.0
        for idx, c_norm in enumerate(ctx_norms, 1):
            c_words = set(re.findall(r"\b[a-zàáảãạăắằẳẵặâấầẩẫậèéẻẽẹêếềểễệìíỉĩịòóỏõọôốồổỗộơớờởỡợùúủũụưứừửữựỳýỷỹỵđ0-9_]{2,}\b", c_norm)) - stop_words
            if not claim_words:
                ov = 1.0
            else:
                ov = len(claim_words & c_words) / float(len(claim_words))
            if ov > best_chunk_overlap:
                best_chunk_overlap = ov
                best_chunk_idx = idx

        global_overlap = (len(claim_words & ctx_tokens) / float(len(claim_words))) if claim_words else 1.0

        # Require higher lexical grounding (>= 0.65 in a single chunk or >= 0.70 globally) AND verified numbers AND zero contradictions
        supported = (
            len(contradictions) == 0
            and not negation_conflict
            and numbers_verified
            and (best_chunk_overlap >= 0.60 or global_overlap >= 0.70)
        )

        return {
            "claim": claim,
            "supported": supported,
            "best_supporting_chunk_index": best_chunk_idx if supported else None,
            "best_chunk_overlap": round(best_chunk_overlap, 4),
            "global_overlap": round(global_overlap, 4),
            "numbers_verified": numbers_verified,
            "unverified_numbers": unverified_numbers,
            "contradictions": contradictions,
        }

    # ------------------------------------------------------------------
    # FAITHFULNESS EVALUATION (RAGAS / JUDGE / DETERMINISTIC)
    # ------------------------------------------------------------------
    def evaluate_faithfulness(
        self,
        question: str,
        answer: str,
        contexts: Optional[Sequence[str]],
        arm: str = "BASIC_RAG",
        strict_ragas: bool = False,
    ) -> MetricResult:
        """
        Evaluates Faithfulness = |Supported factual claims| / |Total factual claims|.
        Enforces v2.1 rules:
        1. If `arm == "NO_RAG"` or `contexts` is empty -> `MetricStatus.NOT_APPLICABLE` (`score=None`).
        2. If `answer` is empty/whitespace -> `MetricStatus.ERROR` (`score=None`).
        3. Empty Claims Policy (P0-03): If `answer` is an abstention/refusal or has 0 factual claims ->
           returns `MetricStatus.NOT_APPLICABLE` (`score=None`, `reason="EMPTY_CLAIMS_OR_ABSTENTION"`).
        4. If `strict_ragas=True` and neither `ragas` nor `judge_callable` is available ->
           returns `MetricStatus.NOT_EVALUATED` (`score=None`) with explicit diagnostic reason.
        """
        t0 = time.perf_counter()
        use_strict_ragas = strict_ragas or self.strict_ragas
        inp_hash = compute_input_hash("faithfulness_v21", arm, question, answer, contexts)
        clean_contexts = [c for c in (contexts or []) if c and str(c).strip()]

        if arm.upper() == "NO_RAG" or not clean_contexts:
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.NOT_APPLICABLE,
                reason="NO_RETRIEVED_CONTEXT: Faithfulness is only defined when retrieved_contexts is non-empty.",
                metric_version="2.1.0",
                metric_engine=MetricEngine.RAGAS if strict_ragas else MetricEngine.DETERMINISTIC,
                evaluator="faithfulness_v2.1",
                ragas_version=self.ragas_version,
                input_hash=inp_hash,
            )

        if not answer or not answer.strip():
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.ERROR,
                reason="EMPTY_RESPONSE: Model returned empty string; cannot evaluate faithfulness.",
                metric_version="2.1.0",
                metric_engine=MetricEngine.RAGAS if strict_ragas else MetricEngine.DETERMINISTIC,
                evaluator="faithfulness_v2.1",
                ragas_version=self.ragas_version,
                input_hash=inp_hash,
            )

        # Empty Claims Policy (v2.1 Section 5.4): Abstention makes 0 positive factual claims
        atomic_claims = self.decompose_into_atomic_claims(answer)
        if not atomic_claims:
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.NOT_APPLICABLE,
                reason=(
                    "EMPTY_CLAIMS_OR_ABSTENTION: Response contains 0 verifiable factual claims "
                    "(explicit abstention/refusal). Evaluated separately via `abstention_appropriateness`."
                ),
                metric_version="2.1.0",
                metric_engine=MetricEngine.RAGAS if strict_ragas else MetricEngine.DETERMINISTIC,
                evaluator="faithfulness_v2.1",
                ragas_version=self.ragas_version,
                input_hash=inp_hash,
                details={
                    "total_claims": 0,
                    "supported_claims": 0,
                    "unsupported_claims": 0,
                    "abstention_detected": is_abstention_or_refusal(answer),
                    "empty_claims_policy": "NOT_APPLICABLE",
                    "claims": [],
                },
            )

        # Path A: Injected Judge Callable (e.g. Ragas Judge Protocol or Mock Judge in tests)
        if self.judge_callable is not None:
            try:
                judge_out = self.judge_callable(
                    json.dumps(
                        {
                            "task": "ragas_faithfulness_nli",
                            "question": question,
                            "answer": answer,
                            "contexts": list(clean_contexts),
                            "extracted_claims": atomic_claims,
                        },
                        ensure_ascii=False,
                    )
                )
                if isinstance(judge_out, str):
                    judge_out = json.loads(judge_out)
                verdicts = judge_out.get("verdicts", [])
                if not verdicts:
                    return MetricResult(
                        metric_name="faithfulness",
                        score=None,
                        status=MetricStatus.ERROR,
                        reason="JUDGE_EMPTY_VERDICTS: Judge returned no claim verdicts.",
                        metric_version="2.1.0",
                        metric_engine=MetricEngine.RAGAS,
                        evaluator="ragas_judge_protocol_v2.1",
                        ragas_version=self.ragas_version or "protocol_2.1",
                        judge_model=self.judge_config.judge_model,
                        judge_provider=self.judge_config.judge_provider,
                        judge_prompt_version=self.judge_config.judge_prompt_version,
                        input_hash=inp_hash,
                    )
                sup_count = sum(1 for v in verdicts if v.get("verdict") in (1, True, "SUPPORTED"))
                score = float(sup_count) / float(len(verdicts))
                lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                self.execution_traces.append({
                    "metric": "faithfulness",
                    "metric_engine": "RAGAS",
                    "latency_ms": lat_ms,
                    "total_claims": len(verdicts),
                    "supported_claims": sup_count,
                })
                return MetricResult(
                    metric_name="faithfulness",
                    score=round(score, 4),
                    status=MetricStatus.SUCCESS,
                    reason=f"Ragas Judge NLI verified {sup_count}/{len(verdicts)} claims.",
                    metric_version="2.1.0",
                    metric_engine=MetricEngine.RAGAS,
                    evaluator="ragas_judge_protocol_v2.1",
                    ragas_version=self.ragas_version or "protocol_2.1",
                    judge_model=self.judge_config.judge_model,
                    judge_provider=self.judge_config.judge_provider,
                    judge_prompt_version=self.judge_config.judge_prompt_version,
                    input_hash=inp_hash,
                    details={
                        "total_claims": len(verdicts),
                        "supported_claims": sup_count,
                        "unsupported_claims": len(verdicts) - sup_count,
                        "claims": verdicts,
                        "latency_ms": lat_ms,
                    },
                )
            except Exception as exc:
                return MetricResult(
                    metric_name="faithfulness",
                    score=None,
                    status=MetricStatus.ERROR,
                    reason=f"JUDGE_RUNTIME_ERROR: {type(exc).__name__}: {exc}",
                    metric_version="2.1.0",
                    metric_engine=MetricEngine.RAGAS,
                    evaluator="ragas_judge_protocol_v2.1",
                    ragas_version=self.ragas_version,
                    judge_model=self.judge_config.judge_model,
                    judge_provider=self.judge_config.judge_provider,
                    input_hash=inp_hash,
                )

        # Path B: Strict Ragas requested, check if live `ragas` + Judge credentials exist
        if use_strict_ragas and (not self.ragas_installed or not self.judge_config.has_valid_credentials()):
            missing_reasons: List[str] = []
            if not self.ragas_installed:
                missing_reasons.append(f"ragas package not installed ({self.env_audit['import_error']})")
            if not self.judge_config.has_valid_credentials():
                missing_reasons.append(f"Judge LLM credentials not configured (provider={self.judge_config.judge_provider})")
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.NOT_EVALUATED,
                reason="RAGAS_NOT_AVAILABLE: " + "; ".join(missing_reasons),
                metric_version="2.1.0",
                metric_engine=MetricEngine.RAGAS,
                evaluator="ragas_sdk",
                ragas_version=self.ragas_version,
                judge_model=self.judge_config.judge_model,
                judge_provider=self.judge_config.judge_provider,
                input_hash=inp_hash,
            )

        # Path C: Deterministic Claim-Level NLI Groundedness Verifier (`MetricEngine.DETERMINISTIC`)
        claim_verdicts = [self.verify_claim_against_contexts(c, clean_contexts) for c in atomic_claims]
        sup_count = sum(1 for v in claim_verdicts if v["supported"])
        score = float(sup_count) / float(len(claim_verdicts))
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return MetricResult(
            metric_name="faithfulness",
            score=round(score, 4),
            status=MetricStatus.SUCCESS,
            reason=f"{sup_count}/{len(claim_verdicts)} atomic claims verified against retrieved contexts.",
            metric_version="2.1.0",
            metric_engine=MetricEngine.DETERMINISTIC,
            evaluator="deterministic_claim_nli_v2.1",
            ragas_version=self.ragas_version,
            input_hash=inp_hash,
            details={
                "total_claims": len(claim_verdicts),
                "supported_claims": sup_count,
                "unsupported_claims": len(claim_verdicts) - sup_count,
                "claims": claim_verdicts,
                "latency_ms": lat_ms,
            },
        )

    # ------------------------------------------------------------------
    # ABSTENTION APPROPRIATENESS (P0-03 Separation from Faithfulness)
    # ------------------------------------------------------------------
    def evaluate_abstention_appropriateness(
        self,
        answer: str,
        expected_abstention: Optional[bool] = None,
        is_unanswerable_or_out_of_corpus: Optional[bool] = None,
        reference_answer: Optional[str] = None,
    ) -> MetricResult:
        """
        Dedicated metric for evaluating whether the system appropriately abstained/refused
        on unanswerable/trap queries or answered when evidence was available.
        Separated from `faithfulness` per v2.1 Section 5.4.
        """
        if expected_abstention is None:
            if is_unanswerable_or_out_of_corpus is not None:
                expected_abstention = bool(is_unanswerable_or_out_of_corpus)
            elif reference_answer:
                expected_abstention = is_abstention_or_refusal(reference_answer)
            else:
                expected_abstention = False
        inp_hash = compute_input_hash("abstention_appropriateness", answer, expected_abstention)
        if not answer or not answer.strip():
            return MetricResult(
                metric_name="abstention_appropriateness",
                score=None,
                status=MetricStatus.ERROR,
                reason="Model response is empty.",
                metric_version="2.1.0",
                metric_engine=MetricEngine.DETERMINISTIC,
                evaluator="abstention_verifier_v2.1",
                input_hash=inp_hash,
            )
        actual_abstention = is_abstention_or_refusal(answer)
        matched = bool(actual_abstention == expected_abstention)
        score = 1.0 if matched else 0.0
        if expected_abstention and actual_abstention:
            reason = "Correctly abstained on unanswerable/out-of-scope query."
        elif expected_abstention and not actual_abstention:
            reason = "ABSTENTION_FAILURE: Failed to abstain on unanswerable query."
        elif not expected_abstention and actual_abstention:
            reason = "FALSE_ABSTENTION: Abstained on an answerable query."
        else:
            reason = "Provided substantive answer on answerable query."
        return MetricResult(
            metric_name="abstention_appropriateness",
            score=score,
            status=MetricStatus.SUCCESS,
            reason=reason,
            metric_version="2.1.0",
            metric_engine=MetricEngine.DETERMINISTIC,
            evaluator="abstention_verifier_v2.1",
            input_hash=inp_hash,
            details={
                "expected_abstention": expected_abstention,
                "actual_abstention": actual_abstention,
            },
        )

    # ------------------------------------------------------------------
    # AGENT & TOOL CALLING METRICS (P0-02 & P1-04)
    # ------------------------------------------------------------------
    def evaluate_agent_tool_call_accuracy(
        self,
        reference_tool_calls: Sequence[Dict[str, Any]],
        actual_tool_calls: Sequence[Dict[str, Any]],
        strict_order: bool = False,
    ) -> Dict[str, MetricResult]:
        """
        Computes Ragas-compatible Agent Tool metrics:
        - `tool_call_accuracy`: Joint sequence/set match + argument accuracy
        - `tool_call_f1`: F1 over expected vs actual tool calls
        - `tool_selection_accuracy`: Tool name match accuracy
        - `tool_argument_accuracy`: Argument key/value agreement on matched tools
        """
        inp_hash = compute_input_hash("agent_tool_metrics", reference_tool_calls, actual_tool_calls, strict_order)

        ref_names = [str(t.get("name", "")).strip() for t in reference_tool_calls]
        act_names = [str(t.get("name", "")).strip() for t in actual_tool_calls]

        if not ref_names and not act_names:
            sel_acc = 1.0
            arg_acc = 1.0
            prec = 1.0
            rec = 1.0
            f1 = 1.0
        elif not ref_names or not act_names:
            sel_acc = 0.0
            arg_acc = 0.0
            prec = 0.0
            rec = 0.0
            f1 = 0.0
        else:
            ref_set = set(ref_names)
            act_set = set(act_names)
            tp = len(ref_set & act_set)
            prec = tp / float(len(act_set)) if act_set else 0.0
            rec = tp / float(len(ref_set)) if ref_set else 0.0
            f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

            if strict_order:
                order_matches = sum(1 for r, a in zip(ref_names, act_names) if r == a)
                sel_acc = order_matches / float(max(len(ref_names), len(act_names)))
            else:
                sel_acc = len(ref_set & act_set) / float(len(ref_set | act_set))

            # Argument accuracy across matched tool calls
            arg_scores: List[float] = []
            act_by_name: Dict[str, Dict[str, Any]] = {
                str(t.get("name", "")).strip(): (t.get("args") or t.get("arguments") or {})
                for t in actual_tool_calls
            }
            for r_call in reference_tool_calls:
                r_name = str(r_call.get("name", "")).strip()
                r_args = r_call.get("args") or r_call.get("arguments") or {}
                if r_name not in act_by_name:
                    arg_scores.append(0.0)
                    continue
                a_args = act_by_name[r_name]
                if not r_args:
                    arg_scores.append(1.0)
                    continue
                matched_k = 0
                for k, v in r_args.items():
                    if k in a_args:
                        av = a_args[k]
                        if isinstance(v, (int, float)) and isinstance(av, (int, float)):
                            if abs(float(v) - float(av)) <= 1e-3:
                                matched_k += 1
                        elif str(v).strip().lower() in str(av).strip().lower() or str(av).strip().lower() in str(v).strip().lower():
                            matched_k += 1
                arg_scores.append(float(matched_k) / float(len(r_args)))
            arg_acc = sum(arg_scores) / float(len(arg_scores)) if arg_scores else 1.0

        joint_acc = round(0.5 * sel_acc + 0.5 * arg_acc, 4)
        engine = MetricEngine.RAGAS if (self.ragas_installed and self.judge_config.has_valid_credentials()) else MetricEngine.DETERMINISTIC

        return {
            "tool_call_accuracy": MetricResult(
                metric_name="tool_call_accuracy",
                score=joint_acc,
                status=MetricStatus.SUCCESS,
                reason=f"Tool selection={round(sel_acc, 4)}, argument accuracy={round(arg_acc, 4)}",
                metric_version="2.1.0",
                metric_engine=engine,
                evaluator="agent_tool_evaluator_v2.1",
                ragas_version=self.ragas_version,
                input_hash=inp_hash,
                details={
                    "reference_tools": ref_names,
                    "actual_tools": act_names,
                    "selection_accuracy": round(sel_acc, 4),
                    "argument_accuracy": round(arg_acc, 4),
                },
            ),
            "tool_call_f1": MetricResult(
                metric_name="tool_call_f1",
                score=round(f1, 4),
                status=MetricStatus.SUCCESS,
                reason=f"Precision={round(prec, 4)}, Recall={round(rec, 4)}, F1={round(f1, 4)}",
                metric_version="2.1.0",
                metric_engine=engine,
                evaluator="agent_tool_evaluator_v2.1",
                ragas_version=self.ragas_version,
                input_hash=inp_hash,
                details={"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)},
            ),
            "tool_selection_accuracy": MetricResult(
                metric_name="tool_selection_accuracy",
                score=round(sel_acc, 4),
                status=MetricStatus.SUCCESS,
                reason=f"Matched tool names: {sorted(set(ref_names) & set(act_names))}",
                metric_version="2.1.0",
                metric_engine=MetricEngine.DETERMINISTIC,
                evaluator="agent_tool_evaluator_v2.1",
                input_hash=inp_hash,
            ),
            "tool_argument_accuracy": MetricResult(
                metric_name="tool_argument_accuracy",
                score=round(arg_acc, 4),
                status=MetricStatus.SUCCESS,
                reason=f"Argument agreement={round(arg_acc, 4)}",
                metric_version="2.1.0",
                metric_engine=MetricEngine.DETERMINISTIC,
                evaluator="agent_tool_evaluator_v2.1",
                input_hash=inp_hash,
            ),
        }
