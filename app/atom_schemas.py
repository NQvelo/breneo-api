"""Pydantic schemas for Atom JSONB fields (content_cards, quiz_data, lessons)."""

from enum import Enum

from pydantic import BaseModel, Field, TypeAdapter, ValidationError, field_validator, model_validator

MAX_CONTENT_CARDS = 10
MAX_QUIZ_QUESTIONS = 20


class ContentType(str, Enum):
    MARKDOWN = "markdown"
    CODE = "code"
    MATH_FORMULA = "math_formula"
    RICH_TEXT = "rich_text"


class ContentCardSchema(BaseModel):
    card_index: int = Field(ge=0)
    content_type: ContentType
    content_body: str = Field(min_length=1)


class QuizQuestionSchema(BaseModel):
    question: str | None = None
    options: list[str] = Field(min_length=3, max_length=3)
    correct_index: int = Field(ge=0, le=2)
    explanation: str = Field(min_length=1)

    @field_validator("question")
    @classmethod
    def validate_question_not_empty(cls, question: str | None) -> str | None:
        if question is not None and not question.strip():
            raise ValueError("Quiz question must be a non-empty string.")
        return question

    @field_validator("options")
    @classmethod
    def validate_options_not_empty(cls, options: list[str]) -> list[str]:
        if any(not option.strip() for option in options):
            raise ValueError("Each quiz option must be a non-empty string.")
        return options


# Backwards-compatible alias for single-question quiz payloads.
QuizDataSchema = QuizQuestionSchema


class MultiQuestionQuizSchema(BaseModel):
    questions: list[QuizQuestionSchema] = Field(min_length=1, max_length=MAX_QUIZ_QUESTIONS)


class ContentCardsListSchema(BaseModel):
    cards: list[ContentCardSchema] = Field(min_length=1, max_length=MAX_CONTENT_CARDS)

    @model_validator(mode="after")
    def validate_card_indices(self) -> "ContentCardsListSchema":
        indices = [card.card_index for card in self.cards]
        if len(indices) != len(set(indices)):
            raise ValueError("content_cards must have unique card_index values.")
        expected = list(range(len(self.cards)))
        if sorted(indices) != expected:
            raise ValueError(
                "content_cards card_index values must be sequential starting at 0."
            )
        return self


class LessonSchema(BaseModel):
    title: str = Field(min_length=1)
    content_cards: list[ContentCardSchema] = Field(
        default_factory=list,
        max_length=MAX_CONTENT_CARDS,
    )
    quiz_data: dict | None = None

    @field_validator("title")
    @classmethod
    def validate_title_not_empty(cls, title: str) -> str:
        if not title.strip():
            raise ValueError("Lesson title must be a non-empty string.")
        return title

    @model_validator(mode="after")
    def validate_lesson_contents(self) -> "LessonSchema":
        if self.content_cards:
            indices = [card.card_index for card in self.content_cards]
            if len(indices) != len(set(indices)):
                raise ValueError("Lesson content_cards must have unique card_index values.")
            expected = list(range(len(self.content_cards)))
            if sorted(indices) != expected:
                raise ValueError(
                    "Lesson content_cards card_index values must be sequential starting at 0."
                )
        if self.quiz_data:
            self.quiz_data = validate_quiz_data(self.quiz_data)
        return self


_content_cards_adapter = TypeAdapter(list[ContentCardSchema])
_quiz_data_adapter = TypeAdapter(QuizQuestionSchema)
_multi_quiz_adapter = TypeAdapter(MultiQuestionQuizSchema)
_lessons_adapter = TypeAdapter(list[LessonSchema])


def validate_content_cards(data: object) -> list[dict]:
    """Validate and normalize content_cards JSONB payload (1 to 10 cards)."""
    if not isinstance(data, list):
        raise ValidationError.from_exception_data(
            "ContentCards",
            [{"type": "list_type", "loc": (), "input": data, "ctx": {"error": "Must be a list."}}],
        )
    parsed = ContentCardsListSchema(cards=_content_cards_adapter.validate_python(data))
    return [card.model_dump(mode="json") for card in parsed.cards]


def validate_quiz_data(data: object) -> dict:
    """
    Validate and normalize quiz_data JSONB payload.

    Accepts either:
    - Multi-question format: {"questions": [{question?, options, correct_index, explanation}, ...]} (1..20)
    - Legacy single-question format: {question?, options, correct_index, explanation}
    """
    if not isinstance(data, dict):
        raise ValidationError.from_exception_data(
            "QuizData",
            [{"type": "dict_type", "loc": (), "input": data, "ctx": {"error": "Must be an object."}}],
        )
    if "questions" in data:
        return _multi_quiz_adapter.validate_python(data).model_dump(
            mode="json", exclude_none=True
        )
    return _quiz_data_adapter.validate_python(data).model_dump(
        mode="json", exclude_none=True
    )


def validate_lessons(data: object) -> list[dict]:
    """Validate and normalize lessons JSONB payload."""
    if not isinstance(data, list):
        raise ValidationError.from_exception_data(
            "Lessons",
            [{"type": "list_type", "loc": (), "input": data, "ctx": {"error": "Must be a list."}}],
        )
    parsed = _lessons_adapter.validate_python(data)
    return [lesson.model_dump(mode="json", exclude_none=True) for lesson in parsed]


def extract_quiz_questions(quiz_data: object) -> list[QuizQuestionSchema]:
    """Normalize validated single- or multi-question quiz_data into a list of QuizQuestionSchema."""
    validated = validate_quiz_data(quiz_data)
    if "questions" in validated:
        return MultiQuestionQuizSchema.model_validate(validated).questions
    return [QuizQuestionSchema.model_validate(validated)]


def format_pydantic_errors(exc: ValidationError) -> list[str]:
    """Convert Pydantic errors into human-readable strings for API responses."""
    messages = []
    for error in exc.errors():
        loc = ".".join(str(part) for part in error.get("loc", ()))
        msg = error.get("msg", "Invalid value.")
        messages.append(f"{loc}: {msg}" if loc else msg)
    return messages


def default_content_cards() -> list:
    """Callable default for Atom.content_cards (returns a new empty list)."""
    return []


def default_quiz_data() -> dict:
    """Callable default for Atom.quiz_data (returns a new empty dict)."""
    return {}


def default_lessons() -> list:
    """Callable default for Atom.lessons (returns a new empty list)."""
    return []
