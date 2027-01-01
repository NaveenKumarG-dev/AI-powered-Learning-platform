"""Pre-knowledge diagnostic assessment service (Phase A redesign: PQA-09).

Scoring methodology (`difficulty_weighted_v1`):
- Deterministic question-count selection eliminates an unnecessary LLM roundtrip.
- Difficulty weights: Beginner=1, Intermediate=2, Advanced=3.
- "I'm not sure" responses are INCLUDED in the denominator (weight counted toward
  total possible points) so abstaining on 50% of items never inflates placement.
- Reports ``diagnosis_confidence`` (``low`` | ``moderate`` | ``high``) and flags
  contradictory patterns (e.g., answering Advanced items right while missing Beginner
  fundamentals), capping low-confidence ``Advanced`` placements to ``Intermediate``.

NOTE: This heuristic rubric is deterministic and auditable, NOT yet psychometrically
or IRT-calibrated against empirical learner populations.
"""

import logging
from typing import Any

from api.services.ai import invoke_structured
from api.services.ai.prompts import PRE_ASSESSMENT_PROMPT
from api.services.ai.schemas import AssessmentResult, QuestionSet

logger = logging.getLogger(__name__)

DIFFICULTY_WEIGHTS: dict[str, int] = {
    'beginner': 1,
    'easy': 1,
    'intermediate': 2,
    'medium': 2,
    'advanced': 3,
    'difficult': 3,
    'hard': 3,
}


