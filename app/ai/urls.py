"""URL routing for Breneo AI endpoints."""

from django.urls import path

from app.ai.views import (
    AIConversationDetailView,
    AIConversationListCreateView,
    AIMessageCreateView,
    AITextToSpeechView,
    AIVoiceTurnView,
)

urlpatterns = [
    path(
        "conversations/",
        AIConversationListCreateView.as_view(),
        name="ai-conversation-list-create",
    ),
    path(
        "conversations/<uuid:conversation_id>/",
        AIConversationDetailView.as_view(),
        name="ai-conversation-detail",
    ),
    path(
        "conversations/<uuid:conversation_id>/messages/",
        AIMessageCreateView.as_view(),
        name="ai-message-create",
    ),
    path(
        "conversations/<uuid:conversation_id>/voice/",
        AIVoiceTurnView.as_view(),
        name="ai-voice-turn",
    ),
    path(
        "tts/",
        AITextToSpeechView.as_view(),
        name="ai-tts",
    ),
]
