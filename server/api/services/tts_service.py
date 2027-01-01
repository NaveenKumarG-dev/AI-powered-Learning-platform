"""Centralized Google Gemini Speech Synthesis Service (Phase C: Subphase C1).

Replaces broken Edge-TTS (HTTP 403) for both Educational Video and Podcast pipelines.
Capabilities:
- Configurable primary & fallback Gemini TTS models (`gemini-3.8-flash-lite-tts` default,
  `gemini-2.5-flash-preview-tts` fallback).
- Handles both native `audio/wav` and raw `audio/L16;codec=pcm;rate=24000` safely via stdlib `wave`.
- Deterministic spoken-text normalization for LaTeX math, Markdown, and scientific symbols.
- SHA-256 content-addressed disk cache under `MEDIA_ROOT/tts_cache/` (zero duplicate quota spend).
- FFmpeg `loudnorm` loudness normalization (-16 LUFS) + exact `ffprobe` duration measurement.
- Real provider-reported `TokenUsage` tracking (`activity_type='tts'`, `is_estimated=False`).
- Multi-speaker synthesis producing exact per-turn measured start/end timestamps for synced transcripts.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.conf import settings
from google import genai
from google.genai import types

from api.services.ai.callbacks import persist_token_usage

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 24000

_GREEK_SPOKEN = {
    r'\\alpha\b': 'alpha',
    r'\\beta\b': 'beta',
    r'\\gamma\b': 'gamma',
    r'\\delta\b': 'delta',
    r'\\epsilon\b': 'epsilon',
    r'\\theta\b': 'theta',
    r'\\lambda\b': 'lambda',
    r'\\mu\b': 'mu',
    r'\\sigma\b': 'sigma',
    r'\\pi\b': 'pi',
    r'\\nabla\b': 'gradient',
    r'\\sum\b': 'the sum of',
    r'\\sqrt\b': 'square root of',
    r'\\infty\b': 'infinity',
    r'\\approx\b': 'approximately equals',
    r'\\neq\b': 'is not equal to',
    r'\\leq\b': 'is less than or equal to',
    r'\\geq\b': 'is greater than or equal to',
    r'\\mid\b': 'given',
    r'\\neg\b': 'not ',
    r'\\cdot\b': 'times',
    r'\\times\b': 'times',
}


@dataclass(frozen=True)
class TTSSynthesisResult:
    audio_path: str
    duration_seconds: float
    model_used: str
    voice_name: str
    cache_hit: bool
    input_tokens: int
    output_tokens: int
    latency_ms: int


@dataclass(frozen=True)
class SpokenTurnSegment:
    index: int
    speaker: str
    voice_name: str
    text: str
    chapter_title: str
    audio_path: str
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    cache_hit: bool


class SpeechSynthesisError(RuntimeError):
    """Raised when speech synthesis fails across retries and fallback models."""


def prepare_spoken_text(raw_text: str, pronunciation_hint: str = '') -> str:
    """Convert Markdown and inline LaTeX into clear, natural spoken prose for TTS."""
    txt = (raw_text or '').strip()
    if not txt:
        return ''
    # Convert simple fractions \frac{a}{b} -> a over b
    txt = re.sub(r'\\frac\{([^{}]+)\}\{([^{}]+)\}', r'\1 over \2', txt)
    for pat, repl in _GREEK_SPOKEN.items():
        txt = re.sub(pat, repl, txt)
    # Remove LaTeX math delimiters and stray formatting commands
    txt = txt.replace('$$', ' ').replace('$', ' ')
    txt = re.sub(r'\\[a-zA-Z]+', ' ', txt)
    txt = txt.replace('{', ' ').replace('}', ' ').replace('|', ' given ')
    # Strip Markdown emphasis, inline code ticks, links, headings
    txt = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', txt)
    txt = re.sub(r'[`*_#]+', '', txt)
    txt = re.sub(r'\s+', ' ', txt).strip()
    return txt


def probe_audio_duration(audio_path: str) -> float:
    """Measure exact audio duration in seconds using ffprobe; falls back to WAV header math."""
    ffprobe = shutil.which('ffprobe')
    if ffprobe and os.path.exists(audio_path):
        try:
            proc = subprocess.run(  # noqa: S603 - resolved ffprobe path, fixed args
                [
                    ffprobe, '-v', 'quiet',
                    '-show_entries', 'format=duration',
                    '-of', 'csv=p=0',
                    audio_path,
                ],
                capture_output=True, text=True, timeout=30, check=True,
            )
            return max(0.0, float(proc.stdout.strip()))
        except Exception:
            pass
    if audio_path.lower().endswith('.wav') and os.path.exists(audio_path):
        try:
            with wave.open(audio_path, 'rb') as wf:
                rate = wf.getframerate() or TARGET_SAMPLE_RATE
                return max(0.0, wf.getnframes() / float(rate))
        except Exception:
            pass
    return 0.0


def _write_audio_bytes_to_wav(raw_bytes: bytes, mime_type: str, out_wav: str) -> None:
    """Safely persist either native WAV bytes or raw L16 PCM bytes to a valid WAV file."""
    lower_mime = (mime_type or '').lower()
    if raw_bytes[:4] == b'RIFF' or 'wav' in lower_mime:
        with open(out_wav, 'wb') as f:
            f.write(raw_bytes)
        return
    # Gemini 2.5 preview TTS returns raw signed 16-bit little-endian PCM (audio/L16;rate=24000)
    m_rate = re.search(r'rate=(\d+)', lower_mime)
    sample_rate = int(m_rate.group(1)) if m_rate else TARGET_SAMPLE_RATE
    with wave.open(out_wav, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(raw_bytes)


def normalize_to_wav(input_wav: str, output_wav: str, *, sample_rate: int = TARGET_SAMPLE_RATE) -> None:
    """Normalize loudness to -16 LUFS and standardize mono PCM WAV via FFmpeg."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        shutil.copy2(input_wav, output_wav)
        return
    cmd = [
        ffmpeg, '-y', '-i', input_wav,
        '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11',
        '-ar', str(sample_rate), '-ac', '1', '-c:a', 'pcm_s16le',
        output_wav,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90, check=False)  # noqa: S603
    if proc.returncode != 0 or not os.path.exists(output_wav) or os.path.getsize(output_wav) == 0:
        logger.warning('FFmpeg loudnorm fallback copy used for %s', os.path.basename(input_wav))
        shutil.copy2(input_wav, output_wav)


