"""
RAG & QA Evaluation Metrics Engine (Version 2.0).
Provides strictly separated, scientifically valid metrics:
1. `faithfulness`: Groundedness of response claims in retrieved contexts (NOT_APPLICABLE when contexts=[]).
2. `factual_correctness`: Agreement of response with reference answer & required facts (applicable to both No-RAG and RAG).
3. `answer_completeness`: Coverage of required factual aspects from reference answer without contradiction.
4. `response_relevancy`: How directly and substantively the response addresses the question (0.0 on refusal/abstention).
5. `unsupported_claim_rate`: Proportion of response sentences/claims not backed by retrieved contexts.
6. `citation_correctness`: Accuracy of source citations against retrieved evidence chunks.
7. `entity_coverage`: Diagnostic normalized entity/phrase coverage with negation, numeric, unit, and formula verification.
"""

import logging
import math
import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from evaluation.metrics.metric_result import (
    MetricEngine,
    MetricResult,
    MetricStatus,
    compute_input_hash,
)

logger = logging.getLogger(__name__)

METRIC_ENGINE_VERSION = "2.1.0"

# ============================================================================
# VIETNAMESE, NUMERIC, UNIT & FORMULA NORMALIZATION
# ============================================================================

ABSTENTION_PATTERNS = [
    r"không có thông tin",
    r"không được đề cập",
    r"chưa được đề cập",
    r"tài liệu không nêu",
    r"tài liệu cung cấp không có",
    r"trong các đoạn tài liệu được cung cấp không có",
    r"không tìm thấy thông tin",
    r"không đủ thông tin",
    r"không đủ cơ sở",
    r"insufficient evidence",
    r"not mentioned in the provided",
    r"cannot answer based on",
]

# Domain-specific synonym & paraphrase expansions for agricultural QA
AGRONOMIC_SYNONYM_MAP: Dict[str, List[str]] = {
    "đất thịt nhẹ": [
        "đất thịt nhẹ",
        "đất tơi xốp",
        "đất cát pha",
        "kết cấu dạng hạt",
        "đất thịt pha cát",
        "đất giàu mùn tơi xốp",
    ],
    "thoát nước tốt": [
        "thoát nước tốt",
        "thoát nước nhanh",
        "hạn chế ngập úng",
        "tránh ngập úng",
        "không bị ngập úng",
        "không ngập úng",
        "chống úng",
        "rãnh thoát nước",
    ],
    "khí khổng đóng ban ngày": [
        "khí khổng đóng ban ngày",
        "khí khổng đóng vào ban ngày",
        "đóng khí khổng vào ban ngày",
        "đóng khí khổng ban ngày",
        "ban ngày khí khổng đóng",
        "khí khổng khép vào ban ngày",
    ],
    "mở ban đêm": [
        "mở ban đêm",
        "mở vào ban đêm",
        "khí khổng mở ban đêm",
        "khí khổng mở vào ban đêm",
        "ban đêm khí khổng mở",
        "mở khí khổng ban đêm",
        "hấp thu co2 vào ban đêm",
        "cố định co2 vào ban đêm",
    ],
    "giảm thoát hơi nước": [
        "giảm thoát hơi nước",
        "giảm bốc thoát hơi nước",
        "hạn chế thoát hơi nước",
        "hạn chế bốc thoát hơi nước",
        "giảm mất nước",
        "tiết kiệm nước",
        "chịu hạn",
    ],
    "quang hợp cam": [
        "quang hợp cam",
        "cơ chế cam",
        "thực vật cam",
        "crassulacean acid metabolism",
    ],
    "pmwav": [
        "pmwav",
        "virus wilt",
        "bệnh héo virus",
        "bệnh héo khô đầu lá",
        "bệnh wilt",
        "mealybug wilt",
    ],
    "kiến cộng sinh": [
        "kiến cộng sinh",
        "kiến đen",
        "kiến làm lây lan rệp sáp",
        "kiến phát tán rệp sáp",
        "kiến tha rệp sáp",
        "kiến bảo vệ rệp",
    ],
    "dysmicoccus brevipes": [
        "dysmicoccus brevipes",
        "rệp sáp",
        "rệp sáp hại dứa",
        "rệp sáp phấn",
    ],
    "phytophthora": [
        "phytophthora",
        "nấm phytophthora",
        "phytophthora nicotianae",
        "phytophthora cinnamomi",
        "phytophthora parasitica",
    ],
    "fosetyl-aluminium": [
        "fosetyl-aluminium",
        "fosetyl aluminium",
        "fosetyl-al",
        "aliette",
    ],
    "metalaxyl": [
        "metalaxyl",
        "ridomil",
        "matalaxyl",
    ],
    "lên luống cao": [
        "lên luống cao",
        "lên luống",
        "luống cao",
        "đào rãnh thoát nước",
    ],
    "tỷ lệ 2:1:3": [
        "tỷ lệ 2:1:3",
        "2:1:3",
        "npk 12-6-18",
        "10g n, 5g p2o5 và 15g k2o",
        "10g n 5g p2o5 15g k2o",
    ],
}

