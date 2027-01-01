"""Redesigned Educational Podcast Service (Phase C: PQA-05).

Replaces broken Edge-TTS (HTTP 403) and shallow 4-turn scripts with:
- Structured chaptered episodes (`PodcastEpisodeOutput`) tailored to learner mastery & gaps.
- Anti-fluff multi-speaker prompts assigning distinct intellectual roles (explainer vs skeptic/learner).
- Centralized `GeminiTTSService` (`gemini-3.8-flash-lite-tts` default) with distinct voices
  (`Kore` & `Puck`), SHA-256 caching, FFmpeg loudnorm normalization, and exact `ffprobe` timestamps.
- Persisted speaker-badged transcripts + chapters + optional RAG indexing (`source_kind='podcast'`).
"""

from __future__ import annotations

import logging
import os
import uuid
from collections.abc import Callable
from typing import Any

from django.conf import settings

from api.services.ai import invoke_structured
from api.services.ai.prompts import (
    PODCAST_PERSONAS_PROMPT,
    PODCAST_SCENARIOS_PROMPT,
    PODCAST_SCRIPT_PROMPT,
)
from api.services.ai.schemas import (
    PersonaOptionsOutput,
    PodcastEpisodeOutput,
    ScenarioOptionsOutput,
)
from api.services.ai.workflows import ValidatedWorkflowResult, run_validated_workflow
from api.services.tts_service import get_tts_service

logger = logging.getLogger(__name__)


FORMAT_GUIDANCE_MAP: dict[str, str] = {
    'quick_concept': (
        'Quick concept briefing: crisp mental model, one memorable analogy, one concrete numeric/real example, '
        'and one fast check-yourself takeaway (6-8 focused turns).'
    ),
    'detailed_discussion': (
        'Deep educational seminar: build from motivation and intuition through a full worked example with explicit '
        'numbers or mechanism steps, debate edge cases and trade-offs, bust a common misconception, and close with '
        'a challenging reflection question (12-16 rich turns).'
    ),
    'guided_revision': (
        'Guided active-recall revision: host asks structured recall questions before explaining, pauses for '
        'the learner to reason mentally, contrasts easily confused concepts, and summarizes high-yield exam pitfalls (10-14 turns).'
    ),
    'misconception_focus': (
        'Misconception clinic: open with the most tempting wrong intuition, dissect step-by-step why it fails using '
        'a counterexample, reconstruct the correct mental model, and verify with a follow-up scenario (10-14 turns).'
    ),
}


