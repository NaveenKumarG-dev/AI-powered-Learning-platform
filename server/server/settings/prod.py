"""Hardened production settings. Fails fast on insecure or missing config."""

import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401, F403
from .base import env_bool, env_list, validate_secret_key

DEBUG = False

SECRET_KEY = os.environ.get('SECRET_KEY', '')
validate_secret_key(SECRET_KEY)
SIMPLE_JWT = {**SIMPLE_JWT, 'SIGNING_KEY': SECRET_KEY}  # noqa: F405

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', [])
if not ALLOWED_HOSTS or '*' in ALLOWED_HOSTS:
    raise ImproperlyConfigured('ALLOWED_HOSTS must list explicit hostnames in production (no wildcard).')

CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', [])
if not CORS_ALLOWED_ORIGINS or any('*' in origin for origin in CORS_ALLOWED_ORIGINS):
    raise ImproperlyConfigured('CORS_ALLOWED_ORIGINS must list explicit origins in production.')

if not os.environ.get('DB_PASSWORD'):
    raise ImproperlyConfigured('DB_PASSWORD must be set in production.')

# Shared multi-worker cache (throttling & rate limiting must NOT use per-process LocMemCache in prod).
REDIS_CACHE_URL = os.environ.get('REDIS_CACHE_URL') or os.environ.get('CELERY_BROKER_URL', '')
if not REDIS_CACHE_URL or not REDIS_CACHE_URL.startswith(('redis://', 'rediss://')):
    raise ImproperlyConfigured(
        'REDIS_CACHE_URL (or redis:// CELERY_BROKER_URL) must be configured in production for shared throttling.'
    )
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': REDIS_CACHE_URL,
        'KEY_PREFIX': 'learnpath',
    }
}

# HTTPS / Cookie / HSTS hardening
SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_HSTS_SECONDS = int(os.environ.get('SECURE_HSTS_SECONDS', '31536000'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = False
AUTH_COOKIE_SECURE = True
