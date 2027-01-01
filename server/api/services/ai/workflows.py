"""Composable LCEL/Runnable workflows with fail-closed validation & bounded retries."""

import logging
from dataclasses import dataclass, field
from typing import Callable, Generic, TypeVar

from django.conf import settings

from .client import AIServiceError, invoke_structured
from .config import get_gemini_config
from .prompts import CONTENT_REVIEW_PROMPT
from .schemas import ValidationReview

logger = logging.getLogger(__name__)

T = TypeVar('T')


def _split_for_review(text: str, max_chars: int) -> list[str]:
    """Split long candidate text into contiguous chunks covering 100% of content (zero silent truncation)."""
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break
        # Prefer splitting cleanly at a Markdown heading or blank line within the last 35% of window
        floor = int(max_chars * 0.65)
        split_at = -1
        for sep in ('\n## ', '\n### ', '\n\n', '\n'):
            pos = remaining.rfind(sep, floor, max_chars)
            if pos != -1:
                split_at = pos
                break
        if split_at == -1:
            split_at = max_chars
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    return [c for c in chunks if c]


@dataclass
class ValidatedWorkflowResult(Generic[T]):
    value: T
    review_status: str  # 'approved' | 'needs_review' | 'rejected'
    feedback: str = ''
    issues: list[str] = field(default_factory=list)
    attempts: int = 1
    reviewed_chunks: int = 1
    reviewed_chars: int = 0


def review_candidate(
    *,
    candidate_text: str,
    topic: str,
    content_type: str,
    user_requirements: str = '',
    user=None,
) -> ValidationReview:
    """Run fail-closed chunked QA review covering 100% of candidate text (no silent 6,000-char clip)."""
    if not candidate_text or not candidate_text.strip():
        return ValidationReview(
            approved=False,
            feedback='Generated content is empty.',
            issues=['empty_output'],
        )

    cfg = get_gemini_config()
    chunk_limit = max(1500, int(getattr(settings, 'AI_REVIEW_CHUNK_CHARS', 4500)))
    chunks = _split_for_review(candidate_text, chunk_limit)
    total_chunks = len(chunks)

    all_issues: list[str] = []
    feedbacks: list[str] = []
    approved = True

    for idx, chunk in enumerate(chunks, start=1):
        chunk_label = (
            f'{content_type} (section {idx}/{total_chunks})'
            if total_chunks > 1
            else content_type
        )
        try:
            review, _ = invoke_structured(
                CONTENT_REVIEW_PROMPT,
                {
                    'content_type': chunk_label,
                    'topic': topic[:200],
                    'user_requirements': user_requirements[:1000] or 'Standard clear educational tone',
                    'candidate': chunk,
                },
                ValidationReview,
                activity_type='content_review',
                user=user,
                model=cfg.review_model,
                temperature=0.0,
                max_output_tokens=512,
                metadata={
                    'reviewed_type': content_type,
                    'section': idx,
                    'total_sections': total_chunks,
                    'candidate_chars': len(candidate_text),
                },
            )
            if not review.approved:
                approved = False
                prefix = f'[section {idx}/{total_chunks}] ' if total_chunks > 1 else ''
                all_issues.extend(f'{prefix}{iss}' for iss in review.issues)
                if review.feedback:
                    feedbacks.append(f'{prefix}{review.feedback}')
            elif review.feedback:
                feedbacks.append(review.feedback)
        except AIServiceError as exc:
            logger.warning('Reviewer call failed closed (%s)', exc.__class__.__name__)
            return ValidationReview(
                approved=False,
                feedback='Automated quality review was unavailable; marked for manual review.',
                issues=[f'reviewer_unavailable:{exc.__class__.__name__}'],
            )

    return ValidationReview(
        approved=approved,
        feedback=' | '.join(feedbacks)[:1000] if feedbacks else ('Approved across all sections.' if approved else 'Issues detected.'),
        issues=all_issues[:10],
    )


def run_validated_workflow(
    *,
    generate_fn: Callable[[str], T],
    serialize_fn: Callable[[T], str],
    topic: str,
    content_type: str,
    user_requirements: str = '',
    user=None,
    max_retries: int | None = None,
) -> ValidatedWorkflowResult:
    """Generate -> Full-coverage Review -> Feedback-guided Retry loop (fail-closed, bounded)."""
    cfg = get_gemini_config()
    limit = max(1, (max_retries if max_retries is not None else cfg.review_max_retries))
    chunk_limit = max(1500, int(getattr(settings, 'AI_REVIEW_CHUNK_CHARS', 4500)))
    retry_feedback = ''
    last_value: T | None = None
    last_review = ValidationReview(approved=False, feedback='', issues=[])
    last_chars = 0
    last_chunks = 1

    for attempt in range(1, limit + 1):
        last_value = generate_fn(retry_feedback)
        serialized = serialize_fn(last_value)
        last_chars = len(serialized)
        last_chunks = len(_split_for_review(serialized, chunk_limit)) if serialized else 1
        last_review = review_candidate(
            candidate_text=serialized,
            topic=topic,
            content_type=content_type,
            user_requirements=user_requirements,
            user=user,
        )
        if last_review.approved:
            return ValidatedWorkflowResult(
                value=last_value,
                review_status='approved',
                feedback=last_review.feedback,
                issues=[],
                attempts=attempt,
                reviewed_chunks=last_chunks,
                reviewed_chars=last_chars,
            )

        issues_str = '; '.join(last_review.issues) or last_review.feedback
        retry_feedback = (
            f'Previous attempt was rejected for: {issues_str}. '
            'Fix these exact issues in this attempt.'
        )
        logger.info(
            'Content validation attempt %d/%d rejected for %s (%s)',
            attempt, limit, content_type, issues_str[:200],
        )

    assert last_value is not None
    return ValidatedWorkflowResult(
        value=last_value,
        review_status='needs_review',
        feedback=last_review.feedback,
        issues=last_review.issues,
        attempts=limit,
        reviewed_chunks=last_chunks,
        reviewed_chars=last_chars,
    )
