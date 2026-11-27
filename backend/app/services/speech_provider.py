"""
Speech-to-Text & Text-to-Speech Multi-Provider Architecture.
Supports Browser Web Speech API, Local Processing, and Azure AI Speech (vi-VN Neural Voices).
"""

import io
import logging
import os
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class SpeechProvider(ABC):
    """Abstract Base Class for Speech-to-Text and Text-to-Speech providers."""

    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, locale: str = "vi-VN", **kwargs) -> Dict[str, Any]:
        """Converts speech audio bytes to text transcript."""
        pass

    @abstractmethod
    async def synthesize(self, text: str, locale: str = "vi-VN", voice_name: str = "vi-VN-HoaiMyNeural", **kwargs) -> bytes:
        """Converts text to synthesized speech audio bytes."""
        pass


class BrowserSpeechProvider(SpeechProvider):
    """
    Browser-native Speech Provider using Web Speech API.
    Audio processing and synthesis are executed locally on the client's browser.
    """

    async def transcribe(self, audio_bytes: bytes, locale: str = "vi-VN", **kwargs) -> Dict[str, Any]:
        return {
            "provider": "browser",
            "locale": locale,
            "text": kwargs.get("client_transcript", ""),
            "is_client_side": True,
            "status": "COMPLETED",
        }

    async def synthesize(self, text: str, locale: str = "vi-VN", voice_name: str = "vi-VN-Standard", **kwargs) -> bytes:
        # Browser handles synthesis via window.speechSynthesis
        return b""


class AzureSpeechProvider(SpeechProvider):
    """
    Azure AI Speech Provider.
    Supports real-time Vietnamese neural voices (vi-VN-HoaiMyNeural, vi-VN-NamMinhNeural).
    """

    def __init__(self, api_key: Optional[str] = None, region: str = "southeastasia"):
        self.api_key = api_key or os.getenv("AZURE_SPEECH_KEY")
        self.region = region or os.getenv("AZURE_SPEECH_REGION", "southeastasia")

    async def transcribe(self, audio_bytes: bytes, locale: str = "vi-VN", **kwargs) -> Dict[str, Any]:
        if not self.api_key:
            logger.warning("Azure Speech API Key not configured; falling back to offline normalization.")
            return {
                "provider": "azure_speech",
                "status": "CONFIG_MISSING",
                "error": "Azure Speech API key is missing. Set AZURE_SPEECH_KEY in configuration.",
                "text": "",
            }

        try:
            import azure.cognitiveservices.speech as speechsdk
            speech_config = speechsdk.SpeechConfig(subscription=self.api_key, region=self.region)
            speech_config.speech_recognition_language = locale

            audio_stream = speechsdk.audio.PushAudioInputStream()
            audio_stream.write(audio_bytes)
            audio_stream.close()

            audio_config = speechsdk.audio.AudioConfig(stream=audio_stream)
            recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)
            result = recognizer.recognize_once_async().get()

            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                return {
                    "provider": "azure_speech",
                    "status": "SUCCESS",
                    "text": result.text,
                    "duration_s": result.duration / 10000000.0,
                    "locale": locale,
                }
            return {
                "provider": "azure_speech",
                "status": "NO_MATCH",
                "error": f"Speech not recognized: {result.reason}",
                "text": "",
            }
        except ImportError:
            return {
                "provider": "azure_speech",
                "status": "SDK_NOT_INSTALLED",
                "error": "azure-cognitiveservices-speech package not installed in environment.",
                "text": "",
            }
        except Exception as e:
            logger.error(f"Azure Speech Transcription error: {e}")
            return {
                "provider": "azure_speech",
                "status": "ERROR",
                "error": str(e),
                "text": "",
            }

    async def synthesize(self, text: str, locale: str = "vi-VN", voice_name: str = "vi-VN-HoaiMyNeural", **kwargs) -> bytes:
        if not self.api_key:
            logger.warning("Azure Speech API Key not configured.")
            return b""
        try:
            import azure.cognitiveservices.speech as speechsdk
            speech_config = speechsdk.SpeechConfig(subscription=self.api_key, region=self.region)
            speech_config.speech_synthesis_voice_name = voice_name
            synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=None)
            result = synthesizer.speak_text_async(text).get()

            if result.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
                return result.audio_data
            return b""
        except Exception as e:
            logger.error(f"Azure Speech Synthesis error: {e}")
            return b""


