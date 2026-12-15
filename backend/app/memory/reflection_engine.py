"""
Stage 2: Episodic Reflection & Experience Replay Engine.
Persists and retrieves structured self-critique experiences in `agent_reflections`:

    Experience = <Mục tiêu (Goal), Kế hoạch (Plan), Lỗi gặp phải (Error), Bài học kinh nghiệm (Lesson Learned)>

After complex multi-step workflows or tool execution failures, triggers Self-Critique.
During new query routing in `SkillRouter`, retrieves similar past experiences as Few-Shot
in-context learning examples so the Agent learns from past mistakes.
"""

from dataclasses import dataclass, field
import json
import logging
import re
from typing import Any, Dict, List, Optional, Sequence
import uuid

from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import engine, get_session_context
from app.memory.models import AgentReflection

logger = logging.getLogger(__name__)


SELF_CRITIQUE_PROMPT = """Bạn là Hệ thống Phản tư Tự phê bình (Episodic Self-Critique Engine) của Farm AI Agent.
Hãy phân tích phiên thực thi công cụ vừa hoàn tất và đúc kết thành bộ tứ Trải nghiệm:
Trải nghiệm (Experience) = <Mục tiêu, Kế hoạch, Lỗi gặp phải, Bài học kinh nghiệm>

THÔNG TIN PHIÊN THỰC THI:
- Câu hỏi người dùng: {user_message}
- Kỹ năng kích hoạt (Skill): {skill_name}
- Chuỗi công cụ đã gọi (Tool Trace): {tool_trace_summary}
- Phản hồi cuối cùng: {final_response_excerpt}

YÊU CẦU: Xuất duy nhất 1 JSON hợp lệ theo cấu trúc:
```json
{{
  "goal": "Mục tiêu cốt lõi của yêu cầu người dùng",
  "plan": "Kế hoạch và thứ tự công cụ đã sử dụng",
  "error_encountered": "Mô tả lỗi tham số, lỗi công cụ hoặc điểm nghẽn (ghi 'Không có lỗi kỹ thuật' nếu thành công)",
  "lesson_learned": "Bài học kinh nghiệm cụ thể để lần sau chọn đúng công cụ, truyền đúng tham số hoặc tránh lặp lại sai lầm"
}}
```"""


@dataclass
class ExperienceTuple:
    """Represents <Mục tiêu, Kế hoạch, Lỗi gặp phải, Bài học kinh nghiệm>."""

    goal: str
    plan: str
    error_encountered: str
    lesson_learned: str
    skill_name: str = "farm-research"
    intent: Optional[str] = None
    had_error: bool = False
    confidence: float = 0.85
    similarity_score: float = 0.0
    id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "goal": self.goal,
            "plan": self.plan,
            "error_encountered": self.error_encountered,
            "lesson_learned": self.lesson_learned,
            "skill_name": self.skill_name,
            "intent": self.intent,
            "had_error": self.had_error,
            "confidence": self.confidence,
            "similarity_score": round(self.similarity_score, 4),
        }


# In-memory cache of recent reflections for ultra-fast synchronous lookup inside SkillRouter
_REFLECTION_MEMORY_CACHE: List[ExperienceTuple] = []
_TABLE_INITIALIZED: bool = False


def _tokenize_vietnamese(text: str) -> List[str]:
    """Tokenize Vietnamese text into normalized lowercase words for similarity scoring."""
    if not text:
        return []
    cleaned = re.sub(r"[^\w\sàáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", " ", text.lower())
    stopwords = {"là", "của", "và", "có", "cho", "tại", "trong", "với", "các", "những", "được", "này", "khi", "để"}
    return [w for w in cleaned.split() if len(w) > 1 and w not in stopwords]


