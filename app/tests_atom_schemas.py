from django.test import SimpleTestCase
from pydantic import ValidationError as PydanticValidationError

from app.atom_schemas import (
    MAX_CONTENT_CARDS,
    MAX_QUIZ_QUESTIONS,
    format_pydantic_errors,
    validate_content_cards,
    validate_lessons,
    validate_quiz_data,
)


def _make_card(idx: int) -> dict:
    return {
        "card_index": idx,
        "content_type": "markdown",
        "content_body": f"Card {idx}",
    }


def _make_question(idx: int) -> dict:
    return {
        "question": f"Question {idx + 1}?",
        "options": [f"A{idx}", f"B{idx}", f"C{idx}"],
        "correct_index": idx % 3,
        "explanation": f"Explanation {idx + 1}.",
    }


class AtomSchemaTests(SimpleTestCase):
    def test_validate_content_cards_success(self):
        cards = validate_content_cards(
            [
                {"card_index": 0, "content_type": "markdown", "content_body": "Hi"},
                {"card_index": 1, "content_type": "code", "content_body": "x = 1"},
            ]
        )
        self.assertEqual(len(cards), 2)
        self.assertEqual(cards[0]["content_type"], "markdown")

    def test_validate_content_cards_allows_up_to_10(self):
        cards = validate_content_cards([_make_card(i) for i in range(MAX_CONTENT_CARDS)])
        self.assertEqual(len(cards), 10)

    def test_validate_content_cards_rejects_more_than_10(self):
        with self.assertRaises(PydanticValidationError):
            validate_content_cards([_make_card(i) for i in range(MAX_CONTENT_CARDS + 1)])

    def test_validate_content_cards_rejects_bad_index(self):
        with self.assertRaises(PydanticValidationError):
            validate_content_cards(
                [
                    {"card_index": 0, "content_type": "markdown", "content_body": "Hi"},
                    {"card_index": 2, "content_type": "code", "content_body": "x = 1"},
                ]
            )

    def test_validate_quiz_data_success(self):
        quiz = validate_quiz_data(
            {
                "options": ["A", "B", "C"],
                "correct_index": 1,
                "explanation": "Because B.",
            }
        )
        self.assertEqual(quiz["correct_index"], 1)

    def test_validate_quiz_data_multi_question_up_to_20(self):
        quiz = validate_quiz_data(
            {"questions": [_make_question(i) for i in range(MAX_QUIZ_QUESTIONS)]}
        )
        self.assertEqual(len(quiz["questions"]), 20)

    def test_validate_quiz_data_rejects_more_than_20_questions(self):
        with self.assertRaises(PydanticValidationError):
            validate_quiz_data(
                {"questions": [_make_question(i) for i in range(MAX_QUIZ_QUESTIONS + 1)]}
            )

    def test_validate_quiz_data_rejects_empty_questions_list(self):
        with self.assertRaises(PydanticValidationError):
            validate_quiz_data({"questions": []})

    def test_validate_quiz_data_rejects_wrong_option_count(self):
        with self.assertRaises(PydanticValidationError):
            validate_quiz_data(
                {
                    "options": ["A", "B"],
                    "correct_index": 0,
                    "explanation": "Nope.",
                }
            )

    def test_validate_lessons_success_with_max_cards_and_quiz_questions(self):
        lessons = validate_lessons(
            [
                {
                    "title": "Lesson 1",
                    "content_cards": [_make_card(i) for i in range(MAX_CONTENT_CARDS)],
                    "quiz_data": {
                        "questions": [
                            _make_question(i) for i in range(MAX_QUIZ_QUESTIONS)
                        ]
                    },
                }
            ]
        )
        self.assertEqual(len(lessons), 1)
        self.assertEqual(len(lessons[0]["content_cards"]), 10)
        self.assertEqual(len(lessons[0]["quiz_data"]["questions"]), 20)

    def test_validate_lessons_rejects_more_than_10_content_cards(self):
        with self.assertRaises(PydanticValidationError):
            validate_lessons(
                [
                    {
                        "title": "Too many cards",
                        "content_cards": [
                            _make_card(i) for i in range(MAX_CONTENT_CARDS + 1)
                        ],
                    }
                ]
            )

    def test_validate_lessons_rejects_more_than_20_quiz_questions(self):
        with self.assertRaises(PydanticValidationError):
            validate_lessons(
                [
                    {
                        "title": "Too many questions",
                        "quiz_data": {
                            "questions": [
                                _make_question(i) for i in range(MAX_QUIZ_QUESTIONS + 1)
                            ]
                        },
                    }
                ]
            )

    def test_format_pydantic_errors(self):
        try:
            validate_quiz_data({"options": ["A"], "correct_index": 0, "explanation": ""})
        except PydanticValidationError as exc:
            messages = format_pydantic_errors(exc)
            self.assertTrue(messages)
