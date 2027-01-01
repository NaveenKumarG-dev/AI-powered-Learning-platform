"""Unified LangChain + Google Gemini client factory and invocation helpers."""

import logging
import time
from datetime import timedelta
from typing import Any, TypeVar

from django.db.models import Sum
from django.utils import timezone
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel

from .callbacks import UsageTrackingCallbackHandler
from .config import get_gemini_config

logger = logging.getLogger(__name__)

T = TypeVar('T', bound=BaseModel)

# Deterministic test injection hooks (used strictly by automated tests)
_test_llm_factory = None
_test_embeddings: Embeddings | None = None


class AIServiceError(RuntimeError):
    """Base error for AI inference failures."""


class AIConfigurationError(AIServiceError):
    """Raised when Gemini API credentials or model settings are missing."""


class AIRateLimitError(AIServiceError):
    """Raised when provider rate limits or quotas are exhausted."""


class AIQuotaExceededError(AIServiceError):
    """Raised when a user exceeds their configured daily token quota."""


def set_test_llm(factory) -> None:
    """Inject a deterministic LangChain LLM (or callable returning one) for tests."""
    global _test_llm_factory
    _test_llm_factory = factory


def set_test_embeddings(embeddings: Embeddings | None) -> None:
    """Inject deterministic embeddings for tests."""
    global _test_embeddings
    _test_embeddings = embeddings


def _is_transient_error(exc: Exception) -> bool:
    name = exc.__class__.__name__.lower()
    msg = str(exc).lower()
    return any(
        token in name or token in msg
        for token in ('ratelimit', 'resourceexhausted', '429', '503', '504', 'timeout', 'temporarily unavailable', 'connection')
    )


