"""Modular Voice Chat backend preparation (STT + BreneoAIService + TTS).

Groq LLM inference alone does not provide a complete voice conversation system.
This module keeps speech-to-text (STT) and text-to-speech (TTS) decoupled from
the Groq LLM core while sharing the same AIConversation and AIMessage history.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from app.ai.config import (
    get_ai_setting,
    get_elevenlabs_api_key,
    get_elevenlabs_model_id,
    get_elevenlabs_output_format,
    get_elevenlabs_stt_model_id,
    get_elevenlabs_voice_id,
    get_groq_api_key,
    get_request_timeout,
    get_stt_provider_name,
    get_tts_provider_name,
)
from app.ai.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
    AIValidationError,
)
from app.ai.service import AIResponsePayload, BreneoAIService
from app.models import AIConversation, AIMessage

logger = logging.getLogger(__name__)


@dataclass
class VoiceTurnResult:
    """Result of a voice-mode conversation turn."""

    transcript: str
    ai_payload: AIResponsePayload
    audio_bytes: bytes | None = None
    audio_mime_type: str = ""


class SpeechToTextProvider(ABC):
    """Abstract interface for transcribing user speech into text."""

    @abstractmethod
    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.webm",
        language: str | None = None,
    ) -> str:
        """Transcribe audio bytes to text."""


class TextToSpeechProvider(ABC):
    """Abstract interface for synthesizing assistant text into speech audio."""

    @abstractmethod
    def synthesize(self, text: str, *, language: str = "ka") -> tuple[bytes, str]:
        """Return (audio_bytes, mime_type)."""


class GroqWhisperSTTProvider(SpeechToTextProvider):
    """STT adapter using Groq's hosted Whisper endpoint."""

    def __init__(self, *, api_key: str | None = None, model: str | None = None):
        self._api_key = (api_key if api_key is not None else get_groq_api_key()).strip()
        self._model = str(
            model or get_ai_setting("BRENEO_AI_STT_MODEL", "whisper-large-v3")
        ).strip()

    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.webm",
        language: str | None = None,
    ) -> str:
        if not self._api_key:
            raise AIConfigurationError("Groq API key is required for Whisper STT.")
        from groq import Groq

        client = Groq(api_key=self._api_key, timeout=get_request_timeout())
        kwargs = {
            "file": (filename, audio_bytes),
            "model": self._model,
        }
        if language:
            kwargs["language"] = language
        try:
            resp = client.audio.transcriptions.create(**kwargs)
            return (getattr(resp, "text", "") or "").strip()
        except Exception as exc:
            logger.warning("Groq Whisper STT failed: %s: %s", type(exc).__name__, str(exc)[:300])
            raise AIProviderError("Speech transcription failed.") from exc


_ELEVENLABS_LANG_MAP = {
    "ka": "kat",
    "en": "eng",
}