class PodcastService:
    def __init__(self, *, tts_service=None):
        self.tts = tts_service or get_tts_service()
        self.default_voice_1 = getattr(settings, 'GEMINI_TTS_HOST1_VOICE', 'Kore')
        self.default_voice_2 = getattr(settings, 'GEMINI_TTS_HOST2_VOICE', 'Puck')

    def generate_persona_options(self, text: str, *, user=None) -> list[dict[str, str]]:
        result, _ = invoke_structured(
            PODCAST_PERSONAS_PROMPT,
            {'content': text[:10000]},
            PersonaOptionsOutput,
            activity_type='podcast',
            user=user,
            temperature=0.5,
            max_output_tokens=1024,
        )
        return [pair.model_dump() for pair in result.options]

    def generate_scenario_options(
        self,
        text: str,
        personas: dict[str, str] | None = None,
        *,
        user=None,
    ) -> list[str]:
        persona_str = (
            f"{personas.get('person1', 'Host 1')} and {personas.get('person2', 'Host 2')}"
            if personas
            else 'two engaging hosts'
        )
        result, _ = invoke_structured(
            PODCAST_SCENARIOS_PROMPT,
            {'personas': persona_str[:200], 'content': text[:10000]},
            ScenarioOptionsOutput,
            activity_type='podcast',
            user=user,
            temperature=0.5,
            max_output_tokens=1024,
        )
        return result.options

    def generate_episode_script(
        self,
        *,
        text: str,
        topic_name: str,
        host1: str,
        host2: str,
        instruction: str,
        style_guidance: str = '',
        difficulty: str = 'intermediate',
        mastery_brief: str = '',
        length_mode: str = 'standard',
        format_mode: str = 'detailed_discussion',
        user=None,
    ) -> ValidatedWorkflowResult[PodcastEpisodeOutput]:
        fmt = format_mode if format_mode in FORMAT_GUIDANCE_MAP else 'detailed_discussion'
        format_guidance = FORMAT_GUIDANCE_MAP[fmt]
        if length_mode == 'concise' or fmt == 'quick_concept':
            length_guidance = '~280-420 words total, tight 2-minute briefing'
        else:
            length_guidance = '~600-950 words total, substantive 4-6 minute deep dive'

        def _generate(retry_feedback: str) -> PodcastEpisodeOutput:
            ep, _ = invoke_structured(
                PODCAST_SCRIPT_PROMPT,
                {
                    'person1': host1,
                    'person2': host2,
                    'instruction': instruction,
                    'style_guidance': style_guidance,
                    'format_guidance': format_guidance,
                    'length_guidance': length_guidance,
                    'retry_feedback': retry_feedback,
                    'topic_name': topic_name[:160],
                    'difficulty': difficulty,
                    'mastery_brief': (mastery_brief or 'No prior concept mastery recorded.')[:600],
                    'content': text[:12000],
                },
                PodcastEpisodeOutput,
                activity_type='podcast',
                user=user,
                temperature=0.45,
                max_output_tokens=5120,
            )
            return ep

        return run_validated_workflow(
            generate_fn=_generate,
            serialize_fn=lambda e: e.model_dump_json(),
            topic=topic_name,
            content_type='podcast_script',
            user_requirements=f'{instruction}\n{style_guidance}'.strip(),
            user=user,
            max_retries=2,
        )

    def generate_podcast(
        self,
        *,
        text: str,
        instruction: str | None = None,
        person1: str | None = None,
        person2: str | None = None,
        system_prompt: str | None = None,
        topic_name: str = 'Lesson Overview',
        difficulty: str = 'intermediate',
        mastery_brief: str = '',
        length_mode: str = 'standard',
        format_mode: str = 'detailed_discussion',
        voice1: str | None = None,
        voice2: str | None = None,
        episode_override: dict[str, Any] | None = None,
        user=None,
        progress_cb: Callable[..., None] | None = None,
        cancel_cb: Callable[[], bool] | None = None,
        pace_seconds: float = 0.0,
    ) -> dict[str, Any]:
        """Generate structured chaptered episode, synthesize multi-voice Gemini TTS, assemble MP3."""
        if cancel_cb and cancel_cb():
            raise InterruptedError('Podcast job cancelled before planning.')
        host1 = (person1 or 'Dr. Maya').strip()[:100]
        host2 = (person2 or 'Alex').strip()[:100]
        theme = (instruction or 'Cover core intuition, a concrete example, and a common misconception.').strip()[:500]
        style_guidance = (system_prompt or '')[:1200]

        def _emit(status: str, pct: int, msg: str, *, completed_stage: str | None = None) -> None:
            if progress_cb:
                progress_cb(
                    status=status,
                    progress_percent=pct,
                    progress_message=msg,
                    current_stage=status,
                    mark_completed_stage=completed_stage,
                )

        _emit('planning', 12, 'Planning chaptered podcast episode...')
        if episode_override:
            ep = PodcastEpisodeOutput.model_validate(episode_override)
            review_status = 'approved'
            review_feedback = 'Pre-validated episode script supplied.'
        else:
            wf = self.generate_episode_script(
                text=text,
                topic_name=topic_name,
                host1=host1,
                host2=host2,
                instruction=theme,
                style_guidance=style_guidance,
                difficulty=difficulty,
                mastery_brief=mastery_brief,
                length_mode=length_mode,
                format_mode=format_mode,
                user=user,
            )
            ep = wf.value
            review_status = wf.review_status
            review_feedback = wf.feedback

        _emit('validating', 30, f'Validated {len(ep.chapters)} chapters.', completed_stage='planning')

        # Flatten chapter turns while preserving chapter titles and deterministic voice mapping
        flat_turns: list[dict[str, Any]] = []
        for ch in ep.chapters:
            for turn in ch.turns:
                flat_turns.append({
                    'speaker': turn.speaker.strip(),
                    'text': turn.text.strip(),
                    'chapter_title': ch.chapter_title.strip(),
                })

        speaker_voices = {
            host1.lower(): (voice1 or self.default_voice_1),
            host2.lower(): (voice2 or self.default_voice_2),
        }
        # Map any slight alias variation deterministically to alternating voices
        for t in flat_turns:
            key = t['speaker'].lower()
            if key not in speaker_voices:
                speaker_voices[key] = (
                    voice2 or self.default_voice_2
                    if len(speaker_voices) % 2 == 1
                    else voice1 or self.default_voice_1
                )

        output_dir = os.path.join(settings.MEDIA_ROOT, 'podcasts')
        os.makedirs(output_dir, exist_ok=True)
        final_path = os.path.join(output_dir, f'podcast_{uuid.uuid4().hex[:12]}.mp3')

        _emit('synthesizing_audio', 45, f'Synthesizing {len(flat_turns)} multi-speaker turns via Gemini TTS...')
        if cancel_cb and cancel_cb():
            raise InterruptedError('Podcast job cancelled before audio synthesis.')
        segments, chapters, duration_s, tts_model = self.tts.synthesize_dialogue_turns(
            flat_turns,
            speaker_voices=speaker_voices,
            output_mp3=final_path,
            user=user,
            pace_seconds=pace_seconds,
            cancel_cb=cancel_cb,
        )

        transcript = [
            {
                'index': seg.index,
                'speaker': seg.speaker,
                'voice': seg.voice_name,
                'chapter_title': seg.chapter_title,
                'text': seg.text,
                'start_seconds': seg.start_seconds,
                'end_seconds': seg.end_seconds,
                'duration_seconds': seg.duration_seconds,
                'cache_hit': seg.cache_hit,
            }
            for seg in segments
        ]
        word_count = sum(len(s.text.split()) for s in segments)
        return {
            'audio_path': final_path,
            'duration_seconds': int(round(duration_s)),
            'episode_title': ep.episode_title,
            'summary': ep.summary,
            'key_takeaways': ep.key_takeaways,
            'chapters': chapters,
            'transcript': transcript,
            'script': transcript,
            'word_count': word_count,
            'turn_count': len(transcript),
            'review_status': review_status,
            'review_feedback': review_feedback,
            'person1': host1,
            'person2': host2,
            'voice1': voice1 or self.default_voice_1,
            'voice2': voice2 or self.default_voice_2,
            'tts_model': tts_model,
            'format_mode': format_mode if format_mode in FORMAT_GUIDANCE_MAP else 'detailed_discussion',
            'cache_hits': sum(1 for s in segments if s.cache_hit),
        }


_podcast_service: PodcastService | None = None


def get_podcast_service() -> PodcastService:
    global _podcast_service
    if _podcast_service is None:
        _podcast_service = PodcastService()
    return _podcast_service
