"""Pydantic v2 structured-output schemas for every Gemini/LangChain workflow."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

DONT_KNOW_OPTION = "I'm not sure"
LEGACY_DONT_KNOW_OPTION = "I don't know about this course"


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
        """Place 'I'm not sure' at index 3 WITHOUT corrupting correct_answer_index."""
        cleaned = [str(opt).strip() for opt in self.options if str(opt).strip()]
        if self.correct_answer_index >= len(cleaned):
            raise ValueError('correct_answer_index is out of bounds for options')
        correct_text = cleaned[self.correct_answer_index]
        if correct_text in (DONT_KNOW_OPTION, LEGACY_DONT_KNOW_OPTION):
            raise ValueError("correct_answer_index cannot point to the uncertainty option")

        regular = [
            opt for opt in cleaned
            if opt not in (DONT_KNOW_OPTION, LEGACY_DONT_KNOW_OPTION)
        ]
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
    raw_answered_percentage: float = 0.0
    weighted_score_percentage: float = 0.0
    diagnosis_confidence: Literal['low', 'moderate', 'high'] = 'moderate'
    contradiction_detected: bool = False
    scoring_method: str = 'difficulty_weighted_v1'
    knowledge_level: Literal['None', 'Basic', 'Intermediate', 'Advanced']
    known_topics: list[str] = Field(default_factory=list)
    weak_topics: list[str] = Field(default_factory=list)
    unknown_topics: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Personalized Syllabus & Review
# ---------------------------------------------------------------------------

class SyllabusTopicSchema(BaseModel):
    topic_name: str
    short_description: str
    detailed_description: str
    estimated_duration_minutes: int

    @model_validator(mode='after')
    def enforce_topic_bounds(self) -> 'SyllabusTopicSchema':
        self.topic_name = self.topic_name.strip()[:200]
        self.short_description = self.short_description.strip()[:400]
        self.detailed_description = self.detailed_description.strip()[:1200]
        self.estimated_duration_minutes = max(5, min(240, int(self.estimated_duration_minutes)))
        if len(self.topic_name) < 2:
            raise ValueError('topic_name is too short.')
        return self


class SyllabusModuleSchema(BaseModel):
    module_name: str
    module_description: str
    difficulty_level: Literal['beginner', 'intermediate', 'advanced'] = 'beginner'
    estimated_duration_minutes: int = 0
    topics: list[SyllabusTopicSchema]

    @model_validator(mode='after')
    def enforce_module_bounds(self) -> 'SyllabusModuleSchema':
        self.module_name = self.module_name.strip()[:200]
        self.module_description = self.module_description.strip()[:600]
        if not self.topics:
            raise ValueError('Each module must contain at least one topic.')
        self.topics = self.topics[:8]
        self.estimated_duration_minutes = sum(t.estimated_duration_minutes for t in self.topics)
        return self


class SyllabusSchema(BaseModel):
    course_name: str
    course_objective: str
    study_method: str
    difficulty_level: Literal['Beginner', 'Intermediate', 'Advanced', 'beginner', 'intermediate', 'advanced'] = 'beginner'
    catalog_difficulty: str = ''
    diagnosed_level: str = ''
    total_modules: int = 1
    total_estimated_hours: float = 1.0
    modules: list[SyllabusModuleSchema]

    @model_validator(mode='after')
    def sync_totals(self) -> 'SyllabusSchema':
        self.course_name = self.course_name.strip()[:200]
        self.course_objective = self.course_objective.strip()[:800]
        self.study_method = self.study_method.strip()[:100]
        if not self.modules:
            raise ValueError('Syllabus must contain at least one module.')
        self.modules = self.modules[:12]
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
    concept_tag: str = Field(default='', max_length=120)
    cognitive_level: Literal['recall', 'application', 'conceptual', 'misconception'] = 'application'
    misconception_tested: str = Field(default='', max_length=200)


class TopicQuizOutput(BaseModel):
    questions: list[TopicQuizQuestion] = Field(..., min_length=3, max_length=10)


class RemediationNoteItem(BaseModel):
    sub_topic: str = Field(..., min_length=2, max_length=160)
    content: str = Field(..., min_length=20, max_length=5000)
    likely_misconception: str = Field(default='', max_length=300)
    uncertainty_note: str = Field(default='', max_length=300)
    worked_example: str = Field(default='', max_length=2000)


class RemediationPracticeQuestion(BaseModel):
    question: str = Field(..., min_length=5, max_length=500)
    options: list[str] = Field(..., min_length=4, max_length=4)
    correct_answer_index: int = Field(..., ge=0, le=3)
    explanation: str = Field(default='', max_length=800)
    concept_tag: str = Field(default='', max_length=120)


class RemediationOutput(BaseModel):
    remediation_notes: list[RemediationNoteItem] = Field(..., min_length=1, max_length=10)
    follow_up_questions: list[RemediationPracticeQuestion] = Field(default_factory=list, max_length=5)


class RewrittenQueryOutput(BaseModel):
    standalone_query: str = Field(..., min_length=2, max_length=400)
    needs_rewrite: bool = False
    reasoning: str = Field(default='', max_length=240)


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


class WorkedExampleBlock(BaseModel):
    type: Literal['worked_example'] = 'worked_example'
    prompt: str = Field(..., min_length=3, max_length=400)
    problem: str = Field(..., min_length=5, max_length=1200)
    steps: list[str] = Field(..., min_length=2, max_length=8)
    takeaway: str = Field(default='', max_length=500)


