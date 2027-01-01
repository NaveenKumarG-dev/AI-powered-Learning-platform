"""Local development settings (MySQL 8.x default, optional SQLite fallback)."""

import os
import secrets

from .base import *  # noqa: F401, F403
from .base import BASE_DIR, env_bool, env_list

DEBUG = env_bool('DEBUG', True)

# Allow an ephemeral dev-only key when unset so developers never commit defaults.
if not os.environ.get('SECRET_KEY'):
    SECRET_KEY = f'dev-only-{secrets.token_urlsafe(48)}'
else:
    SECRET_KEY = os.environ['SECRET_KEY']

SIMPLE_JWT = {**SIMPLE_JWT, 'SIGNING_KEY': SECRET_KEY}  # noqa: F405

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', ['localhost', '127.0.0.1', 'testserver'])
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    ['http://localhost:5173', 'http://127.0.0.1:5173'],
)
CSRF_TRUSTED_ORIGINS = env_list(
    'CSRF_TRUSTED_ORIGINS',
    ['http://localhost:5173', 'http://127.0.0.1:5173'],
)

# Local HTTP cookies
AUTH_COOKIE_SECURE = env_bool('AUTH_COOKIE_SECURE', False)
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

# Optional SQLite mode strictly for local dev/unit testing when MySQL is unavailable.
if env_bool('USE_SQLITE_FOR_DEV', False):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

EMAIL_BACKEND = os.environ.get(
    'EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend'
)
