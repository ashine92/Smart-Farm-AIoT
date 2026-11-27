"""
Stage 1: Token-Budget Optimization in Working Memory.
Replaces naive word-splitting (`len(text.split())`) with dedicated tokenizer encoding
(`tiktoken` / HuggingFace AutoTokenizer) and enforces hard token budget allocation:

    Available Budget = Context Window Max - (System Prompt + Skills + Tools + Memory Facts + Safety Buffer)

Automatically prunes RAG document chunks and older chat history turns to fit the exact token limit.
"""

from dataclasses import dataclass, field
import json
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

logger = logging.getLogger(__name__)


@dataclass
class TokenBudgetAllocation:
    """Detailed breakdown of the hard token budget before invoking the LLM."""

    context_window_max: int
    system_prompt_tokens: int
    skills_tokens: int
    tools_tokens: int
    memory_facts_tokens: int
    safety_buffer_tokens: int
    available_budget: int
    user_query_tokens: int = 0
    remaining_for_context: int = 0

    def to_dict(self) -> Dict[str, int]:
        return {
            "context_window_max": self.context_window_max,
            "system_prompt_tokens": self.system_prompt_tokens,
            "skills_tokens": self.skills_tokens,
            "tools_tokens": self.tools_tokens,
            "memory_facts_tokens": self.memory_facts_tokens,
            "safety_buffer_tokens": self.safety_buffer_tokens,
            "available_budget": self.available_budget,
            "user_query_tokens": self.user_query_tokens,
            "remaining_for_context": self.remaining_for_context,
        }


@dataclass
class PrunedWorkingMemory:
    """Result of token-accurate working memory pruning."""

    pruned_evidence: str
    pruned_chunks: List[str]
    pruned_history: List[Any]
    allocation: TokenBudgetAllocation
    dropped_chunks_count: int = 0
    dropped_history_count: int = 0
    used_evidence_tokens: int = 0
    used_history_tokens: int = 0


