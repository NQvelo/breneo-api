"""Configuration helpers for Breneo AI."""

from __future__ import annotations

import os
from django.conf import settings


def get_ai_setting(name: str, default=None):
    """Read a setting from Django settings first, then environment, then default."""
    if hasattr(settings, name):
        value = getattr(settings, name)
        if value is not None:
            return value
    env_val = os.getenv(name)
    if env_val is not None:
        return env_val
    return default


def get_groq_api_key() -> str:
    return str(get_ai_setting("GROQ_API_KEY", "") or "").strip()


def get_primary_model() -> str:
    return str(get_ai_setting("BRENEO_AI_MODEL", "openai/gpt-oss-120b") or "openai/gpt-oss-120b").strip()


def get_fallback_model() -> str:
    return str(
        get_ai_setting("BRENEO_AI_FALLBACK_MODEL", "openai/gpt-oss-20b") or "openai/gpt-oss-20b"
    ).strip()


def get_request_timeout() -> float:
    try:
        return float(get_ai_setting("BRENEO_AI_TIMEOUT", 45.0))
    except (TypeError, ValueError):
        return 45.0


def get_temperature() -> float:
    try:
        return float(get_ai_setting("BRENEO_AI_TEMPERATURE", 0.4))
    except (TypeError, ValueError):
        return 0.4


def get_max_tokens() -> int:
    try:
        return int(get_ai_setting("BRENEO_AI_MAX_TOKENS", 2048))
    except (TypeError, ValueError):
        return 2048


def get_max_history_messages() -> int:
    try:
        return int(get_ai_setting("BRENEO_AI_MAX_HISTORY_MESSAGES", 16))
    except (TypeError, ValueError):
        return 16


def get_max_history_chars() -> int:
    try:
        return int(get_ai_setting("BRENEO_AI_MAX_HISTORY_CHARS", 12000))
    except (TypeError, ValueError):
        return 12000


def get_max_input_chars() -> int:
    try:
        return int(get_ai_setting("BRENEO_AI_MAX_INPUT_CHARS", 4000))
    except (TypeError, ValueError):
        return 4000


def get_rate_limit_per_minute() -> int:
    try:
        return int(get_ai_setting("BRENEO_AI_RATE_LIMIT_PER_MINUTE", 20))
    except (TypeError, ValueError):
        return 20


def get_elevenlabs_api_key() -> str:
    return str(get_ai_setting("ELEVENLABS_API_KEY", "") or "").strip()


def get_elevenlabs_voice_id() -> str:
    return str(get_ai_setting("ELEVENLABS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL") or "EXAVITQu4vr4xnSDxMaL").strip()


def get_elevenlabs_model_id() -> str:
    return str(get_ai_setting("ELEVENLABS_MODEL_ID", "eleven_v3") or "eleven_v3").strip()


def get_elevenlabs_stt_model_id() -> str:
    return str(get_ai_setting("ELEVENLABS_STT_MODEL_ID", "scribe_v3") or "scribe_v3").strip()


def get_elevenlabs_output_format() -> str:
    return str(get_ai_setting("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128") or "mp3_44100_128").strip()


def get_stt_provider_name() -> str:
    explicit = get_ai_setting("BRENEO_AI_STT_PROVIDER", None)
    if explicit is not None and str(explicit).strip():
        return str(explicit).strip().lower()
    if get_elevenlabs_api_key():
        return "elevenlabs"
    return "groq_whisper"


def get_tts_provider_name() -> str:
    explicit = get_ai_setting("BRENEO_AI_TTS_PROVIDER", None)
    if explicit is not None and str(explicit).strip():
        return str(explicit).strip().lower()
    if get_elevenlabs_api_key():
        return "elevenlabs"
    return "none"
