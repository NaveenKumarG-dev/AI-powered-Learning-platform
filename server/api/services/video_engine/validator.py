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


_ANALOGY_FAMILIES: dict[str, tuple[str, ...]] = {
    'terrain_descent': ('ball', 'marble', 'bowl', 'valley', 'hill', 'downhill', 'mountain', 'slope'),
    'traffic_route': ('highway', 'traffic', 'road', 'gps', 'detour'),
    'kitchen_recipe': ('kitchen', 'recipe', 'cooking', 'chef', 'baking'),
    'water_flow': ('river', 'waterfall', 'plumbing', 'faucet'),
    'lock_key': ('lock', 'key', 'padlock'),
    'library_books': ('library', 'bookshelf', 'filing cabinet'),
    'factory_line': ('factory', 'assembly line', 'conveyor'),
    'mail_post': ('mailman', 'postman', 'post office', 'envelope'),
    'detective_clue': ('detective', 'fingerprint'),
}

_FUNC_NOTATION_RE = re.compile(r'\b([fghJL])\s*\(\s*([a-zθw])\s*\)')


def _matched_analogy_families(text: str) -> set[str]:
    low = (text or '').lower()
    matched: set[str] = set()
    for family, keywords in _ANALOGY_FAMILIES.items():
        if any(re.search(rf'\b{re.escape(kw)}\b', low) for kw in keywords):
            matched.add(family)
    return matched


def _extract_meaningful_words(text: str) -> set[str]:
    stop = {
        'that', 'this', 'with', 'from', 'into', 'like', 'just', 'your', 'have',
        'more', 'than', 'when', 'where', 'what', 'which', 'their', 'about',
        'would', 'could', 'should', 'because', 'through', 'while', 'over',
    }
    return {w for w in re.findall(r'[a-z]{4,}', (text or '').lower()) if w not in stop}


def validate_storyboard_semantics(storyboard: dict[str, Any]) -> dict[str, Any]:
    """Validate visual-vs-narration consistency, notation stability, and summary structure (Phase E4)."""
    scenes = storyboard.get('scenes', []) or []
    issues: list[str] = []
    warnings: list[str] = []

    # 1. Final summary presence for storyboards with >=5 scenes
    if len(scenes) >= 5 and scenes[-1].get('scene_type') != 'summary_takeaways':
        warnings.append(
            f"Final scene is '{scenes[-1].get('scene_type')}' instead of 'summary_takeaways'."
        )

    # 2. Notation consistency across equation, plot, and worked_example scenes
    seen_funcs: list[tuple[str, str, str]] = []  # (scene_id, func, var)
    for scene in scenes:
        sid = scene.get('scene_id', '?')
        stype = scene.get('scene_type', '')
        narration = ' '.join(b.get('text', '') for b in (scene.get('narration_beats') or []))
        if stype in ('equation_derivation', 'math_plot', 'worked_example'):
            visual_blobs: list[str] = []
            for st in scene.get('steps') or []:
                visual_blobs.extend([st.get('label', ''), st.get('latex', ''), st.get('note', '')])
            for ser in scene.get('series') or []:
                visual_blobs.extend([ser.get('label', ''), ser.get('expr', '')])
            for ws in scene.get('worked_steps') or []:
                visual_blobs.extend([ws.get('heading', ''), ws.get('detail', '')])
            visual_blobs.append(scene.get('problem_statement', ''))
            blob = ' '.join(visual_blobs)
            for fn, var in _FUNC_NOTATION_RE.findall(blob):
                seen_funcs.append((sid, fn, var))
                break  # record primary notation per scene
        # Flag explicit CRISPR misleading shorthand in narration or visuals
        combined_low = (
            narration + ' ' + str(scene.get('formal_statement', '')) + ' ' + str(scene.get('outcome_note', ''))
        ).lower()
        if 'crispr' in combined_low and re.search(r'\b(deletes?|erases?)\s+(bad|defective|harmful)\s+dna\b', combined_low):
            issues.append(
                f"{sid}: Imprecise CRISPR phrasing detected ('deletes bad DNA'); describe guided cutting and cellular repair pathways."
            )

    if len({(fn, var) for _, fn, var in seen_funcs}) > 1:
        all_narration = ' '.join(
            ' '.join(b.get('text', '') for b in (s.get('narration_beats') or []))
            for s in scenes
        ).lower()
        explained_rename = any(
            kw in all_narration for kw in ('rename', 'relabel', 'switch notation', 'same as', 'equivalently', 'let us write', 'write it as')
        )
        if not explained_rename:
            pairs = sorted({f'{fn}({var})' for _, fn, var in seen_funcs})
            warnings.append(
                f"Inconsistent mathematical notation across scenes without narrated transition: {', '.join(pairs)}."
            )

    # 3. Visual analogy vs narration analogy alignment (family + word-boundary matching)
    for scene in scenes:
        sid = scene.get('scene_id', '?')
        vis_analogy = (scene.get('visual_analogy') or scene.get('analogy') or '').strip()
        if not vis_analogy:
            continue
        narration = ' '.join(b.get('text', '') for b in (scene.get('narration_beats') or []))
        vis_fams = _matched_analogy_families(vis_analogy)
        nar_fams = _matched_analogy_families(narration)
        conflicting = nar_fams - vis_fams
        if vis_fams and conflicting:
            issues.append(
                f"{sid}: Analogy mismatch between visual ({sorted(vis_fams)}) and narration ({sorted(conflicting)})."
            )

    # 4. Plot series label presence in narration (soft warning)
    for scene in scenes:
        if scene.get('scene_type') != 'math_plot':
            continue
        sid = scene.get('scene_id', '?')
        nar_words = _extract_meaningful_words(
            ' '.join(b.get('text', '') for b in (scene.get('narration_beats') or []))
            + ' ' + scene.get('caption', '')
            + ' ' + scene.get('title', '')
        )
        label_words = _extract_meaningful_words(
            ' '.join(s.get('label', '') for s in (scene.get('series') or []))
            + ' ' + scene.get('x_label', '')
            + ' ' + scene.get('y_label', '')
        )
        if label_words and nar_words and not (label_words & nar_words):
            warnings.append(f"{sid}: Plot axis/series labels share few terms with narration.")

    return {
        'passed': len(issues) == 0,
        'issues': issues,
        'warnings': warnings,
        'notation_pairs': sorted({f'{fn}({var})' for _, fn, var in seen_funcs}),
    }


def build_quality_report(
    *,
    storyboard: dict[str, Any],
    frame_checks: list[dict[str, Any]],
    overflow_checks: list[dict[str, Any]],
    mp4_path: str,
    vtt_text: str,
    expected_duration_seconds: float,
    semantic_report: dict[str, Any] | None = None,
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
    sem = semantic_report if semantic_report is not None else validate_storyboard_semantics(storyboard)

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
    issues.extend(sem.get('issues', []))

    return {
        'passed': len(issues) == 0,
        'issues': issues,
        'warnings': sem.get('warnings', []),
        'semantic_validation': sem,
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
