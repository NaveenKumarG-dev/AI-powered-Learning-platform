"""Two-layer personalized syllabus generation via LangChain + Google Gemini."""

import logging
from typing import Any

from api.services.ai import get_gemini_config, invoke_structured
from api.services.ai.prompts import SYLLABUS_PROMPT
from api.services.ai.schemas import SyllabusSchema
from api.services.ai.workflows import ValidatedWorkflowResult, run_validated_workflow

logger = logging.getLogger(__name__)


class StudyMethodPreferences:
    PREFERENCE_OPTIONS = {
        'real_world': (
            'Include extensive real-world examples, case studies, and practical industry applications.'
        ),
        'theory_depth': (
            'Focus on theoretical foundations, formal definitions, proofs, and first-principles rigor.'
        ),
        'project_based': (
            'Structure each module around tangible hands-on projects, milestones, and deliverables.'
        ),
        'custom': '',
    }

    @staticmethod
    def get_prompt_addition(study_method: str, custom_text: str = '') -> str:
        if study_method == 'custom' and custom_text.strip():
            return f'Customize the curriculum for this learner goal: {custom_text.strip()[:600]}'
        return StudyMethodPreferences.PREFERENCE_OPTIONS.get(
            study_method, StudyMethodPreferences.PREFERENCE_OPTIONS['real_world']
        )


def _build_knowledge_adaptation(assessment_result: dict[str, Any] | None) -> str:
    if not assessment_result:
        return 'No diagnostic assessment provided; assume beginner-to-intermediate progression.'

    level = assessment_result.get('knowledge_level', 'None')
    pct = float(assessment_result.get('knowledge_percentage', 0.0))
    known = ', '.join(assessment_result.get('known_topics', [])[:10])
    weak = ', '.join(assessment_result.get('weak_topics', [])[:10])
    unknown = ', '.join(assessment_result.get('unknown_topics', [])[:10])

    parts = [f'Diagnosed level: {level} ({pct:.1f}% accuracy on answered items).']
    if known:
        parts.append(f'Already known (keep concise): {known}.')
    if weak:
        parts.append(f'Weak areas (reinforce with practice): {weak}.')
    if unknown:
        parts.append(f'Unknown areas (teach from fundamentals): {unknown}.')
    return ' '.join(parts)


class SyllabusGenerator:
    """Generates and QA-reviews structured course syllabi using LCEL + Pydantic v2."""

    def generate_syllabus(
        self,
        *,
        course_name: str,
        course_description: str,
        difficulty: str,
        study_method: str,
        custom_study_method: str = '',
        assessment_result: dict[str, Any] | None = None,
        user=None,
        max_attempts: int | None = None,
    ) -> ValidatedWorkflowResult[SyllabusSchema]:
        cfg = get_gemini_config()
        study_addition = StudyMethodPreferences.get_prompt_addition(study_method, custom_study_method)
        adaptation = _build_knowledge_adaptation(assessment_result)

        def _generate(retry_feedback: str) -> SyllabusSchema:
            syllabus, _ = invoke_structured(
                SYLLABUS_PROMPT,
                {
                    'course_name': course_name[:200],
                    'course_description': course_description[:2000],
                    'difficulty': difficulty,
                    'study_method_addition': study_addition,
                    'knowledge_adaptation': adaptation,
                    'retry_feedback': retry_feedback,
                },
                SyllabusSchema,
                activity_type='syllabus',
                user=user,
                temperature=0.25,
                max_output_tokens=4096,
                metadata={'course_name': course_name[:120], 'study_method': study_method},
            )
            syllabus.study_method = study_method
            syllabus.difficulty_level = difficulty
            return syllabus

        return run_validated_workflow(
            generate_fn=_generate,
            serialize_fn=lambda s: s.model_dump_json(indent=2),
            topic=course_name,
            content_type='syllabus',
            user_requirements=study_addition,
            user=user,
            max_retries=max_attempts or cfg.review_max_retries,
        )

    @staticmethod
    def syllabus_to_dict(syllabus: SyllabusSchema) -> dict[str, Any]:
        return syllabus.model_dump()
