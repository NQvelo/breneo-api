"""DRF serializers for Breneo AI conversations and messages."""

from __future__ import annotations

from rest_framework import serializers

from app.ai.config import get_max_input_chars
from app.models import AIConversation, AIMessage


class AIMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIMessage
        fields = [
            "id",
            "role",
            "content",
            "input_mode",
            "sources",
            "metadata",
            "created_at",
        ]
        read_only_fields = fields


class AIConversationListSerializer(serializers.ModelSerializer):
    message_count = serializers.IntegerField(read_only=True)
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = AIConversation
        fields = [
            "id",
            "title",
            "language",
            "is_archived",
            "message_count",
            "last_message",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_last_message(self, obj: AIConversation) -> str:
        last_msg = obj.messages.order_by("-created_at").values_list("content", flat=True).first()
        return (last_msg or "")[:160]


class AIConversationDetailSerializer(serializers.ModelSerializer):
    messages = AIMessageSerializer(many=True, read_only=True)

    class Meta:
        model = AIConversation
        fields = [
            "id",
            "title",
            "language",
            "is_archived",
            "messages",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class AIConversationCreateSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    language = serializers.ChoiceField(choices=["ka", "en"], required=False, default="ka")


class SendMessageSerializer(serializers.Serializer):
    content = serializers.CharField(trim_whitespace=True)
    stream = serializers.BooleanField(required=False, default=False)
    input_mode = serializers.ChoiceField(
        choices=[AIMessage.INPUT_TEXT, AIMessage.INPUT_VOICE],
        required=False,
        default=AIMessage.INPUT_TEXT,
    )

    def validate_content(self, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("Message content cannot be empty.")
        max_chars = get_max_input_chars()
        if len(cleaned) > max_chars:
            raise serializers.ValidationError(
                f"Message exceeds maximum allowed length of {max_chars} characters."
            )
        return cleaned


class TextToSpeechSerializer(serializers.Serializer):
    text = serializers.CharField(trim_whitespace=True)
    language = serializers.ChoiceField(choices=["ka", "en"], required=False, default="ka")

    def validate_text(self, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("Text cannot be empty.")
        max_chars = get_max_input_chars()
        if len(cleaned) > max_chars:
            raise serializers.ValidationError(
                f"Text exceeds maximum allowed length of {max_chars} characters."
            )
        return cleaned


class VoiceTurnSerializer(serializers.Serializer):
    audio = serializers.FileField()
    language = serializers.ChoiceField(choices=["ka", "en"], required=False, allow_blank=True, default="")
    synthesize_audio = serializers.BooleanField(required=False, default=True)
