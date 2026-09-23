import asyncio
import os
import traceback
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.open_ai_prompt_execution_settings import OpenAIPromptExecutionSettings
from semantic_kernel.contents.chat_history import ChatHistory
from semantic_kernel.core_plugins.time_plugin import TimePlugin
from semantic_kernel import Kernel
from dotenv import load_dotenv

load_dotenv(os.path.abspath('.env'))

async def test():
    try:
        kernel = Kernel()
        service = AzureChatCompletion(
            deployment_name="gpt-5",
            endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            service_id="azure"
        )
        kernel.add_service(service)
        kernel.add_plugin(TimePlugin(), plugin_name="TimePlugin")

        history = ChatHistory()
        history.add_user_message("What time is it right now?")
        
        # FarmAgent exactly does this:
        settings = OpenAIPromptExecutionSettings()
        # FarmAgent uses auto tool calling
        settings.tool_choice = "auto"
        settings.function_choice_behavior = "auto"

        print("Calling get_streaming_chat_message_content with tools enabled...")
        response_stream = service.get_streaming_chat_message_content(
            chat_history=history, 
            settings=settings,
            kernel=kernel
        )
        
        full_content = ""
        async for chunk in response_stream:
            if chunk.content:
                full_content += chunk.content
        print("Success! Streamed content:", full_content)
    except Exception as e:
        print("Crash Traceback:")
        traceback.print_exc()

asyncio.run(test())