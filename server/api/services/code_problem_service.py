"""Coding problem generation service with layered AST + independent oracle + optional sandbox verification (Phase C: PQA-03)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from api.services.ai import get_gemini_config, invoke_structured
from api.services.ai.prompts import CODING_PROBLEM_PROMPT
from api.services.ai.schemas import CodingProblemOutput
from api.services.code_execution_service import get_code_execution_service
from api.services.coding_verification_service import verify_coding_problem_spec

logger = logging.getLogger(__name__)


@dataclass
class GeneratedCodingProblem:
    title: str
    problem_statement: str
    starter_code: str
    reference_solution: str
    difficulty: str
    constraints: dict[str, Any]
    hints: list[str]
    visible_tests: list[dict[str, Any]]
    hidden_tests: list[dict[str, Any]]
    generation_provider: str
    generation_model: str
    is_verified: bool
    verification_status: str = 'unverified'
    verification_notes: str = ''
    explanation: str = ''
    examples: list[dict[str, Any]] = field(default_factory=list)
    concept_tag: str = ''
    oracle_key: str = ''
    floating_point_tolerance: float = 1e-4
    attempts: int = 1


class CodeProblemService:
    """Generates and rigorously verifies Python coding problems using GEMINI_CODING_MODEL."""

    def generate_problem(
        self,
        course_name: str,
        topic_name: str,
        topic_context: str = '',
        *,
        user=None,
        max_attempts: int = 2,
    ) -> GeneratedCodingProblem:
        cfg = get_gemini_config()
        executor = get_code_execution_service()
        feedback = ''
        last_result = None

        for attempt in range(1, max(1, max_attempts) + 1):
            ctx = topic_context[:3000] or 'General programming concepts.'
            if feedback:
                ctx = f'{ctx}\n\nPREVIOUS ATTEMPT REJECTED — FIX THESE ISSUES:\n{feedback}'

            output, meta = invoke_structured(
                CODING_PROBLEM_PROMPT,
                {
                    'course_name': course_name[:200],
                    'topic_name': topic_name[:200],
                    'topic_context': ctx,
                },
                CodingProblemOutput,
                activity_type='coding',
                user=user,
                model=cfg.coding_model,
                temperature=0.15,
                max_output_tokens=3800,
                metadata={'topic_name': topic_name[:120], 'attempt': attempt},
            )

            visible = [
                {**t.model_dump(), 'is_hidden': False, 'order': i, 'weight': 1.0}
                for i, t in enumerate(output.visible_tests, start=1)
            ]
            hidden = [
                {**t.model_dump(), 'is_hidden': True, 'order': len(visible) + i, 'weight': 1.0}
                for i, t in enumerate(output.hidden_tests, start=1)
            ]

            ver = verify_coding_problem_spec(
                starter_code=output.starter_code,
                reference_solution=output.reference_solution,
                tests=visible + hidden,
                oracle_key=output.oracle_key,
                tolerance=output.floating_point_tolerance,
                sandbox_executor=executor if executor.is_available() else None,
            )

            last_result = GeneratedCodingProblem(
                title=output.title,
                problem_statement=output.problem_statement,
                starter_code=output.starter_code,
                reference_solution=output.reference_solution,
                difficulty=output.difficulty,
                constraints=output.constraints,
                hints=output.hints,
                visible_tests=visible,
                hidden_tests=hidden,
                generation_provider=meta['provider'],
                generation_model=meta['model'],
                is_verified=ver.is_verified,
                verification_status=ver.verification_status,
                verification_notes=ver.notes,
                explanation=output.explanation,
                examples=[e.model_dump() for e in output.examples],
                concept_tag=output.concept_tag,
                oracle_key=ver.oracle_matched or output.oracle_key,
                floating_point_tolerance=output.floating_point_tolerance,
                attempts=attempt,
            )

            if ver.verification_status != 'invalid':
                return last_result

            feedback = ver.notes
            if ver.mismatched_cases:
                feedback += f' Mismatches: {ver.mismatched_cases[:3]}'
            logger.info('Coding problem attempt %s/%s rejected (%s)', attempt, max_attempts, ver.notes[:160])

        assert last_result is not None
        return last_result


_service: CodeProblemService | None = None


def get_code_problem_service() -> CodeProblemService:
    global _service
    if _service is None:
        _service = CodeProblemService()
    return _service
