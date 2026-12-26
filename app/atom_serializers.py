from rest_framework import serializers

from .atom_schemas import MAX_QUIZ_QUESTIONS
from .atom_service import build_path_atoms_preview, list_profession_atoms
from .models import Atom, UserProgress


def _sanitize_quiz_for_client(quiz_data: object) -> dict:
    """Return quiz options (and question text) without answer keys."""
    if not isinstance(quiz_data, dict):
        return {"options": []}
    if isinstance(quiz_data.get("questions"), list):
        sanitized_questions = []
        for item in quiz_data["questions"]:
            if not isinstance(item, dict):
                continue
            entry = {"options": item.get("options", [])}
            if "question" in item and item["question"] is not None:
                entry["question"] = item["question"]
            sanitized_questions.append(entry)
        return {"questions": sanitized_questions}
    entry = {"options": quiz_data.get("options", [])}
    if "question" in quiz_data and quiz_data["question"] is not None:
        entry["question"] = quiz_data["question"]
    return entry


class AtomQuizClientSerializer(serializers.Serializer):
    """Quiz payload for clients — options only (no answer key before submit)."""

    question = serializers.CharField(required=False, allow_null=True)
    options = serializers.ListField(child=serializers.CharField(), required=False)
    questions = serializers.ListField(child=serializers.DictField(), required=False)


class AtomPathItemSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    title = serializers.CharField()
    sequence_order = serializers.IntegerField()
    status = serializers.ChoiceField(choices=["locked", "available", "completed"])


class ProfessionAtomPathSerializer(serializers.Serializer):
    profession_id = serializers.IntegerField()
    profession_title = serializers.CharField()
    atoms = AtomPathItemSerializer(many=True)
    current_atom_id = serializers.IntegerField(allow_null=True)
    completed_count = serializers.IntegerField()
    total_count = serializers.IntegerField()


class AtomDetailSerializer(serializers.ModelSerializer):
    profession_id = serializers.IntegerField(source="profession.id", read_only=True)
    profession_title = serializers.CharField(source="profession.title", read_only=True)
    quiz = serializers.SerializerMethodField()
    lessons = serializers.SerializerMethodField()
    total_atoms = serializers.SerializerMethodField()
    path_atoms = serializers.SerializerMethodField()

    class Meta:
        model = Atom
        fields = [
            "id",
            "profession_id",
            "profession_title",
            "title",
            "sequence_order",
            "content_cards",
            "lessons",
            "quiz",
            "total_atoms",
            "path_atoms",
        ]

    def get_quiz(self, obj: Atom) -> dict:
        return _sanitize_quiz_for_client(obj.quiz_data)

    def get_lessons(self, obj: Atom) -> list[dict]:
        raw_lessons = obj.lessons if isinstance(obj.lessons, list) else []
        sanitized = []
        for lesson in raw_lessons:
            if not isinstance(lesson, dict):
                continue
            item = {
                "title": lesson.get("title", ""),
                "content_cards": lesson.get("content_cards", []),
            }
            if lesson.get("quiz_data"):
                item["quiz"] = _sanitize_quiz_for_client(lesson["quiz_data"])
            sanitized.append(item)
        return sanitized

    def get_total_atoms(self, obj: Atom) -> int:
        return Atom.objects.filter(profession_id=obj.profession_id).count()

    def get_path_atoms(self, obj: Atom) -> list[dict]:
        return build_path_atoms_preview(list_profession_atoms(obj.profession))


class AtomCheckQuestionSerializer(serializers.Serializer):
    question_index = serializers.IntegerField(min_value=0)
    selected_option_index = serializers.IntegerField(min_value=0, max_value=2)


class AtomCheckQuestionResultSerializer(serializers.Serializer):
    atom_id = serializers.IntegerField()
    question_index = serializers.IntegerField()
    selected_option_index = serializers.IntegerField()
    is_correct = serializers.BooleanField()
    correct_index = serializers.IntegerField()
    explanation = serializers.CharField()


class AtomSubmitSerializer(serializers.Serializer):
    selected_option_index = serializers.IntegerField(
        min_value=0, max_value=2, required=False
    )
    selected_option_indexes = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=2),
        min_length=1,
        max_length=MAX_QUIZ_QUESTIONS,
        required=False,
    )

    def validate(self, attrs):
        has_single = "selected_option_index" in attrs
        has_multi = "selected_option_indexes" in attrs
        if has_single == has_multi:
            raise serializers.ValidationError(
                "Provide exactly one of 'selected_option_index' or 'selected_option_indexes'."
            )
        return attrs


class AtomQuestionResultSerializer(serializers.Serializer):
    question_index = serializers.IntegerField()
    is_correct = serializers.BooleanField()
    correct_index = serializers.IntegerField()
    explanation = serializers.CharField()


class AtomSubmitResultSerializer(serializers.Serializer):
    atom_id = serializers.IntegerField()
    profession_id = serializers.IntegerField()
    score_percentage = serializers.FloatField()
    is_completed = serializers.BooleanField()
    requires_retake = serializers.BooleanField()
    passed = serializers.BooleanField()
    is_correct = serializers.BooleanField()
    correct_index = serializers.IntegerField()
    explanation = serializers.CharField()
    correct_count = serializers.IntegerField()
    total_questions = serializers.IntegerField()
    results = AtomQuestionResultSerializer(many=True)
    last_attempted_at = serializers.DateTimeField()


class UserProgressSerializer(serializers.ModelSerializer):
    atom_id = serializers.IntegerField(source="atom.id", read_only=True)

    class Meta:
        model = UserProgress
        fields = [
            "atom_id",
            "score_percentage",
            "is_completed",
            "requires_retake",
            "last_attempted_at",
        ]
