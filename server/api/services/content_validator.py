"""Compatibility facade delegating to fail-closed LangChain review workflow."""

from api.services.ai.schemas import ValidationReview
from api.services.ai.workflows import ValidatedWorkflowResult, review_candidate, run_validated_workflow

ValidationResult = ValidationReview


def validate_content(
    content: str,
    topic: str,
    content_type: str,
    user_requirements: str = '',
    max_retries: int = 2,
    user=None,
) -> ValidationReview:
    return review_candidate(
        candidate_text=content,
        topic=topic,
        content_type=content_type,
        user_requirements=user_requirements,
        user=user,
    )


def validate_with_retry(
    generate_fn,
    topic: str,
    content_type: str,
    user_requirements: str = '',
    max_retries: int = 2,
    user=None,
) -> tuple[str, ValidatedWorkflowResult]:
    wf = run_validated_workflow(
        generate_fn=lambda _feedback: generate_fn(),
        serialize_fn=lambda x: str(x),
        topic=topic,
        content_type=content_type,
        user_requirements=user_requirements,
        user=user,
        max_retries=max_retries,
    )
    return wf.value, wf
