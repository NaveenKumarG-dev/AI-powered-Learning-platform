"""Scoped DRF throttles protecting auth, AI inference, media, and code execution."""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    scope = 'auth'


class PasswordResetRateThrottle(AnonRateThrottle):
    scope = 'password_reset'


class AIGenerationRateThrottle(UserRateThrottle):
    scope = 'ai_generation'


class AIChatRateThrottle(UserRateThrottle):
    scope = 'ai_chat'


class MediaGenerationRateThrottle(UserRateThrottle):
    scope = 'media_generation'


class MediaPollingRateThrottle(UserRateThrottle):
    scope = 'media_polling'


class CodeExecutionRateThrottle(UserRateThrottle):
    scope = 'code_execution'
