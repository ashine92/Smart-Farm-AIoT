"""
LLM-based Memory Extractor abstraction.
"""

import json
import logging
from abc import ABC, abstractmethod
from typing import List, Optional

from pydantic import ValidationError

from app.core.config import Settings
from app.memory.schemas import MemoryCandidate

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Extraction Prompt
# ---------------------------------------------------------------------------

EXTRACTION_PROMPT = """You are a meticulous AI memory extraction module.
Your task is to extract stable, factual information from the following user conversation turn.

CONVERSATION TURN:
User: {user_message}
Assistant: {assistant_response}

RULES FOR EXTRACTION:
1. ONLY extract explicitly stated facts. Do not infer or guess.
2. Reject uncertain, conditional, or future-intention statements (e.g., "I might plant corn next year").
3. Use a clear subject naming convention:
   - user.preference.<key> (e.g. user.preference.language)
   - farm.greenhouse.<id>.<key> (e.g. farm.greenhouse.2.crop)
   - crop.<key>
4. Output MUST be valid JSON matching this schema:
{{
    "memories": [
        {{
            "memory_type": "user_preference|user_profile|farm_fact|farm_configuration|crop_context|important_event",
            "subject": "stable.dot.separated.key",
            "content": "extracted fact value",
            "confidence": 0.0_to_1.0,
            "source_excerpt": "short quote from user message"
        }}
    ]
}}
If no stable facts are found, return {{"memories": []}}.
"""


# ---------------------------------------------------------------------------
# Base & Implementations
# ---------------------------------------------------------------------------

class MemoryExtractorBase(ABC):
    """Abstract base for LLM-based memory extraction."""

    def __init__(self, settings: Settings):
        self.settings = settings

    @abstractmethod
    async def extract(
        self, user_message: str, assistant_response: str
    ) -> List[MemoryCandidate]:
        """Extract memory candidates from a conversation turn."""
        pass

    def _parse_and_validate(self, json_str: str) -> List[MemoryCandidate]:
        """Safely parse JSON and validate via Pydantic."""
        try:
            # Clean up markdown formatting if present
            clean_str = json_str.strip()
            if clean_str.startswith("```json"):
                clean_str = clean_str[7:]
            if clean_str.endswith("```"):
                clean_str = clean_str[:-3]
                
            data = json.loads(clean_str)
            candidates = []
            for item in data.get("memories", []):
                try:
                    candidates.append(MemoryCandidate(**item))
                except ValidationError as ve:
                    logger.warning(f"Memory extraction validation failed for item: {ve}")
            return candidates
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode memory extraction JSON: {e}\nOutput: {json_str}")
            return []


class OllamaMemoryExtractor(MemoryExtractorBase):
    """Uses Ollama/Qwen for extraction."""

    async def extract(self, user_message: str, assistant_response: str) -> List[MemoryCandidate]:
        from semantic_kernel.connectors.ai.ollama.services.ollama_chat_completion import OllamaChatCompletion
        from semantic_kernel.contents.chat_history import ChatHistory
        from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings

        service = OllamaChatCompletion(
            ai_model_id=self.settings.ollama_model,
            host=self.settings.ollama_host,
            service_id="ollama",
        )
        
        prompt = EXTRACTION_PROMPT.format(
            user_message=user_message,
            assistant_response=assistant_response
        )
        
        history = ChatHistory()
        history.add_user_message(prompt)
        
        settings = OllamaPromptExecutionSettings(
            format="json",
            options={
                "temperature": 0.0,
                "num_ctx": int(getattr(self.settings, "ollama_num_ctx", 32768) or 32768),
                "num_predict": 256,
            },
        )
        
        try:
            result = await service.get_chat_message_content(
                chat_history=history,
                settings=settings,
            )
            return self._parse_and_validate(str(result.content))
        except Exception as e:
            logger.error(f"Ollama memory extraction failed: {e}")
            return []


class AzureMemoryExtractor(MemoryExtractorBase):
    """Uses Azure OpenAI for extraction."""

    async def extract(self, user_message: str, assistant_response: str) -> List[MemoryCandidate]:
        from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
        from semantic_kernel.contents.chat_history import ChatHistory
        from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.open_ai_prompt_execution_settings import OpenAIPromptExecutionSettings

        from app.core.evaluation_clients import azure_task_client
        service = AzureChatCompletion(
            async_client=azure_task_client(self.settings),
            deployment_name=self.settings.azure_openai_model,
            endpoint=self.settings.azure_openai_endpoint,
            api_key=self.settings.azure_openai_api_key,
            api_version=getattr(self.settings, "azure_openai_api_version", "2024-12-01-preview"),
            service_id="azure",
        )

        prompt = EXTRACTION_PROMPT.format(
            user_message=user_message,
            assistant_response=assistant_response
        )

        history = ChatHistory()
        history.add_user_message(prompt)

        settings = OpenAIPromptExecutionSettings(
            temperature=0.0,
            response_format={"type": "json_object"},
        )

        try:
            result = await service.get_chat_message_content(
                chat_history=history,
                settings=settings,
            )
            return self._parse_and_validate(str(result.content))
        except Exception as e:
            logger.error(f"Azure memory extraction failed: {e}")
            return []


def get_memory_extractor(settings: Settings) -> MemoryExtractorBase:
    """Factory: returns extractor based on active provider config."""
    provider = getattr(settings, "default_llm_provider", "ollama")
    if provider == "azure" and settings.azure_openai_api_key:
        return AzureMemoryExtractor(settings)
    return OllamaMemoryExtractor(settings)
