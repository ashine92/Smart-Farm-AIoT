"""
Real-Time Full-Duplex Voice Conversation WebSocket Endpoint.
Provides hands-free voice interaction with ultra-low latency (<800ms)
featuring Sentence-Boundary TTS Pipelining, Barge-in Interruption, and Voice IoT Control.
"""

import asyncio
import base64
import json
import logging
import re
import time
import uuid as uuid_mod
from typing import Optional, Dict, Any, List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_context
from app.agents.farm_agent import FarmAgent
from app.services.speech_provider import CITVoiceStudioProvider
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.core.action_confirmation import get_pending_action
from app.models.user import User
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/voice", tags=["Voice Stream"])
from app.api.v1.chat import agent


def clean_for_speech(text: str) -> str:
    """Strip markdown, citations, emojis, and system annotations for natural speech synthesis."""
    if not text:
        return ""
    # Strip comments and heartbeats
    text = re.sub(r'<!--[\s\S]*?-->', '', text)
    # Strip blocks and tags
    text = re.sub(r'```[\s\S]*?```', '', text)
    text = re.sub(r'`[^`]*`', '', text)
    text = re.sub(r'\[ACTION_REQUIRED\][\s\S]*?\[/ACTION_REQUIRED\]', '', text)
    text = re.sub(r'\[ACTION_REQUIRED\][^\n]*', '', text)
    text = re.sub(r'\[AGENT_TRACE\][\s\S]*?\[/AGENT_TRACE\]', '', text)
    text = re.sub(r'\[AGENT_CITATIONS\][\s\S]*?\[/AGENT_CITATIONS\]', '', text)
    text = re.sub(r'\[AGENT_SANITIZED_CONTENT\][\s\S]*?\[/AGENT_SANITIZED_CONTENT\]', '', text)
    text = re.sub(r'\[AGENT_EXEC_CONTEXT\][\s\S]*?\[/AGENT_EXEC_CONTEXT\]', '', text)
    text = re.sub(r'\[\^?\d+\]', '', text)  # citations like [1]
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)  # markdown links keep text
    # Strip agent status/timing traces like *(⏱️ TTFT: 15.1s | Chat)* or *(TTFT: ...)*
    text = re.sub(r'\*?\s*\([^)]*TTFT[^)]*\)\s*\*?', '', text, flags=re.IGNORECASE)
    text = re.sub(r'(?:⚙️|✅|🧠|⚠️|🛡️|⏹|⏱️)[^\n]*', '', text)
    # Strip markdown symbols
    text = re.sub(r'[\*\#\_~`>]', ' ', text)
    # Strip emojis
    text = re.sub(r'[\U00010000-\U0010ffff]', '', text)
    text = re.sub(r'[\u2600-\u26ff\u2700-\u27bf]', '', text)
    # Collapse spaces
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


def split_sentences(text: str) -> List[str]:
    """Split text on sentence terminators while preserving readable chunks."""
    # Split on period, exclamation, question mark, or newlines
    raw_parts = re.split(r'([.!?\n]+)', text)
    sentences = []
    current = ""
    for part in raw_parts:
        current += part
        if re.search(r'[.!?\n]', part):
            cleaned = clean_for_speech(current)
            if cleaned:
                sentences.append(cleaned)
            current = ""
    cleaned = clean_for_speech(current)
    if cleaned:
        sentences.append(cleaned)
    return sentences


