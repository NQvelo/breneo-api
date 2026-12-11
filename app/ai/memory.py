"""Conversation history windowing and token-budget management."""

from __future__ import annotations

from app.ai.config import get_max_history_chars, get_max_history_messages
from app.models import AIConversation, AIMessage


def load_windowed_history(conversation: AIConversation) -> list[dict[str, str]]:
    """Return recent user/assistant messages bounded by count and character budget."""
    max_msgs = get_max_history_messages()
    max_chars = get_max_history_chars()

    recent = list(
        conversation.messages.filter(
            role__in=[AIMessage.ROLE_USER, AIMessage.ROLE_ASSISTANT]
        )
        .order_by("-created_at")[:max_msgs]
    )
    recent.reverse()

    selected: list[dict[str, str]] = []
    total_chars = 0
    # Walk newest-to-oldest when enforcing char budget, then restore chronological order.
    for msg in reversed(recent):
        content = msg.content or ""
        if total_chars + len(content) > max_chars and selected:
            break
        selected.append({"role": msg.role, "content": content})
        total_chars += len(content)

    selected.reverse()
    return selected


def derive_conversation_title(first_message: str, max_len: int = 80) -> str:
    """Create a concise conversation title from the first user message."""
    cleaned = " ".join((first_message or "").split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"
