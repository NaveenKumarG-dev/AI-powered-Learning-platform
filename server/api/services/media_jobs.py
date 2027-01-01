"""Shared Multimedia Job Lifecycle Manager (Phase C: Subphase C1).

Unifies state transitions, progress reporting, cancellation checks, idempotency,
and honest worker dispatch (Celery when Redis broker is reachable vs explicit
configured local worker thread — never misrepresenting eager mode as async Celery).
"""

from __future__ import annotations

import logging
import socket
import threading
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


def is_redis_broker_reachable(timeout_s: float = 0.75) -> bool:
    """Fast TCP probe to detect whether the configured Celery Redis broker is listening."""
    broker_url = getattr(settings, 'CELERY_BROKER_URL', '') or ''
    parsed = urlparse(broker_url)
    if parsed.scheme not in ('redis', 'rediss'):
        return False
    host = parsed.hostname or '127.0.0.1'
    port = parsed.port or 6379
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return True
    except OSError:
        return False


def update_job_stage(
    job_id: str,
    *,
    status: str,
    progress_percent: int,
    progress_message: str,
    current_stage: str | None = None,
    mark_completed_stage: str | None = None,
    extra_fields: dict | None = None,
) -> None:
    """Atomically persist MultimediaJob stage & progress in MySQL."""
    from api.models import MultimediaJob

    job = MultimediaJob.objects.filter(pk=job_id).first()
    if not job:
        return
    stages = list(job.stages_completed or [])
    if mark_completed_stage and mark_completed_stage not in stages:
        stages.append(mark_completed_stage)
    job.status = status
    job.progress_percent = max(0, min(100, int(progress_percent)))
    job.progress_message = progress_message[:500]
    job.current_stage = (current_stage or status)[:32]
    job.stages_completed = stages
    if extra_fields:
        for k, v in extra_fields.items():
            setattr(job, k, v)
    job.save()


def is_job_cancelled(job_id: str) -> bool:
    from api.models import MultimediaJob

    return MultimediaJob.objects.filter(pk=job_id, cancel_requested=True).exists()


def mark_job_cancelled(job_id: str) -> None:
    from api.models import MultimediaJob

    MultimediaJob.objects.filter(pk=job_id).update(
        status=MultimediaJob.Status.CANCELLED,
        progress_message='Cancelled by learner.',
        current_stage='cancelled',
        completed_at=timezone.now(),
    )


def mark_job_failed(job_id: str, error_message: str) -> None:
    from api.models import MultimediaJob

    MultimediaJob.objects.filter(pk=job_id).update(
        status=MultimediaJob.Status.FAILED,
        error_message=error_message[:600],
        progress_message='Generation failed.',
        current_stage='failed',
        completed_at=timezone.now(),
    )


def dispatch_multimedia_job(job, task_fn, local_runner_fn) -> str:
    """Dispatch MultimediaJob honestly via Celery (if live) or explicit local thread fallback.

    Returns the actual `execution_backend` stored on the job:
    - 'celery' when queued to a reachable Redis broker
    - 'celery_eager' when Django test config explicitly sets CELERY_TASK_ALWAYS_EAGER=True
    - 'local_thread' when MEDIA_DISPATCH_MODE='thread' or Redis is offline in development
    """
    from api.models import MultimediaJob

    mode = getattr(settings, 'MEDIA_DISPATCH_MODE', 'celery').lower()
    if getattr(settings, 'CELERY_TASK_ALWAYS_EAGER', False):
        job.execution_backend = 'celery_eager'
        job.save(update_fields=['execution_backend'])
        task_fn.delay(str(job.id))
        return 'celery_eager'

    if mode == 'celery' and is_redis_broker_reachable():
        async_res = task_fn.delay(str(job.id))
        job.execution_backend = 'celery'
        job.celery_task_id = str(getattr(async_res, 'id', '') or '')
        job.save(update_fields=['execution_backend', 'celery_task_id'])
        return 'celery'

    # In local development without Redis, run in a background daemon thread and label honestly.
    if mode in ('thread', 'local_thread') or getattr(settings, 'DEBUG', False):
        job.execution_backend = 'local_thread'
        job.progress_message = 'Queued on local background thread (Redis broker offline).'
        job.save(update_fields=['execution_backend', 'progress_message'])
        t = threading.Thread(target=local_runner_fn, args=(str(job.id),), daemon=True, name=f'media-{str(job.id)[:8]}')
        t.start()
        return 'local_thread'

    job.status = MultimediaJob.Status.FAILED
    job.execution_backend = 'unavailable'
    job.error_message = 'Background worker broker (Redis) is unreachable and local fallback is disabled.'
    job.completed_at = timezone.now()
    job.save(update_fields=['status', 'execution_backend', 'error_message', 'completed_at'])
    return 'unavailable'
