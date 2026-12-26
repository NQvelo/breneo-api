from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from app.admin import AtomAdminForm
from app.models import Atom, Profession, UserProgress


SAMPLE_CARDS = [
    {
        "card_index": 0,
        "content_type": "markdown",
        "content_body": "# Hello React\nWelcome to components.",
    },
    {
        "card_index": 1,
        "content_type": "code",
        "content_body": "function App() { return <h1>Hi</h1>; }",
    },
]

SAMPLE_QUIZ = {
    "options": ["A component", "A function", "A database"],
    "correct_index": 0,
    "explanation": "React UI is built from components.",
}


def _create_profession_with_atoms(title="Atom Test Profession"):
    profession = Profession.objects.create(
        title=title,
        description="Intro to React",
    )
    atom1 = Atom.objects.create(
        profession=profession,
        title="What is React?",
        sequence_order=1,
        content_cards=SAMPLE_CARDS,
        quiz_data=SAMPLE_QUIZ,
    )
    atom2 = Atom.objects.create(
        profession=profession,
        title="JSX Basics",
        sequence_order=2,
        content_cards=[
            {
                "card_index": 0,
                "content_type": "markdown",
                "content_body": "JSX looks like HTML.",
            }
        ],
        quiz_data={
            "options": ["JavaScript XML", "JSON XML", "Java Syntax"],
            "correct_index": 0,
            "explanation": "JSX stands for JavaScript XML.",
        },
    )
    return profession, atom1, atom2


class AtomAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="atom_user",
            email="atom@example.com",
            password="pass12345",
        )
        self.client = APIClient()
        self.profession, self.atom1, self.atom2 = _create_profession_with_atoms()

    def test_next_atom_requires_auth(self):
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/next-atom/"
        )
        self.assertEqual(response.status_code, 401)

    def test_next_atom_returns_first_atom(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/next-atom/"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], self.atom1.id)
        self.assertEqual(body["sequence_order"], 1)
        self.assertEqual(body["profession_id"], self.profession.id)
        self.assertEqual(len(body["content_cards"]), 2)
        self.assertEqual(body["quiz"]["options"], SAMPLE_QUIZ["options"])
        self.assertNotIn("correct_index", body["quiz"])
        self.assertNotIn("explanation", body["quiz"])
        self.assertEqual(body["total_atoms"], 2)
        self.assertEqual(len(body["path_atoms"]), 2)
        self.assertEqual(body["path_atoms"][0]["id"], self.atom1.id)
        self.assertEqual(body["path_atoms"][1]["title"], self.atom2.title)

    def test_profession_atoms_list_returns_path_with_status(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/atoms/"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["profession_id"], self.profession.id)
        self.assertEqual(body["total_count"], 2)
        self.assertEqual(body["completed_count"], 0)
        self.assertEqual(body["current_atom_id"], self.atom1.id)
        self.assertEqual(body["atoms"][0]["status"], "available")
        self.assertEqual(body["atoms"][1]["status"], "locked")

    def test_profession_atoms_list_marks_completed_and_advances(self):
        self.client.force_authenticate(user=self.user)
        self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/atoms/"
        )
        body = response.json()
        self.assertEqual(body["atoms"][0]["status"], "completed")
        self.assertEqual(body["atoms"][1]["status"], "available")
        self.assertEqual(body["completed_count"], 1)
        self.assertEqual(body["current_atom_id"], self.atom2.id)

    def test_atom_detail_requires_prerequisites(self):
        self.client.force_authenticate(user=self.user)
        blocked = self.client.get(f"/api/v1/atoms/{self.atom2.id}/")
        self.assertEqual(blocked.status_code, 403)

        self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        allowed = self.client.get(f"/api/v1/atoms/{self.atom2.id}/")
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.json()["id"], self.atom2.id)
        self.assertIn("path_atoms", allowed.json())

    def test_cannot_skip_to_second_atom(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/next-atom/"
        )
        self.assertEqual(response.json()["id"], self.atom1.id)

    def test_submit_correct_answer_completes_atom(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["score_percentage"], 100.0)
        self.assertTrue(body["is_completed"])
        self.assertFalse(body["requires_retake"])
        self.assertTrue(body["passed"])
        self.assertEqual(body["profession_id"], self.profession.id)
        self.assertEqual(body["explanation"], SAMPLE_QUIZ["explanation"])

        progress = UserProgress.objects.get(user=self.user, atom=self.atom1)
        self.assertTrue(progress.is_completed)
        self.assertFalse(progress.requires_retake)

    def test_submit_wrong_answer_requires_retake(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 2},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["score_percentage"], 0.0)
        self.assertFalse(body["is_completed"])
        self.assertTrue(body["requires_retake"])
        self.assertFalse(body["passed"])

    def test_next_atom_after_completion_advances(self):
        self.client.force_authenticate(user=self.user)
        self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/next-atom/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], self.atom2.id)

    def test_failed_atom_is_returned_for_retake(self):
        self.client.force_authenticate(user=self.user)
        self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 1},
            format="json",
        )
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/next-atom/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], self.atom1.id)

    def test_submit_second_atom_blocked_until_first_completed(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            f"/api/v1/atoms/{self.atom2.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_all_completed_returns_404(self):
        self.client.force_authenticate(user=self.user)
        self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        self.client.post(
            f"/api/v1/atoms/{self.atom2.id}/submit/",
            {"selected_option_index": 0},
            format="json",
        )
        response = self.client.get(
            f"/api/v1/professions/{self.profession.id}/next-atom/"
        )
        self.assertEqual(response.status_code, 404)

    def test_profession_not_found(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get("/api/v1/professions/99999/next-atom/")
        self.assertEqual(response.status_code, 404)

    def test_multi_question_quiz_hides_answers_and_grades_submission(self):
        questions = [
            {
                "question": f"Q{i + 1}?",
                "options": ["Opt 0", "Opt 1", "Opt 2"],
                "correct_index": i % 3,
                "explanation": f"Because {i % 3}.",
            }
            for i in range(20)
        ]
        profession = Profession.objects.create(title="Multi Quiz Profession", description="d")
        atom = Atom.objects.create(
            profession=profession,
            title="20-Question Atom",
            sequence_order=1,
            content_cards=[
                {
                    "card_index": i,
                    "content_type": "markdown",
                    "content_body": f"Card {i}",
                }
                for i in range(10)
            ],
            lessons=[
                {
                    "title": "Nested Lesson",
                    "content_cards": [
                        {
                            "card_index": 0,
                            "content_type": "markdown",
                            "content_body": "Intro",
                        }
                    ],
                    "quiz_data": {"questions": questions[:2]},
                }
            ],
            quiz_data={"questions": questions},
        )

        self.client.force_authenticate(user=self.user)
        detail = self.client.get(f"/api/v1/atoms/{atom.id}/")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()
        self.assertEqual(len(body["content_cards"]), 10)
        self.assertEqual(len(body["quiz"]["questions"]), 20)
        for q in body["quiz"]["questions"]:
            self.assertNotIn("correct_index", q)
            self.assertNotIn("explanation", q)
        self.assertEqual(len(body["lessons"]), 1)
        self.assertEqual(len(body["lessons"][0]["quiz"]["questions"]), 2)
        self.assertNotIn("correct_index", body["lessons"][0]["quiz"]["questions"][0])

        # Wrong count returns 400
        bad = self.client.post(
            f"/api/v1/atoms/{atom.id}/submit/",
            {"selected_option_indexes": [0]},
            format="json",
        )
        self.assertEqual(bad.status_code, 400)

        # 16/20 = 80% passes
        answers_pass = [q["correct_index"] if i < 16 else (q["correct_index"] + 1) % 3 for i, q in enumerate(questions)]
        res = self.client.post(
            f"/api/v1/atoms/{atom.id}/submit/",
            {"selected_option_indexes": answers_pass},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        res_body = res.json()
        self.assertEqual(res_body["score_percentage"], 80.0)
        self.assertEqual(res_body["correct_count"], 16)
        self.assertEqual(res_body["total_questions"], 20)
        self.assertTrue(res_body["passed"])
        self.assertFalse(res_body["is_correct"])
        self.assertEqual(len(res_body["results"]), 20)

        # 15/20 = 75% fails
        answers_fail = [q["correct_index"] if i < 15 else (q["correct_index"] + 1) % 3 for i, q in enumerate(questions)]
        fail_res = self.client.post(
            f"/api/v1/atoms/{atom.id}/submit/",
            {"selected_option_indexes": answers_fail},
            format="json",
        )
        self.assertEqual(fail_res.status_code, 200)
        self.assertEqual(fail_res.json()["score_percentage"], 75.0)
        self.assertFalse(fail_res.json()["passed"])
        self.assertTrue(fail_res.json()["requires_retake"])

    def test_atom_admin_form_enforces_limits(self):
        import json

        form = AtomAdminForm(
            data={
                "profession": self.profession.id,
                "title": "Over Limits",
                "sequence_order": 99,
                "content_cards": json.dumps(
                    [
                        {
                            "card_index": i,
                            "content_type": "markdown",
                            "content_body": f"Card {i}",
                        }
                        for i in range(11)
                    ]
                ),
                "quiz_data": json.dumps(
                    {
                        "questions": [
                            {
                                "question": f"Q{i}?",
                                "options": ["A", "B", "C"],
                                "correct_index": 0,
                                "explanation": "Because",
                            }
                            for i in range(21)
                        ]
                    }
                ),
                "lessons": json.dumps(
                    [
                        {
                            "title": "Bad Lesson",
                            "content_cards": [
                                {
                                    "card_index": i,
                                    "content_type": "markdown",
                                    "content_body": f"Card {i}",
                                }
                                for i in range(11)
                            ],
                        }
                    ]
                ),
            }
        )
        self.assertFalse(form.is_valid())
        self.assertIn("content_cards", form.errors)
        self.assertIn("quiz_data", form.errors)
        self.assertIn("lessons", form.errors)

    def test_check_question_correct_and_incorrect_multi_question(self):
        questions = [
            {
                "question": "Q1?",
                "options": ["A", "B", "C"],
                "correct_index": 2,
                "explanation": "Explanation for Q1.",
            },
            {
                "question": "Q2?",
                "options": ["X", "Y", "Z"],
                "correct_index": 1,
                "explanation": "Explanation for Q2.",
            },
        ]
        profession = Profession.objects.create(
            title="Check Question Profession", description="d"
        )
        atom = Atom.objects.create(
            profession=profession,
            title="Multi Question Atom",
            sequence_order=1,
            content_cards=SAMPLE_CARDS,
            quiz_data={"questions": questions},
        )
        self.client.force_authenticate(user=self.user)

        correct_res = self.client.post(
            f"/api/v1/atoms/{atom.id}/check-question/",
            {"question_index": 1, "selected_option_index": 1},
            format="json",
        )
        self.assertEqual(correct_res.status_code, 200)
        self.assertEqual(
            correct_res.json(),
            {
                "atom_id": atom.id,
                "question_index": 1,
                "selected_option_index": 1,
                "is_correct": True,
                "correct_index": 1,
                "explanation": "Explanation for Q2.",
            },
        )

        incorrect_res = self.client.post(
            f"/api/v1/atoms/{atom.id}/check-question/",
            {"question_index": 0, "selected_option_index": 1},
            format="json",
        )
        self.assertEqual(incorrect_res.status_code, 200)
        self.assertEqual(
            incorrect_res.json(),
            {
                "atom_id": atom.id,
                "question_index": 0,
                "selected_option_index": 1,
                "is_correct": False,
                "correct_index": 2,
                "explanation": "Explanation for Q1.",
            },
        )

        # Completion/attempt state must remain untouched
        self.assertFalse(
            UserProgress.objects.filter(user=self.user, atom=atom).exists()
        )

    def test_check_question_legacy_single_question(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 0, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "atom_id": self.atom1.id,
                "question_index": 0,
                "selected_option_index": 0,
                "is_correct": True,
                "correct_index": 0,
                "explanation": SAMPLE_QUIZ["explanation"],
            },
        )
        self.assertFalse(
            UserProgress.objects.filter(user=self.user, atom=self.atom1).exists()
        )

        out_of_range = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 1, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(out_of_range.status_code, 400)

    def test_check_question_validation_errors(self):
        self.client.force_authenticate(user=self.user)

        # Out-of-range question_index
        bad_q = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 5, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(bad_q.status_code, 400)

        # Negative question_index
        neg_q = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": -1, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(neg_q.status_code, 400)

        # Missing question_index
        missing_q = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"selected_option_index": 0},
            format="json",
        )
        self.assertEqual(missing_q.status_code, 400)

        # Invalid selected_option_index
        bad_opt = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 0, "selected_option_index": 3},
            format="json",
        )
        self.assertEqual(bad_opt.status_code, 400)

        # Missing selected_option_index
        missing_opt = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 0},
            format="json",
        )
        self.assertEqual(missing_opt.status_code, 400)

        # Non-integer question_index
        non_int_q = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": "abc", "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(non_int_q.status_code, 400)

    def test_check_question_unknown_atom_returns_404(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(
            "/api/v1/atoms/99999/check-question/",
            {"question_index": 0, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_check_question_requires_auth_and_prerequisites(self):
        unauth = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 0, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(unauth.status_code, 401)

        self.client.force_authenticate(user=self.user)
        blocked = self.client.post(
            f"/api/v1/atoms/{self.atom2.id}/check-question/",
            {"question_index": 0, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(blocked.status_code, 403)

    def test_check_question_does_not_overwrite_existing_progress(self):
        self.client.force_authenticate(user=self.user)
        # First submit an incorrect attempt so progress exists with requires_retake=True
        self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/submit/",
            {"selected_option_index": 2},
            format="json",
        )
        before = UserProgress.objects.get(user=self.user, atom=self.atom1)

        # Calling check-question with the right answer must not modify UserProgress
        check_res = self.client.post(
            f"/api/v1/atoms/{self.atom1.id}/check-question/",
            {"question_index": 0, "selected_option_index": 0},
            format="json",
        )
        self.assertEqual(check_res.status_code, 200)
        self.assertTrue(check_res.json()["is_correct"])

        after = UserProgress.objects.get(user=self.user, atom=self.atom1)
        self.assertEqual(after.score_percentage, before.score_percentage)
        self.assertEqual(after.is_completed, before.is_completed)
        self.assertEqual(after.requires_retake, before.requires_retake)
        self.assertEqual(after.last_attempted_at, before.last_attempted_at)
