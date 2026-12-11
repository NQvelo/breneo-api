"""Domain exceptions for Breneo AI."""

from __future__ import annotations


class BreneoAIError(Exception):
    """Base exception for Breneo AI backend errors."""

    code = "ai_error"
    http_status = 500


class AIConfigurationError(BreneoAIError):
    """Raised when Groq API credentials or configuration are missing/invalid."""

    code = "ai_not_configured"
    http_status = 503


class AITimeoutError(BreneoAIError):
    """Raised when the Groq API request times out."""

    code = "ai_timeout"
    http_status = 504


class AIRateLimitError(BreneoAIError):
    """Raised when the user or upstream provider exceeds rate limits."""

    code = "rate_limit_exceeded"
    http_status = 429


class AIProviderError(BreneoAIError):
    """Raised when Groq fails with an upstream error."""

    code = "ai_provider_error"
    http_status = 503


class AIValidationError(BreneoAIError):
    """Raised when user input fails validation (empty, too long, invalid)."""

    code = "invalid_input"
    http_status = 400
