"""Authentication, HttpOnly rotating refresh cookie, profile, and password-reset views."""

import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from api.auth_cookies import (
    clear_refresh_cookie,
    get_refresh_token_from_request,
    is_trusted_cookie_origin,
    set_refresh_cookie,
)
from api.models import ActivityLog, LearningProfile, PasswordResetToken, User
from api.serializers import (
    ChangePasswordSerializer,
    CustomTokenObtainPairSerializer,
    LearningProfileSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    UserRegisterSerializer,
    UserSerializer,
)
from api.throttles import AuthRateThrottle, PasswordResetRateThrottle

logger = logging.getLogger(__name__)


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = UserRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)

        ActivityLog.objects.create(
            user=user,
            activity_type=ActivityLog.ActivityType.ACCOUNT_CREATED,
            title='Account Created',
            description='New learner account created.',
        )

        resp = Response(
            {
                'user': UserSerializer(user).data,
                'access': str(refresh.access_token),
            },
            status=status.HTTP_201_CREATED,
        )
        set_refresh_cookie(resp, str(refresh))
        return resp


class CustomTokenObtainPairView(TokenObtainPairView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthRateThrottle]
    serializer_class = CustomTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise InvalidToken(exc.args[0]) from exc

        data = dict(serializer.validated_data)
        refresh_token = data.pop('refresh', None)
        resp = Response(data, status=status.HTTP_200_OK)
        if refresh_token:
            set_refresh_cookie(resp, refresh_token)
        return resp


class CookieTokenRefreshView(APIView):
    """Atomically rotate refresh token from HttpOnly cookie; fail closed on blacklist failure (SEC-15)."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

        if request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME) and not is_trusted_cookie_origin(request):
            return Response({'detail': 'Cross-site cookie refresh rejected.'}, status=status.HTTP_403_FORBIDDEN)

        raw_refresh = get_refresh_token_from_request(request)
        if not raw_refresh:
            return Response({'detail': 'Refresh token missing.'}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            old_refresh = RefreshToken(raw_refresh)
            user_id = old_refresh.get('user_id')
            jti = old_refresh.get('jti')
            with transaction.atomic():
                # Row-lock OutstandingToken & User so simultaneous refresh requests cannot replay the same token.
                ot = OutstandingToken.objects.select_for_update().filter(jti=jti).first()
                if ot is not None and BlacklistedToken.objects.filter(token=ot).exists():
                    raise TokenError('Token is blacklisted.')
                user = User.objects.select_for_update().get(pk=user_id, is_active=True)
                # Fail closed: if blacklisting fails for any reason, abort transaction and reject refresh.
                old_refresh.blacklist()
                new_refresh = RefreshToken.for_user(user)
        except (TokenError, User.DoesNotExist):
            resp = Response({'detail': 'Invalid or expired refresh token.'}, status=status.HTTP_401_UNAUTHORIZED)
            clear_refresh_cookie(resp)
            return resp
        except Exception:
            logger.exception('Failed to atomically rotate/blacklist refresh token')
            return Response(
                {'detail': 'Authentication service temporarily unavailable.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        resp = Response({'access': str(new_refresh.access_token)}, status=status.HTTP_200_OK)
        set_refresh_cookie(resp, str(new_refresh))
        return resp


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME) and not is_trusted_cookie_origin(request):
            return Response({'detail': 'Cross-site cookie refresh rejected.'}, status=status.HTTP_403_FORBIDDEN)

        raw_refresh = get_refresh_token_from_request(request)
        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                if str(token.get('user_id')) == str(request.user.id):
                    token.blacklist()
            except TokenError:
                pass

        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.LOGOUT,
            title='Logged Out',
            description='User logged out.',
        )
        resp = Response({'detail': 'Successfully logged out.'}, status=status.HTTP_200_OK)
        clear_refresh_cookie(resp)
        return resp


class UserProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        ActivityLog.objects.create(
            user=user,
            activity_type=ActivityLog.ActivityType.PROFILE_UPDATED,
            title='Profile Updated',
            description='Profile information updated.',
        )
        return Response(UserSerializer(user).data)

    def delete(self, request):
        password = request.data.get('password', '')
        if not password or not request.user.check_password(password):
            return Response(
                {'error': 'Current password is required to delete your account.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = request.user
        user.delete()
        resp = Response({'detail': 'Account deleted.'}, status=status.HTTP_200_OK)
        clear_refresh_cookie(resp)
        return resp


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data['current_password']):
            return Response({'error': 'Current password is incorrect.'}, status=status.HTTP_400_BAD_REQUEST)
        request.user.set_password(serializer.validated_data['new_password'])
        request.user.save(update_fields=['password'])
        return Response({'detail': 'Password updated successfully.'}, status=status.HTTP_200_OK)


class PasswordResetRequestView(APIView):
    """Issues a single-use SHA-256 hashed reset token without user enumeration."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetRateThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()

        user = User.objects.filter(email=email, is_active=True).first()
        if user:
            raw_token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(raw_token.encode('utf-8')).hexdigest()
            expires_at = timezone.now() + timedelta(
                seconds=getattr(settings, 'PASSWORD_RESET_TIMEOUT_SECONDS', 3600)
            )
            PasswordResetToken.objects.create(user=user, token_hash=token_hash, expires_at=expires_at)

            reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
            try:
                send_mail(
                    subject='Reset your LearnPath password',
                    message=(
                        f'Use the link below to reset your password (expires in 1 hour):\n\n{reset_url}\n\n'
                        'If you did not request this, you can safely ignore this email.'
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[user.email],
                    fail_silently=False,
                )
            except Exception:
                logger.exception('Failed to dispatch password reset email')

        # Always return generic 200 to prevent account enumeration
        return Response(
            {'detail': 'If an account with that email exists, a password reset link has been sent.'},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetRateThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        token_hash = hashlib.sha256(serializer.validated_data['token'].encode('utf-8')).hexdigest()

        with transaction.atomic():
            reset_obj = (
                PasswordResetToken.objects.select_for_update()
                .select_related('user')
                .filter(token_hash=token_hash, used_at__isnull=True, expires_at__gt=timezone.now())
                .first()
            )
            if not reset_obj:
                return Response(
                    {'error': 'Reset token is invalid or expired.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            reset_obj.user.set_password(serializer.validated_data['new_password'])
            reset_obj.user.save(update_fields=['password'])
            reset_obj.used_at = timezone.now()
            reset_obj.save(update_fields=['used_at'])

        return Response({'detail': 'Password reset successful. You may now log in.'}, status=status.HTTP_200_OK)


class LearningProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile, _ = LearningProfile.objects.get_or_create(user=request.user)
        return Response(LearningProfileSerializer(profile).data)

    def patch(self, request):
        profile, _ = LearningProfile.objects.get_or_create(user=request.user)
        serializer = LearningProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        ActivityLog.objects.create(
            user=request.user,
            activity_type=ActivityLog.ActivityType.PREFERENCES_UPDATED,
            title='Learning Preferences Updated',
            description='Learning preferences updated.',
        )
        return Response(serializer.data)
