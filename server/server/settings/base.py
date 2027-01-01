"""Base Django settings shared across all environments."""

import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent.parent / '.env')
except ImportError:
    pass


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    raw = os.environ.get(name, '').strip()
    if not raw:
        return list(default or [])
    return [item.strip() for item in raw.split(',') if item.strip()]


BASE_DIR = Path(__file__).resolve().parent.parent.parent

# SECURITY: No insecure hardcoded fallback. Dev/Test modules explicitly provide ephemeral keys if unset.
SECRET_KEY = os.environ.get('SECRET_KEY', '')

DEBUG = False

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', [])

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third party
    'rest_framework',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'drf_spectacular',
    # Local
    'api',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'api.logging_utils.CorrelationIdMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'server.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'server.wsgi.application'
ASGI_APPLICATION = 'server.asgi.application'

# ---------------------------------------------------------------------------
# Database — MySQL 8.x (primary relational database)
# ---------------------------------------------------------------------------
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': os.environ.get('DB_NAME', 'ai_learning_platform'),
        'USER': os.environ.get('DB_USER', 'app_user'),
        'PASSWORD': os.environ.get('DB_PASSWORD', ''),
        'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
        'PORT': os.environ.get('DB_PORT', '3306'),
        'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        'OPTIONS': {
            'charset': 'utf8mb4',
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
        },
    }
}

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'api.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Private media storage (served through authenticated Django view or reverse proxy/S3)
MEDIA_URL = '/api/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Request body upload caps (protect against oversized payload DoS)
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # 5 MB
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # 5 MB

# CORS & CSRF — strict explicit allowlists only (no wildcards)
CORS_ALLOWED_ORIGINS = env_list('CORS_ALLOWED_ORIGINS', [])
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', [])
FRONTEND_URL = os.environ.get('FRONTEND_URL', 'http://localhost:5173')

# ---------------------------------------------------------------------------
# Django REST Framework — secure defaults
# ---------------------------------------------------------------------------
REST_FRAMEWORK = {
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'EXCEPTION_HANDLER': 'api.exceptions.safe_exception_handler',
    'DEFAULT_PAGINATION_CLASS': 'api.pagination.StandardResultsSetPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.environ.get('THROTTLE_ANON', '60/min'),
        'user': os.environ.get('THROTTLE_USER', '180/min'),
        'auth': os.environ.get('THROTTLE_AUTH', '10/min'),
        'password_reset': os.environ.get('THROTTLE_PASSWORD_RESET', '5/hour'),
        'ai_generation': os.environ.get('THROTTLE_AI_GENERATION', '20/hour'),
        'ai_chat': os.environ.get('THROTTLE_AI_CHAT', '40/hour'),
        'media_generation': os.environ.get('THROTTLE_MEDIA_GENERATION', '10/hour'),
        'media_polling': os.environ.get('THROTTLE_MEDIA_POLLING', '120/min'),
        'code_execution': os.environ.get('THROTTLE_CODE_EXECUTION', '30/hour'),
    },
}

# ---------------------------------------------------------------------------
# SimpleJWT — access token in memory/Bearer, rotating refresh token in HttpOnly cookie
# ---------------------------------------------------------------------------
AUTH_REFRESH_COOKIE_NAME = os.environ.get('AUTH_REFRESH_COOKIE_NAME', 'refresh_token')
AUTH_REFRESH_COOKIE_PATH = '/api/auth/'
AUTH_COOKIE_SECURE = env_bool('AUTH_COOKIE_SECURE', True)
AUTH_COOKIE_SAMESITE = os.environ.get('AUTH_COOKIE_SAMESITE', 'Lax')

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'AUTH_TOKEN_CLASSES': ('rest_framework_simplejwt.tokens.AccessToken',),
    'TOKEN_TYPE_CLAIM': 'token_type',
}

# Default in-memory cache is strictly for single-process local dev/tests.
# Production (`settings/prod.py`) switches to shared RedisCache for multi-worker throttling.
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'learnpath-local-dev',
    }
}

