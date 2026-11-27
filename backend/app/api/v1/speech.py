"""
Speech API Router (STT & Real-Time Streaming TTS Management - CIT Voice Studio 1.0.6 Compatible).
"""

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from typing import Optional, Dict, Any, List

from app.core.config import get_settings
from app.services.speech_provider import get_speech_provider, CITVoiceStudioProvider

router = APIRouter(prefix="/speech", tags=["speech"])


class StreamSpeechRequest(BaseModel):
    text: str
    voice_id: Optional[str] = None
    language: Optional[str] = None


class SynthesizeRequest(BaseModel):
    text: str
    locale: str = "vi-VN"
    voice_name: Optional[str] = None
    voice_id: Optional[str] = None
    speed: Optional[float] = 1.0
    temperature: Optional[float] = 0.8
    silence_duration: Optional[float] = 0.2
    format: Optional[str] = "wav"
    use_pronunciation_dict: Optional[bool] = True
    seed: Optional[int] = None
    language: Optional[str] = None
    provider: Optional[str] = None


class ConversationTurnItem(BaseModel):
    speaker: Optional[str] = "Speaker"
    text: str
    voice_id: Optional[str] = None


class ConversationRequest(BaseModel):
    turns: Optional[List[ConversationTurnItem]] = None
    script: Optional[str] = None
    speaker_mapping: Optional[Dict[str, str]] = None
    silence_duration: Optional[float] = 0.4
    speed: Optional[float] = 1.0
    temperature: Optional[float] = 0.8
    format: Optional[str] = "wav"
    seed: Optional[int] = None
    language: Optional[str] = None


@router.get("/health")
async def get_speech_health():
    """4.1. Kiểm tra trạng thái máy chủ CIT Voice Studio."""
    cit_provider = CITVoiceStudioProvider()
    return await cit_provider.get_health()


@router.get("/voices")
async def get_speech_voices():
    """4.2. Lấy danh sách toàn bộ các giọng đọc từ CIT Voice Studio."""
    cit_provider = CITVoiceStudioProvider()
    voices = await cit_provider.get_voices()
    if voices:
        return voices
    return [
        {"id": "Hải Đăng", "name": "Hải Đăng", "gender": "male", "region": "North", "description": "Nam · Bắc · Phong cách tự nhiên · 48 kHz", "isCloned": False},
        {"id": "Minh Đức", "name": "Minh Đức", "gender": "male", "region": "North", "description": "Nam · Bắc · Phong cách tin tức · 48 kHz", "isCloned": False},
        {"id": "Mai Anh", "name": "Mai Anh", "gender": "female", "region": "North", "description": "Nữ · Bắc · Phong cách tin tức · 48 kHz", "isCloned": False},
        {"id": "Trúc Ly", "name": "Trúc Ly", "gender": "female", "region": "North", "description": "Nữ · Bắc · Phong cách tự nhiên · 48 kHz", "isCloned": False},
    ]


@router.get("/config")
async def get_speech_config():
    """Returns the current speech engine configuration and available voices."""
    settings = get_settings()
    cit_provider = CITVoiceStudioProvider()
    cit_online = await cit_provider.is_available()
    active_ep = await cit_provider.resolve_active_endpoint()
    voices = await cit_provider.get_voices() if cit_online else []

    return {
        "enabled": getattr(settings, "ai_speech_enabled", True),
        "active_provider": "cit_voice_studio" if cit_online else getattr(settings, "ai_speech_provider", "browser"),
        "cit_voice_studio_online": cit_online,
        "cit_endpoint": active_ep,
        "default_locale": "vi-VN",
        "available_providers": ["cit_voice_studio", "browser", "azure", "local"],
        "voices": voices,
        "pricing_reference": {
            "cit_voice_studio": "100% Miễn phí vĩnh viễn (Offline / Docker / Local - CIT Voice Studio 1.0.6)",
            "azure_tts_cost_per_million_chars_usd": 16.00,
            "free_tier": "500,000 ký tự TTS/tháng miễn phí với Azure F0",
        }
    }