# Known contradiction / reversal patterns that invalidate an answer
CONTRADICTION_PATTERNS: List[Tuple[str, str, str]] = [
    # (trigger_concept_regex, invalid_pattern_regex, explanation)
    (
        r"(khí khổng|quang hợp cam|cam)",
        r"(khí khổng\s+(mở|mở ra)\s+(vào\s+)?ban\s+ngày|ban\s+ngày\s+khí\s+khổng\s+mở|khí\s+khổng\s+đóng\s+(vào\s+)?ban\s+đêm|ban\s+đêm\s+khí\s+khổng\s+đóng)",
        "Đảo chiều sinh lý thực vật CAM: khí khổng dứa đóng ban ngày và mở ban đêm, không phải mở ban ngày/đóng ban đêm.",
    ),
    (
        r"(etc|eto|kc)",
        r"etc\s*=\s*(eto\s*/\s*kc|kc\s*/\s*eto|eto\s*\+\s*kc|eto\s*-\s*kc)",
        "Sai công thức FAO-56: Công thức đúng là ETc = ETo * Kc (phép nhân), không phải phép chia, cộng hay trừ.",
    ),
    (
        r"(rệp sáp|dysmicoccus|pmwav|kiến)",
        r"(pmwav\s+(truyền|lây)\s+rệp\s+sáp|rệp\s+sáp\s+tiêu\s+diệt\s+kiến|kiến\s+tiêu\s+diệt\s+rệp\s+sáp)",
        "Đảo chiều quan hệ sinh thái: Rệp sáp truyền virus PMWaV và cộng sinh với kiến.",
    ),
    (
        r"(thối nõn|phytophthora)",
        r"vi\s+khuẩn\s+(rhizoctonia|phytophthora)",
        "Sai bản chất tác nhân gây bệnh: Phytophthora/Rhizoctonia không phải là vi khuẩn gây bệnh thối nõn dứa.",
    ),
]


def normalize_vietnamese_text(text: str) -> str:
    """
    Normalizes Vietnamese text while preserving diacritics for semantic precision,
    cleaning Markdown/LaTeX math wrappers (`$K_c$` -> `kc`, `$I_{net}$` -> `i_net`, `\\ge 8$` -> `>= 8`),
    unifying decimal commas to dots (`5,6` -> `5.6`), normalizing ranges (`4.5 - 5.5` -> `4.5-5.5`),
    and normalizing ratios (`2 : 1 : 3` -> `2:1:3`).
    """
    if not text:
        return ""
    norm = unicodedata.normalize("NFC", text).lower().strip()
    # Strip Markdown bold and LaTeX inline math delimiters / escapes
    norm = (
        norm.replace("**", " ")
        .replace("\\%", "%")
        .replace("\\ge", ">=")
        .replace("\\le", "<=")
        .replace("\\approx", "≈")
        .replace("\\times", "*")
        .replace("$", "")
    )
    # Normalize LaTeX braced subscripts: I_{net} -> i_net, K_{cb} -> k_cb
    norm = re.sub(r"_\{([a-z0-9_]+)\}", r"_\1", norm)
    # Expand common FAO-56 subscripted symbols so both 'kc' and 'k_c', 'zr' and 'z_r', 'etc' and 'et_c' match
    norm = re.sub(r"\b(et|k|z|d|e)_(c|a|0|r|s|cb|e)\b", r"\1\2 \1_\2", norm)
    # Convert decimal comma between digits: 5,6 -> 5.6
    norm = re.sub(r"(\d),(\d)", r"\1.\2", norm)
    # Normalize ratio spaces: 2 : 1 : 3 -> 2:1:3
    norm = re.sub(r"(\d)\s*:\s*(\d)", r"\1:\2", norm)
    norm = re.sub(r"(\d)\s*:\s*(\d)", r"\1:\2", norm)
    # Normalize dash variants between numbers: 4.5 - 5.5 or 4.5 – 5.5 -> 4.5-5.5
    norm = re.sub(r"(\d(?:\.\d+)?)\s*[\-–—~]\s*(\d(?:\.\d+)?)", r"\1-\2", norm)
    # Also normalize "từ X đến Y" into "X-Y" while keeping original words accessible
    norm = re.sub(
        r"từ\s+(\d+(?:\.\d+)?)\s+đến\s+(\d+(?:\.\d+)?)",
        r"\1-\2 (từ \1 đến \2)",
        norm,
    )
    # Collapse whitespace
    norm = re.sub(r"\s+", " ", norm)
    return norm


