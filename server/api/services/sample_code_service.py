"""Editable sample code generator powered by LangChain + Google Gemini."""

from typing import Any

from api.services.ai import get_gemini_config, invoke_structured
from api.services.ai.prompts import SAMPLE_CODE_PROMPT
from api.services.ai.schemas import SampleCodeOutput


class SampleCodeService:
    def generate_sample(
        self,
        course_title: str,
        topic_name: str,
        topic_content: str = '',
        *,
        user=None,
    ) -> dict[str, Any]:
        cfg = get_gemini_config()
        sample, meta = invoke_structured(
            SAMPLE_CODE_PROMPT,
            {
                'course_title': course_title[:200],
                'topic_name': topic_name[:200],
                'topic_content': topic_content[:2000] or 'N/A',
            },
            SampleCodeOutput,
            activity_type='sample_code',
            user=user,
            model=cfg.coding_model,
            temperature=0.2,
            max_output_tokens=1536,
        )
        data = sample.model_dump()
        data['generation_provider'] = meta['provider']
        data['generation_model'] = meta['model']
        return data


_sample_code_service: SampleCodeService | None = None


def get_sample_code_service() -> SampleCodeService:
    global _sample_code_service
    if _sample_code_service is None:
        _sample_code_service = SampleCodeService()
    return _sample_code_service