class EpisodicReflectionEngine:
    """
    Engine for generating, storing, and replaying Episodic Reflections (`agent_reflections`).
    """

    @staticmethod
    async def ensure_table_exists() -> None:
        """Ensure `agent_reflections` table exists in PostgreSQL."""
        global _TABLE_INITIALIZED
        if _TABLE_INITIALIZED:
            return
        try:
            async with engine.begin() as conn:
                await conn.run_sync(
                    lambda sync_conn: AgentReflection.__table__.create(sync_conn, checkfirst=True)
                )
            _TABLE_INITIALIZED = True
        except Exception as e:
            logger.debug("AgentReflection table check skipped or handled: %s", e)

    @staticmethod
    def should_reflect(
        tool_trace: Optional[List[Dict[str, Any]]],
        final_response: str = "",
    ) -> bool:
        """
        Determines if an execution episode warrants Self-Critique reflection:
        1. Any tool call failed, errored, timed out, or was blocked by safety interlock.
        2. Multi-step complex workflow (>= 2 tool invocations).
        3. Final response contains an explicit tool/execution error marker.
        """
        if tool_trace:
            if len(tool_trace) >= 2:
                return True
            for step in tool_trace:
                status = str(step.get("status", "")).lower()
                if status in ("error", "fail", "failed", "blocked", "timeout") or step.get("error"):
                    return True

        if final_response:
            if any(
                marker in final_response
                for marker in (
                    "❌ Lỗi",
                    "FAO56_EXCESS_WATER_LOCKOUT",
                    "HIGH_SOIL_MOISTURE_LOCKOUT",
                    "Không thể truy xuất",
                    "thiếu tham số",
                    "[TELEMETRY_SELECTOR]",
                )
            ):
                return True

        return False

    @classmethod
    def synthesize_deterministic_critique(
        cls,
        user_message: str,
        skill_name: str,
        tool_trace: Optional[List[Dict[str, Any]]],
        final_response: str = "",
        intent: Optional[str] = None,
    ) -> ExperienceTuple:
        """
        Constructs a structured <Mục tiêu, Kế hoạch, Lỗi gặp phải, Bài học kinh nghiệm>
        tuple deterministically from the execution trace and outcome.
        """
        goal = user_message.strip()[:300]
        trace_list = tool_trace or []

        if trace_list:
            planned_steps = []
            for idx, step in enumerate(trace_list, start=1):
                t_name = step.get("tool") or step.get("tool_name") or "unknown_tool"
                t_args = json.dumps(step.get("args") or step.get("arguments") or {}, ensure_ascii=False)
                planned_steps.append(f"Bước {idx}: Gọi `{t_name}` với tham số {t_args}")
            plan = " → ".join(planned_steps)
        else:
            plan = f"Kích hoạt kỹ năng `{skill_name}` để phân tích và trả lời trực tiếp."

        errors: List[str] = []
        lessons: List[str] = []
        had_error = False

        for step in trace_list:
            t_name = step.get("tool") or step.get("tool_name") or "tool"
            status = str(step.get("status", "success")).lower()
            err_detail = step.get("error") or ""

            if status == "blocked" or any(code in str(err_detail) for code in ("FAO56_EXCESS_WATER_LOCKOUT", "FORECAST_RAIN_LOCKOUT", "HIGH_SOIL_MOISTURE_LOCKOUT")):
                had_error = True
                err_msg = err_detail or f"Thao tác `{t_name}` bị chặn bởi chốt khóa an toàn FAO-56 (Safety Interlock)."
                errors.append(f"Thao tác `{t_name}` bị chặn: {err_msg}")
                lessons.append(
                    f"Không kích hoạt `{t_name}` (bật bơm tưới) khi mô hình FAO-56 xác định đất đang bão hòa ẩm (Dr <= 0 mm / SURPLUS) hoặc dự báo mưa lớn >= 15 mm; cần kiểm tra cân bằng nước FAO-56 trước."
                )
            elif status in ("error", "fail", "failed", "timeout") or err_detail:
                had_error = True
                err_msg = err_detail or f"Công cụ `{t_name}` trả về trạng thái `{status}`."
                errors.append(f"Lỗi tại `{t_name}`: {err_msg}")

                if "farm_id" in err_msg.lower() or "device_id" in err_msg.lower() or "uuid" in err_msg.lower():
                    lessons.append(
                        f"Trước khi gọi `{t_name}`, bắt buộc kiểm tra và xác định rõ `farm_id` / `device_id` hợp lệ thay vì dùng UUID rỗng."
                    )
                elif "timeout" in err_msg.lower() or "connect" in err_msg.lower():
                    lessons.append(
                        f"Khi `{t_name}` gặp sự cố kết nối hoặc timeout, cần chuyển nhanh sang nguồn dữ liệu dự phòng hoặc tri thức RAG nội bộ."
                    )
                else:
                    lessons.append(
                        f"Kiểm tra kỹ điều kiện đầu vào và schema tham số của `{t_name}` trước khi thực thi; nếu thất bại hãy dùng kết quả từ Cẩm nang Nông học RAG."
                    )

        if not errors and any(code in final_response for code in ("FAO56_EXCESS_WATER_LOCKOUT", "HIGH_SOIL_MOISTURE_LOCKOUT")):
            had_error = True
            errors.append("Lệnh bật bơm tưới bị chặn bởi khóa an toàn cân bằng nước FAO-56 (đất bão hòa Dr <= 0 mm hoặc thặng dư nước).")
            lessons.append(
                "Phải đối chiếu mô hình cân bằng nước vùng rễ FAO-56 và dự báo mưa trước khi đề xuất bật máy bơm; tuyệt đối không tưới khi tầng rễ đã bão hòa ẩm."
            )
        elif not errors and "[TELEMETRY_SELECTOR]" in final_response:
            had_error = True
            errors.append("Thiếu định danh trạm cảm biến (`device_id` / `farm_id`) cụ thể trong câu hỏi ban đầu.")
            lessons.append(
                "Khi người dùng chưa chỉ định rõ nông trại hoặc trạm quan trắc ThingsBoard, cần yêu cầu chọn trạm hoặc truy vấn danh sách thiết bị trước."
            )
        elif not errors and "❌ Lỗi" in final_response:
            had_error = True
            first_err_line = next((l.strip() for l in final_response.splitlines() if "❌" in l), final_response[:160])
            errors.append(first_err_line)
            lessons.append(
                "Khi bước gọi công cụ gặp ngoại lệ, cần kích hoạt nhánh dự phòng (Fallback) để không làm gián đoạn trải nghiệm người dùng."
            )

        if not errors:
            error_encountered = "Không có lỗi kỹ thuật — Chuỗi tác vụ đa bước hoàn thành hợp lệ."
            tool_names = [str(s.get("tool") or s.get("tool_name")) for s in trace_list if s.get("tool") or s.get("tool_name")]
            lessons.append(
                f"Với yêu cầu thuộc kỹ năng `{skill_name}`, kết hợp tuần tự ({', '.join(tool_names)}) giúp cung cấp số liệu thực địa chính xác kèm khuyến nghị VietGAP."
            )
        else:
            error_encountered = " | ".join(errors)

        lesson_learned = " ".join(lessons)

        return ExperienceTuple(
            goal=goal,
            plan=plan,
            error_encountered=error_encountered,
            lesson_learned=lesson_learned,
            skill_name=skill_name,
            intent=intent,
            had_error=had_error,
            confidence=0.92 if had_error else 0.85,
        )

    @classmethod
    async def generate_self_critique(
        cls,
        user_message: str,
        skill_name: str,
        tool_trace: Optional[List[Dict[str, Any]]],
        final_response: str = "",
        intent: Optional[str] = None,
        chat_service: Optional[Any] = None,
        kernel: Optional[Any] = None,
    ) -> ExperienceTuple:
        """
        Generates Self-Critique Experience = <Mục tiêu, Kế hoạch, Lỗi gặp phải, Bài học kinh nghiệm>.
        Uses LLM Self-Critique prompt if `chat_service` is provided, with deterministic guarantee fallback.
        """
        base_experience = cls.synthesize_deterministic_critique(
            user_message=user_message,
            skill_name=skill_name,
            tool_trace=tool_trace,
            final_response=final_response,
            intent=intent,
        )

        if chat_service is not None:
            try:
                from semantic_kernel.contents.chat_history import ChatHistory

                trace_summary = json.dumps(tool_trace or [], ensure_ascii=False)[:1200]
                prompt_text = SELF_CRITIQUE_PROMPT.format(
                    user_message=user_message[:300],
                    skill_name=skill_name,
                    tool_trace_summary=trace_summary,
                    final_response_excerpt=(final_response or "")[:400],
                )
                history = ChatHistory()
                history.add_user_message(prompt_text)

                async with asyncio.timeout(5.0):
                    res = await chat_service.get_chat_message_content(
                        chat_history=history,
                        kernel=kernel,
                    )
                raw = str(res.content if hasattr(res, "content") else res).strip()
                match = re.search(r"\{[\s\S]*\}", raw)
                if match:
                    parsed = json.loads(match.group(0))
                    if all(k in parsed for k in ("goal", "plan", "error_encountered", "lesson_learned")):
                        base_experience.goal = str(parsed["goal"]).strip() or base_experience.goal
                        base_experience.plan = str(parsed["plan"]).strip() or base_experience.plan
                        base_experience.error_encountered = (
                            str(parsed["error_encountered"]).strip() or base_experience.error_encountered
                        )
                        base_experience.lesson_learned = (
                            str(parsed["lesson_learned"]).strip() or base_experience.lesson_learned
                        )
            except Exception as llm_err:
                logger.debug("LLM self-critique fell back to deterministic reflection: %s", llm_err)

        return base_experience

    @classmethod
    async def reflect_and_store(
        cls,
        user_message: str,
        skill_name: str,
        tool_trace: Optional[List[Dict[str, Any]]],
        final_response: str = "",
        user_id: Optional[str] = None,
        farm_id: Optional[str] = None,
        session_id: Optional[str] = None,
        intent: Optional[str] = None,
        chat_service: Optional[Any] = None,
        kernel: Optional[Any] = None,
        force: bool = False,
    ) -> Optional[ExperienceTuple]:
        """
        Evaluates the episode, triggers Self-Critique if applicable, and persists the
        Experience tuple to `agent_reflections` in PostgreSQL (and local replay cache).
        """
        if not force and not cls.should_reflect(tool_trace, final_response):
            return None

        experience = await cls.generate_self_critique(
            user_message=user_message,
            skill_name=skill_name,
            tool_trace=tool_trace,
            final_response=final_response,
            intent=intent,
            chat_service=chat_service,
            kernel=kernel,
        )

        # Store in fast memory cache immediately for SkillRouter access
        experience.id = str(uuid.uuid4())
        _REFLECTION_MEMORY_CACHE.append(experience)
        if len(_REFLECTION_MEMORY_CACHE) > 200:
            _REFLECTION_MEMORY_CACHE.pop(0)

        # Persist to PostgreSQL `agent_reflections`
        try:
            await cls.ensure_table_exists()
            u_uuid = uuid.UUID(user_id) if user_id else None
        except ValueError:
            u_uuid = None

        try:
            f_uuid = (
                uuid.UUID(farm_id)
                if farm_id and farm_id != "00000000-0000-0000-0000-000000000000"
                else None
            )
        except ValueError:
            f_uuid = None

        try:
            s_uuid = uuid.UUID(session_id) if session_id else None
        except ValueError:
            s_uuid = None

        try:
            async with get_session_context() as db:
                row = AgentReflection(
                    id=uuid.UUID(experience.id),
                    user_id=u_uuid,
                    farm_id=f_uuid,
                    session_id=s_uuid,
                    skill_name=experience.skill_name,
                    intent=experience.intent,
                    goal=experience.goal,
                    plan=experience.plan,
                    error_encountered=experience.error_encountered,
                    lesson_learned=experience.lesson_learned,
                    had_error=experience.had_error,
                    confidence=experience.confidence,
                    tool_trace=tool_trace or [],
                )
                db.add(row)
                await db.commit()
                logger.info(
                    "[EpisodicReflectionEngine] Stored reflection %s (skill=%s, had_error=%s)",
                    experience.id,
                    experience.skill_name,
                    experience.had_error,
                )
        except Exception as db_err:
            logger.debug("Persistence to agent_reflections table skipped (cached in memory): %s", db_err)

        return experience

    @classmethod
    def _score_similarity(
        cls,
        query: str,
        target_skill: Optional[str],
        candidate: ExperienceTuple,
    ) -> float:
        """Compute hybrid lexical + skill + error-priority similarity score."""
        q_tokens = set(_tokenize_vietnamese(query))
        c_tokens = set(_tokenize_vietnamese(f"{candidate.goal} {candidate.error_encountered} {candidate.lesson_learned}"))

        if not q_tokens or not c_tokens:
            lexical_sim = 0.0
        else:
            overlap = len(q_tokens & c_tokens)
            lexical_sim = overlap / max(len(q_tokens), 1)

        skill_bonus = 0.25 if (target_skill and candidate.skill_name == target_skill) else 0.0
        error_bonus = 0.15 if candidate.had_error else 0.0

        return round(lexical_sim + skill_bonus + error_bonus, 4)

    @classmethod
    def retrieve_similar_experiences_sync(
        cls,
        query: str,
        skill_name: Optional[str] = None,
        top_k: int = 2,
        min_score: float = 0.20,
    ) -> List[ExperienceTuple]:
        """Synchronous retrieval from the reflection cache for zero-latency SkillRouter calls."""
        if not _REFLECTION_MEMORY_CACHE:
            return []

        scored: List[ExperienceTuple] = []
        for exp in _REFLECTION_MEMORY_CACHE:
            score = cls._score_similarity(query, skill_name, exp)
            if score >= min_score:
                cloned = ExperienceTuple(
                    id=exp.id,
                    goal=exp.goal,
                    plan=exp.plan,
                    error_encountered=exp.error_encountered,
                    lesson_learned=exp.lesson_learned,
                    skill_name=exp.skill_name,
                    intent=exp.intent,
                    had_error=exp.had_error,
                    confidence=exp.confidence,
                    similarity_score=score,
                )
                scored.append(cloned)

        scored.sort(key=lambda x: (x.similarity_score, x.had_error, x.confidence), reverse=True)
        return scored[:top_k]

    @classmethod
    async def retrieve_similar_experiences(
        cls,
        query: str,
        skill_name: Optional[str] = None,
        farm_id: Optional[str] = None,
        top_k: int = 2,
        min_score: float = 0.20,
    ) -> List[ExperienceTuple]:
        """
        Async retrieval of similar past experiences from PostgreSQL `agent_reflections`
        merged with the in-memory cache.
        """
        candidates: Dict[str, ExperienceTuple] = {}
        for cached in _REFLECTION_MEMORY_CACHE:
            key = cached.id or cached.goal
            candidates[key] = cached

        try:
            await cls.ensure_table_exists()
            async with get_session_context() as db:
                stmt = select(AgentReflection).order_by(
                    desc(AgentReflection.had_error),
                    desc(AgentReflection.created_at),
                ).limit(40)
                if skill_name:
                    stmt = select(AgentReflection).where(
                        or_(
                            AgentReflection.skill_name == skill_name,
                            AgentReflection.had_error == True,
                        )
                    ).order_by(desc(AgentReflection.created_at)).limit(40)

                res = await db.execute(stmt)
                rows = res.scalars().all()
                for r in rows:
                    exp = ExperienceTuple(
                        id=str(r.id),
                        goal=r.goal,
                        plan=r.plan,
                        error_encountered=r.error_encountered,
                        lesson_learned=r.lesson_learned,
                        skill_name=r.skill_name,
                        intent=r.intent,
                        had_error=r.had_error,
                        confidence=r.confidence,
                    )
                    candidates[exp.id] = exp
                    if not any(c.id == exp.id for c in _REFLECTION_MEMORY_CACHE):
                        _REFLECTION_MEMORY_CACHE.append(exp)
        except Exception as db_err:
            logger.debug("DB reflection query fell back to memory cache: %s", db_err)

        scored: List[ExperienceTuple] = []
        for exp in candidates.values():
            score = cls._score_similarity(query, skill_name, exp)
            if score >= min_score:
                exp.similarity_score = score
                scored.append(exp)

        scored.sort(key=lambda x: (x.similarity_score, x.had_error, x.confidence), reverse=True)
        return scored[:top_k]

    @classmethod
    def format_few_shot_prompt(cls, experiences: Sequence[ExperienceTuple]) -> str:
        """
        Format retrieved past experiences as Few-Shot In-Context Learning examples
        so the Agent avoids repeating past errors.
        """
        if not experiences:
            return ""

        lines = [
            "## 🔄 BÀI HỌC KINH NGHIỆM TỪ QUÁ KHỨ (EPISODIC EXPERIENCE REPLAY - FEW-SHOT):",
            "Hãy tham khảo các trải nghiệm tương đồng dưới đây để lập kế hoạch chính xác và tránh lặp lại sai lầm:",
        ]
        for idx, exp in enumerate(experiences, start=1):
            lines.append(
                f"- **Trải nghiệm #{idx}** [Kỹ năng: `{exp.skill_name}` | Độ tương đồng: {exp.similarity_score:.2f}]:\n"
                f"  + **Mục tiêu:** {exp.goal}\n"
                f"  + **Kế hoạch:** {exp.plan}\n"
                f"  + **Lỗi gặp phải:** {exp.error_encountered}\n"
                f"  + 💡 **Bài học kinh nghiệm (Áp dụng ngay):** {exp.lesson_learned}"
            )
        return "\n".join(lines)
