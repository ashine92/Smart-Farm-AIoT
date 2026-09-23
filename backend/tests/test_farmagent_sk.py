import asyncio
import os
import traceback
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.open_ai_prompt_execution_settings import OpenAIPromptExecutionSettings
from semantic_kernel.contents.chat_history import ChatHistory
from dotenv import load_dotenv

load_dotenv(os.path.abspath('.env'))

async def test():
    try:
        service = AzureChatCompletion(
            deployment_name="gpt-5",
            endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
            api_key=os.getenv("AZURE_OPENAI_API_KEY"),
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            service_id="azure"
        )
        history = ChatHistory()
        history.add_user_message("What is the capital of France?")
        
        # FarmAgent exactly does this:
        settings = OpenAIPromptExecutionSettings()

        print("Calling get_streaming_chat_message_content with FarmAgent settings...")
        response_stream = service.get_streaming_chat_message_content(chat_history=history, settings=settings)
        
        full_content = ""
        async for chunk in response_stream:
            if chunk.content:
                full_content += chunk.content
        print("Success! Streamed content:", full_content)
    except Exception as e:
        print("Crash Traceback:")
        traceback.print_exc()

asyncio.run(test())