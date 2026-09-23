from openai import OpenAI
import os
import asyncio

# The user provided token_provider, but we are running headless, so DefaultAzureCredential might fail 
# if there is no logged in identity. However, we have an API key. 
# Let's try their exact code first, but maybe with AzureKeyCredential or just pass the key if it fails.
# Actually, the user says "Call this model:", so let's run their exact code but handle identity.
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

endpoint = "https://ai-agents-datn.services.ai.azure.com/openai/v1"
deployment_name = "gpt-5"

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

    print(f"answer: {response.output[0]}")
except Exception as e:
    print(f"Error: {e}")