"""Dynamic interactive learning script generator (LangChain + Google Gemini)."""

from typing import Any

from api.services.ai import invoke_structured
from api.services.ai.prompts import DYNAMIC_SCRIPT_PROMPT
from api.services.ai.schemas import DynamicScriptOutput


class DynamicScriptService:
    """Produces schema-validated interactive lesson scripts composed of typed blocks."""

    def generate_script(
        self,
        course_title: str,
        topic_name: str,
        topic_description: str = '',
        lesson_content: str = '',
        system_prompt: str | None = None,
        mastery_brief: str = '',
        *,
        user=None,
    ) -> dict[str, Any]:
        script, meta = invoke_structured(
            DYNAMIC_SCRIPT_PROMPT,
            {
                'course_title': course_title[:200],
                'topic_name': topic_name[:200],
                'topic_description': topic_description[:1000] or 'N/A',
                'mastery_brief': (mastery_brief or 'No prior concept mastery recorded.')[:1000],
                'lesson_content': lesson_content[:4000] or 'N/A',
                'style_guidance': (system_prompt or '')[:1200],
            },
            DynamicScriptOutput,
            activity_type='dynamic_script',
            user=user,
            temperature=0.25,
            max_output_tokens=3072,
            metadata={'topic_name': topic_name[:120]},
        )
        data = script.model_dump()
        data['generation_model'] = meta['model']
        return data


_dynamic_script_service: DynamicScriptService | None = None


def get_dynamic_script_service() -> DynamicScriptService:
    global _dynamic_script_service
    if _dynamic_script_service is None:
        _dynamic_script_service = DynamicScriptService()
    return _dynamic_script_service