class LocalSpeechProvider(SpeechProvider):
    """Local fallback / edge speech provider using lightweight processing."""

    async def transcribe(self, audio_bytes: bytes, locale: str = "vi-VN", **kwargs) -> Dict[str, Any]:
        return {
            "provider": "local_speech",
            "locale": locale,
            "text": kwargs.get("sample_text", ""),
            "status": "COMPLETED",
        }

    async def synthesize(self, text: str, locale: str = "vi-VN", voice_name: str = "vi-VN-Local", **kwargs) -> bytes:
        return b""


class CITVoiceStudioProvider(SpeechProvider):
    """
    CIT Voice Studio (v1.0.6) & VieNeu-TTS Local Neural Speech Provider.
    Supports local HTTP API on port 8001 (Docker container `smartfarm-tts` or Windows Host `host.docker.internal:8001`).
    Supports Real-Time Chunked WAV Streaming (/stream), full generation (/api/tts/generate),
    SRT subtitles (/api/tts/generate-with-subtitles), and multi-speaker podcasts (/api/tts/conversation).
    """

    DEFAULT_ENDPOINTS = [
        "http://host.docker.internal:8001",
        "http://127.0.0.1:8001",
        "http://localhost:8001",
    ]

    _cached_endpoint: Optional[str] = None
    _cached_at: float = 0.0

    def __init__(self, endpoint: Optional[str] = None, api_key: Optional[str] = None):
        custom_endpoint = endpoint or os.getenv("CIT_VOICE_STUDIO_URL") or os.getenv("TTS_API_URL")
        self.endpoints = [custom_endpoint.rstrip("/")] if custom_endpoint else self.DEFAULT_ENDPOINTS
        self.api_key = api_key or os.getenv("CIT_VOICE_API_KEY")

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    async def resolve_active_endpoint(self) -> Optional[str]:
        import httpx
        import time

        now = time.time()
        if (
            CITVoiceStudioProvider._cached_endpoint
            and CITVoiceStudioProvider._cached_endpoint in self.endpoints
            and (now - CITVoiceStudioProvider._cached_at) < 60.0
        ):
            return CITVoiceStudioProvider._cached_endpoint

        for ep in self.endpoints:
            try:
                async with httpx.AsyncClient(timeout=4.0, headers=self._headers()) as client:
                    resp = await client.get(f"{ep}/health")
                    if resp.status_code == 200:
                        CITVoiceStudioProvider._cached_endpoint = ep
                        CITVoiceStudioProvider._cached_at = now
                        return ep
            except Exception:
                continue

        for ep in self.endpoints:
            try:
                async with httpx.AsyncClient(timeout=4.0, headers=self._headers()) as client:
                    resp = await client.get(f"{ep}/voices")
                    if resp.status_code == 200:
                        CITVoiceStudioProvider._cached_endpoint = ep
                        CITVoiceStudioProvider._cached_at = now
                        return ep
            except Exception:
                continue
        return None

    async def is_available(self) -> bool:
        ep = await self.resolve_active_endpoint()
        return ep is not None

    async def get_health(self) -> Dict[str, Any]:
        import httpx
        ep = await self.resolve_active_endpoint()
        if not ep:
            return {"status": "offline", "message": "CIT Voice Studio không khả dụng"}
        try:
            async with httpx.AsyncClient(timeout=3.0, headers=self._headers()) as client:
                resp = await client.get(f"{ep}/health")
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.warning(f"CIT Voice Studio /health lỗi: {e}")
        return {"status": "error"}

    async def get_voices(self) -> list:
        import httpx
        ep = await self.resolve_active_endpoint()
        if not ep:
            return []
        try:
            async with httpx.AsyncClient(timeout=5.0, headers=self._headers()) as client:
                resp = await client.get(f"{ep}/voices")
                if resp.status_code == 200:
                    return resp.json()
        except Exception as e:
            logger.warning(f"CIT Voice Studio /voices lỗi: {e}")
        return []

    async def transcribe(self, audio_bytes: bytes, locale: str = "vi-VN", **kwargs) -> Dict[str, Any]:
        return {
            "provider": "cit_voice_studio",
            "locale": locale,
            "status": "NOT_SUPPORTED",
            "message": "CIT Voice Studio tập trung vào chức năng Text-to-Speech (tổng hợp giọng nói).",
        }

    async def stream_speech(
        self,
        text: str,
        voice_id: Optional[str] = None,
        language: Optional[str] = None,
    ):
        """
        4.3. Streaming TTS Thời Gian Thực (WAV chunked).
        44 bytes đầu là WAV header, các chunk tiếp theo là PCM16 phát tức thì.
        """
        import httpx
        ep = await self.resolve_active_endpoint()
        if not ep:
            return

        payload: Dict[str, Any] = {"text": text}
        if voice_id:
            payload["voice_id"] = voice_id
        if language:
            payload["language"] = language

        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, read=120.0), headers=self._headers()) as client:
            async with client.stream("POST", f"{ep}/stream", json=payload) as resp:
                if resp.status_code == 400 and voice_id:
                    # Model switched (e.g. Turbo -> Nano) and voice_id not in new model.
                    # Fallback to model's default voice by omitting voice_id.
                    fallback_payload: Dict[str, Any] = {"text": text}
                    if language:
                        fallback_payload["language"] = language
                    async with client.stream("POST", f"{ep}/stream", json=fallback_payload) as fb_resp:
                        fb_resp.raise_for_status()
                        async for chunk in fb_resp.aiter_bytes(chunk_size=8192):
                            if chunk:
                                yield chunk
                    return
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(chunk_size=8192):
                    if chunk:
                        yield chunk

    async def synthesize(
        self,
        text: str,
        locale: str = "vi-VN",
        voice_name: str = "Minh Quân",
        speed: float = 1.0,
        **kwargs
    ) -> bytes:
        import httpx
        ep = await self.resolve_active_endpoint()
        if not ep:
            logger.info("CIT Voice Studio không phản hồi trên các cổng 8001 (Docker/Host).")
            return b""

        # 1. Thử endpoint tiêu chuẩn của CIT Voice Studio: POST /api/tts/generate
        try:
            payload = {
                "text": text,
                "voice_id": voice_name or "Minh Quân",
                "speed": speed,
                "temperature": kwargs.get("temperature", 0.8),
                "silence_duration": kwargs.get("silence_duration", 0.2),
                "format": kwargs.get("format", "wav"),
                "use_pronunciation_dict": kwargs.get("use_pronunciation_dict", True),
            }
            if kwargs.get("language"):
                payload["language"] = kwargs["language"]
            if kwargs.get("seed") is not None:
                payload["seed"] = kwargs["seed"]

            async with httpx.AsyncClient(timeout=60.0, headers=self._headers()) as client:
                resp = await client.post(f"{ep}/api/tts/generate", json=payload)
                if resp.status_code == 200 and len(resp.content) > 100:
                    return resp.content
        except Exception as e:
            logger.warning(f"CIT Voice Studio /api/tts/generate lỗi: {e}")

        # 2. Thử endpoint streaming /stream và cập nhật WAV header chuẩn
        try:
            import struct
            stream_payload: Dict[str, Any] = {"text": text}
            if voice_name:
                stream_payload["voice_id"] = voice_name
            if kwargs.get("language"):
                stream_payload["language"] = kwargs["language"]

            async with httpx.AsyncClient(timeout=60.0, headers=self._headers()) as client:
                resp = await client.post(f"{ep}/stream", json=stream_payload)
                if resp.status_code == 200 and len(resp.content) > 44:
                    raw = bytearray(resp.content)
                    if raw[:4] == b"RIFF" and raw[36:40] == b"data":
                        struct.pack_into("<I", raw, 4, len(raw) - 8)
                        struct.pack_into("<I", raw, 40, len(raw) - 44)
                    return bytes(raw)
        except Exception as e:
            logger.warning(f"CIT Voice Studio /stream fallback lỗi: {e}")

        # 3. Thử endpoint OpenAI-compatible: POST /v1/audio/speech
        try:
            payload_openai = {
                "model": "vieneu-tts",
                "input": text,
                "voice": voice_name or "Minh Quân",
                "response_format": "wav",
                "speed": speed,
            }
            async with httpx.AsyncClient(timeout=60.0, headers=self._headers()) as client:
                resp = await client.post(f"{ep}/v1/audio/speech", json=payload_openai)
                if resp.status_code == 200 and len(resp.content) > 100:
                    return resp.content
        except Exception as e:
            logger.warning(f"VieNeu-TTS /v1/audio/speech lỗi: {e}")

        return b""


def get_speech_provider(provider_name: str = "browser", **kwargs) -> SpeechProvider:
    """Factory function for Speech Provider resolution."""
    name = (provider_name or "browser").lower()
    if name in ("cit", "cit_voice", "cit_voice_studio", "vieneu", "vieneu_tts"):
        return CITVoiceStudioProvider(endpoint=kwargs.get("endpoint"))
    if name == "azure":
        return AzureSpeechProvider(api_key=kwargs.get("api_key"), region=kwargs.get("region", "southeastasia"))
    if name == "local":
        return LocalSpeechProvider()
    return BrowserSpeechProvider()

