import asyncio
import os
import traceback
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, AzureChatPromptExecutionSettings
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
        
        # Temperature MUST be 1 for reasoning models
        settings = AzureChatPromptExecutionSettings(temperature=1.0)

        print("Calling get_streaming_chat_message_content with temperature=1.0...")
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