def create_silence_wav(duration_seconds: float, output_wav: str, *, sample_rate: int = TARGET_SAMPLE_RATE) -> str:
    """Generate exact-duration silent mono PCM WAV for natural pauses between beats/turns."""
    n_frames = max(1, int(round(duration_seconds * sample_rate)))
    with wave.open(output_wav, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b'\x00\x00' * n_frames)
    return output_wav


def concat_wav_to_mp3(wav_paths: list[str], output_mp3: str, *, bitrate: str = '128k') -> float:
    """Concatenate normalized WAV files into one crisp MP3 and return actual ffprobe duration."""
    if not wav_paths:
        raise SpeechSynthesisError('Cannot assemble audio: zero segments provided.')
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise SpeechSynthesisError('FFmpeg is required to assemble audio segments.')

    workdir = tempfile.mkdtemp(prefix='lp_audio_concat_')
    try:
        list_file = os.path.join(workdir, 'concat.txt')
        with open(list_file, 'w', encoding='utf-8') as f:
            for p in wav_paths:
                escaped = os.path.abspath(p).replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")
        cmd = [
            ffmpeg, '-y',
            '-f', 'concat', '-safe', '0', '-i', list_file,
            '-c:a', 'libmp3lame', '-b:a', bitrate,
            '-ar', str(TARGET_SAMPLE_RATE), '-ac', '1',
            output_mp3,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)  # noqa: S603
        if proc.returncode != 0 or not os.path.exists(output_mp3) or os.path.getsize(output_mp3) == 0:
            raise SpeechSynthesisError(f'FFmpeg audio assembly failed: {(proc.stderr or "")[:200]}')
        return probe_audio_duration(output_mp3)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