def reserve_daily_token_quota(user, *, estimated_tokens: int | None = None):
    """Atomically reserve estimated tokens BEFORE an LLM call (prevents concurrent TOCTOU overshoot)."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return None
    if getattr(user, 'is_staff', False) or getattr(user, 'is_superuser', False):
        return None

    cfg = get_gemini_config()
    if cfg.daily_token_quota <= 0:
        return None

    from django.conf import settings
    from django.db import transaction

    from api.models import AIQuotaReservation, TokenUsage, User

    now = timezone.now()
    since = now - timedelta(hours=24)
    reserve_amt = max(
        0,
        int(
            estimated_tokens
            if estimated_tokens is not None
            else getattr(settings, 'AI_DEFAULT_QUOTA_RESERVATION_TOKENS', 4096)
        ),
    )
    ttl_seconds = max(60, int(getattr(settings, 'AI_QUOTA_RESERVATION_TTL_SECONDS', 600)))

    with transaction.atomic():
        User.objects.select_for_update().filter(pk=user.pk).first()
        # Reap stale reservations whose worker crashed mid-call.
        AIQuotaReservation.objects.filter(
            user=user,
            status=AIQuotaReservation.Status.RESERVED,
            expires_at__lte=now,
        ).update(status=AIQuotaReservation.Status.RELEASED, settled_at=now)

        totals = TokenUsage.objects.filter(user=user, created_at__gte=since).aggregate(
            inp=Sum('input_tokens'),
            out=Sum('output_tokens'),
        )
        used = (totals['inp'] or 0) + (totals['out'] or 0)
        pending = (
            AIQuotaReservation.objects.filter(
                user=user,
                status=AIQuotaReservation.Status.RESERVED,
                expires_at__gt=now,
            ).aggregate(est=Sum('estimated_tokens'))['est']
            or 0
        )
        if used + pending + reserve_amt > cfg.daily_token_quota and (used + pending) >= cfg.daily_token_quota:
            raise AIQuotaExceededError(
                f'Daily AI token quota exceeded ({used}/{cfg.daily_token_quota}). Please try again tomorrow.'
            )
        if used + pending + reserve_amt > cfg.daily_token_quota:
            raise AIQuotaExceededError(
                f'Daily AI token quota reserved/reached ({used + pending}/{cfg.daily_token_quota}). Please try again tomorrow.'
            )
        return AIQuotaReservation.objects.create(
            user=user,
            estimated_tokens=reserve_amt,
            status=AIQuotaReservation.Status.RESERVED,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )


def settle_token_quota(reservation, actual_tokens: int) -> None:
    if reservation is None:
        return
    try:
        from api.models import AIQuotaReservation

        AIQuotaReservation.objects.filter(pk=reservation.pk).update(
            actual_tokens=max(0, int(actual_tokens)),
            status=AIQuotaReservation.Status.SETTLED,
            settled_at=timezone.now(),
        )
    except Exception:
        logger.warning('Failed to settle AIQuotaReservation %s', reservation.pk, exc_info=True)


def release_token_quota(reservation) -> None:
    if reservation is None:
        return
    try:
        from api.models import AIQuotaReservation

        AIQuotaReservation.objects.filter(pk=reservation.pk, status=AIQuotaReservation.Status.RESERVED).update(
            status=AIQuotaReservation.Status.RELEASED,
            settled_at=timezone.now(),
        )
    except Exception:
        logger.warning('Failed to release AIQuotaReservation %s', reservation.pk, exc_info=True)


def enforce_daily_token_quota(user) -> None:
    """Reject requests if an authenticated user exceeded daily token quota (includes active reservations)."""
    res = reserve_daily_token_quota(user, estimated_tokens=0)
    if res is not None:
        release_token_quota(res)


def get_chat_model(
    *,
    model: str | None = None,
    temperature: float = 0.2,
    max_output_tokens: int | None = 4096,
) -> BaseChatModel:
    """Create a configured LangChain ChatGoogleGenerativeAI instance."""
    if _test_llm_factory is not None:
        return _test_llm_factory(model=model, temperature=temperature) if callable(_test_llm_factory) else _test_llm_factory

    cfg = get_gemini_config()
    if not cfg.api_key:
        raise AIConfigurationError(
            'GOOGLE_API_KEY is not configured. Set GOOGLE_API_KEY in server/.env.'
        )

    from langchain_google_genai import ChatGoogleGenerativeAI

    model_name = model or cfg.default_model
    kwargs: dict[str, Any] = {
        'model': model_name,
        'google_api_key': cfg.api_key,
        'temperature': temperature,
        'timeout': cfg.timeout_seconds,
        'max_retries': 0,  # retries handled explicitly with telemetry & backoff
    }
    if max_output_tokens is not None:
        kwargs['max_output_tokens'] = max_output_tokens

    return ChatGoogleGenerativeAI(**kwargs)


def get_embeddings(*, model: str | None = None) -> Embeddings:
    """Create a configured LangChain GoogleGenerativeAIEmbeddings instance."""
    if _test_embeddings is not None:
        return _test_embeddings

    cfg = get_gemini_config()
    if not cfg.api_key:
        raise AIConfigurationError(
            'GOOGLE_API_KEY is not configured. Set GOOGLE_API_KEY in server/.env.'
        )

    from langchain_google_genai import GoogleGenerativeAIEmbeddings

    return GoogleGenerativeAIEmbeddings(
        model=model or cfg.embedding_model,
        google_api_key=cfg.api_key,
    )


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return ''.join(
            part.get('text', '') if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content or '')


def _execute_with_retry(fn, *, handler: UsageTrackingCallbackHandler, max_retries: int):
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        handler.retry_count = attempt
        try:
            return fn()
        except (AIConfigurationError, AIQuotaExceededError):
            raise
        except Exception as exc:
            last_exc = exc
            if attempt >= max_retries or not _is_transient_error(exc):
                break
            backoff = min(8.0, 0.75 * (2 ** attempt))
            logger.warning(
                'Transient Gemini error on attempt %d/%d (%s); retrying in %.2fs',
                attempt + 1,
                max_retries + 1,
                exc.__class__.__name__,
                backoff,
            )
            time.sleep(backoff)

    if last_exc and ('429' in str(last_exc) or 'ratelimit' in last_exc.__class__.__name__.lower() or 'resourceexhausted' in last_exc.__class__.__name__.lower()):
        raise AIRateLimitError('AI provider rate limit exceeded. Please try again shortly.') from last_exc
    raise AIServiceError(f'AI inference failed ({last_exc.__class__.__name__ if last_exc else "unknown"}).') from last_exc


def invoke_text(
    prompt: ChatPromptTemplate,
    variables: dict[str, Any],
    *,
    activity_type: str,
    user=None,
    model: str | None = None,
    temperature: float = 0.5,
    max_output_tokens: int = 4096,
    metadata: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Invoke a LangChain ChatPromptTemplate -> Gemini model with telemetry, reservation & retries."""
    reservation = reserve_daily_token_quota(
        user,
        estimated_tokens=min(max_output_tokens, 4096),
    )
    cfg = get_gemini_config()
    model_name = model or cfg.default_model
    llm = get_chat_model(model=model_name, temperature=temperature, max_output_tokens=max_output_tokens)
    handler = UsageTrackingCallbackHandler(
        user=user,
        activity_type=activity_type,
        provider=cfg.provider,
        model_name=model_name,
        prompt_version=cfg.prompt_version,
        metadata=metadata,
    )
    chain = prompt | llm

    try:
        msg = _execute_with_retry(
            lambda: chain.invoke(variables, config={'callbacks': [handler]}),
            handler=handler,
            max_retries=cfg.max_retries,
        )
    except Exception:
        release_token_quota(reservation)
        raise
    settle_token_quota(reservation, handler.total_input_tokens + handler.total_output_tokens)
    text = _content_to_text(getattr(msg, 'content', msg)).strip()
    meta = {
        'provider': cfg.provider,
        'model': model_name,
        'prompt_version': cfg.prompt_version,
        'input_tokens': handler.total_input_tokens,
        'output_tokens': handler.total_output_tokens,
        'latency_ms': handler.total_latency_ms,
        'is_estimated': handler.has_estimated,
    }
    return text, meta


