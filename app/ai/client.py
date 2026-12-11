"""Modular Groq LLM client for Breneo AI.

Supports synchronous completions and streaming responses, configurable models
with automatic fallback, request timeouts, and safe error handling.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterator

from app.ai.config import (
    get_fallback_model,
    get_groq_api_key,
    get_max_tokens,
    get_primary_model,
    get_request_timeout,
    get_temperature,
)
from app.ai.exceptions import (
    AIConfigurationError,
    AIProviderError,
    AIRateLimitError,
    AITimeoutError,
)

logger = logging.getLogger(__name__)

# Groq retired older Llama 3.x models; map them transparently if still configured in env.
_RETIRED_GROQ_MODELS = {
    "llama-3.1-8b-instant": "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
    "llama3-8b-8192": "openai/gpt-oss-20b",
    "llama3-70b-8192": "openai/gpt-oss-120b",
}


@dataclass
class CompletionResult:
    """Normalized result from a Groq chat completion."""

    content: str
    model: str
    usage: dict = field(default_factory=dict)


def _resolve_models(override_model: str | None = None) -> list[str]:
    primary = (override_model or get_primary_model()).strip()
    primary = _RETIRED_GROQ_MODELS.get(primary, primary)
    fallback = get_fallback_model().strip()
    fallback = _RETIRED_GROQ_MODELS.get(fallback, fallback)
    models = [primary]
    if fallback and fallback not in models:
        models.append(fallback)
    return models


class GroqLLMClient:
    """Thin, replaceable wrapper around the official Groq SDK."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        timeout: float | None = None,
        model: str | None = None,
    ):
        self._api_key = (api_key if api_key is not None else get_groq_api_key()).strip()
        self._timeout = timeout if timeout is not None else get_request_timeout()
        self._models = _resolve_models(model)

    def _build_sdk_client(self):
        if not self._api_key:
            raise AIConfigurationError("Groq API key is not configured.")
        from groq import Groq

        return Groq(api_key=self._api_key, timeout=self._timeout)

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> CompletionResult:
        """Execute a non-streaming chat completion with model fallback."""
        client = self._build_sdk_client()
        temp = temperature if temperature is not None else get_temperature()
        tokens = max_tokens if max_tokens is not None else get_max_tokens()

        last_error: Exception | None = None
        for model_name in self._models:
            try:
                response = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=temp,
                    max_tokens=tokens,
                )
                content = (response.choices[0].message.content or "").strip()
                usage = {}
                if getattr(response, "usage", None) is not None:
                    usage = {
                        "prompt_tokens": getattr(response.usage, "prompt_tokens", 0),
                        "completion_tokens": getattr(response.usage, "completion_tokens", 0),
                        "total_tokens": getattr(response.usage, "total_tokens", 0),
                    }
                if not content:
                    raise AIProviderError("Empty response received from Groq.")
                return CompletionResult(content=content, model=model_name, usage=usage)
            except Exception as exc:
                last_error = exc
                mapped = self._map_exception(exc, model_name)
                # Do not retry on auth/config errors.
                if isinstance(mapped, AIConfigurationError):
                    raise mapped from exc
                logger.warning("Groq completion failed on model=%s (%s); trying fallback if available.", model_name, type(exc).__name__)
                continue

        raise self._map_exception(last_error, self._models[-1]) from last_error

    def stream(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> Iterator[tuple[str, str]]:
        """Yield (delta_text, model_name) chunks from a streaming Groq completion."""
        client = self._build_sdk_client()
        temp = temperature if temperature is not None else get_temperature()
        tokens = max_tokens if max_tokens is not None else get_max_tokens()

        last_error: Exception | None = None
        for model_name in self._models:
            try:
                stream_resp = client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    temperature=temp,
                    max_tokens=tokens,
                    stream=True,
                )
                emitted = False
                for chunk in stream_resp:
                    choices = getattr(chunk, "choices", None) or []
                    if not choices:
                        continue
                    delta = getattr(choices[0], "delta", None)
                    text = getattr(delta, "content", None) if delta else None
                    if text:
                        emitted = True
                        yield text, model_name
                if not emitted:
                    raise AIProviderError("Empty stream received from Groq.")
                return
            except Exception as exc:
                last_error = exc
                mapped = self._map_exception(exc, model_name)
                if isinstance(mapped, AIConfigurationError):
                    raise mapped from exc
                logger.warning("Groq stream failed on model=%s (%s); trying fallback if available.", model_name, type(exc).__name__)
                continue

        raise self._map_exception(last_error, self._models[-1]) from last_error

    @staticmethod
    def _map_exception(exc: Exception | None, model_name: str) -> Exception:
        if exc is None:
            return AIProviderError("Unknown Groq error.")
        if isinstance(exc, (AIConfigurationError, AITimeoutError, AIRateLimitError, AIProviderError)):
            return exc

        name = type(exc).__name__.lower()
        msg = str(exc).lower()
        if "authentication" in name or "api_key" in msg or "401" in msg:
            return AIConfigurationError("Groq authentication failed.")
        if "timeout" in name or "timed out" in msg:
            return AITimeoutError("Groq request timed out.")
        if "ratelimit" in name or "429" in msg or "rate limit" in msg:
            return AIRateLimitError("Groq rate limit exceeded. Please try again shortly.")
        return AIProviderError(f"Groq request failed on {model_name}.")
