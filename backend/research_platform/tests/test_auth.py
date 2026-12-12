from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework import status

from research_platform.models import EmailVerificationToken, ProjectMembership
from research_platform.services import accounts as account_service

from .helpers import (
    PlatformTestCaseMixin,
    anon_client,
    auth_client,
    make_project,
    make_user,
)

User = get_user_model()


class AuthenticationTests(PlatformTestCaseMixin, TestCase):
    def test_register_login_me_and_logout(self):
        client = anon_client()
        response = client.post(
            "/api/v1/auth/register/",
            {
                "email": "New.Researcher@Example.com",
                "password": "StrongPass123!",
                "display_name": "New Researcher",
            },
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["user"]["email"], "new.researcher@example.com")
        self.assertTrue(response.data["token"])
        token = response.data["token"]
        client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        me = client.get("/api/v1/auth/me/")
        self.assertEqual(me.status_code, status.HTTP_200_OK)
        self.assertEqual(me.data["display_name"], "New Researcher")

        logout = client.post("/api/v1/auth/logout/")
        self.assertEqual(logout.status_code, status.HTTP_200_OK)
        self.assertEqual(client.get("/api/v1/auth/me/").status_code, status.HTTP_401_UNAUTHORIZED)

        login = client.post(
            "/api/v1/auth/login/",
            {"email": "new.researcher@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        self.assertTrue(login.data["token"])

    def test_duplicate_email_is_rejected(self):
        make_user("exists@example.com")
        client = anon_client()
        response = client.post(
            "/api/v1/auth/register/",
            {"email": "EXISTS@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_weak_password_is_rejected(self):
        client = anon_client()
        response = client.post(
            "/api/v1/auth/register/",
            {"email": "weak@example.com", "password": "123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["code"], "weak_password")

    @override_settings(PLATFORM_REQUIRE_EMAIL_VERIFICATION=True)
    def test_email_verification_flow(self):
        client = anon_client()
        response = client.post(
            "/api/v1/auth/register/",
            {"email": "verify@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["email_verification_required"])
        self.assertIsNone(response.data["token"])
        user = User.objects.get(email="verify@example.com")
        self.assertFalse(user.is_active)

        login = client.post(
            "/api/v1/auth/login/",
            {"email": "verify@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(login.data["code"], "email_not_verified")

        raw = account_service.issue_email_verification(user)
        verified = client.post("/api/v1/auth/verify-email/", {"token": raw}, format="json")
        self.assertEqual(verified.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        login = client.post(
            "/api/v1/auth/login/",
            {"email": "verify@example.com", "password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(login.status_code, status.HTTP_200_OK)
        # The token is single use.
        again = client.post("/api/v1/auth/verify-email/", {"token": raw}, format="json")
        self.assertEqual(again.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(EmailVerificationToken.objects.filter(user=user, used_at__isnull=False).exists())

    def test_password_reset_rotates_password_and_revokes_tokens(self):
        user, token = make_user("reset@example.com")
        raw = account_service.issue_password_reset(user)
        client = auth_client(token)
        response = client.post(
            "/api/v1/auth/password-reset/confirm/",
            {"token": raw, "password": "NewStrongPass456!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user.refresh_from_db()
        self.assertTrue(user.check_password("NewStrongPass456!"))
        self.assertEqual(token.__class__.objects.filter(user=user).count(), 0)

    def test_token_rotation_revokes_previous_token(self):
        user, token = make_user("rotate@example.com")
        client = auth_client(token)
        response = client.post("/api/v1/auth/token/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(response.data["token"], token.key)
        old_client = auth_client(token)
        self.assertEqual(old_client.get("/api/v1/auth/me/").status_code, 401)
        client.credentials(HTTP_AUTHORIZATION=f"Token {response.data['token']}")
        self.assertEqual(client.get("/api/v1/auth/me/").status_code, 200)

    def test_data_export_contains_only_own_data(self):
        user, token = make_user("export@example.com")
        make_project(user, title="My private project")
        other, _ = make_user("other@example.com")
        make_project(other, title="Not mine")
        response = auth_client(token).get("/api/v1/auth/data-export/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("attachment", response["Content-Disposition"])
        payload = response.json()
        self.assertEqual([project["title"] for project in payload["projects"]], ["My private project"])
        self.assertNotIn("Not mine", str(payload))

    def test_account_deletion_transfers_shared_project(self):
        owner, owner_token = make_user("owner@example.com")
        collaborator, _ = make_user("collab@example.com")
        project = make_project(owner, title="Shared project")
        ProjectMembership.objects.create(
            project=project, user=collaborator, role=ProjectMembership.ROLE_EDITOR,
            status=ProjectMembership.STATUS_ACTIVE,
        )
        response = auth_client(owner_token).post(
            "/api/v1/auth/delete-account/",
            {"password": "StrongPass123!", "confirm": "DELETE"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        project.refresh_from_db()
        self.assertEqual(project.owner_id, collaborator.id)
        self.assertFalse(User.objects.filter(pk=owner.id).exists())
        self.assertEqual(len(response.data["transferred_projects"]), 1)

    def test_account_deletion_requires_confirmation(self):
        user, token = make_user("confirm@example.com")
        response = auth_client(token).post(
            "/api/v1/auth/delete-account/",
            {"password": "StrongPass123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(User.objects.filter(pk=user.id).exists())

    def test_public_profile_is_hidden_by_default(self):
        user, _ = make_user("private@example.com")
        from research_platform.models import ResearchProfile

        ResearchProfile.objects.create(user=user, display_name="Private Researcher")
        response = anon_client().get(
            f"/api/v1/users/{user.id}/profile/"
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        user.research_profile.public_visibility = True
        user.research_profile.save(update_fields=["public_visibility"])
        response = anon_client().get(
            f"/api/v1/users/{user.id}/profile/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_account_deletion_resolves_slug_collision_on_transfer(self):
        owner, owner_token = make_user("slug-owner@example.com")
        collaborator, _ = make_user("slug-collab@example.com")
        first = make_project(owner, title="Shared title")
        second = make_project(collaborator, title="Shared title")
        self.assertEqual(first.slug, second.slug)
        ProjectMembership.objects.create(
            project=first, user=collaborator, role=ProjectMembership.ROLE_EDITOR,
            status=ProjectMembership.STATUS_ACTIVE,
        )
        response = auth_client(owner_token).post(
            "/api/v1/auth/delete-account/",
            {"password": "StrongPass123!", "confirm": "DELETE"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        first.refresh_from_db()
        self.assertEqual(first.owner_id, collaborator.id)
        self.assertNotEqual(first.slug, second.slug)