def strip_vietnamese_accents(text: str) -> str:
    """Strips Vietnamese diacritics for secondary fallback matching when appropriate."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def is_abstention_or_refusal(text: str) -> bool:
    """Returns True if the response explicitly states that the information is unavailable."""
    if not text or not text.strip():
        return False
    norm = normalize_vietnamese_text(text)
    for pat in ABSTENTION_PATTERNS:
        if re.search(pat, norm):
            return True
    return False


def _convert_length_or_mass_to_base(value: float, unit: str) -> Tuple[float, str]:
    """Converts common agronomic units to canonical base units for equivalence checking."""
    u = unit.strip().lower()
    if u in ("cm",):
        return (value / 100.0, "m")
    if u in ("mm",):
        return (value / 1000.0, "m")
    if u in ("m", "mét", "met"):
        return (value, "m")
    if u in ("kg", "kilogram"):
        return (value * 1000.0, "g")
    if u in ("g", "gam", "gram"):
        return (value, "g")
    if u in ("mg",):
        return (value / 1000.0, "g")
    return (value, u)


def _check_unit_and_numeric_match(entity_norm: str, resp_norm: str) -> Optional[bool]:
    """
    If the entity contains a numeric specification (range or scalar + optional unit),
    verifies whether the response contains a matching number/range in compatible units.
    Returns:
      - True if matched (including unit conversion like 0.30-0.60 m == 30-60 cm)
      - False if numeric/unit mismatch detected
      - None if the entity is not primarily a numeric/unit specification.
    """
    # Case 1: Ratio like 2:1:3 or 3:1:4
    ratio_match = re.search(r"\b(\d+:\d+:\d+)\b", entity_norm)
    if ratio_match:
        target_ratio = ratio_match.group(1)
        if target_ratio in resp_norm:
            return True
        # Check equivalent NPK grade (e.g. 2:1:3 == 12-6-18 or 10g N, 5g P2O5, 15g K2O)
        parts = [int(x) for x in target_ratio.split(":")]
        if parts == [2, 1, 3] and ("12-6-18" in resp_norm or ("10g n" in resp_norm and "5g p2o5" in resp_norm and "15g k2o" in resp_norm)):
            return True
        return False

    # Case 2: pH range like "ph 4.5-5.5" or "ph 5.6-6.0" or "ph 4.5-6.0"
    ph_match = re.search(r"ph\s*(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", entity_norm)
    if ph_match:
        low_exp = float(ph_match.group(1))
        high_exp = float(ph_match.group(2))
        # Find all pH ranges or values in response
        resp_ph_ranges = re.findall(r"ph.{0,30}?(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)", resp_norm)
        if not resp_ph_ranges:
            resp_ph_ranges = re.findall(r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s*(?:là độ ph|ph)", resp_norm)
        for r_low_s, r_high_s in resp_ph_ranges:
            r_low, r_high = float(r_low_s), float(r_high_s)
            # Check exact or overlapping within tolerance [4.5, 6.0] if entity allows pineapple pH
            if abs(r_low - low_exp) <= 0.15 and abs(r_high - high_exp) <= 0.15:
                return True
        return False

    # Case 3: Range with unit, e.g., "0.30-0.60 m" or "12-16g n"
    range_unit_match = re.search(
        r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s*(cm|mm|m|mét|kg|g|gam|%|độ c|°c)\b",
        entity_norm,
    )
    if range_unit_match:
        low_v = float(range_unit_match.group(1))
        high_v = float(range_unit_match.group(2))
        unit = range_unit_match.group(3)
        base_low, base_u = _convert_length_or_mass_to_base(low_v, unit)
        base_high, _ = _convert_length_or_mass_to_base(high_v, unit)

        # Find all ranges with units in response
        resp_Matches = re.findall(
            r"(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)\s*(cm|mm|m|mét|kg|g|gam|%|độ c|°c)\b",
            resp_norm,
        )
        for rl_s, rh_s, ru in resp_Matches:
            b_rl, b_u = _convert_length_or_mass_to_base(float(rl_s), ru)
            b_rh, _ = _convert_length_or_mass_to_base(float(rh_s), ru)
            if b_u == base_u and abs(b_rl - base_low) <= 1e-3 and abs(b_rh - base_high) <= 1e-3:
                return True
        return False

    # Case 4: Scalar with unit, e.g., "10g n", "5g p2o5", "15g k2o", "kc = 0.50"
    scalar_unit_match = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(cm|mm|m|mét|kg|g|gam)\b(\s+[a-z0-9_]+)?",
        entity_norm,
    )
    if scalar_unit_match:
        val = float(scalar_unit_match.group(1))
        unit = scalar_unit_match.group(2)
        chem = (scalar_unit_match.group(3) or "").strip()
        base_val, base_u = _convert_length_or_mass_to_base(val, unit)

        resp_scalars = re.findall(
            r"\b(\d+(?:\.\d+)?)\s*(cm|mm|m|mét|kg|g|gam)\b(?:\s+([a-z0-9_]+))?",
            resp_norm,
        )
        for rv_s, ru, rchem in resp_scalars:
            b_rv, b_u = _convert_length_or_mass_to_base(float(rv_s), ru)
            if b_u == base_u and abs(b_rv - base_val) <= 1e-3:
                if not chem or not rchem or chem == rchem or chem in resp_norm:
                    return True
        return False

    return None


def _has_local_negation(clause: str, matched_phrase: str) -> bool:
    """
    Checks if `matched_phrase` inside `clause` is directly negated
    (e.g., 'không cần thoát nước tốt', 'không có thông tin về quang hợp cam', 'không phải đất thịt nhẹ').
    """
    idx = clause.find(matched_phrase)
    if idx < 0:
        return False
    prefix = clause[max(0, idx - 45) : idx]
    # Negative markers that negate the following phrase
    neg_markers = [
        r"không\s+cần\s*$",
        r"không\s+phải\s+(là\s*)?$",
        r"không\s+nên\s*$",
        r"không\s+được\s*$",
        r"không\s+có\s+(thông\s+tin\s+về\s*)?$",
        r"chưa\s+có\s+(thông\s+tin\s+về\s*)?$",
        r"tránh\s*$",
        r"không\s+$",
    ]
    # Note: If the matched phrase itself starts with 'không ngập úng' or 'tránh ngập úng', prefix shouldn't double-penalize
    for pat in neg_markers:
        if re.search(pat, prefix):
            return True
    return False


def detect_contradictions(response: str, reference_context: str = "") -> List[str]:
    """
    Checks whether `response` contains scientific/agronomic formula errors,
    directional reversals, or explicit contradictions.
    """
    if not response or not response.strip():
        return []
    resp_norm = normalize_vietnamese_text(response)
    ref_norm = normalize_vietnamese_text(reference_context)
    contradictions: List[str] = []

    for trigger_pat, invalid_pat, explanation in CONTRADICTION_PATTERNS:
        if re.search(trigger_pat, resp_norm) or re.search(trigger_pat, ref_norm):
            if re.search(invalid_pat, resp_norm):
                contradictions.append(explanation)

    return contradictions


def match_single_entity(entity: str, response: str) -> Dict[str, Any]:
    """
    Determines whether `entity` (which may contain `|` separated alternatives)
    is accurately and positively present in `response`.

    Formula & Rules:
    1. If `response` is empty -> not matched.
    2. Split `entity` by `|` into acceptable alternatives (plus domain synonyms from `AGRONOMIC_SYNONYM_MAP`).
    3. Split `response` into clauses (`[.;\n]+`). Ignore any clause that is an abstention/refusal
       (e.g. "Trong tài liệu không có thông tin về...").
    4. Check if the entity is a numeric/unit expression; if so, require exact or unit-converted numeric match.
    5. Check full phrase match or all-content-tokens match within the same non-negated clause.
    """
    if not response or not response.strip():
        return {"entity": entity, "matched": False, "reason": "EMPTY_RESPONSE"}

    resp_norm = normalize_vietnamese_text(response)
    clauses = [
        c.strip()
        for c in re.split(r"(?<!\d)\.(?!\d)|[\n;!?]+", resp_norm)
        if c.strip()
    ]
    # Filter out clauses that are explicit abstentions so echoed question words don't get credit
    valid_clauses = [c for c in clauses if not is_abstention_or_refusal(c)]
    if not valid_clauses:
        return {
            "entity": entity,
            "matched": False,
            "reason": "ABSTENTION_OR_REFUSAL_CLAUSE",
        }
    valid_resp_norm = " . ".join(valid_clauses)

    # Check global contradictions first
    contradictions = detect_contradictions(response, entity)
    if contradictions:
        return {
            "entity": entity,
            "matched": False,
            "reason": f"CONTRADICTION: {contradictions[0]}",
        }

    # Expand alternatives separated by '|'
    raw_alternatives = [alt.strip() for alt in entity.split("|") if alt.strip()]
    candidates: List[str] = []
    for alt in raw_alternatives:
        alt_norm = normalize_vietnamese_text(alt)
        candidates.append(alt_norm)
        if alt_norm in AGRONOMIC_SYNONYM_MAP:
            for syn in AGRONOMIC_SYNONYM_MAP[alt_norm]:
                candidates.append(normalize_vietnamese_text(syn))

    for cand in candidates:
        # 1. Check numeric/unit specialized matching if applicable
        num_check = _check_unit_and_numeric_match(cand, valid_resp_norm)
        if num_check is True:
            return {"entity": entity, "matched": True, "matched_variant": cand, "reason": "NUMERIC_UNIT_MATCH"}
        elif num_check is False:
            # Continue checking other candidates (e.g. alternative pH range 5.6-6.0)
            continue

        # 2. Direct phrase match in a non-negated clause
        for clause in valid_clauses:
            if cand in clause and not _has_local_negation(clause, cand):
                return {"entity": entity, "matched": True, "matched_variant": cand, "reason": "EXACT_PHRASE_MATCH"}

        # 3. Multi-token content match within the same clause (preserving all meaningful tokens, including numbers and 2-char symbols like pH, Kc, Zr)
        tokens = [
            t for t in re.split(r"[\s,;:\(\)\[\]\"']+", cand)
            if t and t not in ("và", "hoặc", "các", "của", "cho", "trong", "với", "là", "có")
        ]
        if tokens:
            for clause in valid_clauses:
                clause_tokens = set(re.split(r"[\s,;:\(\)\[\]\"']+", clause))
                # Every token in the candidate must appear in the clause (not `any`!)
                all_present = all(
                    (tok in clause_tokens or tok in clause)
                    for tok in tokens
                )
                if all_present and not _has_local_negation(clause, tokens[0]):
                    return {
                        "entity": entity,
                        "matched": True,
                        "matched_variant": cand,
                        "reason": "CLAUSE_ALL_TOKENS_MATCH",
                    }

    return {"entity": entity, "matched": False, "reason": "ENTITY_MISSING_OR_MISMATCHED"}


def compute_entity_coverage_detailed(
    response: str,
    key_entities: Sequence[str],
    entity_weights: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Computes weighted or unweighted Entity Coverage:
      EntityCoverage = (Σ_{e in E} w_e * I(match(e, response))) / (Σ_{e in E} w_e)
    Applies a contradiction penalty if response reverses core relations or formulas.
    """
    if not key_entities:
        return {
            "score": 1.0,
            "matched_entities": [],
            "missing_entities": [],
            "per_entity": [],
            "contradictions": [],
        }

    if not response or not response.strip():
        return {
            "score": 0.0,
            "matched_entities": [],
            "missing_entities": list(key_entities),
            "per_entity": [{"entity": e, "matched": False, "reason": "EMPTY_RESPONSE"} for e in key_entities],
            "contradictions": [],
        }

    contradictions = detect_contradictions(response, " ".join(key_entities))
    per_entity: List[Dict[str, Any]] = []
    matched_entities: List[str] = []
    missing_entities: List[str] = []

    total_weight = 0.0
    earned_weight = 0.0

    for ent in key_entities:
        w = float(entity_weights.get(ent, 1.0)) if entity_weights else 1.0
        total_weight += w
        res = match_single_entity(ent, response)
        per_entity.append(res)
        if res["matched"]:
            earned_weight += w
            matched_entities.append(ent)
        else:
            missing_entities.append(ent)

    raw_score = (earned_weight / total_weight) if total_weight > 0 else 1.0
    # If scientific contradiction / formula error is present, cap score
    if contradictions:
        raw_score = min(raw_score, 0.25)

    return {
        "score": round(float(raw_score), 4),
        "matched_entities": matched_entities,
        "missing_entities": missing_entities,
        "per_entity": per_entity,
        "contradictions": contradictions,
    }


