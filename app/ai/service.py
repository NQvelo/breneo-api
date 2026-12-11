"""Core Breneo AI conversational orchestrator."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterator

from django.db import transaction
from django.utils import timezone

from app.ai.client import GroqLLMClient
from app.ai.guardrails import run_guardrails
from app.ai.memory import derive_conversation_title, load_windowed_history
from app.ai.platform_context import PlatformContextService
from app.ai.prompts import build_system_prompt
from app.ai.rag import KnowledgeRetriever
from app.ai.rate_limit import enforce_user_rate_limit
from app.models import AIConversation, AIMessage

logger = logging.getLogger(__name__)


@dataclass
class AIResponsePayload:
    """Structured response returned after processing a user message."""

    user_message: AIMessage
    assistant_message: AIMessage
    sources: list[dict] = field(default_factory=list)
    out_of_scope: bool = False


class BreneoAIService:
    """Coordinates guardrails, RAG, platform context, history, and Groq inference."""

    def __init__(
        self,
        *,
        llm_client: GroqLLMClient | None = None,
        retriever: KnowledgeRetriever | None = None,
        platform_service: PlatformContextService | None = None,
    ):
        self._llm = llm_client or GroqLLMClient()
        self._retriever = retriever or KnowledgeRetriever()
        self._platform = platform_service or PlatformContextService()

    def send_message(
        self,
        *,
        user,
        conversation: AIConversation,
        content: str,
        input_mode: str = AIMessage.INPUT_TEXT,
    ) -> AIResponsePayload:
        """Process a user message synchronously and persist both turns."""
        enforce_user_rate_limit(user.id)
        guard = run_guardrails(content)

        # Persist user message first inside a short transaction.
        with transaction.atomic():
            user_msg = AIMessage.objects.create(
                conversation=conversation,
                role=AIMessage.ROLE_USER,
                content=guard.cleaned_text,
                input_mode=input_mode,
            )
            self._update_conversation_metadata(conversation, guard.cleaned_text, guard.language)

        if guard.blocked_as_out_of_scope:
            with transaction.atomic():
                assistant_msg = AIMessage.objects.create(
                    conversation=conversation,
                    role=AIMessage.ROLE_ASSISTANT,
                    content=guard.canned_response,
                    input_mode=input_mode,
                    metadata={
                        "out_of_scope": True,
                        "injection_detected": guard.injection_detected,
                        "language": guard.language,
                    },
                )
            return AIResponsePayload(
                user_message=user_msg,
                assistant_message=assistant_msg,
                sources=[],
                out_of_scope=True,
            )

        messages, sources, rag_used = self._prepare_llm_messages(
            user=user,
            conversation=conversation,
            latest_query=guard.cleaned_text,
            language=guard.language,
            input_mode=input_mode,
        )

        result = self._llm.complete(messages)

        with transaction.atomic():
            assistant_msg = AIMessage.objects.create(
                conversation=conversation,
                role=AIMessage.ROLE_ASSISTANT,
                content=result.content,
                input_mode=input_mode,
                sources=sources,
                metadata={
                    "model": result.model,
                    "usage": result.usage,
                    "rag_used": rag_used,
                    "language": guard.language,
                    "out_of_scope": False,
                },
            )
            AIConversation.objects.filter(pk=conversation.pk).update(updated_at=timezone.now())

        return AIResponsePayload(
            user_message=user_msg,
            assistant_message=assistant_msg,
            sources=sources,
            out_of_scope=False,
        )

    def stream_message(
        self,
        *,
        user,
        conversation: AIConversation,
        content: str,
        input_mode: str = AIMessage.INPUT_TEXT,
    ) -> Iterator[dict]:
        """Stream assistant response events (deltas + final metadata) and persist to DB."""
        enforce_user_rate_limit(user.id)
        guard = run_guardrails(content)

        with transaction.atomic():
            user_msg = AIMessage.objects.create(
                conversation=conversation,
                role=AIMessage.ROLE_USER,
                content=guard.cleaned_text,
                input_mode=input_mode,
            )
            self._update_conversation_metadata(conversation, guard.cleaned_text, guard.language)

        if guard.blocked_as_out_of_scope:
            with transaction.atomic():
                assistant_msg = AIMessage.objects.create(
                    conversation=conversation,
                    role=AIMessage.ROLE_ASSISTANT,
                    content=guard.canned_response,
                    input_mode=input_mode,
                    metadata={
                        "out_of_scope": True,
                        "injection_detected": guard.injection_detected,
                        "language": guard.language,
                    },
                )
            yield {"event": "delta", "text": guard.canned_response}
            yield {
                "event": "done",
                "user_message_id": str(user_msg.id),
                "assistant_message_id": str(assistant_msg.id),
                "sources": [],
                "out_of_scope": True,
            }
            return

        messages, sources, rag_used = self._prepare_llm_messages(
            user=user,
            conversation=conversation,
            latest_query=guard.cleaned_text,
            language=guard.language,
            input_mode=input_mode,
        )

        chunks: list[str] = []
        model_used = ""
        for delta, model_name in self._llm.stream(messages):
            model_used = model_name
            chunks.append(delta)
            yield {"event": "delta", "text": delta}

        full_text = "".join(chunks).strip()
        with transaction.atomic():
            assistant_msg = AIMessage.objects.create(
                conversation=conversation,
                role=AIMessage.ROLE_ASSISTANT,
                content=full_text,
                input_mode=input_mode,
                sources=sources,
                metadata={
                    "model": model_used,
                    "rag_used": rag_used,
                    "language": guard.language,
                    "out_of_scope": False,
                    "streamed": True,
                },
            )
            AIConversation.objects.filter(pk=conversation.pk).update(updated_at=timezone.now())

        yield {
            "event": "done",
            "user_message_id": str(user_msg.id),
            "assistant_message_id": str(assistant_msg.id),
            "sources": sources,
            "out_of_scope": False,
        }

    def _prepare_llm_messages(
        self,
        *,
        user,
        conversation: AIConversation,
        latest_query: str,
        language: str,
        input_mode: str = AIMessage.INPUT_TEXT,
    ) -> tuple[list[dict[str, str]], list[dict], bool]:
        rag_result = self._retriever.retrieve(latest_query, language=language)
        platform_result = self._platform.build_context(user, latest_query)

        system_prompt = build_system_prompt(
            rag_context=rag_result.context_text,
            platform_context=platform_result.context_text,
            language_hint=language,
            input_mode=input_mode,
        )
        history = load_windowed_history(conversation)
        messages = [{"role": "system", "content": system_prompt}, *history]
        combined_sources = rag_result.sources + platform_result.sources
        return messages, combined_sources, rag_result.used_rag

    @staticmethod
    def _update_conversation_metadata(
        conversation: AIConversation, first_text: str, language: str
    ) -> None:
        update_fields = ["language", "updated_at"]
        conversation.language = language
        if not conversation.title:
            conversation.title = derive_conversation_title(first_text)
            update_fields.append("title")
        conversation.save(update_fields=update_fields)
