"""Authentication, research identity, preferences and account lifecycle."""

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import EmailVerificationToken, PasswordResetToken, ResearchProfile, UserPreference
from ..serializers import ResearchProfileSerializer, UserPreferenceSerializer, UserSerializer
from ..services import accounts as account_service
from .common import error

User = get_user_model()


def _email(value):
    return (value or "").strip().lower()


class RegisterView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth"

    def post(self, request):
        email = _email(request.data.get("email"))
        password = request.data.get("password") or ""
        display_name = (request.data.get("display_name") or "").strip()
        if not email or "@" not in email:
            return error("A valid email address is required.")
        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(
            email__iexact=email
        ).exists():
            return error("An account with this email already exists.", status.HTTP_409_CONFLICT)
        candidate = User(username=email, email=email)
        try:
            validate_password(password, user=candidate)
        except DjangoValidationError as exc:
            return error(" ".join(exc.messages), code="weak_password")
        require_verification = bool(
            getattr(settings, "PLATFORM_REQUIRE_EMAIL_VERIFICATION", False)
        )
        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                is_active=not require_verification,
            )
            profile = ResearchProfile.objects.create(
                user=user,
                display_name=display_name or email.split("@")[0],
                institution=(request.data.get("institution") or "")[:200],
            )
            UserPreference.objects.create(user=user)
            account_service.issue_email_verification(user)
            token = None if require_verification else Token.objects.create(user=user)
        return Response(
            {
                "user": UserSerializer(user).data,
                "token": token.key if token else None,
                "email_verification_required": require_verification,
                "message": "Account created. Check your email to verify the address."
                if require_verification
                else "Account created.",
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth"

    def post(self, request):
        token = (request.data.get("token") or "").strip()
        record = account_service.consume_token(EmailVerificationToken, token)
        if record is None:
            return error("This verification link is invalid or has expired.", code="invalid_token")
        with transaction.atomic():
            record.used_at = timezone.now()
            record.save(update_fields=["used_at"])
            user = record.user
            user.is_active = True
            user.save(update_fields=["is_active"])
            profile, _ = ResearchProfile.objects.get_or_create(user=user)
            profile.email_verified_at = timezone.now()
            profile.save(update_fields=["email_verified_at", "updated_at"])
        return Response({"message": "Email verified. You can now log in."})


class LoginView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth"

    def post(self, request):
        email = _email(request.data.get("email") or request.data.get("username"))
        password = request.data.get("password") or ""
        user = User.objects.filter(username__iexact=email).first()
        if user is None:
            return error("Invalid email or password.", status.HTTP_401_UNAUTHORIZED)
        if not user.is_active:
            return error(
                "This account has not been activated. Verify your email or contact support.",
                status.HTTP_403_FORBIDDEN,
                "email_not_verified",
            )
        user = authenticate(request, username=user.username, password=password)
        if user is None:
            return error("Invalid email or password.", status.HTTP_401_UNAUTHORIZED)
        token, _ = Token.objects.get_or_create(user=user)
        return Response({"token": token.key, "user": UserSerializer(user).data})


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = getattr(request, "auth", None)
        if isinstance(token, Token):
            token.delete()
        return Response({"message": "Logged out."})


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth"

    def post(self, request):
        email = _email(request.data.get("email"))
        user = User.objects.filter(username__iexact=email, is_active=True).first()
        if user:
            account_service.issue_password_reset(user)
        # Same response whether or not the address exists.
        return Response(
            {"message": "If an account exists for that address, a reset link has been sent."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = "auth"

    def post(self, request):
        token = (request.data.get("token") or "").strip()
        password = request.data.get("password") or ""
        record = account_service.consume_token(PasswordResetToken, token)
        if record is None:
            return error("This reset link is invalid or has expired.", code="invalid_token")
        try:
            validate_password(password, user=record.user)
        except DjangoValidationError as exc:
            return error(" ".join(exc.messages), code="weak_password")
        with transaction.atomic():
            user = record.user
            user.set_password(password)
            user.save(update_fields=["password"])
            record.used_at = timezone.now()
            record.save(update_fields=["used_at"])
            # A password reset revokes every existing API session.
            Token.objects.filter(user=user).delete()
        return Response({"message": "Password updated. Please log in again."})


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        account_service.ensure_profile(request.user)
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        profile = account_service.ensure_profile(request.user)
        preferences, _ = UserPreference.objects.get_or_create(user=request.user)
        profile_fields = {
            key: request.data[key]
            for key in (
                "display_name", "institution", "academic_field", "academic_affiliation",
                "orcid_id", "research_interests", "disciplines", "biography",
                "public_visibility",
            )
            if key in request.data
        }
        if "display_name" in profile_fields:
            profile_fields["display_name"] = str(profile_fields["display_name"])[:160]
        profile_serializer = ResearchProfileSerializer(
            profile, data=profile_fields, partial=True
        )
        if not profile_serializer.is_valid():
            return error(profile_serializer.errors, code="validation_error")
        profile_serializer.save()
        preference_fields = {
            key: request.data[key]
            for key in (
                "preferred_language", "theme", "citation_style", "ai_provider",
                "ai_model", "notification_preferences", "default_research_settings",
            )
            if key in request.data
        }
        if preference_fields:
            preference_serializer = UserPreferenceSerializer(
                preferences, data=preference_fields, partial=True
            )
            if not preference_serializer.is_valid():
                return error(preference_serializer.errors, code="validation_error")
            preference_serializer.save()
        return Response(UserSerializer(request.user).data)


class TokenView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        token = Token.objects.filter(user=request.user).first()
        return Response(
            {
                "token": token.key if token else None,
                "note": "Treat this token like a password. Rotate it if it is exposed.",
            }
        )

    def post(self, request):
        Token.objects.filter(user=request.user).delete()
        token = Token.objects.create(user=request.user)
        return Response({"token": token.key}, status=status.HTTP_201_CREATED)

    def delete(self, request):
        Token.objects.filter(user=request.user).delete()
        return Response({"message": "API token revoked."})


class DataExportView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        payload = account_service.export_user_data(request.user)
        response = JsonResponse(payload, json_dumps_params={"indent": 2})
        response["Content-Disposition"] = (
            f'attachment; filename="recommendica-export-{request.user.id}.json"'
        )
        return response


class DeleteAccountView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        password = request.data.get("password") or ""
        if not request.user.check_password(password):
            return error("Password confirmation failed.", status.HTTP_403_FORBIDDEN)
        if request.data.get("confirm") != "DELETE":
            return error('Type "DELETE" in the confirm field to delete the account.')
        result = account_service.delete_account(request.user)
        return Response(
            {
                "message": "Account deleted under the transfer-first policy.",
                **result,
            }
        )


class PublicProfileView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, user_id):
        profile = ResearchProfile.objects.filter(
            user_id=user_id, public_visibility=True
        ).select_related("user").first()
        if profile is None:
            return error("Profile not found.", status.HTTP_404_NOT_FOUND)
        publications = profile.user.publication_records.all()[:100]
        return Response(
            {
                "display_name": profile.display_name,
                "institution": profile.institution,
                "academic_field": profile.academic_field,
                "orcid_id": profile.orcid_id,
                "research_interests": profile.research_interests,
                "biography": profile.biography,
                "publications": [
                    {
                        "title": record.title,
                        "doi": record.doi,
                        "venue": record.venue,
                        "year": record.publication_year,
                        "status": record.status,
                    }
                    for record in publications
                ],
                "note": "Publication records are self-reported unless a provider record "
                "explicitly verifies them.",
            }
        )