@router.websocket("/ws")
@router.websocket("/conversation")
async def voice_conversation_ws(
    websocket: WebSocket,
):
    """
    Full-Duplex Real-Time Voice Conversation WebSocket endpoint.
    Handles user speech streaming, conversational LLM responses,
    instant sentence-boundary TTS streaming, and barge-in interruption.
    """
    await websocket.accept()

    # Authenticate via query param token using a short-lived DB session
    user: Optional[User] = None
    user_id_str = None
    user_role = UserRole.FARMER
    default_farm_id = None
    allowed_farms = set()

    token = websocket.query_params.get("token")
    if token:
        try:
            from app.core.security import decode_token
            from app.repositories.user_repository import UserRepository
            payload = decode_token(token)
            uid = payload.get("sub")
            if uid:
                async with get_session_context() as db:
                    user_repo = UserRepository(db)
                    user = await user_repo.get_by_id(uid)
                    if user:
                        user_id_str = str(user.id)
                        user_role = user.role
                        default_farm_id = str(user.farm_id) if user.farm_id else None
                        if user.role == UserRole.ADMIN:
                            from app.models.farm import Farm
                            from sqlalchemy import select
                            result = await db.execute(select(Farm.id))
                            allowed_farms = set(result.scalars().all())
                        elif user.role == UserRole.FARM_MANAGER:
                            from app.repositories.farm_assignment_repository import FarmAssignmentRepository
                            repo = FarmAssignmentRepository(db)
                            allowed_farms = set(await repo.get_assigned_farm_ids(user.id))
                        elif user.role == UserRole.FARMER and user.farm_id:
                            allowed_farms.add(user.farm_id)
        except Exception as auth_err:
            logger.warning(f"[VoiceWS] Auth check error (proceeding as guest): {auth_err}")

    # Fallback to first active user if guest to satisfy PostgreSQL Foreign Key
    if not user_id_str:
        try:
            async with get_session_context() as db:
                from app.models.user import User as UserModel
                from sqlalchemy import select
                u_res = await db.execute(select(UserModel.id).filter(UserModel.is_active == True).limit(1))
                first_uid = u_res.scalar_one_or_none()
                if first_uid:
                    user_id_str = str(first_uid)
        except Exception:
            pass
    if not user_id_str:
        user_id_str = str(uuid_mod.uuid4())

    # Zero-Trust farm resolution: never escalate empty `allowed_farms` to all farms in DB
    if not default_farm_id or default_farm_id == "00000000-0000-0000-0000-000000000000":
        pref_uuid = uuid_mod.UUID("11497658-c7a1-43a8-a1f2-a973af70537a")
        if pref_uuid in allowed_farms:
            default_farm_id = str(pref_uuid)
        elif len(allowed_farms) == 1:
            default_farm_id = str(next(iter(allowed_farms)))

    # Session State
    session_id = str(uuid_mod.uuid4())
    active_farm_id = default_farm_id
    voice_id = "Minh Quân"  # Default Nano voice
    active_turn_task: Optional[asyncio.Task] = None
    pending_action: Optional[Dict[str, Any]] = None
    state = "IDLE"  # IDLE | LISTENING | THINKING | SPEAKING
    cit_provider = CITVoiceStudioProvider()

    async def send_json(data: Dict[str, Any]):
        try:
            await websocket.send_text(json.dumps(data, ensure_ascii=False))
        except Exception as e:
            logger.debug(f"[VoiceWS] Send JSON error: {e}")

    async def update_state(new_state: str):
        nonlocal state
        state = new_state
        await send_json({"type": "state_change", "state": new_state})

    async def cancel_active_turn():
        nonlocal active_turn_task
        if active_turn_task and not active_turn_task.done():
            logger.info(f"[VoiceWS] Cancelling active turn for session {session_id}")
            active_turn_task.cancel()
            agent.request_stop(session_id)
            try:
                await asyncio.wait_for(asyncio.shield(active_turn_task), timeout=0.3)
            except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                pass
            active_turn_task = None

    async def stream_sentence_tts(sentence: str, sentence_idx: int):
        """Streams audio chunks for a single sentence to the client in real-time."""
        clean_text = clean_for_speech(sentence)
        if not clean_text or len(clean_text) < 2:
            return

        logger.info(f"[VoiceWS] 🔊 Synthesizing sentence #{sentence_idx} ({len(clean_text)} chars): '{clean_text}' with voice '{voice_id}'")

        await send_json({
            "type": "audio_start",
            "sentence_index": sentence_idx,
            "text": clean_text,
        })

        chunk_count = 0
        try:
            # Stream directly from CIT Voice Studio (VieNeu-TTS Nano)
            async for chunk in cit_provider.stream_speech(text=clean_text, voice_id=voice_id):
                if chunk and len(chunk) > 0:
                    b64_audio = base64.b64encode(chunk).decode("ascii")
                    await send_json({
                        "type": "audio_chunk",
                        "sentence_index": sentence_idx,
                        "chunk": b64_audio,
                        "chunk_index": chunk_count,
                    })
                    chunk_count += 1
            logger.info(f"[VoiceWS] ✅ Sent {chunk_count} audio chunks for sentence #{sentence_idx}")
        except asyncio.CancelledError:
            logger.info(f"[VoiceWS] TTS streaming cancelled for sentence {sentence_idx}")
            raise
        except Exception as e:
            logger.error(f"[VoiceWS] TTS stream error for sentence {sentence_idx}: {e}")
            await send_json({
                "type": "audio_error",
                "sentence_index": sentence_idx,
                "error": str(e),
            })
        finally:
            await send_json({
                "type": "audio_end",
                "sentence_index": sentence_idx,
                "total_chunks": chunk_count,
            })

    async def execute_voice_turn(user_text: str):
        """Executes a conversational LLM turn with sentence-boundary TTS pipelining."""
        nonlocal pending_action
        try:
            t_turn_start = time.time()
            first_llm_chunk = True
            logger.info(f"[VoiceWS] 🚀 Executing voice turn for user: '{user_text}'")
            await update_state("THINKING")

            # In direct voice mode, pass user_text cleanly so routers and tool selectors match accurately
            clean_user_message = user_text.strip()
            await send_json({
                "type": "llm_start",
                "text": clean_user_message,
                "timestamp": t_turn_start,
            })

            from app.agents.execution_context import ExecutionContextBuilder

            execution_context = await ExecutionContextBuilder.build(
                user_id=user.id if user else uuid_mod.UUID(user_id_str),
                user_role=user_role.value if hasattr(user_role, "value") else str(user_role),
                session_id=session_id,
                user_message=clean_user_message,
                requested_farm_id=active_farm_id,
                allowed_farm_ids=allowed_farms,
                permissions=ROLE_PERMISSIONS.get(user_role, set()),
                username=getattr(user, "username", None) if user else None,
                full_name=getattr(user, "full_name", None) if user else None,
                input_modality="voice",
                voice_transcript=clean_user_message,
                stt_provider="cit_voice_studio",
            )
            tool_context = execution_context.to_tool_context()
            await send_json({
                "type": "execution_context",
                "execution_context": execution_context.to_public_ui_summary(),
            })

            full_reply = ""
            sentence_buffer = ""
            sentence_index = 0
            has_started_speaking = False

            async for chunk in agent.chat(
                user_message=clean_user_message,
                session_id=session_id,
                user_id=user_id_str,
                farm_id=(
                    str(execution_context.farm_context.active_farm_id)
                    if execution_context.farm_context.active_farm_id
                    else "00000000-0000-0000-0000-000000000000"
                ),
                tool_context=tool_context,
                execution_context=execution_context,
            ):
                if first_llm_chunk and chunk.strip():
                    first_llm_chunk = False
                    ttft = round(time.time() - t_turn_start, 2)
                    logger.info(f"[VoiceWS] ⚡ LLM First Token received in {ttft}s")
                    await send_json({
                        "type": "llm_first_token",
                        "ttft": ttft,
                    })

                from app.citations.manager import unpack_stream_chunk
                structured = unpack_stream_chunk(chunk)
                if structured.get('interaction'):
                    await send_json({'type':'chat_interaction', 'interaction':structured['interaction']})
                if structured.get('debug'):
                    await send_json({'type':'chat_debug', 'debug':structured['debug']})
                chunk = structured.get('content', '')
                # Filter out internal agent status/timing/trace chunks from voice stream buffer
                chunk = re.sub(r'\*?\s*\([^)]*TTFT[^)]*\)\s*\*?', '', chunk, flags=re.IGNORECASE)
                chunk = re.sub(r'\[AGENT_TRACE\][\s\S]*?\[/AGENT_TRACE\]', '', chunk)
                chunk = re.sub(r'\[AGENT_CITATIONS\][\s\S]*?\[/AGENT_CITATIONS\]', '', chunk)
                chunk = re.sub(r'\[AGENT_SANITIZED_CONTENT\][\s\S]*?\[/AGENT_SANITIZED_CONTENT\]', '', chunk)
                chunk = re.sub(r'\[AGENT_EXEC_CONTEXT\][\s\S]*?\[/AGENT_EXEC_CONTEXT\]', '', chunk)
                chunk = re.sub(r'\[TELEMETRY_SELECTOR\][\s\S]*?\[/TELEMETRY_SELECTOR\]', '', chunk)
                chunk = re.sub(r'(?:⚙️|✅|🧠|⏹|⏱️)[^\n]*\n?', '', chunk)
                if not chunk or not chunk.strip():
                    continue

                full_reply += chunk
                sentence_buffer += chunk

                # Check for Action Confirmation request
                if "[ACTION_REQUIRED]" in chunk or "[ACTION_REQUIRED]" in full_reply:
                    match = re.search(r'\[ACTION_REQUIRED\]\s*(\{.*?\})\s*(?:\[/ACTION_REQUIRED\])?', full_reply, re.DOTALL)
                    if match:
                        try:
                            action_payload = json.loads(match.group(1))
                            pending_action = action_payload
                            action_id = action_payload.get("action_id") or action_payload.get("id")
                            desc = action_payload.get("description") or action_payload.get("task") or "Thao tác trên thiết bị"

                            voice_prompt = f"Hệ thống cần bạn xác nhận: {desc}. Bạn có đồng ý thực hiện không?"
                            
                            await send_json({
                                "type": "action_required",
                                "action_id": action_id,
                                "description": desc,
                                "payload": action_payload,
                                "voice_prompt": voice_prompt,
                            })

                            if not has_started_speaking:
                                await update_state("SPEAKING")
                                has_started_speaking = True

                            await send_json({
                                "type": "transcript",
                                "role": "assistant",
                                "text": voice_prompt,
                                "is_final": True,
                            })
                            await stream_sentence_tts(voice_prompt, sentence_index)
                            sentence_index += 1
                            break
                        except Exception as parse_err:
                            logger.warning(f"[VoiceWS] Failed to parse action payload: {parse_err}")

                # Sentence-Boundary Detection (avoid splitting on decimal points like 23.5%)
                words = sentence_buffer.split()
                has_terminator = bool(re.search(r'(?:(?<!\d)\.(?!\d)|[!?;\n])', sentence_buffer))
                has_comma_pause = (',' in sentence_buffer and len(words) >= 10)

                if has_terminator or has_comma_pause:
                    parts = re.split(r'((?:(?<!\d)\.(?!\d)|[!?;\n,])+)', sentence_buffer, maxsplit=1)
                    if len(parts) >= 2:
                        ready_sentence = parts[0] + parts[1]
                        sentence_buffer = parts[2] if len(parts) > 2 else ""

                        clean_sent = clean_for_speech(ready_sentence)
                        if clean_sent and len(clean_sent) >= 3:
                            if not has_started_speaking:
                                await update_state("SPEAKING")
                                has_started_speaking = True

                            await send_json({
                                "type": "transcript",
                                "role": "assistant",
                                "text": clean_sent,
                                "is_final": False,
                                "sentence_index": sentence_index,
                            })

                            await stream_sentence_tts(clean_sent, sentence_index)
                            sentence_index += 1

            # Flush remaining buffer
            clean_remaining = clean_for_speech(sentence_buffer)
            if clean_remaining and len(clean_remaining) >= 2:
                if not has_started_speaking:
                    await update_state("SPEAKING")
                    has_started_speaking = True

                await send_json({
                    "type": "transcript",
                    "role": "assistant",
                    "text": clean_remaining,
                    "is_final": True,
                    "sentence_index": sentence_index,
                })
                await stream_sentence_tts(clean_remaining, sentence_index)
                sentence_index += 1

            await send_json({
                "type": "turn_complete",
                "full_text": clean_for_speech(full_reply),
            })
            await update_state("LISTENING")

        except asyncio.CancelledError:
            logger.info(f"[VoiceWS] Turn cancelled for session {session_id}")
            await send_json({"type": "interrupted"})
            await update_state("LISTENING")
        except Exception as e:
            logger.error(f"[VoiceWS] Error in voice turn: {e}", exc_info=True)
            await send_json({"type": "error", "message": f"Lỗi xử lý giọng nói: {str(e)}"})
            await update_state("LISTENING")

    # Send initial greeting & session ready
    await send_json({
        "type": "session_started",
        "session_id": session_id,
        "user_id": user_id_str,
        "default_voice": voice_id,
        "state": state,
    })
    await update_state("LISTENING")

    try:
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except json.JSONDecodeError:
                continue

            msg_type = msg.get("type")

            # 1. Heartbeat Ping
            if msg_type == "ping":
                await send_json({"type": "pong", "timestamp": time.time()})
                continue

            # 2. Config update (voice_id, farm_id)
            if msg_type == "config":
                if "voice_id" in msg:
                    voice_id = msg["voice_id"]
                if "farm_id" in msg:
                    active_farm_id = msg["farm_id"]
                await send_json({"type": "config_updated", "voice_id": voice_id, "farm_id": active_farm_id})
                continue

            # 3. User Speech Start (VAD triggered)
            if msg_type == "user_speech_start":
                # Do NOT cancel active turn on raw mic noise / speaker echo (`user_speech_start`).
                # Explicit barge-in is handled by `msg_type == "interrupt"` or a new committed `user_transcript`.
                continue

            # 4. Immediate Interrupt (Client Barge-in event)
            if msg_type == "interrupt":
                logger.info("[VoiceWS] Explicit interrupt signal received from client")
                await cancel_active_turn()
                await update_state("LISTENING")
                await send_json({"type": "interrupted"})
                continue

            # 5. Confirm or Reject Action (Voice or Button)
            if msg_type == "confirm_action":
                action_id = msg.get("action_id")
                confirmed = msg.get("confirmed", True)
                reason = msg.get("reason", "Xác nhận qua chế độ giọng nói")

                if action_id:
                    ctx = ToolExecutionContext(
                        user_id=user.id if user else uuid_mod.uuid4(),
                        user_role=user_role,
                        permissions=ROLE_PERMISSIONS.get(user_role, set()),
                        active_farm_id=uuid_mod.UUID(active_farm_id) if active_farm_id and active_farm_id != "00000000-0000-0000-0000-000000000000" else None,
                        allowed_farm_ids=allowed_farms if allowed_farms else None,
                        conversation_id=session_id,
                    )
                    token_ctx = current_tool_context.set(ctx)
                    try:
                        action_type = "confirm" if confirmed else "reject"
                        res = await tool_registry.confirm_and_execute(action_id, action_type, reason=reason)
                        pending_action = None

                        reply_text = "Dạ, em đã thực hiện xong lệnh điều khiển thiết bị." if confirmed else "Dạ, em đã hủy thao tác theo yêu cầu của bạn."
                        await send_json({
                            "type": "action_executed",
                            "action_id": action_id,
                            "confirmed": confirmed,
                            "result": res.model_dump() if hasattr(res, "model_dump") else str(res),
                            "reply_text": reply_text,
                        })

                        # Speak confirmation result
                        await cancel_active_turn()
                        await update_state("SPEAKING")
                        await stream_sentence_tts(reply_text, 0)
                        await update_state("LISTENING")
                    except Exception as err:
                        logger.error(f"[VoiceWS] Action execution error: {err}")
                        await send_json({"type": "error", "message": f"Không thể thực thi lệnh: {err}"})
                        await update_state("LISTENING")
                    finally:
                        current_tool_context.reset(token_ctx)
                continue

            # 6. User Final Transcript (from Client VAD / STT)
            if msg_type == "user_transcript":
                user_text = (msg.get("text") or "").strip()
                is_final = msg.get("is_final", True)

                logger.info(f"[VoiceWS] 🎤 user_transcript: is_final={is_final}, text='{user_text}'")

                # Send live transcript echo to client
                await send_json({
                    "type": "transcript",
                    "role": "user",
                    "text": user_text,
                    "is_final": is_final,
                })

                if not is_final or not user_text:
                    continue

                # Check if there is an active pending action awaiting confirmation
                if pending_action:
                    lowered = user_text.lower()
                    is_affirmative = any(kw in lowered for kw in ["đồng ý", "bật đi", "tắt đi", "xác nhận", "ok", "yes", "làm đi", "chấp nhận", "thực hiện", "được", "chuẩn"])
                    is_negative = any(kw in lowered for kw in ["hủy", "thôi", "đừng", "không", "từ chối", "bỏ qua", "không đồng ý", "no"])

                    if is_affirmative:
                        act_id = pending_action.get("action_id") or pending_action.get("id")
                        ctx = ToolExecutionContext(
                            user_id=user.id if user else uuid_mod.uuid4(),
                            user_role=user_role,
                            permissions=ROLE_PERMISSIONS.get(user_role, set()),
                            active_farm_id=uuid_mod.UUID(active_farm_id) if active_farm_id and active_farm_id != "00000000-0000-0000-0000-000000000000" else None,
                            allowed_farm_ids=allowed_farms if allowed_farms else None,
                            conversation_id=session_id,
                        )
                        token_ctx = current_tool_context.set(ctx)
                        try:
                            res = await tool_registry.confirm_and_execute(act_id, "confirm", reason="Xác nhận bằng giọng nói")
                            pending_action = None
                            reply_text = "Dạ, em đã thực hiện xong lệnh điều khiển thiết bị."
                            await send_json({
                                "type": "action_executed",
                                "action_id": act_id,
                                "confirmed": True,
                                "reply_text": reply_text,
                            })
                            await cancel_active_turn()
                            await update_state("SPEAKING")
                            await stream_sentence_tts(reply_text, 0)
                            await update_state("LISTENING")
                            continue
                        finally:
                            current_tool_context.reset(token_ctx)

                    elif is_negative:
                        act_id = pending_action.get("action_id") or pending_action.get("id")
                        ctx = ToolExecutionContext(
                            user_id=user.id if user else uuid_mod.uuid4(),
                            user_role=user_role,
                            permissions=set(),
                            active_farm_id=None,
                            allowed_farm_ids=[],
                            conversation_id=session_id,
                        )
                        token_ctx = current_tool_context.set(ctx)
                        try:
                            await tool_registry.confirm_and_execute(act_id, "reject", reason="Người dùng từ chối qua giọng nói")
                            pending_action = None
                            reply_text = "Dạ, em đã hủy thao tác."
                            await send_json({
                                "type": "action_executed",
                                "action_id": act_id,
                                "confirmed": False,
                                "reply_text": reply_text,
                            })
                            await cancel_active_turn()
                            await update_state("SPEAKING")
                            await stream_sentence_tts(reply_text, 0)
                            await update_state("LISTENING")
                            continue
                        finally:
                            current_tool_context.reset(token_ctx)

                # Launch conversational LLM turn
                await cancel_active_turn()
                active_turn_task = asyncio.create_task(execute_voice_turn(user_text))

    except WebSocketDisconnect:
        logger.info(f"[VoiceWS] Client disconnected from session {session_id}")
        await cancel_active_turn()
    except Exception as e:
        logger.error(f"[VoiceWS] Unexpected WebSocket error: {e}", exc_info=True)
        await cancel_active_turn()