@router.get("/stream")
async def stream_speech_get(
    text: str = Query(..., description="Nội dung cần đọc"),
    voice_id: Optional[str] = Query(None, description="Tên giọng đọc (bỏ trống = giọng mặc định Hải Đăng)"),
    language: Optional[str] = Query(None, description="Mã ngôn ngữ tùy chọn"),
):
    """
    4.3.A. Streaming TTS Thời Gian Thực qua GET /api/v1/speech/stream
    Trả về luồng âm thanh WAV chunked: 44 bytes đầu là WAV header, các chunk tiếp theo là PCM16 phát tức thì.
    """
    if not text or not text.strip():
        raise HTTPException(status_code=400, detail="Tham số 'text' không được để trống.")

    cit_provider = CITVoiceStudioProvider()
    if not await cit_provider.is_available():
        raise HTTPException(status_code=503, detail="CIT Voice Studio chưa sẵn sàng.")

    return StreamingResponse(
        cit_provider.stream_speech(text=text, voice_id=voice_id, language=language),
        media_type="audio/wav",
        headers={
            "X-AI-Generated": "true",
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/stream")
async def stream_speech_post(req: StreamSpeechRequest):
    """
    4.3.B. Streaming TTS Thời Gian Thực qua POST /api/v1/speech/stream
    Trả về luồng âm thanh WAV chunked thời gian thực.
    """
    if not req.text or not req.text.strip():
        raise HTTPException(status_code=400, detail="Trường 'text' không được để trống.")

    cit_provider = CITVoiceStudioProvider()
    if not await cit_provider.is_available():
        raise HTTPException(status_code=503, detail="CIT Voice Studio chưa sẵn sàng.")

    return StreamingResponse(
        cit_provider.stream_speech(text=req.text, voice_id=req.voice_id, language=req.language),
        media_type="audio/wav",
        headers={
            "X-AI-Generated": "true",
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/transcribe")
async def transcribe_audio(
    file: Optional[UploadFile] = File(None),
    locale: str = Form("vi-VN"),
    provider: Optional[str] = Form(None),
):
    """Transcribes an uploaded audio file into text."""
    settings = get_settings()
    active_provider_name = provider or getattr(settings, "ai_speech_provider", "browser")
    provider_inst = get_speech_provider(
        provider_name=active_provider_name,
        api_key=getattr(settings, "azure_speech_key", None),
        region=getattr(settings, "azure_speech_region", "southeastasia"),
    )

    audio_bytes = await file.read() if file else b""
    result = await provider_inst.transcribe(audio_bytes=audio_bytes, locale=locale)
    return result


@router.post("/synthesize")
async def synthesize_speech(req: SynthesizeRequest):
    """4.4. Tạo Audio Hoàn Chỉnh via CIT Voice Studio or Azure, fallback to browser."""
    settings = get_settings()
    cit_provider = CITVoiceStudioProvider()

    selected_voice = req.voice_id or req.voice_name or "Minh Quân"

    target_provider = (req.provider or "").lower()
    if not target_provider:
        if await cit_provider.is_available():
            target_provider = "cit_voice_studio"
        else:
            target_provider = getattr(settings, "ai_speech_provider", "browser")

    if target_provider in ("cit", "cit_voice", "cit_voice_studio", "vieneu"):
        audio_data = await cit_provider.synthesize(
            text=req.text,
            locale=req.locale,
            voice_name=selected_voice,
            speed=req.speed or 1.0,
            temperature=req.temperature or 0.8,
            silence_duration=req.silence_duration or 0.2,
            format=req.format or "wav",
            use_pronunciation_dict=req.use_pronunciation_dict if req.use_pronunciation_dict is not None else True,
            seed=req.seed,
            language=req.language,
        )
        if audio_data:
            media_type = "audio/wav" if audio_data.startswith(b"RIFF") else "audio/mpeg"
            return Response(
                content=audio_data,
                media_type=media_type,
                headers={
                    "Content-Type": media_type,
                    "Accept-Ranges": "bytes",
                    "X-AI-Generated": "true",
                }
            )

        return {
            "status": "FALLBACK_BROWSER",
            "message": "CIT Voice Studio chưa khả dụng, tự động chuyển sang Web Speech API của trình duyệt.",
            "text": req.text,
            "locale": req.locale,
        }

    if target_provider == "browser":
        return {
            "status": "CLIENT_HANDLED",
            "message": "Trình duyệt tự phát âm thanh qua Web Speech Synthesis API",
            "text": req.text,
            "locale": req.locale,
        }

    provider_inst = get_speech_provider(
        provider_name=target_provider,
        api_key=getattr(settings, "azure_speech_key", None),
        region=getattr(settings, "azure_speech_region", "southeastasia"),
    )

    audio_data = await provider_inst.synthesize(
        text=req.text, locale=req.locale, voice_name=selected_voice, speed=req.speed
    )
    if not audio_data:
        return {
            "status": "FALLBACK_BROWSER",
            "message": "Không thể tạo file âm thanh từ provider, fallback sang trình duyệt.",
            "text": req.text,
            "locale": req.locale,
        }

    media_type = "audio/wav" if audio_data.startswith(b"RIFF") else "audio/mpeg"
    return Response(
        content=audio_data,
        media_type=media_type,
        headers={
            "Content-Type": media_type,
            "Accept-Ranges": "bytes",
            "X-AI-Generated": "true",
        }
    )


@router.post("/generate-with-subtitles")
async def generate_speech_with_subtitles(req: SynthesizeRequest):
    """4.5. Tạo Audio kèm phụ đề SRT (JSON response)."""
    import httpx
    cit_provider = CITVoiceStudioProvider()
    ep = await cit_provider.resolve_active_endpoint()
    if not ep:
        raise HTTPException(status_code=503, detail="CIT Voice Studio chưa sẵn sàng.")

    payload = {
        "text": req.text,
        "voice_id": req.voice_id or req.voice_name or "Hải Đăng",
        "speed": req.speed or 1.0,
        "temperature": req.temperature or 0.8,
        "silence_duration": req.silence_duration or 0.2,
        "format": req.format or "wav",
        "use_pronunciation_dict": req.use_pronunciation_dict if req.use_pronunciation_dict is not None else True,
        "seed": req.seed,
        "language": req.language,
    }
    async with httpx.AsyncClient(timeout=120.0, headers=cit_provider._headers()) as client:
        resp = await client.post(f"{ep}/api/tts/generate-with-subtitles", json=payload)
        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        return resp.json()


@router.post("/conversation")
async def generate_conversation_podcast(req: ConversationRequest):
    """4.7. Tạo Podcast & Hội thoại đa nhân vật."""
    import httpx
    cit_provider = CITVoiceStudioProvider()
    ep = await cit_provider.resolve_active_endpoint()
    if not ep:
        raise HTTPException(status_code=503, detail="CIT Voice Studio chưa sẵn sàng.")

    payload = req.model_dump(exclude_none=True)
    async with httpx.AsyncClient(timeout=180.0, headers=cit_provider._headers()) as client:
        resp = await client.post(f"{ep}/api/tts/conversation", json=payload)
        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail=resp.text)
        media_type = resp.headers.get("Content-Type", "audio/wav")
        return Response(
            content=resp.content,
            media_type=media_type,
            headers={
                "X-Duration-Seconds": resp.headers.get("X-Duration-Seconds", "0"),
                "X-Elapsed-Seconds": resp.headers.get("X-Elapsed-Seconds", "0"),
                "X-Turns-Count": resp.headers.get("X-Turns-Count", "1"),
                "X-Sample-Rate": resp.headers.get("X-Sample-Rate", "48000"),
                "X-AI-Generated": "true",
            },
        )
