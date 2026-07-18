"""
Voice assistant with STT (Vosk) and TTS (pyttsx3).
"""

import asyncio
import json
import logging
import queue
from typing import Any, Callable, Dict, Optional

logger = logging.getLogger(__name__)


class VoiceAssistant:
    """Offline voice assistant using Vosk for STT and pyttsx3 for TTS."""

    def __init__(
        self,
        vosk_model_path: str = "models/vosk-model-small-en-us",
        tts_rate: int = 150,
    ) -> None:
        self.vosk_model_path = vosk_model_path
        self.tts_rate = tts_rate
        self._stt_model = None
        self._tts_engine = None
        self._command_handlers: Dict[str, Callable] = {}

    def _init_stt(self) -> None:
        """Initialize Vosk STT model."""
        if self._stt_model is not None:
            return
        try:
            from vosk import Model
            self._stt_model = Model(self.vosk_model_path)
            logger.info(f"Vosk model loaded: {self.vosk_model_path}")
        except Exception as e:
            logger.error(f"Vosk initialization error: {e}")

    def _init_tts(self) -> None:
        """Initialize pyttsx3 TTS engine."""
        if self._tts_engine is not None:
            return
        try:
            import pyttsx3
            self._tts_engine = pyttsx3.init()
            self._tts_engine.setProperty("rate", self.tts_rate)
            logger.info("TTS engine initialized")
        except Exception as e:
            logger.error(f"TTS initialization error: {e}")

    async def listen(self, duration: float = 5.0) -> Optional[str]:
        """Listen for speech and return transcribed text."""
        self._init_stt()
        if self._stt_model is None:
            return None

        try:
            from vosk import KaldiRecognizer
            import sounddevice as sd

            recognizer = KaldiRecognizer(self._stt_model, 16000)
            audio_queue: queue.Queue = queue.Queue()

            def audio_callback(indata: Any, frames: int, time_info: Any, status: Any) -> None:
                audio_queue.put(bytes(indata))

            with sd.RawInputStream(
                samplerate=16000,
                blocksize=8000,
                dtype="int16",
                channels=1,
                callback=audio_callback,
            ):
                logger.info("Listening...")
                end_time = asyncio.get_event_loop().time() + duration

                while asyncio.get_event_loop().time() < end_time:
                    try:
                        data = audio_queue.get(timeout=0.5)
                        if recognizer.AcceptWaveform(data):
                            result = json.loads(recognizer.Result())
                            text = result.get("text", "").strip()
                            if text:
                                logger.info(f"Recognized: {text}")
                                return text
                    except queue.Empty:
                        continue

                # Get final result
                final = json.loads(recognizer.FinalResult())
                text = final.get("text", "").strip()
                return text if text else None

        except Exception as e:
            logger.error(f"STT error: {e}")
            return None

    async def speak(self, text: str) -> None:
        """Convert text to speech and play it."""
        self._init_tts()
        if self._tts_engine is None:
            logger.warning(f"TTS unavailable, would say: {text}")
            return

        loop = asyncio.get_event_loop()

        def _speak() -> None:
            self._tts_engine.say(text)
            self._tts_engine.runAndWait()

        try:
            await loop.run_in_executor(None, _speak)
        except Exception as e:
            logger.error(f"TTS error: {e}")

    def register_command(
        self, keyword: str, handler: Callable
    ) -> None:
        """Register a voice command handler."""
        self._command_handlers[keyword.lower()] = handler

    async def process_command(self, text: str) -> Optional[str]:
        """Process a voice command and return response text."""
        text_lower = text.lower()
        for keyword, handler in self._command_handlers.items():
            if keyword in text_lower:
                try:
                    result = handler(text)
                    if asyncio.iscoroutine(result):
                        result = await result
                    return str(result)
                except Exception as e:
                    return f"Error processing command: {e}"
        return None
