from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.constants import UserRole

User = get_user_model()


class AccountsAPITests(APITestCase):
    def setUp(self):
        Group.objects.get_or_create(name=UserRole.TENANT)
        Group.objects.get_or_create(name=UserRole.LANDLORD)
        self.register_url = reverse("accounts:register")
        self.login_url = reverse("accounts:login")
        self.profile_url = reverse("accounts:profile")
        self.logout_all_url = reverse("accounts:logout-all")

    def test_register_user_with_multiple_roles_and_case_insensitive_email(self):
        payload = {
            "email": "Max.Mustermann@Example.DE",
            "name": "Max Mustermann",
            "password": "StrongPassword2026!",
            "roles": ["Tenant", "Landlord"],
        }
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["user"]["email"], "max.mustermann@example.de")
        self.assertEqual(set(response.data["user"]["roles"]), {"Tenant", "Landlord"})
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

        # Повторная регистрация с тем же email в другом регистре должна быть отклонена
        duplicate_response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(duplicate_response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_email_requires_current_password(self):
        user = User.objects.create_user(
            email="user@example.de",
            name="Test User",
            password="StrongPassword2026!",
        )
        self.client.force_authenticate(user=user)

        # Попытка сменить email без текущего пароля
        res_no_pwd = self.client.patch(
            self.profile_url,
            {"email": "new@example.de"},
            format="json",
        )
        self.assertEqual(res_no_pwd.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("current_password", res_no_pwd.data)

        # Успешная смена email с верным текущим паролем
        res_ok = self.client.patch(
            self.profile_url,
            {"email": "new@example.de", "current_password": "StrongPassword2026!"},
            format="json",
        )
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ok.data["email"], "new@example.de")
