"""Redesigned Audio-First Educational Video Engine (Phase C: PQA-04).

Replaces repetitive 2-column bullet templates with a strongly typed 10-scene-type
visual storyboard rendered deterministically via headless Chromium + local KaTeX
+ Pygments + Matplotlib (300 DPI) + Gemini TTS + FFmpeg progressive timeline assembly.
"""

from .pipeline import EducationalVideoPipeline

__all__ = ['EducationalVideoPipeline']
