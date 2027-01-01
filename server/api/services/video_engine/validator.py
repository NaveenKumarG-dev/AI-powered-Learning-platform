"""Automated Video Output Quality Validator (Phase C: PQA-04).

Verifies storyboard diversity, DOM overflow reports, PNG visual variance (no blank frames),
MP4 stream integrity, A/V duration synchronization, silence ratio, and WebVTT caption validity.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from typing import Any

import numpy as np
from PIL import Image


def check_frame_not_blank(png_path: str, *, min_std: float = 4.0) -> tuple[bool, float]:
    """Ensure rendered scene PNG contains real visual structure (not a blank/solid frame)."""
    if not os.path.exists(png_path) or os.path.getsize(png_path) < 1024:
        return False, 0.0
    img = Image.open(png_path).convert('L')
    arr = np.asarray(img, dtype=np.float32)
    std = float(np.std(arr))
    return std >= min_std, round(std, 2)


def probe_mp4_streams(mp4_path: str) -> dict[str, Any]:
    """Inspect video/audio streams, resolution, codec, and exact durations via ffprobe."""
    ffprobe = shutil.which('ffprobe')
    if not ffprobe or not os.path.exists(mp4_path):
        return {'valid': False, 'error': 'ffprobe missing or file not found'}
    proc = subprocess.run(  # noqa: S603
        [
            ffprobe, '-v', 'quiet',
            '-print_format', 'json',
            '-show_format', '-show_streams',
            mp4_path,
        ],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if proc.returncode != 0:
        return {'valid': False, 'error': 'ffprobe failed'}
    data = json.loads(proc.stdout or '{}')
    streams = data.get('streams', [])
    v_stream = next((s for s in streams if s.get('codec_type') == 'video'), None)
    a_stream = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    v_dur = float(v_stream.get('duration') or data.get('format', {}).get('duration') or 0.0) if v_stream else 0.0
    a_dur = float(a_stream.get('duration') or data.get('format', {}).get('duration') or 0.0) if a_stream else 0.0
    fmt_dur = float(data.get('format', {}).get('duration') or 0.0)
    return {
        'valid': bool(v_stream and a_stream and fmt_dur > 0.5),
        'has_video': v_stream is not None,
        'has_audio': a_stream is not None,
        'width': int(v_stream.get('width', 0)) if v_stream else 0,
        'height': int(v_stream.get('height', 0)) if v_stream else 0,
        'video_codec': v_stream.get('codec_name') if v_stream else None,
        'audio_codec': a_stream.get('codec_name') if a_stream else None,
        'duration_seconds': round(fmt_dur, 2),
        'video_duration_seconds': round(v_dur, 2),
        'audio_duration_seconds': round(a_dur, 2),
        'av_duration_delta_seconds': round(abs(v_dur - a_dur), 3),
        'file_size_bytes': os.path.getsize(mp4_path),
    }


def measure_silence_ratio(mp4_path: str, total_duration: float) -> float:
    """Measure fraction of audio below -45dB for >=1.2s using FFmpeg silencedetect."""
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg or total_duration <= 0 or not os.path.exists(mp4_path):
        return 0.0
    proc = subprocess.run(  # noqa: S603
        [
            ffmpeg, '-i', mp4_path,
            '-af', 'silencedetect=noise=-45dB:d=1.2',
            '-f', 'null', '-',
        ],
        capture_output=True, text=True, timeout=60, check=False,
    )
    durs = [float(m) for m in re.findall(r'silence_duration:\s*([0-9.]+)', proc.stderr or '')]
    return round(min(1.0, sum(durs) / total_duration), 3)


def validate_vtt_content(vtt_text: str) -> dict[str, Any]:
    lines = (vtt_text or '').strip().splitlines()
    has_header = bool(lines and lines[0].startswith('WEBVTT'))
    cue_count = len(re.findall(r'\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}', vtt_text or ''))
    return {'valid': has_header and cue_count > 0, 'cue_count': cue_count, 'has_header': has_header}


def build_quality_report(
    *,
    storyboard: dict[str, Any],
    frame_checks: list[dict[str, Any]],
    overflow_checks: list[dict[str, Any]],
    mp4_path: str,
    vtt_text: str,
    expected_duration_seconds: float,
) -> dict[str, Any]:
    """Assemble strict pass/fail automated QA report for an educational video."""
    scenes = storyboard.get('scenes', [])
    scene_types = sorted({s.get('scene_type', '') for s in scenes})
    probe = probe_mp4_streams(mp4_path)
    silence_ratio = measure_silence_ratio(mp4_path, float(probe.get('duration_seconds', 0.0)))
    vtt = validate_vtt_content(vtt_text)
    blank_frames = [f for f in frame_checks if not f.get('ok')]
    overflowing_frames = [o for o in overflow_checks if o.get('overflow')]
    av_delta = float(probe.get('av_duration_delta_seconds', 99.0))
    timeline_delta = round(abs(float(probe.get('duration_seconds', 0.0)) - expected_duration_seconds), 3)

    issues: list[str] = []
    if len(scene_types) < min(3, len(scenes)):
        issues.append('Insufficient scene-type diversity.')
    if blank_frames:
        issues.append(f'{len(blank_frames)} blank/low-variance frame(s) detected.')
    if overflowing_frames:
        issues.append(f'{len(overflowing_frames)} scene frame(s) have DOM overflow.')
    if not probe.get('valid'):
        issues.append('MP4 stream validation failed.')
    if av_delta > 0.75:
        issues.append(f'Audio/video duration mismatch ({av_delta}s > 0.75s).')
    if silence_ratio > 0.35:
        issues.append(f'Excessive silence ratio ({silence_ratio:.2f}).')
    if not vtt['valid']:
        issues.append('Invalid or empty WebVTT captions.')

    return {
        'passed': len(issues) == 0,
        'issues': issues,
        'scene_count': len(scenes),
        'distinct_scene_types': scene_types,
        'scene_diversity_count': len(scene_types),
        'frames_checked': len(frame_checks),
        'blank_frame_count': len(blank_frames),
        'overflow_frame_count': len(overflowing_frames),
        'mp4': probe,
        'timeline_duration_delta_seconds': timeline_delta,
        'silence_ratio': silence_ratio,
        'captions': vtt,
    }
