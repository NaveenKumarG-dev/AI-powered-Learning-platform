"""Course planning service powered by LangChain + Google Gemini structured outputs."""

import logging

from api.services.ai import invoke_structured
from api.services.ai.prompts import COURSE_PLAN_PROMPT
from api.services.ai.schemas import CoursePlan

logger = logging.getLogger(__name__)


class CoursePlanningService:
    """Determines whether a topic is broad/narrow and builds a structured course plan."""

    def create_course_plan(self, course_title: str, course_description: str, *, user=None) -> CoursePlan:
        plan, meta = invoke_structured(
            COURSE_PLAN_PROMPT,
            {
                'course_title': course_title[:255],
                'course_description': course_description[:3000],
            },
            CoursePlan,
            activity_type='course_planning',
            user=user,
            temperature=0.2,
            metadata={'course_title': course_title[:120]},
        )
        logger.info(
            'Course plan generated via %s/%s: is_broad=%s total_courses=%d',
            meta['provider'],
            meta['model'],
            plan.is_broad,
            plan.total_courses,
        )
        return plan

    @staticmethod
    def plan_to_dict(plan: CoursePlan) -> dict:
        return plan.model_dump()
