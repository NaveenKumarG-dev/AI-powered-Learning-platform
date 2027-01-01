"""Centralized configuration for Google Gemini via LangChain."""

from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class GeminiConfig:
    provider: str
    api_key: str
    default_model: str
    coding_model: str
    review_model: str
    embedding_model: str
    timeout_seconds: int
    max_retries: int
    review_max_retries: int
    daily_token_quota: int
    prompt_version: str


def get_gemini_config() -> GeminiConfig:
    return GeminiConfig(
        provider=getattr(settings, 'AI_PROVIDER', 'google_gemini'),
        api_key=getattr(settings, 'GOOGLE_API_KEY', '') or '',
        default_model=getattr(settings, 'GEMINI_MODEL', 'gemini-3.5-flash-lite'),
        coding_model=getattr(settings, 'GEMINI_CODING_MODEL', 'gemini-3.5-flash-lite'),
        review_model=getattr(settings, 'GEMINI_REVIEW_MODEL', 'gemini-3.5-flash-lite'),
        embedding_model=getattr(settings, 'GEMINI_EMBEDDING_MODEL', 'gemini-embedding-001'),
        timeout_seconds=int(getattr(settings, 'GEMINI_REQUEST_TIMEOUT', 60)),
        max_retries=int(getattr(settings, 'GEMINI_MAX_RETRIES', 2)),
        review_max_retries=int(getattr(settings, 'AI_CONTENT_REVIEW_MAX_RETRIES', 2)),
        daily_token_quota=int(getattr(settings, 'AI_DAILY_TOKEN_QUOTA_PER_USER', 250000)),
        prompt_version=getattr(settings, 'AI_PROMPT_VERSION', '2.0.0'),
    )