class ElevenLabsSTTProvider(SpeechToTextProvider):
    """STT adapter using ElevenLabs Scribe REST API (best accuracy for Georgian)."""

    URL = "https://api.elevenlabs.io/v1/speech-to-text"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_id: str | None = None,
        timeout: float | None = None,
    ):
        self._api_key = (api_key if api_key is not None else get_elevenlabs_api_key()).strip()
        self._model_id = (
            model_id if model_id is not None else get_elevenlabs_stt_model_id()
        ).strip()
        self._timeout = timeout if timeout is not None else get_request_timeout()

    def transcribe(
        self,
        audio_bytes: bytes,
        *,
        filename: str = "audio.webm",
        language: str | None = None,
    ) -> str:
        if not self._api_key:
            raise AIConfigurationError("ElevenLabs API key is required for Scribe STT.")
        if not audio_bytes:
            raise AIValidationError("Uploaded audio file is empty.")

        headers = {"xi-api-key": self._api_key}
        data: dict[str, str] = {"model_id": self._model_id}
        if language:
            normalized = language.strip().lower()
            data["language_code"] = _ELEVENLABS_LANG_MAP.get(normalized, normalized)
        files = {"file": (filename, audio_bytes)}

        try:
            response = httpx.post(
                self.URL,
                headers=headers,
                data=data,
                files=files,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise AITimeoutError("ElevenLabs STT request timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning("ElevenLabs STT HTTP transport error: %s", type(exc).__name__)
            raise AIProviderError("ElevenLabs STT request failed.") from exc

        if response.status_code in (401, 403):
            logger.warning(
                "ElevenLabs STT auth failed status=%s body=%s",
                response.status_code,
                (response.text or "")[:300],
            )
            raise AIConfigurationError("ElevenLabs authentication failed.")
        if response.status_code == 429:
            raise AIRateLimitError("ElevenLabs rate limit exceeded. Please try again shortly.")
        if response.status_code >= 400:
            logger.warning(
                "ElevenLabs STT failed status=%s body=%s",
                response.status_code,
                (response.text or "")[:300],
            )
            raise AIProviderError(f"ElevenLabs STT request failed ({response.status_code}).")

        try:
            body = response.json()
        except ValueError as exc:
            raise AIProviderError("Invalid JSON response from ElevenLabs STT.") from exc

        transcript = (body.get("text") or "").strip()
        if not transcript:
            raise AIValidationError("Could not detect any speech in the uploaded audio.")
        return transcript


class NullTextToSpeechProvider(TextToSpeechProvider):
    """Default placeholder when no external TTS provider (e.g. ElevenLabs/Google TTS) is configured."""

    def synthesize(self, text: str, *, language: str = "ka") -> tuple[bytes, str]:
        raise AIConfigurationError(
            "No TTS provider configured. Set ELEVENLABS_API_KEY (or BRENEO_AI_TTS_PROVIDER=elevenlabs)."
        )


def _mime_type_for_output_format(output_format: str) -> str:
    fmt = (output_format or "").lower()
    if fmt.startswith("opus"):
        return "audio/ogg"
    if fmt.startswith("pcm"):
        return "audio/pcm"
    if fmt.startswith("ulaw") or fmt.startswith("alaw"):
        return "audio/basic"
    return "audio/mpeg"


class ElevenLabsTTSProvider(TextToSpeechProvider):
    """TTS adapter using ElevenLabs Text-to-Speech REST API (supports Georgian via eleven_v3)."""

    BASE_URL = "https://api.elevenlabs.io/v1/text-to-speech"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        voice_id: str | None = None,
        model_id: str | None = None,
        output_format: str | None = None,
        timeout: float | None = None,
    ):
        self._api_key = (api_key if api_key is not None else get_elevenlabs_api_key()).strip()
        self._voice_id = (voice_id if voice_id is not None else get_elevenlabs_voice_id()).strip()
        self._model_id = (model_id if model_id is not None else get_elevenlabs_model_id()).strip()
        self._output_format = (
            output_format if output_format is not None else get_elevenlabs_output_format()
        ).strip()
        self._timeout = timeout if timeout is not None else get_request_timeout()

    def synthesize(self, text: str, *, language: str = "ka") -> tuple[bytes, str]:
        if not self._api_key:
            raise AIConfigurationError("ElevenLabs API key is not configured.")
        if not self._voice_id:
            raise AIConfigurationError("ElevenLabs voice ID is not configured.")

        cleaned = (text or "").strip()
        if not cleaned:
            raise AIValidationError("Text to synthesize cannot be empty.")

        mime_type = _mime_type_for_output_format(self._output_format)
        url = f"{self.BASE_URL}/{self._voice_id}"
        headers = {
            "xi-api-key": self._api_key,
            "Content-Type": "application/json",
            "Accept": mime_type,
        }
        payload = {
            "text": cleaned,
            "model_id": self._model_id,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
            },
        }
        params = {"output_format": self._output_format} if self._output_format else None

        try:
            response = httpx.post(
                url,
                headers=headers,
                json=payload,
                params=params,
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise AITimeoutError("ElevenLabs TTS request timed out.") from exc
        except httpx.HTTPError as exc:
            logger.warning("ElevenLabs HTTP transport error: %s", type(exc).__name__)
            raise AIProviderError("ElevenLabs TTS request failed.") from exc

        if response.status_code in (401, 403):
            logger.warning(
                "ElevenLabs TTS auth failed status=%s body=%s",
                response.status_code,
                (response.text or "")[:300],
            )
            raise AIConfigurationError("ElevenLabs authentication failed.")
        if response.status_code == 429:
            raise AIRateLimitError("ElevenLabs rate limit exceeded. Please try again shortly.")
        if response.status_code >= 400:
            logger.warning(
                "ElevenLabs TTS failed status=%s body=%s",
                response.status_code,
                (response.text or "")[:300],
            )
            raise AIProviderError(f"ElevenLabs TTS request failed ({response.status_code}).")

        audio_bytes = response.content or b""
        if not audio_bytes:
            raise AIProviderError("Empty audio received from ElevenLabs TTS.")
        return audio_bytes, mime_type


def get_stt_provider() -> SpeechToTextProvider:
    """Return the configured STT provider instance (prefers ElevenLabs Scribe for Georgian)."""
    provider = get_stt_provider_name()
    if provider == "elevenlabs":
        return ElevenLabsSTTProvider()
    return GroqWhisperSTTProvider()


def get_tts_provider() -> TextToSpeechProvider:
    """Return the configured TTS provider instance."""
    provider = get_tts_provider_name()
    if provider == "elevenlabs":
        return ElevenLabsTTSProvider()
    return NullTextToSpeechProvider()


class VoiceChatService:
    """Orchestrates voice turns while sharing persistent conversation history with text chat."""

    def __init__(
        self,
        *,
        ai_service: BreneoAIService | None = None,
        stt_provider: SpeechToTextProvider | None = None,
        tts_provider: TextToSpeechProvider | None = None,
    ):
        self._ai = ai_service or BreneoAIService()
        self._stt = stt_provider or get_stt_provider()
        self._tts = tts_provider or get_tts_provider()

    def handle_voice_turn(
        self,
        *,
        user,
        conversation: AIConversation,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language: str | None = None,
        synthesize_audio: bool = False,
    ) -> VoiceTurnResult:
        transcript = self._stt.transcribe(audio_bytes, filename=filename, language=language)
        payload = self._ai.send_message(
            user=user,
            conversation=conversation,
            content=transcript,
            input_mode=AIMessage.INPUT_VOICE,
        )
        out_audio = None
        mime_type = ""
        if synthesize_audio:
            out_audio, mime_type = self._tts.synthesize(
                payload.assistant_message.content,
                language=conversation.language or "ka",
            )
        return VoiceTurnResult(
            transcript=transcript,
            ai_payload=payload,
            audio_bytes=out_audio,
            audio_mime_type=mime_type,
        )
