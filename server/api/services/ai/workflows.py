"""Composable LCEL/Runnable workflows with fail-closed validation & bounded retries."""

import logging
from dataclasses import dataclass, field
from typing import Callable, Generic, TypeVar

from .client import AIServiceError, invoke_structured
from .config import get_gemini_config
from .prompts import CONTENT_REVIEW_PROMPT
from .schemas import ValidationReview

logger = logging.getLogger(__name__)

T = TypeVar('T')


@dataclass
class ValidatedWorkflowResult(Generic[T]):
    value: T
    review_status: str  # 'approved' | 'needs_review' | 'rejected'
    feedback: str = ''
    issues: list[str] = field(default_factory=list)
    attempts: int = 1


def review_candidate(
    *,
    candidate_text: str,
    topic: str,
    content_type: str,
    user_requirements: str = '',
    user=None,
) -> ValidationReview:
    """Run fail-closed QA review via LangChain structured output."""
    if not candidate_text or not candidate_text.strip():
        return ValidationReview(
            approved=False,
            feedback='Generated content is empty.',
            issues=['empty_output'],
        )

    cfg = get_gemini_config()
    try:
        review, _ = invoke_structured(
            CONTENT_REVIEW_PROMPT,
            {
                'content_type': content_type,
                'topic': topic[:200],
                'user_requirements': user_requirements[:1000] or 'Standard clear educational tone',
                'candidate': candidate_text[:6000],
            },
            ValidationReview,
            activity_type='content_review',
            user=user,
            model=cfg.review_model,
            temperature=0.0,
            max_output_tokens=512,
            metadata={'reviewed_type': content_type},
        )
        return review
    except AIServiceError as exc:
        logger.warning('Reviewer call failed closed (%s)', exc.__class__.__name__)
        return ValidationReview(
            approved=False,
            feedback='Automated quality review was unavailable; marked for manual review.',
            issues=[f'reviewer_unavailable:{exc.__class__.__name__}'],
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
    """Generate -> Review -> Feedback-guided Retry loop (fail-closed, bounded)."""
    cfg = get_gemini_config()
    limit = max(1, (max_retries if max_retries is not None else cfg.review_max_retries))
    retry_feedback = ''
    last_value: T | None = None
    last_review = ValidationReview(approved=False, feedback='', issues=[])

    for attempt in range(1, limit + 1):
        last_value = generate_fn(retry_feedback)
        last_review = review_candidate(
            candidate_text=serialize_fn(last_value),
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
    )
