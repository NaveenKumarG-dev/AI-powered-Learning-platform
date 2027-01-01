"""Coding problem generation service (Gemini coding model + optional sandbox verification)."""

import logging
from dataclasses import dataclass
from typing import Any

from api.services.ai import get_gemini_config, invoke_structured
from api.services.ai.prompts import CODING_PROBLEM_PROMPT
from api.services.ai.schemas import CodingProblemOutput
from api.services.code_execution_service import CodeRunnerDisabledError, get_code_execution_service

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


class CodeProblemService:
    """Generates validated Python coding problems using GEMINI_CODING_MODEL."""

    def generate_problem(
        self,
        course_name: str,
        topic_name: str,
        topic_context: str = '',
        *,
        user=None,
    ) -> GeneratedCodingProblem:
        cfg = get_gemini_config()
        output, meta = invoke_structured(
            CODING_PROBLEM_PROMPT,
            {
                'course_name': course_name[:200],
                'topic_name': topic_name[:200],
                'topic_context': topic_context[:3000] or 'General programming concepts.',
            },
            CodingProblemOutput,
            activity_type='coding',
            user=user,
            model=cfg.coding_model,
            temperature=0.15,
            max_output_tokens=3072,
            metadata={'topic_name': topic_name[:120]},
        )

        visible = [
            {**t.model_dump(), 'is_hidden': False, 'order': i, 'weight': 1.0}
            for i, t in enumerate(output.visible_tests, start=1)
        ]
        hidden = [
            {**t.model_dump(), 'is_hidden': True, 'order': len(visible) + i, 'weight': 1.0}
            for i, t in enumerate(output.hidden_tests, start=1)
        ]

        is_verified, verification_status, verification_notes = self._verify_in_sandbox(
            output.reference_solution, visible + hidden
        )

        return GeneratedCodingProblem(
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
            is_verified=is_verified,
            verification_status=verification_status,
            verification_notes=verification_notes,
        )

    @staticmethod
    def _verify_in_sandbox(reference_solution: str, tests: list[dict[str, Any]]) -> tuple[bool, str, str]:
        """Verify LLM reference solution passes generated tests when sandbox is enabled."""
        executor = get_code_execution_service()
        if not executor.is_available():
            return (
                False,
                'unverified',
                'Unverified AI-generated practice exercise: automated test verification requires an isolated sandbox runner.',
            )
        from types import SimpleNamespace

        case_objs = [
            SimpleNamespace(id=i, input_data=t['input_data'], expected_output=t['expected_output'], is_hidden=t['is_hidden'])
            for i, t in enumerate(tests, start=1)
        ]
        try:
            res = executor.run_python_tests(reference_solution, case_objs)
            if res['score_percent'] == 100.0:
                return (True, 'verified', 'Reference solution passed all automated tests in isolated sandbox.')
            return (
                False,
                'invalid',
                f"Reference solution passed only {res['passed_tests']}/{res['total_tests']} generated tests.",
            )
        except (CodeRunnerDisabledError, Exception) as exc:
            logger.warning('Could not verify generated coding problem (%s)', exc.__class__.__name__)
            return (
                False,
                'unverified',
                'Sandbox verification could not complete; treat expected outputs as unverified.',
            )


_service: CodeProblemService | None = None


def get_code_problem_service() -> CodeProblemService:
    global _service
    if _service is None:
        _service = CodeProblemService()
    return _service