# ---------------------------------------------------------------------------
# Celery & Redis (durable background jobs)
# ---------------------------------------------------------------------------
USE_CELERY = env_bool('USE_CELERY', True)
CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://127.0.0.1:6379/0')
CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'redis://127.0.0.1:6379/1')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_SOFT_TIME_LIMIT = int(os.environ.get('CELERY_TASK_SOFT_TIME_LIMIT', '300'))
CELERY_TASK_TIME_LIMIT = int(os.environ.get('CELERY_TASK_TIME_LIMIT', '360'))
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_TASK_ALWAYS_EAGER = env_bool('CELERY_TASK_ALWAYS_EAGER', False)
CELERY_TASK_EAGER_PROPAGATES = env_bool('CELERY_TASK_EAGER_PROPAGATES', False)

# ---------------------------------------------------------------------------
# Google Gemini + LangChain AI Orchestration
# ---------------------------------------------------------------------------
AI_PROVIDER = 'google_gemini'
GOOGLE_API_KEY = os.environ.get('GOOGLE_API_KEY') or os.environ.get('GEMINI_API_KEY', '')
GEMINI_MODEL = os.environ.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
GEMINI_CODING_MODEL = os.environ.get('GEMINI_CODING_MODEL', GEMINI_MODEL)
GEMINI_REVIEW_MODEL = os.environ.get('GEMINI_REVIEW_MODEL', GEMINI_MODEL)
GEMINI_EMBEDDING_MODEL = os.environ.get('GEMINI_EMBEDDING_MODEL', 'gemini-embedding-001')
GEMINI_REQUEST_TIMEOUT = int(os.environ.get('GEMINI_REQUEST_TIMEOUT', '60'))
GEMINI_MAX_RETRIES = int(os.environ.get('GEMINI_MAX_RETRIES', '2'))
AI_CONTENT_REVIEW_MAX_RETRIES = int(os.environ.get('AI_CONTENT_REVIEW_MAX_RETRIES', '2'))
AI_SYLLABUS_MAX_OUTPUT_TOKENS = int(os.environ.get('AI_SYLLABUS_MAX_OUTPUT_TOKENS', '8192'))
AI_REVIEW_CHUNK_CHARS = int(os.environ.get('AI_REVIEW_CHUNK_CHARS', '4500'))
AI_DAILY_TOKEN_QUOTA_PER_USER = int(os.environ.get('AI_DAILY_TOKEN_QUOTA_PER_USER', '250000'))
AI_DEFAULT_QUOTA_RESERVATION_TOKENS = int(os.environ.get('AI_DEFAULT_QUOTA_RESERVATION_TOKENS', '4096'))
AI_QUOTA_RESERVATION_TTL_SECONDS = int(os.environ.get('AI_QUOTA_RESERVATION_TTL_SECONDS', '600'))
SPECTACULAR_SETTINGS = {
    'TITLE': 'LearnPath AI-Powered Learning Platform API',
    'DESCRIPTION': 'Adaptive mastery-driven learning platform (MySQL 8.x + LangChain + Google Gemini).',
    'VERSION': '3.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
}

AI_EXPECTED_PROMPT_VERSION = '3.0.0'
AI_PROMPT_VERSION = os.environ.get('AI_PROMPT_VERSION', AI_EXPECTED_PROMPT_VERSION)
RAG_CURRENT_LESSON_BOOST = float(os.environ.get('RAG_CURRENT_LESSON_BOOST', '0.05'))

