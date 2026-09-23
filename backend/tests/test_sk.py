import asyncio
from semantic_kernel.connectors.ai.open_ai.prompt_execution_settings.open_ai_prompt_execution_settings import OpenAIPromptExecutionSettings
from semantic_kernel.connectors.ai.open_ai.services.azure_chat_completion import AzureChatCompletion
from semantic_kernel.contents.chat_history import ChatHistory
import os
from dotenv import load_dotenv

load_dotenv(os.path.abspath('.env'))

async def main():
    service = AzureChatCompletion(
        deployment_name="gpt-5",
        endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
        api_key=os.getenv("AZURE_OPENAI_API_KEY"),
        api_version="2024-12-01-preview"
    )
    history = ChatHistory()
    history.add_user_message("What is the capital of France?")
    
    settings = OpenAIPromptExecutionSettings(temperature=1.0)
    
    print("Sending request...")
    try:
        response = service.get_streaming_chat_message_content(
            chat_history=history,
            settings=settings
        )
        async for chunk in response:
            print(f"Got chunk: {chunk.content}")
    except Exception as e:
        print(f"Error occurred: {e}")

asyncio.run(main())