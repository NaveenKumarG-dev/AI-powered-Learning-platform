"""Audio-First Educational Video Pipeline (Phase C: PQA-04).

Workflow:
1. planning: Gemini + LangChain generates strongly typed `VideoStoryboard`.
2. validating: Pydantic enforces schema + >=3 distinct scene types (1 bounded retry).
3. synthesizing_audio: Gemini TTS synthesizes every narration beat, measuring exact `ffprobe` durations.
4. rendering: Chromium renders one crisp 1920x1080 PNG per progressive reveal beat (KaTeX,
   Pygments, Matplotlib 180-DPI, SVG flow), builds FFmpeg beat clips + scene fades,
   and emits WebVTT captions, SRT, chapters, and synced transcript.
5. final_validation: Automated QA checks diversity, blank frames, DOM overflow, MP4 streams,
   A/V duration delta, silence ratio, and VTT captions.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from typing import Any

from django.conf import settings

from api.services.ai import invoke_structured
from api.services.ai.prompts import VIDEO_STORYBOARD_PROMPT
from api.services.tts_service import create_silence_wav, get_tts_service

from .renderer import FRAME_H, FRAME_W, build_scene_html, render_frames_batch
from .schemas import VideoStoryboard, VideoStoryboardLLM
from .validator import build_quality_report, check_frame_not_blank, validate_storyboard_semantics

logger = logging.getLogger(__name__)


def _fmt_vtt_ts(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f'{hrs:02d}:{mins:02d}:{secs:02d}.{ms:03d}'


def build_webvtt(cues: list[dict[str, Any]]) -> str:
    lines = ['WEBVTT', '']
    for idx, cue in enumerate(cues, start=1):
        lines.append(str(idx))
        lines.append(f"{_fmt_vtt_ts(cue['start_seconds'])} --> {_fmt_vtt_ts(cue['end_seconds'])}")
        lines.append(cue['text'].strip())
        lines.append('')
    return '\n'.join(lines)


def _render_beat_clip(png_path: str, wav_path: str, output_mp4: str, duration: float, *, fade_in: bool = False) -> None:
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('FFmpeg is required to render educational video clips.')
    vf = f'scale={FRAME_W}:{FRAME_H}:force_original_aspect_ratio=decrease,pad={FRAME_W}:{FRAME_H}:(ow-iw)/2:(oh-ih)/2,format=yuv420p'
    if fade_in and duration > 0.6:
        vf += ',fade=t=in:st=0:d=0.28'
    cmd = [
        ffmpeg, '-y',
        '-loop', '1', '-framerate', '24', '-i', png_path,
        '-i', wav_path,
        '-vf', vf,
        '-c:v', 'libx264', '-preset', 'veryfast', '-tune', 'stillimage',
        '-c:a', 'aac', '-b:a', '128k', '-ar', '24000', '-ac', '1',
        '-t', f'{max(0.2, duration):.3f}',
        '-movflags', '+faststart',
        output_mp4,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)  # noqa: S603
    if proc.returncode != 0 or not os.path.exists(output_mp4) or os.path.getsize(output_mp4) == 0:
        raise RuntimeError(f'FFmpeg beat clip failed: {(proc.stderr or "")[:200]}')


def _concat_mp4s(clip_paths: list[str], output_mp4: str, workdir: str) -> None:
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg or not clip_paths:
        raise RuntimeError('FFmpeg or clip list missing.')
    list_file = os.path.join(workdir, 'clips.txt')
    with open(list_file, 'w', encoding='utf-8') as f:
        for p in clip_paths:
            esc = os.path.abspath(p).replace("'", "'\\''")
            f.write(f"file '{esc}'\n")
    cmd = [
        ffmpeg, '-y', '-f', 'concat', '-safe', '0', '-i', list_file,
        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-ar', '24000', '-ac', '1',
        '-movflags', '+faststart',
        output_mp4,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)  # noqa: S603
    if proc.returncode != 0 or not os.path.exists(output_mp4) or os.path.getsize(output_mp4) == 0:
        raise RuntimeError(f'FFmpeg concat failed: {(proc.stderr or "")[:200]}')


class EducationalVideoPipeline:
    """Runs complete storyboard -> Gemini TTS -> progressive Chromium -> FFmpeg -> QA pipeline."""

    def __init__(
        self,
        *,
        job_id: str,
        user=None,
        progress_cb: Callable[..., None] | None = None,
        cancel_cb: Callable[[], bool] | None = None,
        tts_service=None,
        pace_seconds: float = 0.0,
    ):
        self.job_id = str(job_id)
        self.user = user
        self.progress_cb = progress_cb
        self.cancel_cb = cancel_cb
        self.tts = tts_service or get_tts_service()
        self.pace_seconds = pace_seconds
        self.out_dir = os.path.join(settings.MEDIA_ROOT, 'videos')
        os.makedirs(self.out_dir, exist_ok=True)

    def _emit(self, status: str, pct: int, msg: str, *, completed_stage: str | None = None, extra: dict | None = None) -> None:
        if self.progress_cb:
            self.progress_cb(
                status=status,
                progress_percent=pct,
                progress_message=msg,
                current_stage=status,
                mark_completed_stage=completed_stage,
                extra_fields=extra,
            )

    def _check_cancel(self) -> None:
        if self.cancel_cb and self.cancel_cb():
            raise InterruptedError('Video job cancelled by learner.')

    def generate_storyboard(
        self,
        *,
        topic: str,
        lesson_content: str,
        difficulty: str = 'intermediate',
        mastery_summary: str = '',
        theme: str = 'editorial_warm',
        target_scenes: int = 5,
    ) -> dict[str, Any]:
        """Generate & validate diverse VideoStoryboard JSON with semantic consistency check (1 retry)."""
        last_sb: dict[str, Any] | None = None
        retry_note = ''
        for attempt in range(2):
            raw_sb, _ = invoke_structured(
                VIDEO_STORYBOARD_PROMPT,
                {
                    'topic': topic[:160],
                    'difficulty': difficulty,
                    'mastery_summary': (mastery_summary or 'No prior concept mastery recorded.')[:600],
                    'preferred_theme': theme,
                    'target_scenes': max(4, min(7, int(target_scenes))),
                    'content': ((lesson_content or topic)[:6200] + retry_note),
                },
                VideoStoryboardLLM,
                activity_type='video_generation',
                user=self.user,
                temperature=0.3 if attempt == 0 else 0.15,
                max_output_tokens=6144,
            )
            validated = VideoStoryboard.model_validate(raw_sb.model_dump())
            last_sb = validated.model_dump()
            sem = validate_storyboard_semantics(last_sb)
            if sem['passed'] and not sem['warnings']:
                return last_sb
            feedback_items = sem['issues'] + sem['warnings']
            logger.info('Storyboard semantic check (attempt %d): %s', attempt + 1, feedback_items)
            if sem['passed'] and attempt == 1:
                return last_sb
            retry_note = (
                '\n\n[FIX THESE CONSISTENCY ISSUES BEFORE FINALIZING]: '
                + '; '.join(feedback_items)[:400]
            )
        return last_sb or {}

    def run(
        self,
        *,
        topic: str,
        lesson_content: str,
        difficulty: str = 'intermediate',
        mastery_summary: str = '',
        theme: str = 'editorial_warm',
        voice_name: str | None = None,
        storyboard_override: dict[str, Any] | None = None,
        target_scenes: int = 5,
    ) -> dict[str, Any]:
        """Execute full audio-first video pipeline inside isolated temp workdir."""
        t_start = time.perf_counter()
        self._emit('planning', 8, 'Planning visual storyboard and scene progression...')
        if storyboard_override:
            storyboard = VideoStoryboard.model_validate(storyboard_override).model_dump()
        else:
            storyboard = self.generate_storyboard(
                topic=topic,
                lesson_content=lesson_content,
                difficulty=difficulty,
                mastery_summary=mastery_summary,
                theme=theme,
                target_scenes=target_scenes,
            )
        self._check_cancel()

        scenes = storyboard['scenes']
        semantic_report = validate_storyboard_semantics(storyboard)
        self._emit(
            'validating', 18,
            f'Validated {len(scenes)} scenes across {len({s["scene_type"] for s in scenes})} visual layouts.',
            completed_stage='planning',
            extra={'storyboard_data': storyboard},
        )

        workdir = tempfile.mkdtemp(prefix=f'lp_vid_{self.job_id[:8]}_')
        final_mp4 = os.path.join(self.out_dir, f'video_{self.job_id}.mp4')
        final_vtt = os.path.join(self.out_dir, f'video_{self.job_id}.vtt')
        beat_records: list[dict[str, Any]] = []
        render_jobs: list[dict[str, Any]] = []
        chapters: list[dict[str, Any]] = []
        cursor = 0.0
        tts_model_used = self.tts.primary_model

        try:
            # Stage 3: Audio-first synthesis for every narration beat
            total_beats = sum(len(s.get('narration_beats') or []) for s in scenes)
            beat_num = 0
            pause_pad = 0.25
            pause_wav = create_silence_wav(pause_pad, os.path.join(workdir, 'beat_pad.wav'))

            for s_idx, scene in enumerate(scenes, start=1):
                self._check_cancel()
                chapter_start = round(cursor, 2)
                chapters.append({
                    'scene_id': scene['scene_id'],
                    'scene_type': scene['scene_type'],
                    'title': scene['chapter_title'],
                    'start_seconds': chapter_start,
                })
                beats = scene.get('narration_beats') or []
                for b_idx, beat in enumerate(beats):
                    beat_num += 1
                    pct = 20 + int((beat_num / max(1, total_beats)) * 34)
                    self._emit(
                        'synthesizing_audio', pct,
                        f'Synthesizing narration beat {beat_num}/{total_beats} ({scene["chapter_title"]})...',
                    )
                    wav_path = os.path.join(workdir, f's{s_idx:02d}_b{b_idx:02d}.wav')
                    tts_res = self.tts.synthesize_text(
                        beat['text'],
                        voice_name=voice_name,
                        pronunciation_hint=beat.get('pronunciation_hint', ''),
                        output_path=wav_path,
                        user=self.user,
                    )
                    tts_model_used = tts_res.model_used
                    start_s = round(cursor, 3)
                    end_s = round(cursor + tts_res.duration_seconds, 3)
                    cursor += tts_res.duration_seconds

                    png_path = os.path.join(workdir, f's{s_idx:02d}_b{b_idx:02d}.png')
                    html_doc = build_scene_html(
                        scene,
                        theme=storyboard.get('theme', theme),
                        scene_index=s_idx,
                        total_scenes=len(scenes),
                        reveal_step=int(beat.get('reveal_step', b_idx)),
                        course_topic=storyboard.get('topic', topic),
                    )
                    render_jobs.append({
                        'scene_id': scene['scene_id'],
                        'reveal_step': int(beat.get('reveal_step', b_idx)),
                        'html': html_doc,
                        'output_png': png_path,
                    })
                    beat_records.append({
                        'scene_id': scene['scene_id'],
                        'scene_type': scene['scene_type'],
                        'chapter_title': scene['chapter_title'],
                        'beat_index': b_idx,
                        'text': beat['text'],
                        'start_seconds': start_s,
                        'end_seconds': end_s,
                        'duration_seconds': round(tts_res.duration_seconds, 3),
                        'png_path': png_path,
                        'wav_path': wav_path,
                        'fade_in': b_idx == 0,
                        'cache_hit': tts_res.cache_hit,
                    })
                    if self.pace_seconds > 0 and not tts_res.cache_hit:
                        time.sleep(self.pace_seconds)
                # Brief breathing pause between scenes
                chapters[-1]['end_seconds'] = round(cursor, 2)
                if s_idx < len(scenes):
                    beat_records[-1]['trailing_pause_wav'] = pause_wav
                    cursor += pause_pad
                    chapters[-1]['end_seconds'] = round(cursor, 2)

            self._check_cancel()
            # Stage 4: Render progressive visual PNGs in one Chromium session
            self._emit(
                'rendering', 58,
                f'Rendering {len(render_jobs)} progressive visual frames via Chromium + KaTeX + Matplotlib...',
                completed_stage='synthesizing_audio',
            )
            overflow_checks = render_frames_batch(render_jobs, workdir)
            frame_checks = []
            for job in render_jobs:
                ok, std = check_frame_not_blank(job['output_png'])
                frame_checks.append({'scene_id': job['scene_id'], 'reveal_step': job['reveal_step'], 'ok': ok, 'std': std})

            # Build beat clips with exact audio durations
            clip_paths: list[str] = []
            for idx, br in enumerate(beat_records):
                self._check_cancel()
                pct = 72 + int(((idx + 1) / max(1, len(beat_records))) * 18)
                self._emit('rendering', pct, f'Encoding beat clip {idx + 1}/{len(beat_records)}...')
                clip_out = os.path.join(workdir, f'clip_{idx:03d}.mp4')
                audio_for_clip = br['wav_path']
                clip_dur = br['duration_seconds']
                if br.get('trailing_pause_wav'):
                    # Pad beat audio with silence cleanly using FFmpeg apad filter
                    padded_wav = os.path.join(workdir, f'pad_{idx:03d}.wav')
                    ffmpeg = shutil.which('ffmpeg')
                    subprocess.run(  # noqa: S603
                        [
                            ffmpeg, '-y', '-i', br['wav_path'],
                            '-af', f'apad=pad_dur={pause_pad:.3f}',
                            '-ar', '24000', '-ac', '1', padded_wav,
                        ],
                        capture_output=True, timeout=60, check=True,
                    )
                    audio_for_clip = padded_wav
                    clip_dur += pause_pad
                _render_beat_clip(br['png_path'], audio_for_clip, clip_out, clip_dur, fade_in=br['fade_in'])
                clip_paths.append(clip_out)

            _concat_mp4s(clip_paths, final_mp4, workdir)

            # Build captions + clean transcript metadata
            transcript = [
                {
                    'scene_id': br['scene_id'],
                    'scene_type': br['scene_type'],
                    'chapter_title': br['chapter_title'],
                    'text': br['text'],
                    'start_seconds': round(br['start_seconds'], 2),
                    'end_seconds': round(br['end_seconds'], 2),
                }
                for br in beat_records
            ]
            vtt_text = build_webvtt(transcript)
            with open(final_vtt, 'w', encoding='utf-8') as f:
                f.write(vtt_text)

            # Stage 5: Automated QA validation
            self._emit('final_validation', 93, 'Validating MP4 streams, A/V sync, frames, and captions...', completed_stage='rendering')
            qa_report = build_quality_report(
                storyboard=storyboard,
                frame_checks=frame_checks,
                overflow_checks=overflow_checks,
                mp4_path=final_mp4,
                vtt_text=vtt_text,
                expected_duration_seconds=cursor,
                semantic_report=semantic_report,
            )
            qa_report['total_generation_seconds'] = round(time.perf_counter() - t_start, 2)
            qa_report['tts_model'] = tts_model_used
            qa_report['tts_cache_hits'] = sum(1 for br in beat_records if br['cache_hit'])
            qa_report['beat_count'] = len(beat_records)

            return {
                'mp4_path': final_mp4,
                'vtt_path': final_vtt,
                'storyboard': storyboard,
                'transcript': transcript,
                'chapters': chapters,
                'duration_seconds': int(round(qa_report['mp4'].get('duration_seconds', cursor))),
                'quality_report': qa_report,
                'tts_model': tts_model_used,
            }
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