class PreKnowledgeAssessment:
    """Generates MCQ pre-assessments via Gemini and grades deterministically in Python."""

    def determine_question_count(
        self,
        course_name: str,
        course_description: str,
        difficulty: str,
        *,
        user=None,
    ) -> dict[str, Any]:
        """Deterministic question-count policy (saves 1 LLM call & reduces latency/429s)."""
        diff_key = (difficulty or 'beginner').strip().lower()
        base = {'beginner': 6, 'intermediate': 8, 'advanced': 10}.get(diff_key, 6)
        desc = (course_description or '').strip()
        clauses = desc.count(',') + desc.count(';') + (1 if len(desc) > 180 else 0)
        bonus = 2 if clauses >= 4 else (1 if clauses >= 2 else 0)
        count = max(6, min(12, base + bonus))
        return {
            'question_count': count,
            'reasoning': (
                f'Deterministic count ({count}) for {difficulty or "Beginner"} topic '
                f'with breadth indicator {clauses}.'
            ),
        }

    def generate_questions(
        self,
        course_name: str,
        course_description: str,
        difficulty: str,
        num_questions: int,
        *,
        user=None,
    ) -> QuestionSet:
        target = max(5, min(15, int(num_questions)))
        question_set: QuestionSet | None = None
        for attempt in range(2):
            desc = course_description[:2000]
            if attempt == 1 and question_set is not None:
                desc = (
                    f'{desc}\n[IMPORTANT: Previous draft returned {len(question_set.questions)} items. '
                    f'You MUST return EXACTLY {target} distinct questions covering Beginner, Intermediate, '
                    f'and Advanced difficulty levels and diverse sub-concepts.]'
                )
            question_set, _ = invoke_structured(
                PRE_ASSESSMENT_PROMPT,
                {
                    'num_questions': target,
                    'course_name': course_name[:200],
                    'course_description': desc,
                    'difficulty': difficulty,
                },
                QuestionSet,
                activity_type='assessment',
                user=user,
                temperature=0.2,
                max_output_tokens=4096,
            )
            diffs = {q.difficulty_hint for q in question_set.questions}
            if len(question_set.questions) == target and len(diffs) >= 2:
                return question_set
        assert question_set is not None
        if len(question_set.questions) > target:
            question_set.questions = question_set.questions[:target]
        return question_set

    def evaluate_assessment(
        self,
        questions: list[dict[str, Any]],
        user_answers: list[int],
        *,
        course_name: str = 'Course',
    ) -> AssessmentResult:
        """Difficulty-weighted server-side grading including uncertainty items in denominator."""
        if len(questions) != len(user_answers):
            raise ValueError(
                f'Questions count ({len(questions)}) must match answers count ({len(user_answers)}).'
            )
        if not questions:
            raise ValueError('Assessment contains no questions.')

        correct = 0
        incorrect = 0
        dont_know = 0
        weighted_correct = 0.0
        weighted_total = 0.0
        beg_total = beg_correct = 0
        adv_total = adv_correct = 0
        known_topics: list[str] = []
        weak_topics: list[str] = []
        unknown_topics: list[str] = []

        for question, raw_answer in zip(questions, user_answers, strict=True):
            if not isinstance(raw_answer, int) or raw_answer < 0 or raw_answer > 3:
                raise ValueError('Each answer must be an integer index between 0 and 3.')

            correct_idx = int(question['correct_answer_index'])
            topic = str(question.get('topic') or 'General')
            diff_label = str(question.get('difficulty_hint') or 'Beginner').strip().lower()
            weight = float(DIFFICULTY_WEIGHTS.get(diff_label, 1))
            weighted_total += weight

            if diff_label in ('beginner', 'easy'):
                beg_total += 1
            elif diff_label in ('advanced', 'difficult', 'hard'):
                adv_total += 1

            if raw_answer == 3:
                dont_know += 1
                unknown_topics.append(topic)
            elif raw_answer == correct_idx:
                correct += 1
                weighted_correct += weight
                known_topics.append(topic)
                if diff_label in ('beginner', 'easy'):
                    beg_correct += 1
                elif diff_label in ('advanced', 'difficult', 'hard'):
                    adv_correct += 1
            else:
                incorrect += 1
                weak_topics.append(topic)

        total = len(questions)
        answered = total - dont_know
        dont_know_ratio = dont_know / total
        raw_answered_pct = round((correct / answered) * 100.0, 2) if answered > 0 else 0.0
        weighted_pct = round((weighted_correct / weighted_total) * 100.0, 2) if weighted_total > 0 else 0.0

        contradiction = (
            beg_total >= 1
            and adv_total >= 1
            and (beg_correct / beg_total) < 0.5
            and (adv_correct / adv_total) >= 0.5
        )

        if dont_know_ratio >= 0.5 or contradiction or total < 5:
            confidence = 'low'
        elif dont_know_ratio >= 0.25 or (total < 8):
            confidence = 'moderate'
        else:
            confidence = 'high'

        if dont_know_ratio >= 0.6 or weighted_pct < 25.0:
            knowledge_level = 'None'
        elif weighted_pct < 50.0:
            knowledge_level = 'Basic'
        elif weighted_pct < 78.0:
            knowledge_level = 'Intermediate'
        else:
            knowledge_level = 'Advanced'

        # Avoid skipping foundational modules on low-confidence or contradictory diagnoses
        # (e.g., 50% "I'm not sure" + lucky guesses, or missing ALL beginner prerequisite items).
        missed_all_prerequisites = beg_total >= 1 and beg_correct == 0
        if knowledge_level == 'Advanced' and (confidence == 'low' or missed_all_prerequisites):
            knowledge_level = 'Intermediate'
        if knowledge_level == 'Intermediate' and (confidence == 'low' and (contradiction or dont_know_ratio >= 0.5 or missed_all_prerequisites)):
            knowledge_level = 'Basic'
        if missed_all_prerequisites and dont_know_ratio >= 0.5 and knowledge_level not in ('None', 'Basic'):
            knowledge_level = 'Basic'

        return AssessmentResult(
            course_name=course_name,
            total_questions=total,
            correct_answers=correct,
            incorrect_answers=incorrect,
            dont_know_answers=dont_know,
            knowledge_percentage=weighted_pct,
            raw_answered_percentage=raw_answered_pct,
            weighted_score_percentage=weighted_pct,
            diagnosis_confidence=confidence,
            contradiction_detected=contradiction,
            scoring_method='difficulty_weighted_v1',
            knowledge_level=knowledge_level,
            known_topics=known_topics,
            weak_topics=weak_topics,
            unknown_topics=unknown_topics,
        )

    @staticmethod
    def sanitize_for_client(question_set: QuestionSet) -> list[dict[str, Any]]:
        """Strip correct_answer_index & explanation before sending to browser."""
        return [
            {
                'index': idx,
                'question_text': q.question_text,
                'topic': q.topic,
                'options': q.options,
                'difficulty_hint': q.difficulty_hint,
            }
            for idx, q in enumerate(question_set.questions)
        ]

    @staticmethod
    def result_to_dict(result: AssessmentResult) -> dict[str, Any]:
        return result.model_dump()
