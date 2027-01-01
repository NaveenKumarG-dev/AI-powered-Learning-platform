"""Helpers for HttpOnly rotating JWT refresh cookies with CSRF origin verification."""

from urllib.parse import urlparse

from django.conf import settings
from rest_framework.response import Response


def is_trusted_cookie_origin(request) -> bool:
    """Defense-in-depth CSRF check for cookie-authenticated POST endpoints."""
    sec_fetch_site = (request.META.get('HTTP_SEC_FETCH_SITE') or '').strip().lower()
    if sec_fetch_site == 'cross-site':
        return False

    origin = (request.META.get('HTTP_ORIGIN') or '').strip().rstrip('/')
    if not origin:
        # Non-browser clients / same-origin requests omitting Origin are allowed
        # only when Sec-Fetch-Site is not cross-site (checked above).
        return True

    allowed = {o.rstrip('/') for o in getattr(settings, 'CORS_ALLOWED_ORIGINS', [])}
    allowed.update({o.rstrip('/') for o in getattr(settings, 'CSRF_TRUSTED_ORIGINS', [])})
    if origin in allowed:
        return True

    # Also allow exact same-host origin
    try:
        origin_host = urlparse(origin).netloc.lower()
        req_host = (request.get_host() or '').lower()
        return bool(origin_host and origin_host == req_host)
    except Exception:
        return False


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
