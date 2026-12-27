from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIRequestFactory

from app.models import TemporaryAcademy, TemporaryEmployer, TemporaryUser
from app.views import (
    AcademyRegistrationEmailView,
    RegisterView,
    TemporaryAcademyRegisterView,
    TemporaryEmployerRegisterView,
)


class RegistrationEmailTests(TestCase):
    def submit(self, view, email):
        data = {
            "email": email,
            "first_name": "Test",
            "last_name": "User",
            "name": "Test Academy",
            "password": "test-password",
            "phone_number": "000000000",
        }
        request = APIRequestFactory().post("/", data, format="json")
        return view.as_view()(request)

    @patch("app.views.send_email_safely")
    def test_existing_account_stops_registration_before_code_delivery(self, send):
        get_user_model().objects.create(
            username="registered@example.org", email="registered@example.org"
        )
        for view in (
            RegisterView,
            TemporaryAcademyRegisterView,
            TemporaryEmployerRegisterView,
            AcademyRegistrationEmailView,
        ):
            with self.subTest(view=view.__name__):
                response = self.submit(view, " Registered@Example.org ")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["code"], "email_exists")
        send.assert_not_called()
        for model in (TemporaryUser, TemporaryAcademy, TemporaryEmployer):
            self.assertFalse(model.objects.exists())

    @patch("app.views.send_email_safely", return_value=(True, None))
    def test_pending_registration_can_request_another_code(self, send):
        for view, model in (
            (RegisterView, TemporaryUser),
            (TemporaryAcademyRegisterView, TemporaryAcademy),
            (TemporaryEmployerRegisterView, TemporaryEmployer),
        ):
            with self.subTest(view=view.__name__):
                send.reset_mock()
                for _ in range(2):
                    response = self.submit(view, "pending@example.org")
                    self.assertEqual(response.status_code, 200)
                self.assertEqual(model.objects.count(), 1)
                self.assertEqual(send.call_count, 2)
