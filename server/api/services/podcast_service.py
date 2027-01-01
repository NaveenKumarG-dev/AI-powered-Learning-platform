"""Podcast generation service: LangChain Gemini scripts + Edge-TTS + FFmpeg concat."""

import asyncio
import logging
import os
import shutil
import subprocess
import tempfile
import uuid
from typing import Any

import edge_tts
from django.conf import settings

from api.services.ai import invoke_structured
from api.services.ai.prompts import (
    PODCAST_PERSONAS_PROMPT,
    PODCAST_SCENARIOS_PROMPT,
    PODCAST_SCRIPT_PROMPT,
)
from api.services.ai.schemas import (
    PersonaOptionsOutput,
    PodcastScriptOutput,
    ScenarioOptionsOutput,
)
from api.services.ai.workflows import ValidatedWorkflowResult, run_validated_workflow

logger = logging.getLogger(__name__)


class PodcastService:
    def __init__(self):
        self.voice_map = {
            'person1': 'en-US-GuyNeural',
            'person2': 'en-US-JennyNeural',
        }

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

    def generate_podcast(
        self,
        *,
        text: str,
        instruction: str | None = None,
        person1: str | None = None,
        person2: str | None = None,
        system_prompt: str | None = None,
        topic_name: str = 'Lesson Overview',
        user=None,
    ) -> dict[str, Any]:
        """Generate validated script, synthesize TTS, merge via FFmpeg, and return temp MP3 path."""
        host1 = (person1 or 'Host 1').strip()[:100]
        host2 = (person2 or 'Host 2').strip()[:100]
        theme = (instruction or 'Cover the core ideas naturally.').strip()[:500]
        style_guidance = (system_prompt or '')[:1200]

        def _generate(retry_feedback: str) -> PodcastScriptOutput:
            script, _ = invoke_structured(
                PODCAST_SCRIPT_PROMPT,
                {
                    'person1': host1,
                    'person2': host2,
                    'instruction': theme,
                    'style_guidance': style_guidance,
                    'retry_feedback': retry_feedback,
                    'content': text[:12000],
                },
                PodcastScriptOutput,
                activity_type='podcast',
                user=user,
                temperature=0.5,
                max_output_tokens=4096,
            )
            return script

        wf: ValidatedWorkflowResult[PodcastScriptOutput] = run_validated_workflow(
            generate_fn=_generate,
            serialize_fn=lambda s: s.model_dump_json(),
            topic=topic_name,
            content_type='podcast_script',
            user_requirements=f'{theme}\n{style_guidance}'.strip(),
            user=user,
        )

        script_turns = [t.model_dump() for t in wf.value.conversation]
        audio_path, duration_seconds = self._synthesize_and_concat(script_turns, host1)

        return {
            'audio_path': audio_path,
            'duration_seconds': duration_seconds,
            'script': script_turns,
            'review_status': wf.review_status,
            'review_feedback': wf.feedback,
            'person1': host1,
            'person2': host2,
        }

    def _synthesize_and_concat(self, turns: list[dict[str, str]], person1_role: str) -> tuple[str, int | None]:
        """Synthesize Edge-TTS segments in isolated loop and merge cleanly via FFmpeg."""
        output_dir = os.path.join(settings.MEDIA_ROOT, 'podcasts')
        os.makedirs(output_dir, exist_ok=True)
        workdir = tempfile.mkdtemp(prefix='podcast_seg_')
        final_path = os.path.join(output_dir, f'podcast_{uuid.uuid4().hex[:12]}.mp3')

        async def _build_segments() -> list[str]:
            paths: list[str] = []
            for idx, turn in enumerate(turns):
                text = (turn.get('text') or '').strip()
                speaker = (turn.get('speaker') or '').strip()
                if not text:
                    continue
                voice = self.voice_map['person1'] if speaker.lower() == person1_role.lower() else self.voice_map['person2']
                seg_path = os.path.join(workdir, f'seg_{idx:03d}.mp3')
                await edge_tts.Communicate(text, voice).save(seg_path)
                paths.append(seg_path)
            return paths

        try:
            # Always run inside a dedicated event loop (safe under WSGI and ASGI).
            loop = asyncio.new_event_loop()
            try:
                segment_files = loop.run_until_complete(_build_segments())
            finally:
                loop.close()

            if not segment_files:
                raise RuntimeError('No podcast audio segments were generated.')

            list_file = os.path.join(workdir, 'concat.txt')
            with open(list_file, 'w', encoding='utf-8') as f:
                for path in segment_files:
                    escaped = os.path.abspath(path).replace("'", "'\\''")
                    f.write(f"file '{escaped}'\n")

            ffmpeg = shutil.which('ffmpeg')
            if ffmpeg:
                cmd = [
                    ffmpeg, '-y',
                    '-f', 'concat', '-safe', '0',
                    '-i', list_file,
                    '-c:a', 'libmp3lame', '-b:a', '128k',
                    final_path,
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)  # noqa: S603 - resolved ffmpeg path, arg list
                if proc.returncode != 0:
                    raise RuntimeError('FFmpeg audio merge failed.')
            else:
                raise RuntimeError('FFmpeg is required to merge podcast audio segments cleanly.')

            duration = _probe_duration(final_path)
            return final_path, duration
        finally:
            shutil.rmtree(workdir, ignore_errors=True)


def _probe_duration(path: str) -> int | None:
    ffprobe = shutil.which('ffprobe')
    if not ffprobe:
        return None
    try:
        res = subprocess.run(  # noqa: S603 - resolved ffprobe path, arg list
            [ffprobe, '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
            capture_output=True, text=True, timeout=30, check=True,
        )
        return int(float(res.stdout.strip()))
    except Exception:
        return None


_podcast_service: PodcastService | None = None


def get_podcast_service() -> PodcastService:
    global _podcast_service
    if _podcast_service is None:
        _podcast_service = PodcastService()
    return _podcast_service
