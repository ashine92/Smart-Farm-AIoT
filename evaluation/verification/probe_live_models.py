import sys
import asyncio
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "backend"))

from app.core.config import settings

print(f"Azure Endpoint: {settings.azure_openai_endpoint}")
print(f"Azure Model: {settings.azure_openai_model}")
print(f"Azure API Version: {settings.azure_openai_api_version}")
key_preview = f"***{settings.azure_openai_api_key[-4:]}" if settings.azure_openai_api_key else "NONE"
print(f"Azure Key: {key_preview}")
print(f"Ollama Host: {settings.ollama_host}")
print(f"Ollama Model: {settings.ollama_model}")

async def test_qwen_live():
    print("\n--- Testing Qwen Live via Ollama ---")
    import urllib.request
    import json
    req_body = json.dumps({
        "model": settings.ollama_model,
        "prompt": "Xin chào! Bạn là ai?",
        "stream": False
    }).encode("utf-8")
    req = urllib.request.Request(f"{settings.ollama_host}/api/generate", data=req_body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            print(f"Qwen response success! Response: {data.get('response')[:120]}...")
            print(f"Tokens eval_count: {data.get('eval_count')}, eval_duration: {data.get('eval_duration')}")
    except Exception as e:
        print(f"Qwen call failed: {e}")

async def test_azure_live():
    print("\n--- Testing Azure OpenAI Live ---")
    if not settings.azure_openai_api_key or not settings.azure_openai_endpoint:
        print("No Azure API key or endpoint set.")
        return
    import urllib.request
    import json
    url = f"{settings.azure_openai_endpoint.rstrip('/')}/openai/deployments/{settings.azure_openai_model}/chat/completions?api-version={settings.azure_openai_api_version}"
    headers = {
        "Content-Type": "application/json",
        "api-key": settings.azure_openai_api_key
    }
    body = json.dumps({
        "messages": [{"role": "user", "content": "Xin chao, hay tra loi ngan gon trong 1 cau."}],
        "max_tokens": 50
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())
            print(f"Azure response success! Content: {data['choices'][0]['message']['content']}")
            print(f"Usage: {data.get('usage')}")
    except Exception as e:
        print(f"Azure call failed: {e}")

async def test_postgres_live():
    print("\n--- Testing PostgreSQL 5432 Live ---")
    import psycopg2
    try:
        conn = psycopg2.connect(
            host=settings.postgres_host,
            port=settings.postgres_port,
            user=settings.postgres_user,
            password=settings.postgres_password,
            dbname=settings.postgres_db,
            connect_timeout=3
        )
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        res = cur.fetchone()
        print(f"PostgreSQL Connection Success! SELECT 1 -> {res}")
        conn.close()
    except Exception as e:
        print(f"PostgreSQL direct connection: {e}")

if __name__ == "__main__":
    asyncio.run(test_qwen_live())
    asyncio.run(test_azure_live())
    asyncio.run(test_postgres_live())
