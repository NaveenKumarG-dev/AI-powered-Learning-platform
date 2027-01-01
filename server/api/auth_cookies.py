"""Helpers for HttpOnly rotating JWT refresh cookies."""

from django.conf import settings
from rest_framework.response import Response


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    max_age = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
    response.set_cookie(
        key=settings.AUTH_REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.AUTH_COOKIE_SECURE,
        samesite=settings.AUTH_COOKIE_SAMESITE,
        path=settings.AUTH_REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.AUTH_REFRESH_COOKIE_NAME,
        path=settings.AUTH_REFRESH_COOKIE_PATH,
        samesite=settings.AUTH_COOKIE_SAMESITE,
    )


def get_refresh_token_from_request(request) -> str | None:
    cookie_token = request.COOKIES.get(settings.AUTH_REFRESH_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    body_token = request.data.get('refresh') if hasattr(request, 'data') else None
    if isinstance(body_token, str) and body_token.strip():
        return body_token.strip()
    return None
