"""Pydantic v2 structured-output schemas for every Gemini/LangChain workflow."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

DONT_KNOW_OPTION = "I don't know about this course"


# ---------------------------------------------------------------------------
# Course Planning
# ---------------------------------------------------------------------------

class CoursePlanItem(BaseModel):
    course_name: str = Field(..., min_length=2, max_length=200)
    description: str = Field(..., min_length=10, max_length=1000)
    difficulty: Literal['Beginner', 'Intermediate', 'Advanced']
    prerequisites: list[str] = Field(default_factory=list, max_length=10)


class CoursePlan(BaseModel):
    is_broad: bool
    total_courses: int = Field(..., ge=1, le=8)
    courses: list[CoursePlanItem] = Field(..., min_length=1, max_length=8)

    @model_validator(mode='after')
    def sync_total(self) -> 'CoursePlan':
        self.total_courses = len(self.courses)
        return self


# ---------------------------------------------------------------------------
# Pre-Knowledge Assessment
# ---------------------------------------------------------------------------

class QuestionCountDecision(BaseModel):
    question_count: int = Field(..., ge=5, le=15)
    reasoning: str = Field(..., min_length=5, max_length=500)


class PreAssessmentQuestion(BaseModel):
    question_text: str = Field(..., min_length=5, max_length=600)
    topic: str = Field(..., min_length=2, max_length=120)
    options: list[str] = Field(..., min_length=3, max_length=5)
    correct_answer_index: int = Field(..., ge=0, le=3)
    explanation: str = Field(default='', max_length=1000)
    difficulty_hint: Literal['Beginner', 'Intermediate', 'Advanced'] = 'Beginner'

    @model_validator(mode='after')
    def normalize_options_preserving_answer(self) -> 'PreAssessmentQuestion':
        """Place 'I don't know' at index 3 WITHOUT corrupting correct_answer_index."""
        cleaned = [str(opt).strip() for opt in self.options if str(opt).strip()]
        if self.correct_answer_index >= len(cleaned):
            raise ValueError('correct_answer_index is out of bounds for options')
        correct_text = cleaned[self.correct_answer_index]
        if correct_text == DONT_KNOW_OPTION:
            raise ValueError("correct_answer_index cannot point to the 'I don't know' option")

        regular = [opt for opt in cleaned if opt != DONT_KNOW_OPTION]
        # Ensure correct_text stays in the first 3 regular options
        if correct_text not in regular[:3]:
            regular = [correct_text] + [o for o in regular if o != correct_text]
        regular = regular[:3]
        if len(regular) < 3:
            raise ValueError('At least 3 substantive options are required')

        self.options = regular + [DONT_KNOW_OPTION]
        self.correct_answer_index = regular.index(correct_text)
        return self


class QuestionSet(BaseModel):
    course_name: str = Field(..., min_length=2, max_length=200)
    questions: list[PreAssessmentQuestion] = Field(..., min_length=5, max_length=15)


class AssessmentResult(BaseModel):
    course_name: str
    total_questions: int
    correct_answers: int
    incorrect_answers: int
    dont_know_answers: int
    knowledge_percentage: float
    knowledge_level: Literal['None', 'Basic', 'Intermediate', 'Advanced']
    known_topics: list[str] = Field(default_factory=list)
    weak_topics: list[str] = Field(default_factory=list)
    unknown_topics: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Personalized Syllabus & Review
# ---------------------------------------------------------------------------

class SyllabusTopicSchema(BaseModel):
    topic_name: str = Field(..., min_length=2, max_length=200)
    short_description: str = Field(..., min_length=5, max_length=400)
    detailed_description: str = Field(..., min_length=10, max_length=1200)
    estimated_duration_minutes: int = Field(..., ge=5, le=240)


class SyllabusModuleSchema(BaseModel):
    module_name: str = Field(..., min_length=2, max_length=200)
    module_description: str = Field(..., min_length=5, max_length=600)
    difficulty_level: Literal['beginner', 'intermediate', 'advanced'] = 'beginner'
    topics: list[SyllabusTopicSchema] = Field(..., min_length=1, max_length=8)


class SyllabusSchema(BaseModel):
    course_name: str = Field(..., min_length=2, max_length=200)
    course_objective: str = Field(..., min_length=5, max_length=800)
    study_method: str = Field(..., max_length=100)
    difficulty_level: Literal['Beginner', 'Intermediate', 'Advanced', 'beginner', 'intermediate', 'advanced'] = 'beginner'
    total_modules: int = Field(..., ge=1, le=12)
    total_estimated_hours: float = Field(..., ge=0.1, le=200.0)
    modules: list[SyllabusModuleSchema] = Field(..., min_length=1, max_length=12)

    @model_validator(mode='after')
    def sync_totals(self) -> 'SyllabusSchema':
        self.total_modules = len(self.modules)
        total_mins = sum(t.estimated_duration_minutes for m in self.modules for t in m.topics)
        self.total_estimated_hours = round(total_mins / 60.0, 2)
        return self


class ValidationReview(BaseModel):
    approved: bool
    feedback: str = Field(..., max_length=1000)
    issues: list[str] = Field(default_factory=list, max_length=10)