class TokenBudgetManager:
    """
    Dedicated tokenizer & hard token-budget allocator for Working Memory.
    Uses `tiktoken` (cl100k_base / o200k_base) or HuggingFace tokenizer corresponding to the serving model.
    """

    _encoders: Dict[str, Any] = {}

    @classmethod
    def _get_encoder(cls, model_name: str = "gpt-4o"):
        """Lazy load and cache tiktoken encoding for the target model."""
        norm_model = (model_name or "gpt-4o").lower().strip()
        if norm_model in cls._encoders:
            return cls._encoders[norm_model]

        try:
            import tiktoken

            try:
                enc = tiktoken.encoding_for_model(norm_model)
            except KeyError:
                # Qwen2.5, GPT-4, and modern multilingual models align closely with cl100k_base / o200k_base BPE
                if "gpt-5" in norm_model or "gpt-4o" in norm_model:
                    try:
                        enc = tiktoken.get_encoding("o200k_base")
                    except Exception:
                        enc = tiktoken.get_encoding("cl100k_base")
                else:
                    enc = tiktoken.get_encoding("cl100k_base")

            cls._encoders[norm_model] = enc
            return enc
        except Exception as e:
            logger.debug("tiktoken encoder fallback triggered for model '%s': %s", norm_model, e)
            return None

    @classmethod
    def encode_tokens(cls, text: str, model_name: str = "gpt-4o") -> List[int]:
        """Encode string into token IDs using dedicated BPE tokenizer."""
        if not text:
            return []
        enc = cls._get_encoder(model_name)
        if enc is not None:
            try:
                return enc.encode(text, disallowed_special=())
            except Exception:
                pass
        # Subword BPE approximation fallback only if tiktoken binary wheel is missing
        # Vietnamese UTF-8 averages ~2.8 chars per BPE token
        raw_bytes = text.encode("utf-8")
        step = 3
        return [int.from_bytes(raw_bytes[i : i + step], "little") for i in range(0, len(raw_bytes), step)]

    @classmethod
    def count_tokens(cls, text: str, model_name: str = "gpt-4o") -> int:
        """Return exact token count using dedicated tokenizer (replaces `len(text.split())`)."""
        if not text:
            return 0
        return len(cls.encode_tokens(text, model_name=model_name))

    @classmethod
    def truncate_to_token_limit(cls, text: str, max_tokens: int, model_name: str = "gpt-4o") -> str:
        """Truncate text to at most `max_tokens` tokens cleanly without corrupting UTF-8 characters."""
        if not text or max_tokens <= 0:
            return ""
        enc = cls._get_encoder(model_name)
        if enc is not None:
            try:
                tokens = enc.encode(text, disallowed_special=())
                if len(tokens) <= max_tokens:
                    return text
                truncated_ids = tokens[:max_tokens]
                decoded = enc.decode(truncated_ids)
                return decoded.rstrip() + "..."
            except Exception:
                pass

        # Fallback character-level bound (~3 chars per token)
        curr_count = cls.count_tokens(text, model_name=model_name)
        if curr_count <= max_tokens:
            return text
        approx_chars = max(1, int(len(text) * (max_tokens / max(curr_count, 1))))
        return text[:approx_chars].rstrip() + "..."

    @classmethod
    def count_tools_tokens(cls, tools: Optional[Any] = None, model_name: str = "gpt-4o") -> int:
        """
        Count exact BPE tokens consumed by Tool definitions / JSON schemas / tool prompt blocks.
        Supports:
        - `int`: pre-computed token count
        - `str`: rendered tool catalog prompt or JSON schema string
        - `Sequence[ToolDefinition | dict]`: MCP ToolDefinition models or OpenAI function schemas
        """
        if tools is None:
            return 0
        if isinstance(tools, int):
            return max(0, tools)
        if isinstance(tools, str):
            return cls.count_tokens(tools, model_name=model_name)
        if isinstance(tools, dict):
            serialized = json.dumps(tools, ensure_ascii=False, default=str)
            return cls.count_tokens(serialized, model_name=model_name) + 8
        if isinstance(tools, (list, tuple, set)):
            total = 0
            for item in tools:
                if item is None:
                    continue
                if isinstance(item, str):
                    total += cls.count_tokens(item, model_name=model_name)
                elif isinstance(item, dict):
                    serialized = json.dumps(item, ensure_ascii=False, default=str)
                    total += cls.count_tokens(serialized, model_name=model_name) + 8
                elif hasattr(item, "model_dump"):
                    serialized = json.dumps(item.model_dump(), ensure_ascii=False, default=str)
                    total += cls.count_tokens(serialized, model_name=model_name) + 8
                elif hasattr(item, "name") and hasattr(item, "description"):
                    schema_obj = getattr(item, "inputSchema", None)
                    schema_dict = (
                        schema_obj.model_dump()
                        if hasattr(schema_obj, "model_dump")
                        else (schema_obj if isinstance(schema_obj, dict) else {})
                    )
                    serialized = json.dumps(
                        {
                            "name": getattr(item, "name", ""),
                            "description": getattr(item, "description", ""),
                            "inputSchema": schema_dict,
                        },
                        ensure_ascii=False,
                        default=str,
                    )
                    total += cls.count_tokens(serialized, model_name=model_name) + 8
                else:
                    total += cls.count_tokens(str(item), model_name=model_name)
            return total

        return cls.count_tokens(str(tools), model_name=model_name)

    @classmethod
    def allocate_budget(
        cls,
        context_window_max: int,
        system_prompt: str = "",
        skills_prompt: str = "",
        tools: Optional[Any] = None,
        tools_prompt: str = "",
        memory_facts: str = "",
        safety_buffer: int = 512,
        user_query: str = "",
        model_name: str = "gpt-4o",
    ) -> TokenBudgetAllocation:
        """
        Compute the hard token budget before calling the model:
        Available Budget = Context Window Max - (System Prompt + Skills + Tools + Memory Facts + Safety Buffer)
        """
        sys_tokens = cls.count_tokens(system_prompt, model_name=model_name)
        skills_tokens = cls.count_tokens(skills_prompt, model_name=model_name)
        tools_tokens = cls.count_tools_tokens(tools, model_name=model_name) + cls.count_tokens(
            tools_prompt, model_name=model_name
        )
        mem_tokens = cls.count_tokens(memory_facts, model_name=model_name)
        user_tokens = cls.count_tokens(user_query, model_name=model_name)

        fixed_overhead = sys_tokens + skills_tokens + tools_tokens + mem_tokens + safety_buffer
        available_budget = max(0, context_window_max - fixed_overhead)
        remaining_for_context = max(0, available_budget - user_tokens)

        return TokenBudgetAllocation(
            context_window_max=context_window_max,
            system_prompt_tokens=sys_tokens,
            skills_tokens=skills_tokens,
            tools_tokens=tools_tokens,
            memory_facts_tokens=mem_tokens,
            safety_buffer_tokens=safety_buffer,
            available_budget=available_budget,
            user_query_tokens=user_tokens,
            remaining_for_context=remaining_for_context,
        )

    @classmethod
    def prune_working_memory(
        cls,
        context_window_max: int,
        system_prompt: str = "",
        skills_prompt: str = "",
        tools: Optional[Any] = None,
        tools_prompt: str = "",
        memory_facts: str = "",
        user_query: str = "",
        rag_chunks: Optional[Sequence[str]] = None,
        raw_evidence: str = "",
        chat_history: Optional[Sequence[Any]] = None,
        safety_buffer: int = 512,
        evidence_budget_ratio: float = 0.65,
        model_name: str = "gpt-4o",
    ) -> PrunedWorkingMemory:
        """
        Enforces hard token budget by pruning RAG document chunks and older chat history turns
        to fit strictly within `Available Budget`.
        """
        allocation = cls.allocate_budget(
            context_window_max=context_window_max,
            system_prompt=system_prompt,
            skills_prompt=skills_prompt,
            tools=tools,
            tools_prompt=tools_prompt,
            memory_facts=memory_facts,
            safety_buffer=safety_buffer,
            user_query=user_query,
            model_name=model_name,
        )

        budget_pool = allocation.remaining_for_context
        history_list = list(chat_history) if chat_history else []

        # Normalize RAG chunks from either explicit list or raw_evidence blocks
        if rag_chunks is not None:
            chunks_input = [c for c in rag_chunks if c and c.strip()]
        elif raw_evidence and raw_evidence.strip():
            # Split evidence blocks by double newline or document separator
            chunks_input = [b.strip() for b in raw_evidence.split("\n\n") if b.strip()]
        else:
            chunks_input = []

        has_evidence = len(chunks_input) > 0
        has_history = len(history_list) > 0

        if has_evidence and has_history:
            max_evidence_tokens = int(budget_pool * evidence_budget_ratio)
            max_history_tokens = budget_pool - max_evidence_tokens
        elif has_evidence:
            max_evidence_tokens = budget_pool
            max_history_tokens = 0
        else:
            max_evidence_tokens = 0
            max_history_tokens = budget_pool

        # 1. Prune RAG chunks (highest priority chunks first)
        kept_chunks: List[str] = []
        used_evidence_tokens = 0
        dropped_chunks = 0

        for idx, chunk in enumerate(chunks_input):
            chunk_toks = cls.count_tokens(chunk, model_name=model_name)
            if used_evidence_tokens + chunk_toks <= max_evidence_tokens:
                kept_chunks.append(chunk)
                used_evidence_tokens += chunk_toks
            else:
                remaining_ev = max_evidence_tokens - used_evidence_tokens
                # If substantial space left (>= 30 tokens), truncate this chunk to fit exact budget
                if remaining_ev >= 30:
                    truncated_chunk = cls.truncate_to_token_limit(chunk, remaining_ev, model_name=model_name)
                    kept_chunks.append(truncated_chunk)
                    used_evidence_tokens += cls.count_tokens(truncated_chunk, model_name=model_name)
                    dropped_chunks += len(chunks_input) - (idx + 1)
                else:
                    dropped_chunks += len(chunks_input) - idx
                break

        # Donate any unused evidence budget back to chat history
        unused_evidence_budget = max(0, max_evidence_tokens - used_evidence_tokens)
        effective_history_budget = max_history_tokens + unused_evidence_budget

        # 2. Prune older chat history turns (keep most recent turns first - LIFO)
        kept_history_reversed: List[Any] = []
        used_history_tokens = 0
        dropped_history = 0

        for idx in range(len(history_list) - 1, -1, -1):
            msg = history_list[idx]
            content = getattr(msg, "content", None)
            if content is None and isinstance(msg, dict):
                content = msg.get("content", "")
            content_str = str(content or "")
            # Account for role framing overhead (~4 tokens per message)
            msg_toks = cls.count_tokens(content_str, model_name=model_name) + 4

            if used_history_tokens + msg_toks <= effective_history_budget:
                kept_history_reversed.append(msg)
                used_history_tokens += msg_toks
            else:
                dropped_history = idx + 1
                break

        kept_history = list(reversed(kept_history_reversed))
        pruned_evidence_str = "\n\n".join(kept_chunks)

        if dropped_chunks > 0 or dropped_history > 0:
            logger.info(
                "[TokenBudgetManager] Pruned working memory to fit budget=%d tokens "
                "(kept %d/%d chunks [%d tok], kept %d/%d history turns [%d tok])",
                allocation.available_budget,
                len(kept_chunks),
                len(chunks_input),
                used_evidence_tokens,
                len(kept_history),
                len(history_list),
                used_history_tokens,
            )

        return PrunedWorkingMemory(
            pruned_evidence=pruned_evidence_str,
            pruned_chunks=kept_chunks,
            pruned_history=kept_history,
            allocation=allocation,
            dropped_chunks_count=dropped_chunks,
            dropped_history_count=dropped_history,
            used_evidence_tokens=used_evidence_tokens,
            used_history_tokens=used_history_tokens,
        )
