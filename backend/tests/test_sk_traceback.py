import asyncio
import os
import traceback
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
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
        
        print("Calling get_chat_message_content...")
        response = await service.get_chat_message_content(chat_history=history, settings=None)
        print("Success:", response.content)
    except Exception as e:
        print("Crash Traceback:")
        traceback.print_exc()

asyncio.run(test())