# Centralized Speech Synthesis (Phase C: Gemini TTS — replaces broken Edge-TTS)
GEMINI_TTS_MODEL = os.environ.get('GEMINI_TTS_MODEL', 'gemini-3.8-flash-lite-tts')
GEMINI_TTS_FALLBACK_MODEL = os.environ.get('GEMINI_TTS_FALLBACK_MODEL', 'gemini-2.5-flash-preview-tts')
GEMINI_TTS_VOICE = os.environ.get('GEMINI_TTS_VOICE', 'Kore')
GEMINI_TTS_HOST1_VOICE = os.environ.get('GEMINI_TTS_HOST1_VOICE', 'Kore')
GEMINI_TTS_HOST2_VOICE = os.environ.get('GEMINI_TTS_HOST2_VOICE', 'Puck')
GEMINI_TTS_TIMEOUT_SECONDS = int(os.environ.get('GEMINI_TTS_TIMEOUT_SECONDS', '90'))
MEDIA_DISPATCH_MODE = os.environ.get('MEDIA_DISPATCH_MODE', 'celery').strip().lower()
MEDIA_ALLOW_LOCAL_THREAD = env_bool('MEDIA_ALLOW_LOCAL_THREAD', False)

# Progression & mastery threshold (Phase A: PQA-01)
MASTERY_PASS_THRESHOLD = int(os.environ.get('MASTERY_PASS_THRESHOLD', '80'))

# Optional external image lookup for video slides (disabled by default)
ENABLE_DDGS_IMAGE_SEARCH = env_bool('ENABLE_DDGS_IMAGE_SEARCH', False)

# ---------------------------------------------------------------------------
# Hardened Code Execution Sandbox (disabled by default — never runs on host)
# ---------------------------------------------------------------------------
CODE_RUNNER_ENABLED = env_bool('CODE_RUNNER_ENABLED', False)
CODE_RUNNER_BACKEND = os.environ.get('CODE_RUNNER_BACKEND', 'disabled').strip().lower()
CODE_RUNNER_DOCKER_IMAGE = os.environ.get('CODE_RUNNER_DOCKER_IMAGE', 'python:3.11-slim')
CODE_RUNNER_TIMEOUT_SECONDS = int(os.environ.get('CODE_RUNNER_TIMEOUT_SECONDS', '5'))
CODE_RUNNER_MEMORY_LIMIT = os.environ.get('CODE_RUNNER_MEMORY_LIMIT', '128m')
CODE_RUNNER_CPUS = os.environ.get('CODE_RUNNER_CPUS', '0.5')
CODE_RUNNER_MAX_SOURCE_BYTES = int(os.environ.get('CODE_RUNNER_MAX_SOURCE_BYTES', '20000'))
CODE_RUNNER_MAX_OUTPUT_BYTES = int(os.environ.get('CODE_RUNNER_MAX_OUTPUT_BYTES', '65536'))

# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', True)
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', 'noreply@learnpath.local')
PASSWORD_RESET_TIMEOUT_SECONDS = int(os.environ.get('PASSWORD_RESET_TIMEOUT_SECONDS', '3600'))

# ---------------------------------------------------------------------------
# Browser / Security Headers
# ---------------------------------------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
X_FRAME_OPTIONS = 'DENY'

# ---------------------------------------------------------------------------
# Structured Logging with Redaction Filter
# ---------------------------------------------------------------------------
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'filters': {
        'redact_secrets': {'()': 'api.logging_utils.SecretRedactionFilter'},
        'correlation_id': {'()': 'api.logging_utils.CorrelationIdFilter'},
    },
    'formatters': {
        'json': {'()': 'api.logging_utils.JsonLogFormatter'},
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json',
            'filters': ['redact_secrets', 'correlation_id'],
        },
    },
    'root': {
        'handlers': ['console'],
        'level': os.environ.get('LOG_LEVEL', 'INFO'),
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': os.environ.get('DJANGO_LOG_LEVEL', 'WARNING'),
            'propagate': False,
        },
        'api': {
            'handlers': ['console'],
            'level': os.environ.get('API_LOG_LEVEL', 'INFO'),
            'propagate': False,
        },
    },
}


def validate_secret_key(key: str) -> None:
    if not key or len(key) < 50 or key.startswith('django-insecure-') or 'replace-with' in key:
        raise ImproperlyConfigured(
            'SECRET_KEY must be set to a cryptographically random value of at least 50 characters.'
        )
