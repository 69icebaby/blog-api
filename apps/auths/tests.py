from rest_framework.test import APITestCase

from apps.auths.models import User

REGISTER_URL = "/api/auths/v1/users/register"
LOGIN_URL = "/api/auths/v1/users/login"
REFRESH_URL = "/api/auths/v1/token/refresh"
ME_URL = "/api/auths/v1/users/me"
PASSWORD = "Orbit!Ridge2026"


class UserApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="student@example.com",
            password=PASSWORD,
            first_name="First",
            last_name="Student",
        )

    def test_register_normalizes_email_and_never_returns_password(self):
        response = self.client.post(
            REGISTER_URL,
            {
                "email": "New.Student@Example.com",
                "password": PASSWORD,
                "first_name": "New",
                "last_name": "Student",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["email"], "new.student@example.com")
        self.assertNotIn("password", response.data)
        created_user = User.objects.get(email="new.student@example.com")
        self.assertTrue(created_user.check_password(PASSWORD))

    def test_register_rejects_case_insensitive_duplicate_and_weak_password(self):
        duplicate = self.client.post(
            REGISTER_URL,
            {
                "email": "STUDENT@EXAMPLE.COM",
                "password": PASSWORD,
                "first_name": "Another",
                "last_name": "Student",
            },
            format="json",
        )
        weak_password = self.client.post(
            REGISTER_URL,
            {
                "email": "weak@example.com",
                "password": "12345678",
                "first_name": "Weak",
                "last_name": "Password",
            },
            format="json",
        )

        self.assertEqual(duplicate.status_code, 400)
        self.assertEqual(weak_password.status_code, 400)

    def test_login_returns_tokens_only_in_headers_and_refreshes_access(self):
        response = self.client.post(
            LOGIN_URL,
            {"email": "STUDENT@EXAMPLE.COM", "password": PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["email"], self.user.email)
        self.assertNotIn("access", response.data)
        self.assertNotIn("refresh", response.data)
        self.assertIn("X-Access-Token", response)
        self.assertIn("X-Refresh-Token", response)

        refresh = self.client.post(
            REFRESH_URL,
            {"refresh": response["X-Refresh-Token"]},
            format="json",
        )
        self.assertEqual(refresh.status_code, 200)
        self.assertIn("X-Access-Token", refresh)
        self.assertNotIn("access", refresh.data)

    def test_invalid_login_has_one_generic_error(self):
        response = self.client.post(
            LOGIN_URL,
            {"email": "missing@example.com", "password": PASSWORD},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Invalid email or password.")
        malformed = self.client.post(
            LOGIN_URL,
            {"email": "not-an-email", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(malformed.status_code, 400)
        self.assertEqual(malformed.data["detail"], "Invalid email or password.")

    def test_me_requires_token_and_patch_ignores_email(self):
        anonymous_response = self.client.get(ME_URL)
        self.assertEqual(anonymous_response.status_code, 401)

        self.client.force_authenticate(self.user)
        response = self.client.patch(
            ME_URL,
            {"first_name": "Changed", "email": "changed@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["first_name"], "Changed")
        self.assertEqual(response.data["email"], "student@example.com")
