"""Structured JSON logging, correlation ID middleware, and secret redaction."""

import contextvars
import json
import logging
import re
import uuid
from datetime import datetime, timezone

_correlation_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar('correlation_id', default='-')

_SECRET_PATTERNS = [
    re.compile(r'(AIza[0-9A-Za-z_-]{20,})'),
    re.compile(r'(Bearer\s+[A-Za-z0-9._-]{15,})', re.IGNORECASE),
    re.compile(r'(mongodb(?:\+srv)?://)[^:@\s]+:[^@\s]+@', re.IGNORECASE),
    re.compile(r'(mysql://)[^:@\s]+:[^@\s]+@', re.IGNORECASE),
    re.compile(r'((?:api_?key|secret_?key|password|token)["\']?\s*[:=]\s*["\']?)([^\s"\',;}]{6,})', re.IGNORECASE),
]


def get_correlation_id() -> str:
    return _correlation_id_ctx.get()


def redact_secrets(text: str) -> str:
    if not text:
        return text
    result = text
    for pat in _SECRET_PATTERNS:
        if pat.groups >= 2:
            result = pat.sub(r'\1[REDACTED]', result)
        else:
            result = pat.sub('[REDACTED]', result)
    return result


class CorrelationIdMiddleware:
    """Attach a per-request correlation ID for logging and error responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get('X-Request-ID', '').strip()
        req_id = incoming[:64] if incoming and re.match(r'^[A-Za-z0-9._-]+$', incoming) else uuid.uuid4().hex
        token = _correlation_id_ctx.set(req_id)
        request.correlation_id = req_id
        try:
            response = self.get_response(request)
            response['X-Request-ID'] = req_id
            return response
        finally:
            _correlation_id_ctx.reset(token)


class CorrelationIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = get_correlation_id()
        return True


class SecretRedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            redacted = redact_secrets(msg)
            if redacted != msg:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'correlation_id': getattr(record, 'correlation_id', '-'),
            'message': redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload['exception'] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)
