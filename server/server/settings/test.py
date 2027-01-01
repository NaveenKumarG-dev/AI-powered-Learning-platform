"""Deterministic automated test settings.

Uses MySQL when ``TEST_USE_MYSQL=true`` (e.g., CI service container or local MySQL),
otherwise SQLite in-memory for fast isolated unit tests.
"""

import os
import secrets

from .base import *  # noqa: F401, F403
from .base import env_bool

DEBUG = False
SECRET_KEY = os.environ.get('SECRET_KEY') or f'test-only-{secrets.token_urlsafe(48)}'
SIMPLE_JWT = {**SIMPLE_JWT, 'SIGNING_KEY': SECRET_KEY}  # noqa: F405

ALLOWED_HOSTS = ['localhost', '127.0.0.1', 'testserver']
CORS_ALLOWED_ORIGINS = ['http://localhost:5173']
AUTH_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Never invoke live external APIs or execute host code during automated tests.
GOOGLE_API_KEY = os.environ.get('TEST_GOOGLE_API_KEY', '')
ENABLE_DDGS_IMAGE_SEARCH = False
CODE_RUNNER_ENABLED = False
CODE_RUNNER_BACKEND = 'disabled'

# Disable Celery broker dependency in unit tests.
USE_CELERY = False
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# High default throttles in tests unless specifically overridden by throttle tests.
REST_FRAMEWORK = {
    **REST_FRAMEWORK,  # noqa: F405
    'DEFAULT_THROTTLE_RATES': {
        'anon': '10000/min',
        'user': '10000/min',
        'auth': '10000/min',
        'password_reset': '10000/hour',
        'ai_generation': '10000/hour',
        'ai_chat': '10000/hour',
        'media_generation': '10000/hour',
        'media_polling': '10000/min',
        'code_execution': '10000/hour',
    },
}

if not env_bool('TEST_USE_MYSQL', False):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': ':memory:',
        }
    }