# ============================================================================
# RAGAS & FACTUALITY EVALUATION ADAPTER
# ============================================================================

class RagasEvaluationAdapter:
    """
    Unified Evaluation Adapter for RAG and No-RAG experiments.
    Enforces strict separation between:
      - `faithfulness` (context-groundedness; NOT_APPLICABLE when contexts is empty)
      - `factual_correctness` (reference-grounded correctness; equal footing for No-RAG and RAG)
      - `answer_completeness` (coverage of required facts from reference)
      - `response_relevancy` (question-answer alignment)
      - `unsupported_claim_rate` (hallucination / ungrounded claim ratio relative to context)
      - `citation_correctness` (validity of explicit citations relative to retrieved contexts)
      - `entity_coverage` (diagnostic normalized entity match)
    """

    def __init__(self, llm_judge: Optional[Any] = None, embeddings: Optional[Any] = None):
        self.llm_judge = llm_judge
        self.embeddings = embeddings
        self._ragas_available = False
        if self.llm_judge is not None:
            try:
                import ragas  # noqa: F401
                self._ragas_available = True
            except ImportError:
                pass

    # ------------------------------------------------------------------
    # 1. FAITHFULNESS (Context Groundedness)
    # ------------------------------------------------------------------
    def evaluate_faithfulness_result(
        self,
        answer: str,
        contexts: Optional[Sequence[str]],
        arm: str = "BASIC_RAG",
    ) -> MetricResult:
        """
        Evaluates Faithfulness = |Supported claims in answer| / |Total claims in answer|.
        CRITICAL RULES (v2.1 P0-03):
        - If `arm == "NO_RAG"` or `contexts` is empty/None: returns `MetricStatus.NOT_APPLICABLE` (`score=None`).
        - If `answer` is empty/whitespace: returns `MetricStatus.ERROR` (`score=None`).
        - Empty Claims Policy: If `answer` is an abstention/refusal or contains 0 verifiable factual claims:
          returns `MetricStatus.NOT_APPLICABLE` (`score=None`, `reason="EMPTY_CLAIMS_OR_ABSTENTION"`).
          Abstention behavior is scored separately by `evaluate_abstention_appropriateness_result`.
        """
        from evaluation.adapters.ragas_adapter import RagasAdapterV21

        v21_adapter = RagasAdapterV21()
        return v21_adapter.evaluate_faithfulness(
            question="",
            answer=answer,
            contexts=contexts,
            arm=arm,
            strict_ragas=False,
        )

    def evaluate_abstention_appropriateness_result(
        self,
        answer: str,
        expected_abstention: bool = False,
    ) -> MetricResult:
        """
        Evaluates whether the model appropriately abstained on an unanswerable query
        or answered on an answerable query (v2.1 Section 5.4).
        """
        from evaluation.adapters.ragas_adapter import RagasAdapterV21

        v21_adapter = RagasAdapterV21()
        return v21_adapter.evaluate_abstention_appropriateness(
            answer=answer,
            expected_abstention=expected_abstention,
        )

    # ------------------------------------------------------------------
    # 2. UNSUPPORTED CLAIM RATE
    # ------------------------------------------------------------------
    def evaluate_unsupported_claim_rate_result(
        self,
        answer: str,
        contexts: Optional[Sequence[str]],
        arm: str = "BASIC_RAG",
    ) -> MetricResult:
        """Computes UnsupportedClaimRate = 1.0 - Faithfulness (NOT_APPLICABLE when no context)."""
        faith = self.evaluate_faithfulness_result(answer, contexts, arm=arm)
        inp_hash = compute_input_hash("unsupported_claim_rate", arm, answer, contexts)
        if faith.status != MetricStatus.SUCCESS or faith.score is None:
            return MetricResult(
                metric_name="unsupported_claim_rate",
                score=None,
                status=faith.status,
                reason=faith.reason,
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="groundedness_v2",
                input_hash=inp_hash,
            )
        return MetricResult(
            metric_name="unsupported_claim_rate",
            score=round(1.0 - faith.score, 4),
            status=MetricStatus.SUCCESS,
            reason=f"Unsupported claim rate = {round(1.0 - faith.score, 4)}",
            metric_version=METRIC_ENGINE_VERSION,
            evaluator="groundedness_v2",
            input_hash=inp_hash,
            details=faith.details,
        )

    # ------------------------------------------------------------------
    # 3. FACTUAL CORRECTNESS (Reference-Grounded, Equal Footing for No-RAG & RAG)
    # ------------------------------------------------------------------
    def evaluate_factual_correctness_result(
        self,
        answer: str,
        reference_answer: str,
        required_facts: Optional[Sequence[str]] = None,
        forbidden_claims: Optional[Sequence[str]] = None,
        expected_abstention: bool = False,
    ) -> MetricResult:
        """
        Evaluates factual correctness of `answer` against `reference_answer` and `required_facts`.
        Applies identically to both `NO_RAG` and `BASIC_RAG` / `AGENTIC_RAG`.
        Combines:
          - Required fact / entity satisfaction (weight 0.65)
          - Reference token/number F1 overlap (weight 0.35)
          - Contradiction & forbidden claim penalties
        """
        inp_hash = compute_input_hash(
            "factual_correctness", answer, reference_answer, required_facts, forbidden_claims
        )
        if not answer or not answer.strip():
            return MetricResult(
                metric_name="factual_correctness",
                score=None,
                status=MetricStatus.ERROR,
                reason="Model response is empty; cannot evaluate factual correctness.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="reference_factuality_v2",
                input_hash=inp_hash,
            )

        abstaining = is_abstention_or_refusal(answer)
        if expected_abstention:
            score = 1.0 if abstaining else 0.0
            return MetricResult(
                metric_name="factual_correctness",
                score=score,
                status=MetricStatus.SUCCESS,
                reason="Expected abstention verified." if abstaining else "Model failed to abstain on unanswerable query.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="reference_factuality_v2",
                input_hash=inp_hash,
                details={"expected_abstention": True, "actual_abstention": abstaining},
            )

        if abstaining:
            return MetricResult(
                metric_name="factual_correctness",
                score=0.0,
                status=MetricStatus.SUCCESS,
                reason="Model abstained/refused to answer an answerable question.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="reference_factuality_v2",
                input_hash=inp_hash,
                details={"abstention_on_answerable": True},
            )

        # Check forbidden claims
        violated_forbidden: List[str] = []
        resp_norm = normalize_vietnamese_text(answer)
        if forbidden_claims:
            for fc in forbidden_claims:
                fc_norm = normalize_vietnamese_text(fc)
                if fc_norm and fc_norm in resp_norm:
                    violated_forbidden.append(fc)

        contradictions = detect_contradictions(answer, reference_answer)

        # Component A: Required facts / entities coverage
        facts_list = list(required_facts) if required_facts else []
        if facts_list:
            ent_detail = compute_entity_coverage_detailed(answer, facts_list)
            fact_score = ent_detail["score"]
        else:
            ent_detail = {"score": 1.0, "matched_entities": [], "missing_entities": []}
            fact_score = 1.0

        # Component B: Reference lexical & numerical F1
        ref_norm = normalize_vietnamese_text(reference_answer)
        stop_words = {"theo", "tài", "liệu", "trong", "được", "cung", "cấp", "như", "sau", "cho", "của", "và", "là", "có", "các", "một", "những"}
        ref_tokens = set(re.findall(r"\b\w{2,}\b", ref_norm)) - stop_words
        ans_tokens = set(re.findall(r"\b\w{2,}\b", resp_norm)) - stop_words

        if ref_tokens and ans_tokens:
            overlap = len(ref_tokens & ans_tokens)
            recall = overlap / float(len(ref_tokens))
            precision = overlap / float(min(len(ans_tokens), max(len(ref_tokens) * 2, 1)))
            f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        else:
            f1 = 0.0

        combined = (0.70 * fact_score + 0.30 * min(1.0, f1 * 1.35)) if facts_list else f1

        if contradictions or violated_forbidden:
            combined = min(combined, 0.20)

        return MetricResult(
            metric_name="factual_correctness",
            score=round(float(combined), 4),
            status=MetricStatus.SUCCESS,
            reason=(
                f"Contradiction/forbidden claim detected: {contradictions + violated_forbidden}"
                if (contradictions or violated_forbidden)
                else f"Required fact coverage={round(fact_score, 4)}, reference F1={round(f1, 4)}"
            ),
            metric_version=METRIC_ENGINE_VERSION,
            evaluator="reference_factuality_v2",
            input_hash=inp_hash,
            details={
                "fact_score": round(fact_score, 4),
                "reference_f1": round(f1, 4),
                "matched_facts": ent_detail.get("matched_entities", []),
                "missing_facts": ent_detail.get("missing_entities", []),
                "contradictions": contradictions,
                "violated_forbidden_claims": violated_forbidden,
            },
        )

    # ------------------------------------------------------------------
    # 4. ANSWER COMPLETENESS
    # ------------------------------------------------------------------
    def evaluate_answer_completeness_result(
        self,
        answer: str,
        reference_answer: str,
        required_facts: Optional[Sequence[str]] = None,
    ) -> MetricResult:
        """Measures the proportion of required facts/aspects covered in the answer."""
        inp_hash = compute_input_hash("answer_completeness", answer, reference_answer, required_facts)
        if not answer or not answer.strip():
            return MetricResult(
                metric_name="answer_completeness",
                score=None,
                status=MetricStatus.ERROR,
                reason="Model response is empty.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="completeness_v2",
                input_hash=inp_hash,
            )
        if is_abstention_or_refusal(answer):
            return MetricResult(
                metric_name="answer_completeness",
                score=0.0,
                status=MetricStatus.SUCCESS,
                reason="Model abstained; 0% of required aspects answered.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="completeness_v2",
                input_hash=inp_hash,
            )
        if required_facts:
            detail = compute_entity_coverage_detailed(answer, required_facts)
            return MetricResult(
                metric_name="answer_completeness",
                score=detail["score"],
                status=MetricStatus.SUCCESS,
                reason=f"Covered {len(detail['matched_entities'])}/{len(required_facts)} required facts.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="completeness_v2",
                input_hash=inp_hash,
                details=detail,
            )
        # Fallback to reference clause recall
        ref_norm = normalize_vietnamese_text(reference_answer)
        resp_norm = normalize_vietnamese_text(answer)
        ref_words = set(re.findall(r"\b\w{3,}\b", ref_norm))
        ans_words = set(re.findall(r"\b\w{3,}\b", resp_norm))
        score = (len(ref_words & ans_words) / float(len(ref_words))) if ref_words else 1.0
        return MetricResult(
            metric_name="answer_completeness",
            score=round(score, 4),
            status=MetricStatus.SUCCESS,
            reason="Reference term recall computed.",
            metric_version=METRIC_ENGINE_VERSION,
            evaluator="completeness_v2",
            input_hash=inp_hash,
        )

    # ------------------------------------------------------------------
    # 5. RESPONSE RELEVANCY
    # ------------------------------------------------------------------
    def evaluate_response_relevancy_result(
        self,
        question: str,
        answer: str,
    ) -> MetricResult:
        """
        Evaluates whether `answer` directly addresses `question`.
        Fixes historical bug where empty answer or swapped arguments returned 1.0.
        """
        inp_hash = compute_input_hash("response_relevancy", question, answer)
        if not answer or not answer.strip():
            return MetricResult(
                metric_name="response_relevancy",
                score=None,
                status=MetricStatus.ERROR,
                reason="Model response is empty; cannot compute response relevancy.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="relevancy_v2",
                input_hash=inp_hash,
            )
        if is_abstention_or_refusal(answer):
            return MetricResult(
                metric_name="response_relevancy",
                score=0.0,
                status=MetricStatus.SUCCESS,
                reason="Model refused/abstained from answering the question.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="relevancy_v2",
                input_hash=inp_hash,
            )
        q_norm = normalize_vietnamese_text(question)
        a_norm = normalize_vietnamese_text(answer)
        stop_words = {"là", "gì", "như", "thế", "nào", "bao", "nhiêu", "của", "cho", "trong", "và", "các", "cần", "khi", "về", "hãy", "nêu"}
        q_words = set(re.findall(r"\b\w{2,}\b", q_norm)) - stop_words
        a_words = set(re.findall(r"\b\w{2,}\b", a_norm)) - stop_words
        if not q_words:
            return MetricResult(
                metric_name="response_relevancy",
                score=1.0,
                status=MetricStatus.SUCCESS,
                reason="Trivial question tokens.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="relevancy_v2",
                input_hash=inp_hash,
            )
        overlap = len(q_words & a_words) / float(len(q_words))
        score = min(1.0, overlap * 1.4)
        return MetricResult(
            metric_name="response_relevancy",
            score=round(score, 4),
            status=MetricStatus.SUCCESS,
            reason=f"Question-answer topical overlap = {round(overlap, 4)}",
            metric_version=METRIC_ENGINE_VERSION,
            evaluator="relevancy_v2",
            input_hash=inp_hash,
        )

    # ------------------------------------------------------------------
    # 6. CITATION CORRECTNESS
    # ------------------------------------------------------------------
    def evaluate_citation_correctness_result(
        self,
        answer: str,
        retrieved_chunks: Optional[Sequence[Dict[str, Any]]],
        arm: str = "BASIC_RAG",
    ) -> MetricResult:
        """
        Verifies whether bracket citations (e.g. `[1]`, `[Tài liệu 1]`) or named sources in `answer`
        correspond to valid retrieved chunks.
        Returns NOT_APPLICABLE for NO_RAG.
        """
        inp_hash = compute_input_hash("citation_correctness", arm, answer, retrieved_chunks)
        if arm.upper() == "NO_RAG" or not retrieved_chunks:
            return MetricResult(
                metric_name="citation_correctness",
                score=None,
                status=MetricStatus.NOT_APPLICABLE,
                reason="No retrieved chunks available (NO_RAG); citation correctness is not applicable.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="citation_verifier_v2",
                input_hash=inp_hash,
            )
        if not answer or not answer.strip():
            return MetricResult(
                metric_name="citation_correctness",
                score=None,
                status=MetricStatus.ERROR,
                reason="Model response is empty.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="citation_verifier_v2",
                input_hash=inp_hash,
            )

        # Find numeric bracket citations like [1], [2], [Tài liệu 1]
        cited_indices = [
            int(m)
            for m in re.findall(r"\[(?:tài liệu\s*|nguồn\s*)?(\d+)\]", answer.lower())
        ]
        max_idx = len(retrieved_chunks)
        if cited_indices:
            valid_cites = [idx for idx in cited_indices if 1 <= idx <= max_idx]
            score = float(len(valid_cites)) / float(len(cited_indices))
            return MetricResult(
                metric_name="citation_correctness",
                score=round(score, 4),
                status=MetricStatus.SUCCESS,
                reason=f"{len(valid_cites)}/{len(cited_indices)} explicit bracket citations within [1..{max_idx}].",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="citation_verifier_v2",
                input_hash=inp_hash,
                details={"cited_indices": cited_indices, "valid_cites": valid_cites, "available_chunks": max_idx},
            )

        # If no bracket citation, check whether response references "theo tài liệu" and matches retrieved text
        contexts = [c.get("text", "") for c in retrieved_chunks if isinstance(c, dict)]
        faith = self.evaluate_faithfulness_result(answer, contexts, arm=arm)
        score = faith.score if faith.score is not None else 0.0
        return MetricResult(
            metric_name="citation_correctness",
            score=round(score, 4),
            status=MetricStatus.SUCCESS,
            reason="Implicit source attribution verified via context grounding.",
            metric_version=METRIC_ENGINE_VERSION,
            evaluator="citation_verifier_v2",
            input_hash=inp_hash,
        )

    # ------------------------------------------------------------------
    # 7. ENTITY COVERAGE (Diagnostic Metric)
    # ------------------------------------------------------------------
    def evaluate_entity_coverage_result(
        self,
        answer: str,
        key_entities: Sequence[str],
        entity_weights: Optional[Dict[str, float]] = None,
    ) -> MetricResult:
        """
        Computes normalized diagnostic Entity Coverage.
        Returns ERROR if answer is empty.
        """
        inp_hash = compute_input_hash("entity_coverage", answer, key_entities, entity_weights)
        if not answer or not answer.strip():
            return MetricResult(
                metric_name="entity_coverage",
                score=None,
                status=MetricStatus.ERROR,
                reason="Model response is empty; cannot compute entity coverage.",
                metric_version=METRIC_ENGINE_VERSION,
                evaluator="entity_matcher_v2",
                input_hash=inp_hash,
            )
        detail = compute_entity_coverage_detailed(answer, key_entities, entity_weights=entity_weights)
        return MetricResult(
            metric_name="entity_coverage",
            score=detail["score"],
            status=MetricStatus.SUCCESS,
            reason=(
                f"Matched {len(detail['matched_entities'])}/{len(key_entities)} entities"
                + (f" (Contradictions: {detail['contradictions']})" if detail["contradictions"] else "")
            ),
            metric_version=METRIC_ENGINE_VERSION,
            evaluator="entity_matcher_v2",
            input_hash=inp_hash,
            details=detail,
        )

    # ------------------------------------------------------------------
    # LEGACY / CONVENIENCE METHODS (Fixed Parameter Order & Safe Defaults)
    # ------------------------------------------------------------------
    def evaluate_rag_sample(
        self,
        question: str,
        answer: str,
        contexts: Sequence[str],
        ground_truth: str,
        required_facts: Optional[Sequence[str]] = None,
        arm: str = "BASIC_RAG",
    ) -> Dict[str, Any]:
        """Evaluates a sample and returns both raw scores and full MetricResult dicts."""
        faith_res = self.evaluate_faithfulness_result(answer, contexts, arm=arm)
        rel_res = self.evaluate_response_relevancy_result(question, answer)
        fact_res = self.evaluate_factual_correctness_result(answer, ground_truth, required_facts=required_facts)
        comp_res = self.evaluate_answer_completeness_result(answer, ground_truth, required_facts=required_facts)
        unsup_res = self.evaluate_unsupported_claim_rate_result(answer, contexts, arm=arm)

        if arm.upper() == "NO_RAG" or not contexts:
            ctx_prec = None
            ctx_rec = None
        else:
            ctx_prec = round(self._evaluate_context_precision(question, contexts, ground_truth), 4)
            ctx_rec = round(self._evaluate_context_recall(contexts, ground_truth), 4)

        return {
            "faithfulness": faith_res.score,
            "answer_relevancy": rel_res.score,
            "response_relevancy": rel_res.score,
            "factual_correctness": fact_res.score,
            "answer_completeness": comp_res.score,
            "unsupported_claim_rate": unsup_res.score,
            "context_precision": ctx_prec,
            "context_recall": ctx_rec,
            "evaluation_mode": "ragas_llm_judge" if (self._ragas_available and self.llm_judge) else "deterministic_v2",
            "metric_results": {
                "faithfulness": faith_res.to_dict(),
                "response_relevancy": rel_res.to_dict(),
                "factual_correctness": fact_res.to_dict(),
                "answer_completeness": comp_res.to_dict(),
                "unsupported_claim_rate": unsup_res.to_dict(),
            },
        }

    def calculate_faithfulness(self, answer: str, contexts: Sequence[str]) -> Optional[float]:
        """Returns None when contexts is empty (NO_RAG) or answer is empty."""
        arm = "NO_RAG" if not contexts else "BASIC_RAG"
        return self.evaluate_faithfulness_result(answer, contexts, arm=arm).score

    def calculate_answer_relevancy(self, question: str, answer: str) -> Optional[float]:
        """Returns None when answer is empty, or float in [0.0, 1.0]."""
        return self.evaluate_response_relevancy_result(question, answer).score

    def _evaluate_context_precision(self, question: str, contexts: Sequence[str], ground_truth: str) -> float:
        if not contexts:
            return 0.0
        gt_words = set(re.findall(r"\b\w{3,}\b", normalize_vietnamese_text(ground_truth)))
        q_words = set(re.findall(r"\b\w{3,}\b", normalize_vietnamese_text(question)))
        target_words = gt_words | q_words
        if not target_words:
            return 1.0

        relevant_flags = []
        for ctx in contexts:
            c_words = set(re.findall(r"\b\w{3,}\b", normalize_vietnamese_text(ctx)))
            overlap = len(target_words & c_words) / float(len(target_words))
            relevant_flags.append(1 if overlap >= 0.15 else 0)

        total_rel = sum(relevant_flags)
        if total_rel == 0:
            return 0.0

        prec_sum = 0.0
        rel_so_far = 0
        for k_idx, flag in enumerate(relevant_flags, 1):
            if flag == 1:
                rel_so_far += 1
                prec_sum += float(rel_so_far) / float(k_idx)
        return prec_sum / float(total_rel)

    def _evaluate_context_recall(self, contexts: Sequence[str], ground_truth: str) -> float:
        if not contexts:
            return 0.0
        all_context = normalize_vietnamese_text(" ".join(contexts))
        gt_sentences = [
            s.strip()
            for s in re.split(r"(?<!\d)\.(?!\d)|[\n;]+", normalize_vietnamese_text(ground_truth))
            if len(s.strip()) > 5
        ]
        if not gt_sentences:
            return 1.0
        recalled = 0
        ctx_words = set(re.findall(r"\b\w{3,}\b", all_context))
        for sent in gt_sentences:
            s_words = set(re.findall(r"\b\w{3,}\b", sent))
            if not s_words:
                recalled += 1
                continue
            overlap = len(s_words & ctx_words) / float(len(s_words))
            if overlap >= 0.45:
                recalled += 1
        return float(recalled) / float(len(gt_sentences))
