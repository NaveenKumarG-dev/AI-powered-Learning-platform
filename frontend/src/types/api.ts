// TypeScript interfaces aligned strictly with MySQL Django REST Framework API.

export interface User {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  avatar?: string | null;
  bio?: string;
  notify_email?: boolean;
  notify_push?: boolean;
  notify_course_updates?: boolean;
  language?: string;
  theme?: string;
  date_joined: string;
  is_staff: boolean;
  learning_profile?: LearningProfile;
}

export interface LearningProfile {
  id: number;
  user: number;
  preferred_style: 'mindmap' | 'videos' | 'summary' | 'books' | 'reels';
  depth_preference: 'surface' | 'deep';
  pace_preference: 'slow' | 'moderate' | 'fast';
  quiz_preference: boolean;
  attention_span_minutes: number;
  podcast_enabled: boolean;
  podcast_auto_generate: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface Course {
  id: number;
  name: string;
  title: string;
  description: string;
  is_sub_topic?: boolean;
  parent_topic_name?: string;
  category: 'web_dev' | 'data_science' | 'ai_ml' | 'mobile_dev' | 'cloud' | 'mathematics' | 'biology' | 'physics' | 'business' | 'design' | 'devops' | 'cybersecurity' | 'blockchain' | 'other';
  difficulty_level: 'beginner' | 'intermediate' | 'advanced';
  estimated_duration: number;
  thumbnail?: string;
  is_popular?: boolean;
  prerequisites?: string[];
  learning_objectives?: string[];
  created_by?: number | null;
  created_by_email?: string | null;
  created_at: string;
  updated_at: string;
  modules?: Module[];
  modules_count?: number;
  enrolled_count?: number;
}

export interface Module {
  id: number;
  course: number;
  title: string;
  description: string;
  order: number;
  difficulty_level: 'beginner' | 'intermediate' | 'advanced';
  estimated_duration_minutes: number;
  is_generated?: boolean;
  lessons?: Lesson[];
  lessons_count?: number;
  created_at?: string;
}

export interface Lesson {
  id: number;
  module: number;
  title: string;
  content: string;
  order: number;
  estimated_duration_minutes: number;
  resources?: Resource[];
  created_at?: string;
  updated_at?: string;
}

export interface Resource {
  id: number;
  lesson: number;
  title: string;
  resource_type: 'video' | 'pdf' | 'mindmap' | 'notes' | 'remediation' | 'audio' | 'image' | 'reel' | 'video_script' | 'ppt' | 'code_exercise';
  file?: string | null;
  file_url?: string | null;
  content_text?: string;
  content_json?: any;
  file_size_bytes?: number | null;
  duration_seconds?: number | null;
  is_generated?: boolean;
  generation_provider?: string;
  generation_model?: string;
  created_at: string;
}

export interface Enrollment {
  id: number;
  user: number;
  course: Course;
  learning_style_override?: string;
  diagnosed_level?: 'beginner' | 'intermediate' | 'advanced';
  study_method_preference?: 'real_world' | 'theory_depth' | 'project_based' | 'custom';
  custom_study_method?: string;
  status: 'active' | 'completed' | 'paused';
  overall_progress: number;
  total_study_time_minutes: number;
  enrolled_at: string;
  completed_at?: string | null;
}

export interface Question {
  id: number;
  course: number;
  module?: number | null;
  lesson?: number | null;
  question_type: 'diagnostic' | 'topic_quiz' | 'final_quiz' | 'code_problem';
  difficulty: 'easy' | 'intermediate' | 'difficult';
  question_text: string;
  options: string[];
  correct_answer_index?: number;
  explanation?: string;
}

export interface QuizAttempt {
  id: number;
  enrollment: number;
  module?: number | null;
  lesson?: number | null;
  attempt_type: 'diagnostic' | 'topic_quiz' | 'final_quiz';
  score_percent: number;
  passed?: boolean;
  pass_threshold?: number;
  diagnosis_confidence?: string;
  total_questions: number;
  correct_answers: number;
  time_taken_seconds?: number | null;
  weak_areas: string[];
  started_at: string;
  completed_at?: string | null;
  answers?: QuizAnswer[];
}

export interface QuizAnswer {
  id: number;
  attempt: number;
  question: number;
  selected_option_index: number | null;
  is_correct: boolean;
  response_time_seconds?: number | null;
}

export interface ModuleProgress {
  id: number;
  enrollment: number;
  module: Module;
  status: 'locked' | 'in_progress' | 'needs_review' | 'completed';
  progress_percent: number;
  best_score_percent?: number | null;
  mastered_topics_count?: number;
  started_at?: string | null;
  completed_at?: string | null;
  time_spent_minutes: number;
}

export type LessonProgressStatus =
  | 'not_started'
  | 'viewed'
  | 'quiz_attempted'
  | 'needs_review'
  | 'passed'
  | 'skipped'
  | 'completed';

export type LessonMasteryState = 'not_started' | 'attempted' | 'familiar' | 'mastered';

export interface LessonProgressMeta {
  status: LessonProgressStatus;
  mastery_state: LessonMasteryState;
  is_completed: boolean;
  best_quiz_score?: number | null;
  attempts_count?: number;
  skip_acknowledged?: boolean;
}

export interface LearningRoadmap {
  id: number;
  enrollment: number;
  version: number;
  roadmap_data: { topics?: Array<{ topic_name: string; level: string; description?: string }> };
  generated_by_model: string;
  is_active: boolean;
  created_at: string;
}

export interface Achievement {
  id: number;
  name: string;
  description: string;
  icon: string;
  category: 'completion' | 'streak' | 'mastery' | 'engagement';
  criteria: Record<string, any>;
}

export interface UserAchievement {
  id: number;
  user: number;
  achievement: Achievement;
  earned_at: string;
}

export interface ActivityLog {
  id: number;
  user: number;
  activity_type: string;
  title: string;
  description: string;
  created_at: string;
  metadata?: Record<string, any> | null;
}

export interface DashboardData {
  user: User;
  stats: {
    total_courses: number;
    active_courses: number;
    completed_courses: number;
    average_progress: number;
    study_time_hours: number;
    streak_days: number;
    achievements_earned: number;
    mastered_lessons_count?: number;
    passed_quizzes_count?: number;
  };
  recent_activities: ActivityLog[];
  active_enrollments: Enrollment[];
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface RegisterData {
  email: string;
  password: string;
  password2: string;
  first_name: string;
  last_name: string;
}

export interface AuthResponse {
  access: string;
  user: User;
}

export interface ApiError {
  message?: string;
  detail?: string;
  error?: string;
  details?: string[];
  [key: string]: any;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface CoursePlanningTask {
  id: string;
  course_title: string;
  course_description: string;
  category: Course['category'];
  difficulty_level: Course['difficulty_level'];
  estimated_duration: number;
  thumbnail: string;
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled';
  progress_message: string;
  result_data: {
    is_broad: boolean;
    total_courses: number;
    courses: Array<{
      course_name: string;
      description: string;
      difficulty: string;
      prerequisites: string[];
    }>;
  } | null;
  created_courses: number[] | null;
  error_message: string;
  created_at: string;
  completed_at: string | null;
}

export interface CodingTestCase {
  id: number;
  input_data: string;
  expected_output: string;
  explanation: string;
  is_hidden: boolean;
  weight: number;
  order: number;
}

export interface CodingExample {
  input_data: string;
  output_data: string;
  explanation?: string;
}

export interface CodingProblem {
  id: number;
  course: number;
  module?: number | null;
  lesson?: number | null;
  concept_slug?: string;
  title: string;
  problem_statement: string;
  starter_code: string;
  explanation?: string;
  examples?: CodingExample[];
  oracle_key?: string;
  floating_point_tolerance?: number;
  language: 'python';
  difficulty: 'easy' | 'intermediate' | 'difficult';
  constraints: Record<string, any>;
  hints: string[];
  is_generated: boolean;
  is_verified?: boolean;
  verification_status?: 'draft' | 'unverified' | 'static_checked' | 'oracle_verified' | 'verified' | 'invalid';
  verification_notes?: string;
  generation_provider?: string;
  generation_model: string;
  created_at: string;
  updated_at: string;
  test_cases: CodingTestCase[];
}

export interface CodeSubmission {
  id: string;
  user: number;
  enrollment: number;
  problem: number;
  language: 'python';
  source_code: string;
  status: 'pending' | 'running' | 'completed' | 'failed' | 'disabled';
  score_percent: number;
  passed_tests: number;
  total_tests: number;
  feedback: Record<string, any>;
  error_message: string;
  submitted_at: string;
  completed_at?: string | null;
}

export interface CodeExecutionTask {
  id: string;
  submission: string;
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'disabled';
  progress_message: string;
  result_data: Record<string, any>;
  error_message: string;
  created_at: string;
  completed_at?: string | null;
}

export type ConceptMasteryState =
  | 'not_assessed'
  | 'attempted'
  | 'developing'
  | 'proficient'
  | 'mastered'
  | 'needs_reinforcement';

export interface ConceptMasteryOverlay {
  state: ConceptMasteryState;
  mastery_score: number;
  confidence: number;
  evidence_count: number;
  contradiction_flag: boolean;
  next_review_at: string | null;
  explanation_summary: string;
}

export interface ConceptNode {
  id: number;
  slug: string;
  title: string;
  description: string;
  domain: string;
  difficulty: 'beginner' | 'intermediate' | 'advanced';
  learning_objective: string;
  lesson_id: number | null;
  prerequisite_ids: number[];
  mastery: ConceptMasteryOverlay;
}

export interface ConceptGraphResponse {
  course_id: number;
  course_title: string;
  nodes: ConceptNode[];
  edges: Array<{ from_id: number; to_id: number }>;
}

export interface LearnerConceptMasteryItem {
  concept_id: number;
  slug: string;
  title: string;
  domain: string;
  difficulty: string;
  state: ConceptMasteryState;
  mastery_score: number;
  confidence: number;
  evidence_count: number;
  correct_count: number;
  incorrect_count: number;
  uncertain_count: number;
  contradiction_flag: boolean;
  misconception_counts: Record<string, number>;
  interval_days: number;
  next_review_at: string | null;
  is_due_for_review: boolean;
  explanation_summary: string;
}

export interface MasteryProfileResponse {
  summary: {
    total_concepts: number;
    mastered: number;
    proficient: number;
    developing: number;
    needs_reinforcement: number;
    attempted: number;
    due_for_review: number;
  };
  concepts: LearnerConceptMasteryItem[];
  brief?: {
    mastered: string[];
    proficient: string[];
    gaps: string[];
    due_reviews: string[];
    misconceptions: string[];
    prompt_summary: string;
  };
  graph?: ConceptGraphResponse;
}

export interface RemediationRecordItem {
  id: number;
  enrollment_id: number;
  lesson_id: number;
  lesson_title: string;
  concept: string | null;
  concept_slug: string | null;
  status: 'open' | 'practicing' | 'resolved';
  evidence_summary: string;
  weak_areas: string[];
  likely_misconception: string;
  uncertainty_note: string;
  alternative_explanation: string;
  worked_example: string;
  follow_up_questions: Array<{
    id: number;
    question: string;
    options: string[];
    concept_slug?: string;
  }>;
  created_at: string;
  resolved_at: string | null;
}

export interface Citation {
  chunk_id: number;
  lesson_id: number;
  topic_name: string;
  chunk_index: number;
  score: number;
  snippet: string;
}
