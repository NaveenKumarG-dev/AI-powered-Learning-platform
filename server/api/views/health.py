"""Health and readiness probes (no secrets exposed)."""

from django.conf import settings
from django.db import connection
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthLiveView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = []

    def get(self, request):
        return Response({'status': 'ok'}, status=status.HTTP_200_OK)


class HealthReadyView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = []

    def get(self, request):
        db_ok = False
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT 1')
            db_ok = True
        except Exception:
            db_ok = False

        prompt_ver = getattr(settings, 'AI_PROMPT_VERSION', '')
        expected_ver = getattr(settings, 'AI_EXPECTED_PROMPT_VERSION', '3.0.0')
        body = {
            'status': 'ready' if db_ok else 'degraded',
            'database': 'ok' if db_ok else 'unreachable',
            'ai_provider': getattr(settings, 'AI_PROVIDER', 'google_gemini'),
            'ai_configured': bool(getattr(settings, 'GOOGLE_API_KEY', '')),
            'code_runner_enabled': bool(getattr(settings, 'CODE_RUNNER_ENABLED', False)),
            'prompt_version': prompt_ver,
            'expected_prompt_version': expected_ver,
            'prompt_version_drift': bool(prompt_ver and expected_ver and prompt_ver != expected_ver),
        }
        return Response(body, status=status.HTTP_200_OK if db_ok else status.HTTP_503_SERVICE_UNAVAILABLE)