class GeminiTTSService:
    """Centralized cached speech synthesis backed by Google Gemini TTS models."""

    def __init__(self, *, client=None):
        self._client = client
        self.primary_model = getattr(settings, 'GEMINI_TTS_MODEL', 'gemini-3.8-flash-lite-tts')
        self.fallback_model = getattr(settings, 'GEMINI_TTS_FALLBACK_MODEL', 'gemini-2.5-flash-preview-tts')
        extra_fallbacks = getattr(
            settings,
            'GEMINI_TTS_FALLBACK_MODELS',
            ['gemini-3.8-flash-tts', 'gemini-3.1-flash-tts-preview', self.fallback_model],
        )
        self.fallback_models: list[str] = []
        for m in extra_fallbacks:
            if m and m != self.primary_model and m not in self.fallback_models:
                self.fallback_models.append(m)
        self.default_voice = getattr(settings, 'GEMINI_TTS_VOICE', 'Kore')
        self.cache_dir = Path(settings.MEDIA_ROOT) / 'tts_cache'
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _get_client(self):
        if self._client is not None:
            return self._client
        api_key = getattr(settings, 'GOOGLE_API_KEY', '') or ''
        if not api_key:
            raise SpeechSynthesisError('GOOGLE_API_KEY is not configured for Gemini TTS.')
        self._client = genai.Client(api_key=api_key)
        return self._client

    def _cache_key(self, spoken_text: str, voice_name: str, model_name: str) -> str:
        payload = f'v1|{model_name}|{voice_name}|{spoken_text}'.encode('utf-8')
        return hashlib.sha256(payload).hexdigest()

    def synthesize_text(
        self,
        text: str,
        *,
        voice_name: str | None = None,
        pronunciation_hint: str = '',
        output_path: str | None = None,
        user=None,
        use_cache: bool = True,
        max_retries: int = 2,
    ) -> TTSSynthesisResult:
        """Synthesize one text segment to normalized 24kHz mono WAV with SHA-256 caching."""
        spoken = prepare_spoken_text(text, pronunciation_hint=pronunciation_hint)
        if not spoken:
            raise SpeechSynthesisError('Cannot synthesize empty text.')
        voice = (voice_name or self.default_voice).strip()
        models_to_try = [self.primary_model, *self.fallback_models]

        # Return immediately from SHA-256 disk cache for ANY model in the configured chain.
        if use_cache:
            for m in models_to_try:
                ck = self._cache_key(spoken, voice, m)
                cached_wav = self.cache_dir / f'{ck}.wav'
                if cached_wav.exists() and cached_wav.stat().st_size > 256:
                    target = output_path or str(cached_wav)
                    if output_path and os.path.abspath(output_path) != str(cached_wav.resolve()):
                        shutil.copy2(str(cached_wav), output_path)
                    return TTSSynthesisResult(
                        audio_path=target,
                        duration_seconds=probe_audio_duration(target),
                        model_used=m,
                        voice_name=voice,
                        cache_hit=True,
                        input_tokens=0,
                        output_tokens=0,
                        latency_ms=0,
                    )

        client = self._get_client()
        last_exc: Exception | None = None
        workdir = tempfile.mkdtemp(prefix='lp_tts_')
        try:
            for model in models_to_try:
                for attempt in range(max(1, max_retries)):
                    t0 = time.perf_counter()
                    try:
                        # IMPORTANT: Pass ONLY spoken text (never instruction prefixes), because Gemini TTS speaks contents verbatim.
                        resp = client.models.generate_content(
                            model=model,
                            contents=spoken,
                            config=types.GenerateContentConfig(
                                response_modalities=['AUDIO'],
                                speech_config=types.SpeechConfig(
                                    voice_config=types.VoiceConfig(
                                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                                    )
                                ),
                            ),
                        )
                        latency_ms = int((time.perf_counter() - t0) * 1000)
                        parts = resp.candidates[0].content.parts
                        inline = next((getattr(p, 'inline_data', None) for p in parts if getattr(p, 'inline_data', None)), None)
                        if inline is None or not inline.data:
                            raise SpeechSynthesisError(f'No audio payload returned by {model}.')

                        raw_wav = os.path.join(workdir, 'raw.wav')
                        norm_wav = os.path.join(workdir, 'norm.wav')
                        _write_audio_bytes_to_wav(inline.data, getattr(inline, 'mime_type', '') or '', raw_wav)
                        normalize_to_wav(raw_wav, norm_wav)
                        dur = probe_audio_duration(norm_wav)
                        if dur <= 0.05:
                            raise SpeechSynthesisError(f'Synthesized audio from {model} had invalid duration.')

                        cache_target = self.cache_dir / f'{self._cache_key(spoken, voice, model)}.wav'
                        shutil.copy2(norm_wav, str(cache_target))
                        final_target = output_path or str(cache_target)
                        if output_path:
                            shutil.copy2(norm_wav, output_path)

                        usage = getattr(resp, 'usage_metadata', None)
                        in_tok = int(getattr(usage, 'prompt_token_count', 0) or 0)
                        out_tok = int(getattr(usage, 'candidates_token_count', 0) or 0)
                        persist_token_usage(
                            user=user,
                            activity_type='tts',
                            provider='google_gemini',
                            model_name=model,
                            prompt_version=getattr(settings, 'AI_PROMPT_VERSION', '3.0.0'),
                            input_tokens=in_tok,
                            output_tokens=out_tok,
                            latency_ms=latency_ms,
                            retry_count=attempt,
                            is_estimated=False if (in_tok or out_tok) else True,
                            metadata={'voice': voice, 'duration_s': round(dur, 2)},
                        )
                        return TTSSynthesisResult(
                            audio_path=final_target,
                            duration_seconds=dur,
                            model_used=model,
                            voice_name=voice,
                            cache_hit=False,
                            input_tokens=in_tok,
                            output_tokens=out_tok,
                            latency_ms=latency_ms,
                        )
                    except Exception as exc:
                        last_exc = exc
                        msg = str(exc)
                        logger.warning(
                            'TTS attempt %s/%s failed on %s (%s)',
                            attempt + 1, max_retries, model, exc.__class__.__name__,
                        )
                        # On quota/429 exhaustion, fail over immediately to the next configured TTS model!
                        if '429' in msg or 'RESOURCE_EXHAUSTED' in msg:
                            break
                        if attempt + 1 < max_retries:
                            time.sleep(min(4.0, 1.5 * (attempt + 1)))
            raise SpeechSynthesisError(f'Speech synthesis failed ({last_exc.__class__.__name__ if last_exc else "unknown"}).') from last_exc
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def synthesize_dialogue_turns(
        self,
        turns: list[dict[str, Any]],
        *,
        speaker_voices: dict[str, str],
        output_mp3: str,
        intra_pause_s: float = 0.35,
        chapter_pause_s: float = 0.75,
        user=None,
        pace_seconds: float = 0.0,
        cancel_cb=None,
    ) -> tuple[list[SpokenTurnSegment], list[dict[str, Any]], float, str]:
        """Synthesize multi-speaker turns with distinct voices and exact measured timestamps."""
        workdir = tempfile.mkdtemp(prefix='lp_dialogue_')
        concat_list: list[str] = []
        segments: list[SpokenTurnSegment] = []
        chapters: list[dict[str, Any]] = []
        cursor = 0.0
        prev_chapter = None
        model_used = self.primary_model

        try:
            intra_wav = create_silence_wav(intra_pause_s, os.path.join(workdir, 'pause_intra.wav'))
            chap_wav = create_silence_wav(chapter_pause_s, os.path.join(workdir, 'pause_chapter.wav'))

            for idx, turn in enumerate(turns):
                if cancel_cb and cancel_cb():
                    raise InterruptedError('Podcast job cancelled by learner.')
                text = (turn.get('text') or '').strip()
                if not text:
                    continue
                speaker = (turn.get('speaker') or 'Host').strip()
                chap_title = (turn.get('chapter_title') or 'Discussion').strip()
                voice = speaker_voices.get(speaker.lower(), self.default_voice)

                if prev_chapter is not None:
                    if chap_title != prev_chapter:
                        concat_list.append(chap_wav)
                        cursor += chapter_pause_s
                    else:
                        concat_list.append(intra_wav)
                        cursor += intra_pause_s

                if chap_title != prev_chapter:
                    chapters.append({
                        'title': chap_title,
                        'start_seconds': round(cursor, 2),
                    })
                    prev_chapter = chap_title

                seg_wav = os.path.join(workdir, f'turn_{idx:03d}.wav')
                res = self.synthesize_text(text, voice_name=voice, output_path=seg_wav, user=user)
                model_used = res.model_used
                start_s = round(cursor, 2)
                end_s = round(cursor + res.duration_seconds, 2)
                concat_list.append(seg_wav)
                cursor += res.duration_seconds

                segments.append(SpokenTurnSegment(
                    index=idx,
                    speaker=speaker,
                    voice_name=res.voice_name,
                    text=text,
                    chapter_title=chap_title,
                    audio_path=seg_wav,
                    start_seconds=start_s,
                    end_seconds=end_s,
                    duration_seconds=round(res.duration_seconds, 2),
                    cache_hit=res.cache_hit,
                ))
                if pace_seconds > 0 and not res.cache_hit:
                    time.sleep(pace_seconds)

            total_duration = concat_wav_to_mp3(concat_list, output_mp3)
            # Annotate chapter end times
            for i, ch in enumerate(chapters):
                ch['end_seconds'] = (
                    chapters[i + 1]['start_seconds']
                    if i + 1 < len(chapters)
                    else round(total_duration, 2)
                )
            return segments, chapters, total_duration, model_used
        finally:
            shutil.rmtree(workdir, ignore_errors=True)


_tts_service: GeminiTTSService | None = None


def get_tts_service() -> GeminiTTSService:
    global _tts_service
    if _tts_service is None:
        _tts_service = GeminiTTSService()
    return _tts_service
