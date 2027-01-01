"""Mind map generation service using LangChain + Google Gemini structured output."""

from api.services.ai import invoke_structured
from api.services.ai.prompts import COURSE_MINDMAP_PROMPT, TOPIC_MINDMAP_PROMPT
from api.services.ai.schemas import MindMapOutput


class MindMapService:
    @staticmethod
    def generate_course_mindmap(course_title: str, user_level: str, *, user=None) -> dict:
        mm, _ = invoke_structured(
            COURSE_MINDMAP_PROMPT,
            {'course_title': course_title[:200], 'user_level': user_level[:40]},
            MindMapOutput,
            activity_type='mindmap',
            user=user,
            temperature=0.2,
            max_output_tokens=2048,
        )
        return mm.model_dump()

    @staticmethod
    def generate_topic_mindmap(topic_name: str, content: str, *, user=None) -> dict:
        mm, _ = invoke_structured(
            TOPIC_MINDMAP_PROMPT,
            {'topic_name': topic_name[:200], 'lesson_content': content[:8000]},
            MindMapOutput,
            activity_type='mindmap',
            user=user,
            temperature=0.15,
            max_output_tokens=2048,
        )
        return mm.model_dump()
