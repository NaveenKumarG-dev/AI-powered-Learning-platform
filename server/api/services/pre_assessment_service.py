"""Pre-knowledge diagnostic assessment service (LangChain + Gemini + deterministic grading)."""

import logging
from typing import Any

from api.services.ai import invoke_structured
from api.services.ai.prompts import PRE_ASSESSMENT_PROMPT, QUESTION_COUNT_PROMPT
from api.services.ai.schemas import AssessmentResult, QuestionCountDecision, QuestionSet

logger = logging.getLogger(__name__)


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
        decision, _ = invoke_structured(
            QUESTION_COUNT_PROMPT,
            {
                'course_name': course_name[:200],
                'course_description': course_description[:2000],
                'difficulty': difficulty,
            },
            QuestionCountDecision,
            activity_type='assessment',
            user=user,
            temperature=0.1,
            max_output_tokens=512,
        )
        return {
            'question_count': decision.question_count,
            'reasoning': decision.reasoning,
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
        question_set, _ = invoke_structured(
            PRE_ASSESSMENT_PROMPT,
            {
                'num_questions': max(5, min(15, int(num_questions))),
                'course_name': course_name[:200],
                'course_description': course_description[:2000],
                'difficulty': difficulty,
            },
            QuestionSet,
            activity_type='assessment',
            user=user,
            temperature=0.2,
            max_output_tokens=4096,
        )
        return question_set

    def evaluate_assessment(
        self,
        questions: list[dict[str, Any]],
        user_answers: list[int],
        *,
        course_name: str = 'Course',
    ) -> AssessmentResult:
        """Deterministic server-side grading using authoritative stored questions."""
        if len(questions) != len(user_answers):
            raise ValueError(
                f'Questions count ({len(questions)}) must match answers count ({len(user_answers)}).'
            )
        if not questions:
            raise ValueError('Assessment contains no questions.')

        correct = 0
        incorrect = 0
        dont_know = 0
        known_topics: list[str] = []
        weak_topics: list[str] = []
        unknown_topics: list[str] = []

        for question, raw_answer in zip(questions, user_answers, strict=True):
            if not isinstance(raw_answer, int) or raw_answer < 0 or raw_answer > 3:
                raise ValueError('Each answer must be an integer index between 0 and 3.')

            correct_idx = int(question['correct_answer_index'])
            topic = str(question.get('topic') or 'General')

            if raw_answer == 3:
                dont_know += 1
                unknown_topics.append(topic)
            elif raw_answer == correct_idx:
                correct += 1
                known_topics.append(topic)
            else:
                incorrect += 1
                weak_topics.append(topic)

        total = len(questions)
        answered = total - dont_know
        knowledge_pct = round((correct / answered) * 100.0, 2) if answered > 0 else 0.0

        if dont_know >= total * 0.6 or knowledge_pct < 30:
            knowledge_level = 'None'
        elif knowledge_pct < 50:
            knowledge_level = 'Basic'
        elif knowledge_pct < 80:
            knowledge_level = 'Intermediate'
        else:
            knowledge_level = 'Advanced'

        return AssessmentResult(
            course_name=course_name,
            total_questions=total,
            correct_answers=correct,
            incorrect_answers=incorrect,
            dont_know_answers=dont_know,
            knowledge_percentage=knowledge_pct,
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
