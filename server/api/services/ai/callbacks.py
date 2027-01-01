"""LangChain callback handler capturing real provider token usage & latency."""

import logging
import time
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

logger = logging.getLogger(__name__)


def _extract_usage(response: LLMResult) -> tuple[int, int, bool]:
    """Extract (input_tokens, output_tokens, is_estimated) from a LangChain LLMResult."""
    input_tokens = 0
    output_tokens = 0
    found_real = False

    # 1. Preferred: AIMessage.usage_metadata (LangChain v0.3+ / langchain-google-genai v4+)
    for gen_list in response.generations or []:
        for gen in gen_list:
            msg = getattr(gen, 'message', None)
            usage = getattr(msg, 'usage_metadata', None)
            if isinstance(usage, dict):
                inp = usage.get('input_tokens')
                out = usage.get('output_tokens')
                if inp is not None or out is not None:
                    input_tokens += int(inp or 0)
                    output_tokens += int(out or 0)
                    found_real = True

    # 2. Fallback: llm_output token_usage / usage_metadata dicts
    if not found_real and isinstance(response.llm_output, dict):
        usage = (
            response.llm_output.get('usage_metadata')
            or response.llm_output.get('token_usage')
            or {}
        )
        if isinstance(usage, dict):
            inp = usage.get('input_tokens', usage.get('prompt_token_count', usage.get('prompt_tokens')))
            out = usage.get('output_tokens', usage.get('candidates_token_count', usage.get('completion_tokens')))
            if inp is not None or out is not None:
                input_tokens = int(inp or 0)
                output_tokens = int(out or 0)
                found_real = True

    return input_tokens, output_tokens, (not found_real)


def persist_token_usage(
    *,
    user=None,
    activity_type: str,
    provider: str,
    model_name: str,
    prompt_version: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    retry_count: int = 0,
    status: str = 'success',
    error_type: str = '',
    is_estimated: bool = False,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist AI usage telemetry to MySQL without leaking sensitive prompts."""
    try:
        from api.models import TokenUsage

        TokenUsage.objects.create(
            user=user if (user is not None and getattr(user, 'is_authenticated', False)) else None,
            activity_type=activity_type,
            provider=provider,
            model_name=model_name or '',
            prompt_version=prompt_version or '',
            input_tokens=max(0, int(input_tokens)),
            output_tokens=max(0, int(output_tokens)),
            latency_ms=max(0, int(latency_ms)),
            retry_count=max(0, int(retry_count)),
            status=status,
            error_type=error_type[:100],
            is_estimated=bool(is_estimated),
            metadata=metadata or {},
        )
    except Exception:
        logger.warning('Failed to persist TokenUsage telemetry', exc_info=True)


class UsageTrackingCallbackHandler(BaseCallbackHandler):
    """Records exact model usage, latency, status, and errors per LangChain run."""

    def __init__(
        self,
        *,
        user=None,
        activity_type: str,
        provider: str,
        model_name: str,
        prompt_version: str,
        metadata: dict[str, Any] | None = None,
    ):
        super().__init__()
        self.user = user
        self.activity_type = activity_type
        self.provider = provider
        self.model_name = model_name
        self.prompt_version = prompt_version
        self.metadata = metadata or {}
        self._start_times: dict[UUID, float] = {}
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_latency_ms = 0
        self.retry_count = 0
        self.has_estimated = False

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        self._start_times[run_id] = time.perf_counter()

    def on_llm_start(self, serialized, prompts, *, run_id, **kwargs):
        self._start_times[run_id] = time.perf_counter()

    def on_llm_end(self, response: LLMResult, *, run_id, **kwargs):
        started = self._start_times.pop(run_id, None)
        latency_ms = int((time.perf_counter() - started) * 1000) if started is not None else 0
        inp, out, is_est = _extract_usage(response)
        self.total_input_tokens += inp
        self.total_output_tokens += out
        self.total_latency_ms += latency_ms
        if is_est:
            self.has_estimated = True

        persist_token_usage(
            user=self.user,
            activity_type=self.activity_type,
            provider=self.provider,
            model_name=self.model_name,
            prompt_version=self.prompt_version,
            input_tokens=inp,
            output_tokens=out,
            latency_ms=latency_ms,
            retry_count=self.retry_count,
            status='success',
            is_estimated=is_est,
            metadata=self.metadata,
        )

    def on_llm_error(self, error: BaseException, *, run_id, **kwargs):
        started = self._start_times.pop(run_id, None)
        latency_ms = int((time.perf_counter() - started) * 1000) if started is not None else 0
        persist_token_usage(
            user=self.user,
            activity_type=self.activity_type,
            provider=self.provider,
            model_name=self.model_name,
            prompt_version=self.prompt_version,
            input_tokens=0,
            output_tokens=0,
            latency_ms=latency_ms,
            retry_count=self.retry_count,
            status='error',
            error_type=error.__class__.__name__,
            is_estimated=False,
            metadata=self.metadata,
        )
