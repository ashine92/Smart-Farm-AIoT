import sys
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))
from app.core.config import settings
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.open_ai import AzureChatCompletion, OpenAIChatPromptExecutionSettings
from semantic_kernel.contents import ChatHistory

async def test_sk_azure():
    kernel = Kernel()
    service = AzureChatCompletion(
        deployment_name=settings.azure_openai_model,
        endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
        service_id="azure"
    )
    kernel.add_service(service)
    chat_history = ChatHistory()
    chat_history.add_user_message("Xin chao, hay tra loi ngan gon trong 1 cau tieng Viet.")
    
    exec_settings = OpenAIChatPromptExecutionSettings(
        temperature=1.0,
        max_completion_tokens=500
    )
    try:
        response = await service.get_chat_message_content(
            chat_history=chat_history,
            settings=exec_settings,
            kernel=kernel
        )
        print("Semantic Kernel Azure Response Success:")
        print(response.content)
    except Exception as e:
        print("Semantic Kernel Azure Error:", e)

if __name__ == "__main__":
    asyncio.run(test_sk_azure())

