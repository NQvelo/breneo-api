"""Modular Voice Chat backend preparation (STT + BreneoAIService + TTS).

Groq LLM inference alone does not provide a complete voice conversation system.
This module keeps speech-to-text (STT) and text-to-speech (TTS) decoupled from
the Groq LLM core while sharing the same AIConversation and AIMessage history.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.ai.config import get_ai_setting, get_groq_api_key, get_request_timeout
from app.ai.exceptions import AIConfigurationError, AIProviderError
from app.ai.service import AIResponsePayload, BreneoAIService
from app.models import AIConversation, AIMessage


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
            model or get_ai_setting("BRENEO_AI_STT_MODEL", "whisper-large-v3-turbo")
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
            raise AIProviderError("Speech transcription failed.") from exc


class NullTextToSpeechProvider(TextToSpeechProvider):
    """Default placeholder when no external TTS provider (e.g. ElevenLabs/Google TTS) is configured."""

    def synthesize(self, text: str, *, language: str = "ka") -> tuple[bytes, str]:
        raise AIConfigurationError(
            "No TTS provider configured. Configure BRENEO_AI_TTS_PROVIDER (e.g. ElevenLabs or Google Cloud TTS)."
        )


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
        self._stt = stt_provider or GroqWhisperSTTProvider()
        self._tts = tts_provider or NullTextToSpeechProvider()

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
