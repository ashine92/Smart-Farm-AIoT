from openai import AsyncAzureOpenAI
import os
import asyncio
from dotenv import load_dotenv
import time

load_dotenv(os.path.abspath('.env'))

endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
api_key = os.getenv("AZURE_OPENAI_API_KEY")
deployment_name = "gpt-5"

async def test():
    try:
        client = AsyncAzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version="2024-12-01-preview"
        )

        print("Starting stream request...")
        start_time = time.time()
        
        response = await client.chat.completions.create(
            model=deployment_name,
            messages=[{"role": "user", "content": "What is the capital of France?"}],
            stream=True
        )
        
        chunk_count = 0
        async for chunk in response:
            chunk_time = time.time() - start_time
            if chunk.choices and len(chunk.choices) > 0:
                print(f"Chunk {chunk_count} arrived at {chunk_time:.2f}s: {chunk.choices[0].delta.content}")
            else:
                print(f"Chunk {chunk_count} arrived at {chunk_time:.2f}s: No choices (possibly reasoning token?)")
            chunk_count += 1
            
    except Exception as e:
        print(f"Error: {e}")

asyncio.run(test())