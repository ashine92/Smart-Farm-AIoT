"""
Session Summarization logic.
"""

import logging
from typing import List

from app.core.config import Settings
from app.models.chat_history import ChatMessage

logger = logging.getLogger(__name__)


SUMMARIZE_PROMPT = """You are a precise conversation summarizer.
Your task is to create a concise, updated summary of a chat session between a user and a Farm AI agent.

EXISTING SUMMARY:
{existing_summary}

NEW MESSAGES TO CONSOLIDATE:
{new_messages}

RULES:
1. Combine the existing summary with the new messages to produce a single updated summary.
2. If new messages contradict the existing summary, the NEW messages take precedence.
3. Keep it brief. Focus on core topics, actions taken, and the current state of the conversation.
4. Output ONLY the new summary text. Do not include introductory phrases.
"""

class SessionSummarizer:
    """Handles LLM-based incremental session summarization."""

    def __init__(self, settings: Settings):
        self.settings = settings
        # We will use the default active provider for summarization.
        self.provider = getattr(self.settings, "default_llm_provider", "ollama")

    async def summarize_incremental(
        self,
        existing_summary: str,
        new_messages: List[ChatMessage],
    ) -> str:
        """
        Takes an existing summary (or empty string) and a list of new ChatMessage objects.
        Returns a consolidated, updated summary text.
        """
        if not new_messages:
            return existing_summary

        # Sort new messages chronologically just to be safe
        # (Assuming they are mostly sorted, but rely on created_at or ID)
        sorted_messages = sorted(new_messages, key=lambda x: x.created_at)

        # Format messages
        formatted_msgs = []
        for msg in sorted_messages:
            role = "User" if msg.role == "user" else "Assistant"
            # Truncate content slightly if too long, to save tokens
            content = msg.content
            if len(content) > 500:
                content = content[:500] + "... [truncated]"
            formatted_msgs.append(f"{role}: {content}")
            
        messages_str = "\n".join(formatted_msgs)
        
        prompt = SUMMARIZE_PROMPT.format(
            existing_summary=existing_summary if existing_summary else "(None)",
            new_messages=messages_str
        )

        try:
            if self.provider == "azure" and getattr(self.settings, "azure_openai_api_key", None):
                return await self._summarize_azure(prompt)
            else:
                return await self._summarize_ollama(prompt)
        except Exception as e:
            logger.error(f"Session summarization failed: {e}")
            # If summarization fails, returning the existing summary is safe
            return existing_summary

    async def _summarize_ollama(self, prompt: str) -> str:
        from semantic_kernel.connectors.ai.ollama.services.ollama_chat_completion import OllamaChatCompletion
        from semantic_kernel.contents.chat_history import ChatHistory
        from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings

        service = OllamaChatCompletion(
            ai_model_id=self.settings.ollama_model,
            host=self.settings.ollama_host,
            service_id="ollama",
        )
        
        history = ChatHistory()
        history.add_user_message(prompt)
        
        settings = OllamaPromptExecutionSettings(
            options={
                "temperature": 0.1,
                "num_ctx": int(getattr(self.settings, "ollama_num_ctx", 32768) or 32768),
            }
        )
        
        result = await service.get_chat_message_content(
            chat_history=history,
            settings=settings,
        )
        return str(result.content).strip()

    async def _summarize_azure(self, prompt: str) -> str:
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

        history = ChatHistory()
        history.add_user_message(prompt)

        settings = OpenAIPromptExecutionSettings(temperature=0.1)

        result = await service.get_chat_message_content(
            chat_history=history,
            settings=settings,
        )
        return str(result.content).strip()
