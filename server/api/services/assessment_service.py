"""Topic content, quiz, remediation, roadmap refinement, and personalization service."""

import json
import logging
from typing import Any

from api.services.ai import invoke_structured, invoke_text
from api.services.ai.prompts import (
    REFINE_ROADMAP_PROMPT,
    REMEDIATION_PROMPT,
    SYSTEM_PROMPT_PERSONALIZATION_PROMPT,
    TOPIC_CONTENT_PROMPT,
    TOPIC_QUIZ_PROMPT,
)
from api.services.ai.schemas import (
    RefinedRoadmapOutput,
    RemediationOutput,
    TopicQuizOutput,
)
from api.services.ai.workflows import ValidatedWorkflowResult, run_validated_workflow

logger = logging.getLogger(__name__)


class AssessmentService:
    """Unified LangChain + Gemini service for lesson content and formative assessments."""

    def generate_personalized_system_prompt(
        self,
        *,
        course_title: str,
        diagnosed_level: str,
        study_method: str,
        study_desc: str,
        user=None,
    ) -> str:
        text, _ = invoke_text(
            SYSTEM_PROMPT_PERSONALIZATION_PROMPT,
            {
                'course_title': course_title[:200],
                'diagnosed_level': diagnosed_level,
                'study_method': study_method.replace('_', ' '),
                'study_desc': study_desc[:800],
            },
            activity_type='assessment',
            user=user,
            temperature=0.3,
            max_output_tokens=512,
        )
        return text

    def generate_topic_content(
        self,
        course_name: str,
        topic_name: str,
        study_method: str = '',
        topic_description: str = '',
        system_prompt: str | None = None,
        mastery_brief: str = '',
        *,
        user=None,
    ) -> ValidatedWorkflowResult[str]:
        style_guidance = system_prompt or (
            f'Adapt teaching style toward: {study_method}.' if study_method else ''
        )
        m_brief = (mastery_brief or 'No prior concept-level mastery recorded yet.')[:1200]

        def _generate(retry_feedback: str) -> str:
            text, _ = invoke_text(
                TOPIC_CONTENT_PROMPT,
                {
                    'course_name': course_name[:200],
                    'topic_name': topic_name[:200],
                    'topic_description': topic_description[:1200] or 'Cover fundamentals through practical usage.',
                    'style_guidance': style_guidance[:1500],
                    'mastery_brief': m_brief,
                    'retry_feedback': retry_feedback,
                },
                activity_type='notes',
                user=user,
                temperature=0.4,
                max_output_tokens=4096,
                metadata={'topic_name': topic_name[:120]},
            )
            return text

        return run_validated_workflow(
            generate_fn=_generate,
            serialize_fn=lambda text: text,
            topic=topic_name,
            content_type='notes',
            user_requirements=style_guidance[:1000],
            user=user,
        )

    def generate_topic_quiz(
        self,
        topic_name: str,
        topic_content: str,
        mastery_brief: str = '',
        *,
        user=None,
    ) -> TopicQuizOutput:
        quiz, _ = invoke_structured(
            TOPIC_QUIZ_PROMPT,
            {
                'topic_name': topic_name[:200],
                'mastery_brief': (mastery_brief or 'No prior mastery data.')[:1000],
                'lesson_content': topic_content[:6000],
            },
            TopicQuizOutput,
            activity_type='quiz',
            user=user,
            temperature=0.15,
            max_output_tokens=2500,
            metadata={'topic_name': topic_name[:120]},
        )
        return quiz

    def generate_remediation_content(
        self,
        course_name: str,
        topic_name: str,
        weak_areas: list[str],
        original_content: str,
        system_prompt: str | None = None,
        mastery_brief: str = '',
        *,
        user=None,
    ) -> ValidatedWorkflowResult[RemediationOutput]:
        style_guidance = (system_prompt or '')[:1500]
        weak_text = '\n'.join(f'- {area[:300]}' for area in weak_areas[:10])
        m_brief = (mastery_brief or 'Insufficient prior error history to infer specific misconceptions.')[:1200]

        def _generate(retry_feedback: str) -> RemediationOutput:
            rem, _ = invoke_structured(
                REMEDIATION_PROMPT,
                {
                    'course_name': course_name[:200],
                    'topic_name': topic_name[:200],
                    'lesson_content': original_content[:4000],
                    'mastery_brief': m_brief,
                    'weak_areas': weak_text,
                    'style_guidance': style_guidance,
                    'retry_feedback': retry_feedback,
                },
                RemediationOutput,
                activity_type='remediation',
                user=user,
                temperature=0.35,
                max_output_tokens=3500,
                metadata={'topic_name': topic_name[:120]},
            )
            return rem

        return run_validated_workflow(
            generate_fn=_generate,
            serialize_fn=lambda rem: rem.model_dump_json(),
            topic=topic_name,
            content_type='remediation',
            user_requirements=style_guidance[:1000],
            user=user,
        )

    def refine_roadmap(
        self,
        course_name: str,
        remaining_topics: list[dict[str, str]],
        weak_areas: list[str],
        *,
        user=None,
    ) -> dict[str, Any]:
        if not remaining_topics:
            return {'topics': []}
        refined, _ = invoke_structured(
            REFINE_ROADMAP_PROMPT,
            {
                'course_name': course_name[:200],
                'remaining_topics': json.dumps(remaining_topics[:15]),
                'weak_areas': json.dumps([w[:200] for w in weak_areas[:10]]),
            },
            RefinedRoadmapOutput,
            activity_type='assessment',
            user=user,
            temperature=0.15,
            max_output_tokens=1024,
        )
        return refined.model_dump()


_assessment_service: AssessmentService | None = None


def get_assessment_service() -> AssessmentService:
    global _assessment_service
    if _assessment_service is None:
        _assessment_service = AssessmentService()
    return _assessment_service
