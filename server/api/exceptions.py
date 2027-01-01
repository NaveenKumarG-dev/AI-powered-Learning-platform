"""Safe DRF exception handler — never leaks raw internal tracebacks or secrets."""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler

from .logging_utils import get_correlation_id

logger = logging.getLogger(__name__)


def safe_exception_handler(exc, context):
    response = exception_handler(exc, context)
    corr_id = get_correlation_id()

    if response is not None:
        if isinstance(response.data, dict):
            response.data.setdefault('request_id', corr_id)
        return response

    view = context.get('view')
    logger.exception(
        'Unhandled API exception in %s (request_id=%s)',
        view.__class__.__name__ if view else 'unknown',
        corr_id,
    )
    return Response(
        {
            'error': 'An unexpected server error occurred. Please try again later.',
            'request_id': corr_id,
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
