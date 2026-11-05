"""
Independent Verification Environment & Port Auditor.
Tests connectivity to Ollama, PostgreSQL, Redis, Qdrant, ThingsBoard, and checks packages and configuration.
"""
import os
import sys
import socket
from pathlib import Path

def check_port(host, port, timeout=0.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((host, port))
        s.close()
        return True, "OPEN"
    except socket.timeout:
        return False, "TIMED_OUT"
    except ConnectionRefusedError:
        return False, "CONNECTION_REFUSED"
    except Exception as e:
        return False, str(e)

print("=== 1. SERVICE CONNECTIVITY ===")
services = [
    ("Ollama (Local LLM)", "127.0.0.1", 11434),
    ("PostgreSQL (Database)", "127.0.0.1", 5432),
    ("Redis (Cache/PubSub)", "127.0.0.1", 6379),
    ("Qdrant (Vector DB)", "127.0.0.1", 6333),
    ("ThingsBoard (IoT Platform)", "127.0.0.1", 8080),
]
for name, host, port in services:
    ok, msg = check_port(host, port)
    print(f"[{'ONLINE' if ok else 'OFFLINE'}] {name} on {host}:{port} -> {msg}")

print("\n=== 2. PYTHON ENVIRONMENT & PACKAGES ===")
print("Python Executable:", sys.executable)
print("Python Version:", sys.version)

pkgs = [
    "semantic_kernel", "openai", "httpx", "fastapi", "pydantic",
    "pytest", "anyio", "sqlalchemy", "psycopg2", "asyncpg", "qdrant_client"
]
for p in pkgs:
    try:
        mod = __import__(p)
        ver = getattr(mod, "__version__", "installed")
        print(f"  - {p}: {ver}")
    except ImportError:
        print(f"  - {p}: NOT INSTALLED")

print("\n=== 3. CONFIGURATION & SECRETS AUDIT ===")
env_path = Path("backend/.env")
print("backend/.env exists:", env_path.exists())
if env_path.exists():
    content = env_path.read_text(encoding="utf-8", errors="ignore")
    lines = content.splitlines()
    detected_keys = []
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            has_val = len(v) > 0 and v != '""' and v != "''"
            detected_keys.append((k, has_val, len(v)))
    
    print(f"Total configuration keys detected: {len(detected_keys)}")
    for k, has_val, v_len in detected_keys:
        # Mask value, show presence and length only
        print(f"  - {k}: {'CONFIGURED' if has_val else 'EMPTY'} (len={v_len})")

