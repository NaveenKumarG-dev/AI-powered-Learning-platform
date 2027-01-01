"""Phase E4: Live verification of 4 distinct podcast formats + video storyboard semantic validator.

Reports quota/429 honestly without retrying beyond bounded limits. Does NOT fabricate audio results.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'server'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'server.settings.dev')

import django  # noqa: E402

django.setup()

from api.services.podcast_service import get_podcast_service  # noqa: E402
from api.services.video_engine.pipeline import EducationalVideoPipeline  # noqa: E402
from api.services.video_engine.validator import validate_storyboard_semantics  # noqa: E402

LESSON_TEXT = (
    "Bayes' theorem updates a prior probability P(H) after observing evidence E: "
    "P(H|E) = P(E|H) * P(H) / P(E). "
    "Example: Suppose a disease affects 1% of people (prior 0.01). A screening test has 90% sensitivity "
    "(true positive rate) and 10% false positive rate. For 1000 people: 10 are sick (9 test positive), "
    "990 are healthy (99 test positive). So out of 108 positive results, only 9 actually have the disease "
    "— roughly 8.3%! People commit the base-rate fallacy when they confuse P(Positive|Disease) = 90% "
    "with P(Disease|Positive) = 8.3%."
)


def main():
    report: dict = {'podcast_scripts': {}, 'video_storyboard_check': {}}
    psvc = get_podcast_service()
    formats = ['quick_concept', 'detailed_discussion', 'guided_revision', 'misconception_focus']
    for fmt in formats:
        try:
            wf = psvc.generate_episode_script(
                text=LESSON_TEXT,
                topic_name="Bayes' Theorem and Base-Rate Fallacy",
                host1='Dr. Rao',
                host2='Sam',
                instruction=f'Explain Bayes theorem using the {fmt.replace("_", " ")} format.',
                style_guidance='',
                difficulty='beginner',
                mastery_brief='',
                length_mode='concise' if fmt == 'quick_concept' else 'standard',
                format_mode=fmt,
                user=None,
            )
            ep = wf.value
            turns = [t for ch in ep.chapters for t in ch.turns]
            words = sum(len(t.text.split()) for t in turns)
            report['podcast_scripts'][fmt] = {
                'ok': True,
                'review_status': wf.review_status,
                'episode_title': ep.episode_title,
                'chapter_count': len(ep.chapters),
                'turn_count': len(turns),
                'word_count': words,
                'chapter_titles': [c.chapter_title for c in ep.chapters],
            }
        except Exception as exc:
            report['podcast_scripts'][fmt] = {'ok': False, 'error': f'{exc.__class__.__name__}: {str(exc)[:180]}'}

    # Test video storyboard semantic consistency live (no TTS quota consumed!)
    try:
        pipe = EducationalVideoPipeline(job_id='phase-e-sb-check', user=None)
        sb = pipe.generate_storyboard(
            topic='Gradient Descent for Linear Regression',
            lesson_content=(
                'Minimize mean squared error J(w) = (1/N) * sum((w*x_i - y_i)^2) using '
                'update rule w <- w - alpha * dJ/dw. Keep parameter symbol w and loss J(w) '
                'consistent across equation, plot, and worked example scenes.'
            ),
            difficulty='beginner',
            theme='editorial_warm',
            target_scenes=5,
        )
        sem = validate_storyboard_semantics(sb)
        report['video_storyboard_check'] = {
            'ok': True,
            'scene_types': [s['scene_type'] for s in sb['scenes']],
            'semantic_validation': sem,
        }
    except Exception as exc:
        report['video_storyboard_check'] = {'ok': False, 'error': f'{exc.__class__.__name__}: {str(exc)[:180]}'}

    out_path = ROOT / 'scripts' / 'phase_e' / 'ai_quality_live_results.json'
    out_path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