# ---------------------------------------------------------------------------
# Topic Quizzes, Remediation, Mind Maps, Dynamic Scripts
# ---------------------------------------------------------------------------

class TopicQuizQuestion(BaseModel):
    question: str = Field(..., min_length=5, max_length=600)
    options: list[str] = Field(..., min_length=4, max_length=4)
    correct_answer_index: int = Field(..., ge=0, le=3)
    explanation: str = Field(default='', max_length=1000)


class TopicQuizOutput(BaseModel):
    questions: list[TopicQuizQuestion] = Field(..., min_length=3, max_length=10)


class RemediationNoteItem(BaseModel):
    sub_topic: str = Field(..., min_length=2, max_length=160)
    content: str = Field(..., min_length=20, max_length=5000)


class RemediationOutput(BaseModel):
    remediation_notes: list[RemediationNoteItem] = Field(..., min_length=1, max_length=10)


class MindMapBranch(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    subtopics: list[str] = Field(..., min_length=1, max_length=10)


class MindMapOutput(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    level: str = Field(default='Content Mind Map', max_length=60)
    branches: list[MindMapBranch] = Field(..., min_length=2, max_length=10)


class RoadmapTopicItem(BaseModel):
    topic_name: str = Field(..., min_length=2, max_length=120)
    level: Literal['beginner', 'intermediate', 'advanced']


class RefinedRoadmapOutput(BaseModel):
    topics: list[RoadmapTopicItem] = Field(..., min_length=1, max_length=15)


class DynamicScriptBlock(BaseModel):
    type: Literal['text', 'code', 'video', 'mind_map', 'quiz']
    prompt: str = Field(..., min_length=3, max_length=400)
    payload: dict[str, Any] = Field(default_factory=dict)


class DynamicScriptOutput(BaseModel):
    schema_version: str = '1.0'
    title: str = Field(..., min_length=2, max_length=200)
    overview: str = Field(default='', max_length=1000)
    blocks: list[DynamicScriptBlock] = Field(..., min_length=2, max_length=12)


# ---------------------------------------------------------------------------
# Coding Lab
# ---------------------------------------------------------------------------

class CodingTestCaseOutput(BaseModel):
    input_data: str = Field(..., max_length=2000)
    expected_output: str = Field(..., max_length=2000)
    explanation: str = Field(default='', max_length=400)


class CodingProblemOutput(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    problem_statement: str = Field(..., min_length=20, max_length=3000)
    starter_code: str = Field(..., min_length=10, max_length=3000)
    reference_solution: str = Field(..., min_length=10, max_length=5000)
    difficulty: Literal['easy', 'intermediate', 'difficult'] = 'intermediate'
    constraints: dict[str, Any] = Field(default_factory=dict)
    hints: list[str] = Field(default_factory=list, max_length=6)
    visible_tests: list[CodingTestCaseOutput] = Field(..., min_length=2, max_length=6)
    hidden_tests: list[CodingTestCaseOutput] = Field(..., min_length=2, max_length=6)

    @field_validator('starter_code', 'reference_solution')
    @classmethod
    def must_define_solve(cls, v: str) -> str:
        if 'def solve' not in v:
            raise ValueError('Generated Python code must define solve(raw_input: str) -> str')
        return v


class SampleCodeOutput(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    explanation: str = Field(..., min_length=10, max_length=1000)
    starter_code: str = Field(..., min_length=10, max_length=3000)
    sample_input: str = Field(default='', max_length=1000)


# ---------------------------------------------------------------------------
# Podcast & Video
# ---------------------------------------------------------------------------

class PersonaPair(BaseModel):
    person1: str = Field(..., min_length=2, max_length=100)
    person2: str = Field(..., min_length=2, max_length=100)


class PersonaOptionsOutput(BaseModel):
    options: list[PersonaPair] = Field(..., min_length=3, max_length=3)


class ScenarioOptionsOutput(BaseModel):
    options: list[str] = Field(..., min_length=3, max_length=3)


class PodcastTurn(BaseModel):
    speaker: str = Field(..., min_length=1, max_length=100)
    text: str = Field(..., min_length=2, max_length=2000)


class PodcastScriptOutput(BaseModel):
    conversation: list[PodcastTurn] = Field(..., min_length=4, max_length=40)


class VideoSlide(BaseModel):
    layout: Literal['title_bullets'] = 'title_bullets'
    title: str = Field(..., min_length=2, max_length=140)
    sub_points: list[str] = Field(..., min_length=2, max_length=5)
    image_prompt: str = Field(..., min_length=5, max_length=300)
    narration: str = Field(..., min_length=20, max_length=1200)


class VideoBlueprintOutput(BaseModel):
    theme: Literal['modern_dark', 'light_minimal', 'gradient_academic'] = 'modern_dark'
    video_style: str = 'cinematic'
    slides: list[VideoSlide] = Field(..., min_length=4, max_length=10)


# ---------------------------------------------------------------------------
# RAG Grounded Tutor Answer
# ---------------------------------------------------------------------------

class GroundedAnswerOutput(BaseModel):
    answer: str = Field(..., min_length=1, max_length=6000)
    cited_chunk_numbers: list[int] = Field(default_factory=list, max_length=10)
    grounded_in_material: bool = True
