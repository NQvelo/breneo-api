"""Per-user rate limiting for Breneo AI endpoints."""

from __future__ import annotations

from django.core.cache import cache

from app.ai.config import get_rate_limit_per_minute
from app.ai.exceptions import AIRateLimitError


def enforce_user_rate_limit(user_id: int) -> None:
    """Enforce a sliding/fixed 60-second per-user request limit."""
    limit = get_rate_limit_per_minute()
    if limit <= 0:
        return

    key = f"breneo_ai:rl:{user_id}"
    added = cache.add(key, 1, timeout=60)
    if added:
        return

    try:
        current = cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=60)
        return

    if current > limit:
        raise AIRateLimitError(
            "Too many AI requests. Please wait a moment before sending another message."
        )