class ConceptCheckBlock(BaseModel):
    type: Literal['concept_check'] = 'concept_check'
    prompt: str = Field(..., min_length=3, max_length=400)
    question: str = Field(..., min_length=5, max_length=500)
    options: list[str] = Field(..., min_length=4, max_length=4)
    correct_answer_index: int = Field(..., ge=0, le=3)
    explanation: str = Field(default='', max_length=800)


class HintStepBlock(BaseModel):
    type: Literal['hint_step'] = 'hint_step'
    prompt: str = Field(..., min_length=3, max_length=400)
    challenge: str = Field(..., min_length=5, max_length=1000)
    hints: list[str] = Field(..., min_length=2, max_length=5)
    solution_summary: str = Field(default='', max_length=800)


class ReflectionPromptBlock(BaseModel):
    type: Literal['reflection'] = 'reflection'
    prompt: str = Field(..., min_length=3, max_length=400)
    guiding_questions: list[str] = Field(..., min_length=2, max_length=5)
    rubric_hints: str = Field(default='', max_length=600)


InteractivePracticeBlock = Annotated[
    WorkedExampleBlock | ConceptCheckBlock | HintStepBlock | ReflectionPromptBlock,
    Field(discriminator='type'),
]


class DynamicScriptOutput(BaseModel):
    schema_version: str = '2.0'
    title: str = Field(..., min_length=2, max_length=200)
    overview: str = Field(default='', max_length=1000)
    blocks: list[InteractivePracticeBlock] = Field(..., min_length=3, max_length=8)


# ---------------------------------------------------------------------------
# Coding Lab
# ---------------------------------------------------------------------------

class CodingTestCaseOutput(BaseModel):
    input_data: str
    expected_output: str
    explanation: str = ''

    @model_validator(mode='after')
    def clamp_test_case(self) -> 'CodingTestCaseOutput':
        self.input_data = str(self.input_data)[:2000]
        self.expected_output = str(self.expected_output)[:2000]
        # Avoid OutputParserException when Gemini writes verbose reasoning inside explanation.
        self.explanation = str(self.explanation).strip()[:600]
        return self


class CodingExampleOutput(BaseModel):
    input_data: str = Field(..., max_length=500)
    output_data: str = Field(..., max_length=500)
    explanation: str = Field(default='', max_length=400)


class CodingProblemOutput(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    problem_statement: str = Field(..., min_length=20, max_length=3000)
    starter_code: str = Field(..., min_length=10, max_length=3000)
    reference_solution: str = Field(..., min_length=10, max_length=5000)
    explanation: str = Field(default='', max_length=1500)
    concept_tag: str = Field(default='', max_length=120)
    oracle_key: str = Field(default='', max_length=64)
    floating_point_tolerance: float = Field(default=1e-4, ge=0.0, le=0.1)
    difficulty: Literal['easy', 'intermediate', 'difficult'] = 'intermediate'
    constraints: dict[str, Any] = Field(default_factory=dict)
    examples: list[CodingExampleOutput] = Field(default_factory=list, max_length=5)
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
    text: str = Field(..., min_length=6, max_length=1400)


class PodcastChapter(BaseModel):
    chapter_title: str = Field(..., min_length=2, max_length=90)
    goal: str = Field(default='', max_length=220)
    turns: list[PodcastTurn] = Field(..., min_length=2, max_length=6)


class PodcastEpisodeOutput(BaseModel):
    episode_title: str = Field(..., min_length=3, max_length=140)
    summary: str = Field(default='', max_length=500)
    key_takeaways: list[str] = Field(default_factory=list, max_length=5)
    chapters: list[PodcastChapter] = Field(..., min_length=3, max_length=6)


class PodcastScriptOutput(BaseModel):
    conversation: list[PodcastTurn] = Field(..., min_length=4, max_length=40)


class VideoSlide(BaseModel):
    layout: Literal['title_bullets', 'title', 'bullets'] = 'title_bullets'
    title: str
    sub_points: list[str]
    image_prompt: str
    narration: str

    @model_validator(mode='after')
    def normalize_slide(self) -> 'VideoSlide':
        self.layout = 'title_bullets'
        self.title = self.title.strip()[:140]
        self.sub_points = [str(p).strip() for p in self.sub_points if str(p).strip()][:5]
        self.image_prompt = self.image_prompt.strip()[:300]
        self.narration = self.narration.strip()[:1200]
        if not self.sub_points:
            raise ValueError('Each slide must include at least one bullet point.')
        return self


class VideoBlueprintOutput(BaseModel):
    theme: Literal['modern_dark', 'light_minimal', 'gradient_academic'] = 'modern_dark'
    video_style: str = 'cinematic'
    slides: list[VideoSlide]

    @model_validator(mode='after')
    def validate_slide_count(self) -> 'VideoBlueprintOutput':
        if len(self.slides) < 3:
            raise ValueError('Video blueprint must include at least 3 slides.')
        self.slides = self.slides[:10]
        return self


# ---------------------------------------------------------------------------
# RAG Grounded Tutor Answer
# ---------------------------------------------------------------------------

class GroundedAnswerOutput(BaseModel):
    answer: str = Field(..., min_length=1, max_length=6000)
    cited_chunk_numbers: list[int] = Field(default_factory=list, max_length=10)
    grounded_in_material: bool = True
