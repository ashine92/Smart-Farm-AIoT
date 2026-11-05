"""
Speech API Router (STT & TTS Management).
"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, Dict, Any

from app.core.config import get_settings
from app.services.speech_provider import get_speech_provider

router = APIRouter(prefix="/speech", tags=["speech"])


class SynthesizeRequest(BaseModel):
    text: str
    locale: str = "vi-VN"
    voice_name: Optional[str] = "vi-VN-HoaiMyNeural"


@router.get("/config")
async def get_speech_config():
    """Returns the current speech engine configuration and available voices."""
    settings = get_settings()
    return {
        "enabled": getattr(settings, "ai_speech_enabled", True),
        "active_provider": getattr(settings, "ai_speech_provider", "browser"),
        "default_locale": "vi-VN",
        "available_providers": ["browser", "azure", "local"],
        "voices": [
            {"id": "vi-VN-HoaiMyNeural", "name": "Hoài My (Nữ - Truyền cảm)", "gender": "Female", "provider": "azure"},
            {"id": "vi-VN-NamMinhNeural", "name": "Nam Minh (Nam - Rõ ràng)", "gender": "Male", "provider": "azure"},
            {"id": "browser-default", "name": "Giọng trình duyệt mặc định", "gender": "Neutral", "provider": "browser"},
        ],
        "pricing_reference": {
            "stt_cost_per_hour_usd": 1.00,
            "tts_cost_per_million_chars_usd": 16.00,
            "free_tier": "5 hours STT/tháng & 500,000 ký tự TTS/tháng miễn phí",
            "as_of_date": "2026-11-03",
        }
    }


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
    """Synthesizes text into Vietnamese audio."""
    settings = get_settings()
    provider_name = getattr(settings, "ai_speech_provider", "browser")
    if provider_name == "browser":
        return {
            "status": "CLIENT_HANDLED",
            "message": "Trình duyệt tự phát âm thanh qua Web Speech Synthesis API",
            "text": req.text,
            "locale": req.locale,
        }

    provider_inst = get_speech_provider(
        provider_name=provider_name,
        api_key=getattr(settings, "azure_speech_key", None),
        region=getattr(settings, "azure_speech_region", "southeastasia"),
    )

    audio_data = await provider_inst.synthesize(text=req.text, locale=req.locale, voice_name=req.voice_name)
    if not audio_data:
        raise HTTPException(status_code=500, detail="Không thể tạo file âm thanh từ text.")

    return Response(content=audio_data, media_type="audio/wav")

