import sys
import os
import uuid
import httpx

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.security import create_access_token

token = create_access_token({"sub": "c57c7f92-fee7-4185-86f1-dc8d47bf0186", "role": "ADMIN"})
headers = {"Authorization": f"Bearer {token}"}

# 1. Test GET existing session 412f5975-037f-47fd-af0c-07d7fe57c015
resp = httpx.get("http://localhost:8000/api/v1/chat/sessions/412f5975-037f-47fd-af0c-07d7fe57c015", headers=headers)
print("GET session 412f5975 status:", resp.status_code)
if resp.status_code == 200:
    data = resp.json()["data"]
    print("Session title:", data["title"])
    msgs = data["messages"]
    print("Total messages in session:", len(msgs))
    for i, m in enumerate(msgs[:3]):
        print(f"  [{i+1}] ({m['role']}): {m['content'][:70]}...")

# 2. Test sending a message to a new session
test_session_id = str(uuid.uuid4())
print("\nCreating new session and sending message...")
# Create session
create_resp = httpx.post(
    "http://localhost:8000/api/v1/chat/sessions",
    headers=headers,
    json={"title": "Kiểm tra lưu câu hỏi người dùng"}
)
print("Create session status:", create_resp.status_code)
if create_resp.status_code == 200:
    new_session_id = create_resp.json()["data"]["id"]
    print("New session id:", new_session_id)
    
    # Send message stream
    user_question = "Kiểm tra độ ẩm đất hiện tại ở lô A2"
    with httpx.stream(
        "POST",
        "http://localhost:8000/api/v1/chat/stream",
        headers=headers,
        json={
            "session_id": new_session_id,
            "message": user_question,
            "content": user_question
        },
        timeout=30.0
    ) as stream_resp:
        print("Stream status:", stream_resp.status_code)
        chunks = []
        for line in stream_resp.iter_lines():
            if line:
                chunks.append(line)
        print(f"Received {len(chunks)} SSE lines")

    # Now verify GET session returns BOTH user message and assistant message!
    get_resp = httpx.get(f"http://localhost:8000/api/v1/chat/sessions/{new_session_id}", headers=headers)
    print("GET new session status:", get_resp.status_code)
    if get_resp.status_code == 200:
        new_msgs = get_resp.json()["data"]["messages"]
        print(f"Total messages in new session: {len(new_msgs)}")
        for i, m in enumerate(new_msgs):
            print(f"  [{i+1}] ({m['role']}): {m['content'][:70]}...")
        
        has_user = any(m["role"] == "user" for m in new_msgs)
        has_assistant = any(m["role"] == "assistant" for m in new_msgs)
        if has_user and has_assistant:
            print("\n>>> SUCCESS: BOTH USER QUESTION AND ASSISTANT RESPONSE ARE PERSISTED! <<<")
        else:
            print(f"\n>>> FAILURE: has_user={has_user}, has_assistant={has_assistant} <<<")

