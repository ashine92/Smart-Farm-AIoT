"""
Tool Builder Agent - Dynamically generates MCP tools using LLMs.
"""

import logging
from typing import Dict, Any, Tuple

from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.open_ai_prompt_execution_settings import OpenAIPromptExecutionSettings
from semantic_kernel.connectors.ai.ollama.ollama_prompt_execution_settings import OllamaPromptExecutionSettings

from app.core.config import get_settings
from app.mcp.tools.web_search import search_web

logger = logging.getLogger(__name__)


async def generate_tool_code(task: str) -> Tuple[str, str]:
    """
    Search the web for info related to the task, and then generate Python code for an MCP Tool.
    Returns (tool_name, python_code).
    """
    settings = get_settings()
    
    # 1. Search the web for context
    search_query = f"API for {task}"
    search_result = await search_web(query=search_query, max_results=3)
    search_context = str(search_result.content if hasattr(search_result, 'content') else search_result)
    
    # 2. Build Prompt
    prompt = f"""
You are an expert Python developer writing a tool for the Smart Farm AI System.
Task: Write a tool to accomplish: {task}
Search Context: {search_context}

Requirements:
1. Write a single async Python function that returns an `MCPToolResult`.
2. Do not use any external dependencies other than `httpx`, `json`, `os`.
3. You must include a `register_dynamic_tool()` function that calls `tool_registry.register(...)`.
4. Output ONLY valid Python code inside a ```python block. No explanations.

Example format:
```python
import httpx
from typing import Optional
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

async def my_new_tool(param1: str) -> MCPToolResult:
    \"\"\"Tool description\"\"\"
    return MCPToolResult.json_result({{"data": param1}})

def register_dynamic_tool() -> None:
    tool_registry.register(
        name="custom.my_new_tool",
        description="Tool description",
        handler=my_new_tool,
        input_schema=ToolInputSchema(
            properties={{
                "param1": {{"type": "string", "description": "Param 1"}}
            }}
        )
    )
```
    """

    # 3. Call LLM
    kernel = Kernel()
    provider = getattr(settings, "default_llm_provider", "ollama")
    
    if provider == "azure":
        from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
        from app.core.evaluation_clients import azure_task_client
        chat_service = AzureChatCompletion(
            async_client=azure_task_client(settings),
            deployment_name=getattr(settings, "azure_openai_model", "gpt-5"),
            endpoint=getattr(settings, "azure_openai_endpoint", ""),
            api_key=getattr(settings, "azure_openai_api_key", ""),
            api_version=getattr(settings, "azure_openai_api_version", "2024-12-01-preview"),
            service_id="azure",
        )
        kernel.add_service(chat_service)
        exec_settings = OpenAIPromptExecutionSettings(temperature=0.2)
    else:
        from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
        chat_service = OllamaChatCompletion(
            ai_model_id=settings.ollama_model,
            host=settings.ollama_host,
            service_id="ollama",
        )
        kernel.add_service(chat_service)
        exec_settings = OllamaPromptExecutionSettings(temperature=0.2)
        
    from semantic_kernel.contents.chat_history import ChatHistory
    history = ChatHistory(system_message="You only output python code inside ```python blocks.")
    history.add_user_message(prompt)
    
    result = await chat_service.get_chat_message_content(
        chat_history=history,
        settings=exec_settings,
        kernel=kernel
    )
    
    content = str(result.content)
    
    # 4. Extract code
    import re
    code_match = re.search(r'```python\s*(.*?)\s*```', content, re.DOTALL)
    if code_match:
        code = code_match.group(1)
    else:
        code = content.strip()
        
    # Extract tool name from register_dynamic_tool
    name_match = re.search(r'name=["\'](.*?)["\']', code)
    tool_name = name_match.group(1) if name_match else "custom.dynamic_tool"
    
    return tool_name, code
