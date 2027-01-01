"""Gemini-compatible strongly typed VideoStoryboard schemas (Phase C: PQA-04).

Uses a flat declarative `VideoScene` model (rather than a 10-branch `anyOf` union,
which Gemini's JSON-schema structured-output endpoint rejects with HTTP 400) while
still enforcing strict per-scene-type required fields and scene diversity via Pydantic v2.
LLMs emit ONLY structured declarative scene data — NEVER executable renderer code.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

SceneType = Literal[
    'title_intro',
    'concept_definition',
    'equation_derivation',
    'math_plot',
    'process_flow',
    'comparison_split',
    'code_walkthrough',
    'worked_example',
    'knowledge_check',
    'summary_takeaways',
]


class NarrationBeat(BaseModel):
    text: str = Field(..., min_length=8, max_length=700)
    reveal_step: int = Field(default=0, ge=0, le=8)
    pronunciation_hint: str = Field(default='', max_length=120)


class EquationStep(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    latex: str = Field(..., min_length=1, max_length=220)
    note: str = Field(default='', max_length=160)


class ChartSeries(BaseModel):
    label: str = Field(..., min_length=1, max_length=48)
    expr: str = Field(default='', max_length=120)
    x_values: list[float] = Field(default_factory=list, max_length=40)
    y_values: list[float] = Field(default_factory=list, max_length=40)
    color: str = Field(default='', max_length=20)


class FlowNode(BaseModel):
    label: str = Field(..., min_length=2, max_length=48)
    detail: str = Field(default='', max_length=120)
    tag: str = Field(default='', max_length=24)


class CodeHighlightStep(BaseModel):
    lines: list[int] = Field(..., min_length=1, max_length=6)
    note: str = Field(..., min_length=3, max_length=180)


class WorkedStep(BaseModel):
    heading: str = Field(..., min_length=2, max_length=60)
    detail: str = Field(..., min_length=3, max_length=240)


class VideoScene(BaseModel):
    scene_id: str = Field(..., min_length=1, max_length=40)
    scene_type: SceneType
    chapter_title: str = Field(..., min_length=2, max_length=90)
    title: str = Field(..., min_length=2, max_length=120)
    narration_beats: list[NarrationBeat] = Field(..., min_length=1, max_length=4)

    # Shared visual-narration source of truth (Phase E4)
    visual_analogy: str = Field(default='', max_length=240)
    canonical_symbols: list[str] = Field(default_factory=list, max_length=6)
    key_facts: list[str] = Field(default_factory=list, max_length=5)

    # title_intro / concept_definition
    subtitle: str = Field(default='', max_length=200)
    learning_objective: str = Field(default='', max_length=240)
    prerequisites: list[str] = Field(default_factory=list, max_length=4)
    domain_badge: str = Field(default='LearnPath Lesson', max_length=40)
    term: str = Field(default='', max_length=100)
    formal_statement: str = Field(default='', max_length=400)
    analogy: str = Field(default='', max_length=320)
    key_terms: list[str] = Field(default_factory=list, max_length=4)

    # equation_derivation
    context_line: str = Field(default='', max_length=180)
    steps: list[EquationStep] = Field(default_factory=list, max_length=4)

    # math_plot
    chart_kind: Literal['line_function', 'bar_comparison', 'scatter_regression'] = 'line_function'
    x_label: str = Field(default='x', max_length=40)
    y_label: str = Field(default='y', max_length=40)
    x_min: float = -3.0
    x_max: float = 3.0
    series: list[ChartSeries] = Field(default_factory=list, max_length=4)
    caption: str = Field(default='', max_length=220)
    callout: str = Field(default='', max_length=180)

    # process_flow
    nodes: list[FlowNode] = Field(default_factory=list, max_length=5)
    outcome_note: str = Field(default='', max_length=200)

    # comparison_split
    left_heading: str = Field(default='', max_length=60)
    left_points: list[str] = Field(default_factory=list, max_length=4)
    right_heading: str = Field(default='', max_length=60)
    right_points: list[str] = Field(default_factory=list, max_length=4)
    takeaway: str = Field(default='', max_length=200)

    # code_walkthrough
    language: Literal['python', 'sql', 'bash', 'javascript'] = 'python'
    code: str = Field(default='', max_length=1400)
    highlights: list[CodeHighlightStep] = Field(default_factory=list, max_length=4)
    output_preview: str = Field(default='', max_length=260)

    # worked_example
    problem_statement: str = Field(default='', max_length=300)
    worked_steps: list[WorkedStep] = Field(default_factory=list, max_length=4)
    final_answer: str = Field(default='', max_length=140)

    # knowledge_check
    question: str = Field(default='', max_length=240)
    options: list[str] = Field(default_factory=list, max_length=4)
    correct_index: int = Field(default=0, ge=0, le=3)
    explanation: str = Field(default='', max_length=260)

    # summary_takeaways
    takeaways: list[str] = Field(default_factory=list, max_length=4)
    next_step: str = Field(default='', max_length=180)

    @model_validator(mode='after')
    def normalize_and_check_scene(self) -> 'VideoScene':
        st = self.scene_type
        if st == 'equation_derivation' and not self.steps:
            raise ValueError('equation_derivation scene requires at least 1 step.')
        if st == 'math_plot' and not self.series:
            self.series = [ChartSeries(label='f(x) = x^2', expr='x**2')]
        if st == 'process_flow' and len(self.nodes) < 2:
            raise ValueError('process_flow scene requires at least 2 nodes.')
        if st == 'comparison_split' and (not self.left_points or not self.right_points):
            raise ValueError('comparison_split scene requires left_points and right_points.')
        if st == 'code_walkthrough' and not self.code.strip():
            raise ValueError('code_walkthrough scene requires non-empty code.')
        if st == 'knowledge_check':
            if not self.options:
                raise ValueError('knowledge_check scene requires options.')
            if self.correct_index >= len(self.options):
                self.correct_index = 0
        if st == 'summary_takeaways' and not self.takeaways:
            raise ValueError('summary_takeaways scene requires takeaways.')
        return self


class VideoStoryboard(BaseModel):
    schema_version: str = '3.0'
    theme: Literal['editorial_warm', 'academic_midnight', 'clean_slate'] = 'editorial_warm'
    topic: str = Field(..., min_length=2, max_length=160)
    learning_objective: str = Field(..., min_length=5, max_length=260)
    target_difficulty: Literal['beginner', 'intermediate', 'advanced'] = 'intermediate'
    scenes: list[VideoScene] = Field(..., min_length=4, max_length=8)

    @model_validator(mode='after')
    def enforce_scene_diversity(self) -> 'VideoStoryboard':
        types = {s.scene_type for s in self.scenes}
        required = min(3, len(self.scenes))
        if len(types) < required:
            raise ValueError(
                f'Storyboard lacks visual diversity ({len(types)} distinct scene types; need >= {required}).'
            )
        return self


# ── Ultra-lean Gemini serving grammar (zero min/max/length bounds -> avoids HTTP 400 state explosion) ──

class _LLMBeat(BaseModel):
    text: str
    reveal_step: int = 0


class _LLMEqStep(BaseModel):
    label: str
    latex: str
    note: str = ''


class _LLMSeries(BaseModel):
    label: str
    expr: str = ''
    x_values: list[float] = Field(default_factory=list)
    y_values: list[float] = Field(default_factory=list)


class _LLMNode(BaseModel):
    label: str
    detail: str = ''
    tag: str = ''


class _LLMHighlight(BaseModel):
    lines: list[int]
    note: str


class _LLMWorkedStep(BaseModel):
    heading: str
    detail: str


class _LLMScene(BaseModel):
    scene_id: str
    scene_type: str
    chapter_title: str
    title: str
    narration_beats: list[_LLMBeat]
    visual_analogy: str = ''
    canonical_symbols: list[str] = Field(default_factory=list)
    key_facts: list[str] = Field(default_factory=list)
    subtitle: str = ''
    learning_objective: str = ''
    prerequisites: list[str] = Field(default_factory=list)
    term: str = ''
    formal_statement: str = ''
    analogy: str = ''
    key_terms: list[str] = Field(default_factory=list)
    context_line: str = ''
    steps: list[_LLMEqStep] = Field(default_factory=list)
    chart_kind: str = 'line_function'
    x_label: str = 'x'
    y_label: str = 'y'
    x_min: float = -3.0
    x_max: float = 3.0
    series: list[_LLMSeries] = Field(default_factory=list)
    caption: str = ''
    callout: str = ''
    nodes: list[_LLMNode] = Field(default_factory=list)
    outcome_note: str = ''
    left_heading: str = ''
    left_points: list[str] = Field(default_factory=list)
    right_heading: str = ''
    right_points: list[str] = Field(default_factory=list)
    takeaway: str = ''
    language: str = 'python'
    code: str = ''
    highlights: list[_LLMHighlight] = Field(default_factory=list)
    output_preview: str = ''
    problem_statement: str = ''
    worked_steps: list[_LLMWorkedStep] = Field(default_factory=list)
    final_answer: str = ''
    question: str = ''
    options: list[str] = Field(default_factory=list)
    correct_index: int = 0
    explanation: str = ''
    takeaways: list[str] = Field(default_factory=list)
    next_step: str = ''


class VideoStoryboardLLM(BaseModel):
    theme: str = 'editorial_warm'
    topic: str
    learning_objective: str
    target_difficulty: str = 'intermediate'
    scenes: list[_LLMScene]
