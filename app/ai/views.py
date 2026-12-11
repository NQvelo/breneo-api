"""DRF API views for Breneo AI conversations and messages."""

from __future__ import annotations

import json
import logging

from django.db.models import Count
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from app.ai.exceptions import BreneoAIError
from app.ai.serializers import (
    AIConversationCreateSerializer,
    AIConversationDetailSerializer,
    AIConversationListSerializer,
    AIMessageSerializer,
    SendMessageSerializer,
)
from app.ai.service import BreneoAIService
from app.models import AIConversation

logger = logging.getLogger(__name__)


def _error_response(exc: BreneoAIError) -> Response:
    return Response(
        {"error": {"code": exc.code, "message": str(exc)}},
        status=exc.http_status,
    )


class AIConversationListCreateView(APIView):
    """GET /api/ai/conversations/ and POST /api/ai/conversations/."""

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        conversations = (
            AIConversation.objects.filter(user=request.user, is_archived=False)
            .annotate(message_count=Count("messages"))
            .order_by("-updated_at")
        )
        serializer = AIConversationListSerializer(conversations, many=True)
        return Response({"conversations": serializer.data}, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = AIConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = AIConversation.objects.create(
            user=request.user,
            title=serializer.validated_data.get("title", ""),
            language=serializer.validated_data.get("language", "ka"),
        )
        detail = AIConversationDetailSerializer(conversation)
        return Response(detail.data, status=status.HTTP_201_CREATED)


class AIConversationDetailView(APIView):
    """GET /api/ai/conversations/{id}/ and DELETE /api/ai/conversations/{id}/."""

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, conversation_id):
        conversation = get_object_or_404(
            AIConversation.objects.prefetch_related("messages"),
            id=conversation_id,
            user=request.user,
        )
        serializer = AIConversationDetailSerializer(conversation)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, conversation_id):
        conversation = get_object_or_404(
            AIConversation,
            id=conversation_id,
            user=request.user,
        )
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AIMessageCreateView(APIView):
    """POST /api/ai/conversations/{id}/messages/ (JSON or SSE streaming)."""

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, conversation_id):
        conversation = get_object_or_404(
            AIConversation,
            id=conversation_id,
            user=request.user,
        )
        serializer = SendMessageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        content = serializer.validated_data["content"]
        stream = serializer.validated_data["stream"]
        input_mode = serializer.validated_data["input_mode"]

        service = BreneoAIService()

        if stream:
            return self._stream_response(
                service=service,
                user=request.user,
                conversation=conversation,
                content=content,
                input_mode=input_mode,
            )

        try:
            payload = service.send_message(
                user=request.user,
                conversation=conversation,
                content=content,
                input_mode=input_mode,
            )
        except BreneoAIError as exc:
            logger.warning("Breneo AI error (%s): %s", exc.code, exc)
            return _error_response(exc)

        return Response(
            {
                "conversation_id": str(conversation.id),
                "user_message": AIMessageSerializer(payload.user_message).data,
                "assistant_message": AIMessageSerializer(payload.assistant_message).data,
                "sources": payload.sources,
                "out_of_scope": payload.out_of_scope,
            },
            status=status.HTTP_201_CREATED,
        )

    @staticmethod
    def _stream_response(
        *,
        service: BreneoAIService,
        user,
        conversation: AIConversation,
        content: str,
        input_mode: str,
    ) -> StreamingHttpResponse:
        def event_stream():
            try:
                for event in service.stream_message(
                    user=user,
                    conversation=conversation,
                    content=content,
                    input_mode=input_mode,
                ):
                    event_name = event.get("event", "message")
                    yield f"event: {event_name}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
            except BreneoAIError as exc:
                logger.warning("Breneo AI stream error (%s): %s", exc.code, exc)
                err_payload = {"event": "error", "code": exc.code, "message": str(exc)}
                yield f"event: error\ndata: {json.dumps(err_payload, ensure_ascii=False)}\n\n"

        response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response
