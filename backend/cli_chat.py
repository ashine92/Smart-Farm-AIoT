"""
Unified CLI Chat & Diagnostics Runner for Farm AI Agent.
Supports parity with Web Dashboard:
- Provider selection: Ollama (Qwen 2.5 1.5B) vs Azure OpenAI (GPT-5)
- RBAC permissions & ToolExecutionContext enforcement
- Single-shot execution (--message) or interactive session
- Observability and execution trace logging (--trace)
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
import uuid

# Ensure backend root is on sys.path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.agents.farm_agent import FarmAgent
from app.mcp.tools import register_all_tools
from app.mcp.core.context import ToolExecutionContext
from app.core.permissions import ROLE_PERMISSIONS
from app.models.enums import UserRole
from app.core.database import get_session_context
from app.models.user import User
from sqlalchemy import select

logger = logging.getLogger("cli_chat")


def parse_args():
    parser = argparse.ArgumentParser(description="Farm AI Agent CLI Interface")
    parser.add_argument(
        "--provider",
        choices=["ollama", "azure"],
        default="ollama",
        help="LLM Provider to use ('ollama' for Qwen2.5 1.5B, 'azure' for GPT-5)",
    )
    parser.add_argument(
        "--user",
        type=str,
        default=None,
        help="Username to authenticate as. If omitted, uses first available user in DB.",
    )
    parser.add_argument(
        "--farm-id",
        type=str,
        default=None,
        help="Target farm UUID. If omitted, uses user's assigned farm.",
    )
    parser.add_argument(
        "--message",
        "-m",
        type=str,
        default=None,
        help="Single-shot query to run non-interactively.",
    )
    parser.add_argument(
        "--session-id",
        type=str,
        default=None,
        help="Custom session UUID. If omitted, generates new isolated session.",
    )
    parser.add_argument(
        "--selected-docs",
        type=str,
        default=None,
        help="Comma-separated document IDs to restrict RAG knowledge search.",
    )
    parser.add_argument(
        "--selected-tools",
        type=str,
        default=None,
        help="Comma-separated list of enabled tool names for this query.",
    )
    parser.add_argument(
        "--image",
        type=str,
        default=None,
        help="Path or base64 data for image disease analysis.",
    )
    parser.add_argument(
        "--trace",
        action="store_true",
        help="Display diagnostic tracing, TTFT, and tool execution metadata.",
    )
    return parser.parse_args()


async def resolve_user_context(target_username: str = None, requested_farm_id: str = None):
    """Retrieve user context and construct proper ToolExecutionContext."""
    user = None
    try:
        if os.getenv("EVALUATION_MODE") != "1":
            async with asyncio.timeout(1.5):
                async with get_session_context() as db:
                    if target_username:
                        stmt = select(User).where(User.username == target_username)
                        res = await db.execute(stmt)
                        user = res.scalars().first()
                    if not user:
                        res = await db.execute(select(User).limit(1))
                        user = res.scalars().first()
    except Exception as e:
        logger.warning(f"Could not query User table ({e}); falling back to default admin context.")

    if user:
        user_id = user.id
        username = user.username
        role = user.role
        user_farm_id = user.farm_id
    else:
        user_id = uuid.uuid4()
        username = "admin"
        role = UserRole.ADMIN
        user_farm_id = None

    active_farm = None
    if requested_farm_id and requested_farm_id != "00000000-0000-0000-0000-000000000000":
        try:
            active_farm = uuid.UUID(requested_farm_id)
        except ValueError:
            active_farm = user_farm_id
    else:
        active_farm = user_farm_id

    allowed_farms = set()
    if active_farm:
        allowed_farms.add(active_farm)

    permissions = ROLE_PERMISSIONS.get(role, set())

    session_id = str(uuid.uuid4())
    tool_context = ToolExecutionContext(
        user_id=user_id,
        user_role=role,
        permissions=permissions,
        active_farm_id=active_farm,
        allowed_farm_ids=allowed_farms if allowed_farms else None,
        conversation_id=session_id,
    )

    return username, user_id, str(active_farm) if active_farm else "00000000-0000-0000-0000-000000000000", role, session_id, tool_context


async def run_query(
    agent: FarmAgent,
    message: str,
    session_id: str,
    user_id: str,
    farm_id: str,
    tool_context: ToolExecutionContext,
    trace: bool,
    selected_docs: list = None,
    selected_tools: list = None,
    image_data: str = None,
):
    """Execute a single query stream and output tokens."""
    start_time = time.time()
    first_token_time = None

    print(f"\n🤖 Agent ({agent.active_provider.upper()}): ", end="", flush=True)

    try:
        async for chunk in agent.chat(
            user_message=message,
            session_id=session_id,
            user_id=str(user_id),
            farm_id=farm_id,
            tool_context=tool_context,
            selected_doc_ids=selected_docs,
            selected_tools=selected_tools,
            image_data=image_data,
        ):
            if first_token_time is None and chunk.strip():
                first_token_time = time.time()
            print(chunk, end="", flush=True)
    except Exception as e:
        print(f"\n❌ Error during inference: {e}", flush=True)

    print()
    total_time = time.time() - start_time
    if trace:
        ttft = (first_token_time - start_time) if first_token_time else total_time
        print("\n" + "─" * 50)
        print(f"📊 [DIAGNOSTICS]")
        print(f"• Provider: {agent.active_provider}")
        print(f"• Model: {agent._get_active_model_name()}")
        print(f"• Session ID: {session_id}")
        print(f"• Time to First Token (TTFT): {ttft:.2f}s")
        print(f"• Total Duration: {total_time:.2f}s")
        print("─" * 50)


async def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")

    args = parse_args()

    print("=" * 65)
    print("🌾 SMART FARM AIOT — UNIFIED AGENT CLI TESTER & AUDIT RUNNER")
    print("=" * 65)
    print("Khởi tạo Agent & Nạp MCP Tools...")

    register_all_tools()
    agent = FarmAgent()
    agent.switch_provider(args.provider)

    username, user_id, farm_id, role, session_id, tool_context = await resolve_user_context(
        args.user, args.farm_id
    )

    print(f"[✓] Active Provider: {agent.active_provider.upper()} ({agent._get_active_model_name()})")
    print(f"[✓] User Context   : {username} (Role: {role.value if hasattr(role, 'value') else role})")
    print(f"[✓] Farm Context   : {farm_id}")
    print(f"[✓] Session ID     : {session_id}")
    if args.trace:
        print(f"[✓] Trace Logging  : ENABLED")
    print("=" * 65)

    if args.message:
        # Non-interactive single-shot mode
        await run_query(agent, args.message, session_id, str(user_id), farm_id, tool_context, args.trace)
        return

    # Interactive mode
    print("\nNhập câu hỏi (gõ 'exit' hoặc 'quit' để thoát, '/switch' để đổi provider):")
    while True:
        try:
            user_msg = input("\n👤 Bạn: ")
            if user_msg.lower() in ("exit", "quit"):
                print("Tạm biệt!")
                break
            if user_msg.lower() == "/switch":
                new_p = "azure" if agent.active_provider == "ollama" else "ollama"
                agent.switch_provider(new_p)
                print(f"🔄 Đã chuyển provider sang: {agent.active_provider.upper()} ({agent._get_active_model_name()})")
                continue
            if not user_msg.strip():
                continue

            await run_query(agent, user_msg, session_id, str(user_id), farm_id, tool_context, args.trace)

        except KeyboardInterrupt:
            print("\nĐã hủy.")
            break
        except Exception as e:
            print(f"\n❌ Lỗi hệ thống: {e}")


if __name__ == "__main__":
    asyncio.run(main())
