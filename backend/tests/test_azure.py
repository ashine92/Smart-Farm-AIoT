import asyncio
import os
import sys
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion
from semantic_kernel.contents.chat_history import ChatHistory
from dotenv import load_dotenv

load_dotenv(os.path.abspath('.env'))

async def test_azure():
    azure_model = os.getenv("AZURE_OPENAI_MODEL")
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    azure_key = os.getenv("AZURE_OPENAI_API_KEY")
    azure_version = os.getenv("AZURE_OPENAI_API_VERSION")
    
    print(f"Testing Azure OpenAI with Model: {azure_model}, Endpoint: {azure_endpoint}")
    try:
        service = AzureChatCompletion(
            deployment_name=azure_model,
            endpoint=azure_endpoint,
            api_key=azure_key,
            api_version=azure_version,
            service_id="azure"
        )
        history = ChatHistory()
        history.add_user_message("Hello")
        
        # Test a simple chat
        response = await service.get_chat_message_content(chat_history=history, settings=None)
        print("Success! Response:")
        print(response.content)
    except Exception as e:
        print("Error occurred:")
        print(e)

asyncio.run(test_azure())