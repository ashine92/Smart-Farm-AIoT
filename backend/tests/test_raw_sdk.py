from openai import OpenAI
import os
import asyncio
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv

load_dotenv(os.path.abspath('.env'))

endpoint = "https://ai-agents-datn.services.ai.azure.com/openai/v1"
deployment_name = "gpt-5"

print(f"Testing Azure OpenAI SDK directly on {endpoint} with {deployment_name}")

try:
    token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://ai.azure.com/.default")
    client = OpenAI(
        base_url=endpoint,
        api_key=token_provider
    )

    response = client.responses.create(
        model=deployment_name,
        input="What is the capital of France?",
    )
    
    print("\n--- Testing output_text ---")
    if hasattr(response, 'output_text'):
        print(f"output_text: {response.output_text}")
    else:
        print("response does not have 'output_text' attribute")

    print("\n--- Enumerating response.output ---")
    if hasattr(response, 'output'):
        for i, item in enumerate(response.output):
            print(f"Item {i}: Type={type(item)}")
            print(f"Item {i} getattr type: {getattr(item, 'type', None)}")
            if getattr(item, 'type', None) == 'message':
                print(f"Message content: {getattr(item, 'content', 'None')}")
    else:
        print("response does not have 'output' attribute")

except Exception as e:
    print(f"Error: {e}")