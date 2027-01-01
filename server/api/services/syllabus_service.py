"""Two-layer personalized syllabus generation via LangChain + Google Gemini (Phase A: PQA-07, PQA-13)."""

import logging
from typing import Any

from django.conf import settings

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


def _map_diagnosed_level_to_difficulty(assessment_result: dict[str, Any] | None, catalog_difficulty: str) -> str:
    """Keep diagnosed learner difficulty distinct from catalog difficulty (fixes PQA-13 clobber bug)."""
    if not assessment_result:
        return (catalog_difficulty or 'beginner').strip().lower()
    raw = str(assessment_result.get('knowledge_level') or 'None').strip().lower()
    return {
        'none': 'beginner',
        'basic': 'beginner',
        'beginner': 'beginner',
        'intermediate': 'intermediate',
        'advanced': 'advanced',
    }.get(raw, 'beginner')


def _build_knowledge_adaptation(assessment_result: dict[str, Any] | None) -> str:
    if not assessment_result:
        return 'No diagnostic assessment provided; assume beginner-to-intermediate progression.'

    level = assessment_result.get('knowledge_level', 'None')
    pct = float(assessment_result.get('weighted_score_percentage', assessment_result.get('knowledge_percentage', 0.0)))
    conf = assessment_result.get('diagnosis_confidence', '')
    known = ', '.join(assessment_result.get('known_topics', [])[:10])
    weak = ', '.join(assessment_result.get('weak_topics', [])[:10])
    unknown = ', '.join(assessment_result.get('unknown_topics', [])[:10])

    conf_str = f', confidence={conf}' if conf else ''
    parts = [f'Diagnosed learner level: {level} ({pct:.1f}% difficulty-weighted score{conf_str}).']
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
        mastery_brief: dict[str, Any] | None = None,
        prerequisite_order: list[str] | None = None,
        user=None,
        max_attempts: int | None = None,
    ) -> ValidatedWorkflowResult[SyllabusSchema]:
        cfg = get_gemini_config()
        study_addition = StudyMethodPreferences.get_prompt_addition(study_method, custom_study_method)
        adaptation = _build_knowledge_adaptation(assessment_result)
        if mastery_brief and mastery_brief.get('prompt_summary'):
            adaptation = f"{adaptation} Concept mastery: {mastery_brief['prompt_summary']}"
        prereq_text = (
            ' -> '.join(prerequisite_order[:20])
            if prerequisite_order
            else 'Order concepts strictly from foundational prerequisites to advanced applications.'
        )
        target_difficulty = _map_diagnosed_level_to_difficulty(assessment_result, difficulty)
        max_out = int(getattr(settings, 'AI_SYLLABUS_MAX_OUTPUT_TOKENS', 8192))

        def _generate(retry_feedback: str) -> SyllabusSchema:
            syllabus, _ = invoke_structured(
                SYLLABUS_PROMPT,
                {
                    'course_name': course_name[:200],
                    'course_description': course_description[:2000],
                    'difficulty': difficulty,
                    'study_method_addition': study_addition,
                    'knowledge_adaptation': adaptation,
                    'prerequisite_order': prereq_text,
                    'retry_feedback': retry_feedback,
                },
                SyllabusSchema,
                activity_type='syllabus',
                user=user,
                temperature=0.25,
                max_output_tokens=max_out,
                metadata={'course_name': course_name[:120], 'study_method': study_method},
            )
            syllabus.study_method = study_method
            # PQA-13: Preserve BOTH learner-adapted difficulty AND catalog difficulty instead of clobbering.
            syllabus.catalog_difficulty = difficulty
            syllabus.diagnosed_level = target_difficulty
            syllabus.difficulty_level = target_difficulty
            return syllabus

        def _serialize_for_review(s: SyllabusSchema) -> str:
            lines = [
                f'# {s.course_name}',
                f'Objective: {s.course_objective}',
                f'Study method: {s.study_method} | Target learner level (AUTHORITATIVE): {s.diagnosed_level}',
                f'Modules: {s.total_modules} | Estimated hours: {s.total_estimated_hours}',
            ]
            for i, m in enumerate(s.modules, start=1):
                lines.append(
                    f'\n## Module {i}: {m.module_name} ({m.difficulty_level}, {m.estimated_duration_minutes} min)'
                )
                lines.append(m.module_description)
                for j, t in enumerate(m.topics, start=1):
                    lines.append(
                        f'- {i}.{j} {t.topic_name} ({t.estimated_duration_minutes} min): {t.short_description}'
                    )
            return '\n'.join(lines)

        return run_validated_workflow(
            generate_fn=_generate,
            serialize_fn=_serialize_for_review,
            topic=course_name,
            content_type='syllabus',
            user_requirements=(
                f'Study method: {study_method}. {study_addition}\n'
                f'Authoritative target learner level: {target_difficulty} '
                f'(ignore any different catalog label).'
            ).strip(),
            user=user,
            max_retries=max_attempts or cfg.review_max_retries,
        )

    @staticmethod
    def syllabus_to_dict(syllabus: SyllabusSchema) -> dict[str, Any]:
        return syllabus.model_dump()