def invoke_structured(
    prompt: ChatPromptTemplate,
    variables: dict[str, Any],
    schema: type[T],
    *,
    activity_type: str,
    user=None,
    model: str | None = None,
    temperature: float = 0.1,
    max_output_tokens: int = 4096,
    metadata: dict[str, Any] | None = None,
) -> tuple[T, dict[str, Any]]:
    """Invoke an LCEL structured-output chain validated against a Pydantic v2 schema."""
    reservation = reserve_daily_token_quota(
        user,
        estimated_tokens=min(max_output_tokens, 4096),
    )
    cfg = get_gemini_config()
    model_name = model or cfg.default_model
    llm = get_chat_model(model=model_name, temperature=temperature, max_output_tokens=max_output_tokens)
    handler = UsageTrackingCallbackHandler(
        user=user,
        activity_type=activity_type,
        provider=cfg.provider,
        model_name=model_name,
        prompt_version=cfg.prompt_version,
        metadata={**(metadata or {}), 'schema': schema.__name__},
    )
    structured_llm = llm.with_structured_output(schema)
    chain = prompt | structured_llm

    try:
        result = _execute_with_retry(
            lambda: chain.invoke(variables, config={'callbacks': [handler]}),
            handler=handler,
            max_retries=cfg.max_retries,
        )
    except Exception:
        release_token_quota(reservation)
        raise
    settle_token_quota(reservation, handler.total_input_tokens + handler.total_output_tokens)
    if not isinstance(result, schema):
        result = schema.model_validate(result)

    meta = {
        'provider': cfg.provider,
        'model': model_name,
        'prompt_version': cfg.prompt_version,
        'input_tokens': handler.total_input_tokens,
        'output_tokens': handler.total_output_tokens,
        'latency_ms': handler.total_latency_ms,
        'is_estimated': handler.has_estimated,
    }
    return result, meta
