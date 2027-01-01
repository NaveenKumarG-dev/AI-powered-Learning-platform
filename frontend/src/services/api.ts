import api, { AI_REQUEST_TIMEOUT_MS, getMediaUrl } from './http';
import {
  Achievement,
  ActivityLog,
  AuthResponse,
  Citation,
  CodeExecutionTask,
  CodeSubmission,
  CodingProblem,
  ConceptGraphResponse,
  Course,
  CoursePlanningTask,
  DashboardData,
  Enrollment,
  LearningProfile,
  LearningRoadmap,
  Lesson,
  LoginCredentials,
  MasteryProfileResponse,
  Module,
  ModuleProgress,
  PaginatedResponse,
  Question,
  QuizAnswer,
  QuizAttempt,
  RegisterData,
  RemediationRecordItem,
  Resource,
  User,
  UserAchievement,
} from '../types/api';

export { api, getMediaUrl };

// ============================================================================
// AUTHENTICATION API
// ============================================================================

export const authAPI = {
  register: async (data: RegisterData): Promise<AuthResponse> => {
    const response = await api.post<AuthResponse>('/auth/register/', data);
    return response.data;
  },
  login: async (credentials: LoginCredentials): Promise<AuthResponse> => {
    const response = await api.post<AuthResponse>('/auth/login/', credentials);
    return response.data;
  },
  logout: async (): Promise<void> => {
    await api.post('/auth/logout/', {});
  },
  refreshToken: async (): Promise<{ access: string }> => {
    const response = await api.post<{ access: string }>('/auth/token/refresh/', {});
    return response.data;
  },
  changePassword: async (data: {
    current_password: string;
    new_password: string;
    confirm_password: string;
  }): Promise<{ detail: string }> => {
    const response = await api.post('/auth/change-password/', data);
    return response.data;
  },
  requestPasswordReset: async (email: string): Promise<{ detail: string }> => {
    const response = await api.post('/auth/password-reset/', { email });
    return response.data;
  },
  confirmPasswordReset: async (data: {
    token: string;
    new_password: string;
    confirm_password: string;
  }): Promise<{ detail: string }> => {
    const response = await api.post('/auth/password-reset/confirm/', data);
    return response.data;
  },
};

// ============================================================================
// USER API
// ============================================================================

export const userAPI = {
  getProfile: async (): Promise<User> => {
    const response = await api.get<User>('/users/me/');
    return response.data;
  },
  updateProfile: async (data: Partial<User>): Promise<User> => {
    const response = await api.patch<User>('/users/me/', data);
    return response.data;
  },
  deleteAccount: async (password: string): Promise<{ detail: string }> => {
    const response = await api.delete('/users/me/', { data: { password } });
    return response.data;
  },
  getLearningProfile: async (): Promise<LearningProfile> => {
    const response = await api.get<LearningProfile>('/users/me/learning-profile/');
    return response.data;
  },
  updateLearningProfile: async (data: Partial<LearningProfile>): Promise<LearningProfile> => {
    const response = await api.patch<LearningProfile>('/users/me/learning-profile/', data);
    return response.data;
  },
};

// ============================================================================
// COURSE / MODULE / LESSON / ENROLLMENT API
// ============================================================================

export const courseAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<Course>> => {
    const response = await api.get<PaginatedResponse<Course>>('/courses/', { params });
    return response.data;
  },
  get: async (id: string | number): Promise<Course> => {
    const response = await api.get<Course>(`/courses/${id}/`);
    return response.data;
  },
  getModules: async (courseId: string | number): Promise<Module[]> => {
    const response = await api.get<Module[]>(`/courses/${courseId}/modules/`);
    return response.data;
  },
  getMyCreated: async (): Promise<Course[]> => {
    const response = await api.get<Course[]>('/courses/my_created/');
    return response.data;
  },
  getCourseEnrollments: async (courseId: string | number): Promise<any> => {
    const response = await api.get(`/courses/${courseId}/enrollments_with_curricula/`);
    return response.data;
  },
  getConceptGraph: async (courseId: string | number): Promise<ConceptGraphResponse> => {
    const response = await api.get<ConceptGraphResponse>(`/courses/${courseId}/concept_graph/`);
    return response.data;
  },
  create: async (data: Partial<Course>): Promise<Course> => {
    const response = await api.post<Course>('/courses/', data);
    return response.data;
  },
  update: async (id: string | number, data: Partial<Course>): Promise<Course> => {
    const response = await api.patch<Course>(`/courses/${id}/`, data);
    return response.data;
  },
  delete: async (id: string | number): Promise<void> => {
    await api.delete(`/courses/${id}/`);
  },
};

export const coursePlanningAPI = {
  create: async (data: {
    course_title: string;
    course_description: string;
    category: Course['category'];
    difficulty_level: Course['difficulty_level'];
    estimated_duration: number;
    thumbnail?: string;
  }): Promise<CoursePlanningTask> => {
    const response = await api.post<CoursePlanningTask>('/courses/plan/', data);
    return response.data;
  },
  getStatus: async (taskId: string): Promise<CoursePlanningTask> => {
    const response = await api.get<CoursePlanningTask>(`/courses/plan/status/${taskId}/`);
    return response.data;
  },
};

export const moduleAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<Module>> => {
    const response = await api.get<PaginatedResponse<Module>>('/modules/', { params });
    return response.data;
  },
  get: async (id: string | number): Promise<Module> => {
    const response = await api.get<Module>(`/modules/${id}/`);
    return response.data;
  },
  getLessons: async (moduleId: string | number): Promise<Lesson[]> => {
    const response = await api.get<Lesson[]>(`/modules/${moduleId}/lessons/`);
    return response.data;
  },
};

export const lessonAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<Lesson>> => {
    const response = await api.get<PaginatedResponse<Lesson>>('/lessons/', { params });
    return response.data;
  },
  get: async (id: string | number): Promise<Lesson> => {
    const response = await api.get<Lesson>(`/lessons/${id}/`);
    return response.data;
  },
  getResources: async (lessonId: string | number): Promise<Resource[]> => {
    const response = await api.get<Resource[]>(`/lessons/${lessonId}/resources/`);
    return response.data;
  },
  getIndexStatus: async (lessonId: string | number): Promise<{
    lesson_id: number;
    index_status: string;
    indexed_chunk_count: number;
    index_error: string;
    last_indexed_at: string | null;
  }> => {
    const response = await api.get(`/lessons/${lessonId}/index-status/`);
    return response.data;
  },
  reindex: async (lessonId: string | number): Promise<{
    lesson_id: number;
    chunks_embedded: number;
    index_status: string;
    indexed_chunk_count: number;
  }> => {
    const response = await api.post(`/lessons/${lessonId}/reindex/`, {});
    return response.data;
  },
};

export const masteryAPI = {
  getProfile: async (courseId?: string | number): Promise<MasteryProfileResponse> => {
    const response = await api.get<MasteryProfileResponse>('/mastery/profile/', {
      params: courseId ? { course_id: courseId } : undefined,
    });
    return response.data;
  },
  listRemediation: async (params?: { enrollment_id?: string | number; lesson_id?: string | number }): Promise<{
    records: RemediationRecordItem[];
  }> => {
    const response = await api.get('/mastery/remediation/', { params });
    return response.data;
  },
  evaluateRemediationPractice: async (
    recordId: number,
    data: { question_ids: number[]; answers: string[] }
  ): Promise<{
    record_id: number;
    status: string;
    correct_count: number;
    total_questions: number;
    score_percent: number;
    results: Array<{ question_id: number; is_correct: boolean; explanation: string }>;
    updated_masteries: Array<{ concept_slug: string; state: string; mastery_score: number; confidence: number }>;
  }> => {
    const response = await api.post(`/mastery/remediation/${recordId}/practice/evaluate/`, data);
    return response.data;
  },
  updateSyllabusPreferences: async (
    enrollmentId: string | number,
    data: { study_method?: string; module_order?: number[] }
  ): Promise<any> => {
    const response = await api.put(`/assessment/syllabus/${enrollmentId}/preferences/`, data);
    return response.data;
  },
};

export const enrollmentAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<Enrollment>> => {
    const response = await api.get<PaginatedResponse<Enrollment>>('/enrollments/', { params });
    return response.data;
  },
  get: async (id: string | number): Promise<Enrollment> => {
    const response = await api.get<Enrollment>(`/enrollments/${id}/`);
    return response.data;
  },
  create: async (data: { course_id: string | number }): Promise<Enrollment> => {
    const response = await api.post<Enrollment>('/enrollments/', data);
    return response.data;
  },
  getProgress: async (id: string | number): Promise<any> => {
    const response = await api.get(`/enrollments/${id}/progress/`);
    return response.data;
  },
  generateMindMap: async (id: string | number): Promise<MindMapData> => {
    const response = await api.post(`/enrollments/${id}/generate_mindmap/`, {}, { timeout: AI_REQUEST_TIMEOUT_MS });
    return response.data;
  },
};

export const quizAPI = {
  getQuestions: async (params?: Record<string, any>): Promise<PaginatedResponse<Question>> => {
    const response = await api.get<PaginatedResponse<Question>>('/questions/', { params });
    return response.data;
  },
  getAttempt: async (id: string | number): Promise<QuizAttempt> => {
    const response = await api.get<QuizAttempt>(`/quiz-attempts/${id}/`);
    return response.data;
  },
  getAnswers: async (attemptId: string | number): Promise<QuizAnswer[]> => {
    const response = await api.get<PaginatedResponse<QuizAnswer>>('/quiz-answers/', {
      params: { attempt: attemptId },
    });
    return response.data.results;
  },
};

export const progressAPI = {
  getModuleProgress: async (params?: Record<string, any>): Promise<PaginatedResponse<ModuleProgress>> => {
    const response = await api.get<PaginatedResponse<ModuleProgress>>('/module-progress/', { params });
    return response.data;
  },
  getLessonProgressByEnrollment: async (enrollmentId: string | number): Promise<any[]> => {
    const response = await api.get('/lesson-progress/by_enrollment/', {
      params: { enrollment_id: enrollmentId },
    });
    return response.data;
  },
  markLessonComplete: async (data: {
    enrollment_id: string | number;
    lesson_id: string | number;
    is_completed: boolean;
    skipped?: boolean;
  }): Promise<any> => {
    const response = await api.post('/lesson-progress/mark_complete/', data);
    return response.data;
  },
  sendStudyHeartbeat: async (data: {
    enrollment_id: string | number;
    lesson_id?: string | number;
    seconds_delta: number;
  }): Promise<{
    session_id: number;
    duration_seconds: number;
    total_study_time_minutes: number;
    streak_days: number;
  }> => {
    const response = await api.post('/progress/study-heartbeat/', data);
    return response.data;
  },
};

export const roadmapAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<LearningRoadmap>> => {
    const response = await api.get<PaginatedResponse<LearningRoadmap>>('/learning-roadmaps/', { params });
    return response.data;
  },
  get: async (id: string | number): Promise<LearningRoadmap> => {
    const response = await api.get<LearningRoadmap>(`/learning-roadmaps/${id}/`);
    return response.data;
  },
};

export const resourceAPI = {
  listByLesson: async (lessonId: string | number): Promise<Resource[]> => {
    const response = await api.get<PaginatedResponse<Resource>>('/resources/', {
      params: { lesson: lessonId },
    });
    return response.data.results;
  },
  get: async (id: string | number): Promise<Resource> => {
    const response = await api.get<Resource>(`/resources/${id}/`);
    return response.data;
  },
  createNote: async (data: {
    lesson: string | number;
    title: string;
    content_text: string;
  }): Promise<Resource> => {
    const response = await api.post<Resource>('/resources/', {
      ...data,
      resource_type: 'notes',
    });
    return response.data;
  },
};

export const achievementAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<Achievement>> => {
    const response = await api.get<PaginatedResponse<Achievement>>('/achievements/', { params });
    return response.data;
  },
  getUserAchievements: async (params?: Record<string, any>): Promise<PaginatedResponse<UserAchievement>> => {
    const response = await api.get<PaginatedResponse<UserAchievement>>('/user-achievements/', { params });
    return response.data;
  },
};

export const activityAPI = {
  list: async (params?: Record<string, any>): Promise<PaginatedResponse<ActivityLog>> => {
    const response = await api.get<PaginatedResponse<ActivityLog>>('/activity-logs/', { params });
    return response.data;
  },
};

export const dashboardAPI = {
  get: async (): Promise<DashboardData> => {
    const response = await api.get<DashboardData>('/dashboard/');
    return response.data;
  },
};

export const adminAPI = {
  getStats: async (params?: Record<string, string | number>): Promise<any> => {
    const response = await api.get('/admin/stats/', { params });
    return response.data;
  },
};

export type PodcastFormatMode =
  | 'quick_concept'
  | 'detailed_discussion'
  | 'guided_revision'
  | 'misconception_focus';

export interface MultimediaJobResponse {
  id: string;
  job_type: 'video' | 'podcast';
  topic: string;
  lesson?: number | null;
  enrollment?: number | null;
  resource?: number | null;
  status:
    | 'queued'
    | 'planning'
    | 'validating'
    | 'synthesizing_audio'
    | 'rendering'
    | 'final_validation'
    | 'completed'
    | 'failed'
    | 'cancelled';
  execution_backend: string;
  progress_percent: number;
  progress_message: string;
  current_stage: string;
  stages_completed: string[];
  artifact_url?: string | null;
  captions_url?: string | null;
  storyboard_data?: any;
  transcript_data?: any[];
  chapters_data?: any[];
  quality_report?: any;
  duration_seconds?: number | null;
  cancel_requested: boolean;
  error_message: string;
  created_at: string;
  completed_at?: string | null;
}

export const mediaJobsAPI = {
  create: async (data: {
    job_type: 'video' | 'podcast';
    topic: string;
    lesson_id?: string | number;
    enrollment_id?: string | number;
    idempotency_key?: string;
    theme?: 'editorial_warm' | 'academic_midnight' | 'clean_slate';
    target_scenes?: number;
    text?: string;
    instruction?: string;
    person1?: string;
    person2?: string;
    voice1?: string;
    voice2?: string;
    length_mode?: 'concise' | 'standard';
    format_mode?: PodcastFormatMode;
  }): Promise<MultimediaJobResponse> => {
    const response = await api.post<MultimediaJobResponse>('/media/jobs/', data);
    return response.data;
  },
  list: async (params?: { job_type?: 'video' | 'podcast'; lesson_id?: string | number }): Promise<{ jobs: MultimediaJobResponse[] }> => {
    const response = await api.get<{ jobs: MultimediaJobResponse[] }>('/media/jobs/', { params });
    return response.data;
  },
  get: async (jobId: string): Promise<MultimediaJobResponse> => {
    const response = await api.get<MultimediaJobResponse>(`/media/jobs/${jobId}/`);
    return response.data;
  },
  cancel: async (jobId: string): Promise<MultimediaJobResponse> => {
    const response = await api.post<MultimediaJobResponse>(`/media/jobs/${jobId}/cancel/`, {});
    return response.data;
  },
};

export const videoAPI = {
  generate: async (data: { topic: string; lesson_id?: number; idempotency_key?: string }): Promise<any> => {
    const response = await api.post('/videos/generate/', data);
    return response.data;
  },
  getStatus: async (taskId: string): Promise<any> => {
    const response = await api.get(`/videos/status/${taskId}/`);
    return response.data;
  },
};

// ============================================================================
// ASSESSMENT & PERSONALIZED LEARNING API
// ============================================================================

export interface AssessmentQuestion {
  id?: number;
  index?: number;
  question?: string;
  question_text?: string;
  topic?: string;
  options: string[];
  difficulty_hint?: string;
}

export interface InitialAssessmentResponse {
  session_id: string;
  question_count: number;
  question_count_reasoning: string;
  questions: AssessmentQuestion[];
}

export interface SyllabusTopic {
  topic_name: string;
  description?: string;
  short_description?: string;
  detailed_description?: string;
  estimated_duration_minutes?: number;
  order?: number;
}

export interface SyllabusModule {
  module_name: string;
  description?: string;
  module_description?: string;
  order?: number;
  difficulty_level?: string;
  estimated_duration_minutes?: number;
  topics: SyllabusTopic[];
}

export interface MindMapBranch {
  name: string;
  subtopics: string[];
}

export interface MindMapData {
  title: string;
  level: string;
  branches: MindMapBranch[];
}

export interface Syllabus {
  course_name: string;
  knowledge_level?: string;
  catalog_difficulty?: string;
  diagnosed_level?: string;
  difficulty_level: string;
  total_modules: number;
  total_estimated_hours?: number;
  modules: SyllabusModule[];
}

export interface EnrollmentResponse {
  enrollment_id: number;
  assessment_result: {
    knowledge_level: string;
    knowledge_percentage: number;
    raw_answered_percentage?: number;
    weighted_score_percentage?: number;
    diagnosis_confidence?: 'low' | 'moderate' | 'high';
    contradiction_detected?: boolean;
    scoring_method?: string;
    correct_answers: number;
    incorrect_answers: number;
    dont_know_answers: number;
    total_questions: number;
    known_topics: string[];
    weak_topics: string[];
    unknown_topics: string[];
  };
  roadmap: { topics: Array<{ topic_name: string; level: string; description?: string }> };
  syllabus: Syllabus;
  review_status?: string;
  message: string;
}

export interface CachedTopicContentResponse {
  exists: boolean;
  cached?: boolean;
  lesson_id?: number;
  content?: string;
  review_status?: string;
  review_feedback?: string;
  remediation_notes?: RemediationNote[];
  lesson_progress?: {
    status: 'not_started' | 'viewed' | 'quiz_attempted' | 'needs_review' | 'passed' | 'skipped' | 'completed';
    mastery_state: 'not_started' | 'attempted' | 'familiar' | 'mastered';
    is_completed: boolean;
    best_quiz_score?: number | null;
    attempts_count?: number;
    skip_acknowledged?: boolean;
  };
}

export interface TopicContentResponse {
  lesson_id: number;
  content: string;
  review_status?: string;
  review_feedback?: string;
  cached?: boolean;
  lesson_progress?: CachedTopicContentResponse['lesson_progress'];
}

export type DynamicScriptBlockType = 'worked_example' | 'concept_check' | 'hint_step' | 'reflection';

export interface DynamicScriptBlock {
  type: DynamicScriptBlockType;
  prompt: string;
  problem?: string;
  steps?: string[];
  takeaway?: string;
  question?: string;
  options?: string[];
  correct_answer_index?: number;
  explanation?: string;
  challenge?: string;
  hints?: string[];
  solution_summary?: string;
  guiding_questions?: string[];
  rubric_hints?: string;
  payload?: Record<string, any>;
}

export interface DynamicScriptResponse {
  lesson_id: number;
  schema_version: string;
  title: string;
  overview: string;
  blocks: DynamicScriptBlock[];
}

export interface SampleCodeRunResponse {
  status: 'ok' | 'runtime_error' | 'timeout' | 'internal_error';
  stdout: string;
  stderr: string;
  error_message: string;
  runtime_ms: number;
}

export interface InteractiveSampleResponse {
  session_id: string;
  output: string;
  is_running: boolean;
  exit_code: number | null;
}

export interface TopicQuizResponse {
  quiz_session_id?: string | null;
  questions: AssessmentQuestion[];
}

export interface QuizEvaluationResult {
  attempt_id?: number;
  score: string;
  score_percent: number;
  correct_count: number;
  total_questions: number;
  passed?: boolean;
  pass_threshold?: number;
  mastery_state?: 'not_started' | 'attempted' | 'familiar' | 'mastered';
  lesson_status?: 'not_started' | 'viewed' | 'quiz_attempted' | 'needs_review' | 'passed' | 'skipped' | 'completed';
  module_status?: string;
  module_completed?: boolean;
  next_module_unlocked?: boolean;
  overall_progress?: number;
  attempts_count?: number;
  best_quiz_score?: number | null;
  achievements_awarded?: string[];
  weak_areas: string[];
}

export interface TopicEvaluationResponse {
  evaluation: QuizEvaluationResult;
  progress_updated: boolean;
}

export interface RemediationNote {
  sub_topic: string;
  content: string;
}

export interface RemediationResponse {
  remediation_notes: RemediationNote[];
  review_status?: string;
}

export const assessmentAPI = {
  generateInitialAssessment: async (data: {
    course_id: string | number;
    course_name?: string;
  }): Promise<InitialAssessmentResponse> => {
    const response = await api.post<InitialAssessmentResponse>(
      '/assessment/initial/',
      { course_id: Number(data.course_id) },
      { timeout: AI_REQUEST_TIMEOUT_MS }
    );
    return response.data;
  },

  evaluateAssessment: async (data: {
    session_id: string;
    answers: number[];
    study_method: 'real_world' | 'theory_depth' | 'project_based' | 'custom';
    custom_study_method?: string;
    learning_style?: 'mindmap' | 'videos' | 'summary' | 'books' | 'reels';
  }): Promise<EnrollmentResponse> => {
    const response = await api.post<EnrollmentResponse>('/assessment/evaluate/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },

  getTopicContent: async (params: {
    enrollment_id: string | number;
    module_id: string | number;
    topic_name: string;
  }): Promise<CachedTopicContentResponse> => {
    const response = await api.get<CachedTopicContentResponse>('/assessment/topic/content/', {
      params,
    });
    return response.data;
  },

  generateTopicContent: async (data: {
    enrollment_id: string | number;
    module_id: string | number;
    topic_name: string;
    regenerate?: boolean;
  }): Promise<TopicContentResponse> => {
    const response = await api.post<TopicContentResponse>('/assessment/topic/content/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },

  skipTopic: async (data: {
    enrollment_id: string | number;
    lesson_id: string | number;
  }): Promise<{
    lesson_id: number;
    status: string;
    mastery_state: string;
    is_completed: boolean;
    skip_acknowledged: boolean;
  }> => {
    const response = await api.post('/assessment/topic/skip/', data);
    return response.data;
  },

  generateTopicQuiz: async (data: {
    lesson_id: string | number;
    topic_name: string;
  }): Promise<TopicQuizResponse> => {
    const response = await api.post<TopicQuizResponse>('/assessment/topic/quiz/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },

  generateDynamicScript: async (data: {
    enrollment_id: string | number;
    module_id: string | number;
    topic_name: string;
    regenerate?: boolean;
  }): Promise<DynamicScriptResponse> => {
    const response = await api.post<DynamicScriptResponse>('/assessment/topic/dynamic-script/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },

  evaluateTopicQuiz: async (data: {
    enrollment_id: string | number;
    module_id: string | number;
    lesson_id?: string | number;
    quiz_session_id?: string | null;
    question_ids: number[];
    answers: string[];
  }): Promise<TopicEvaluationResponse> => {
    const response = await api.post<TopicEvaluationResponse>('/assessment/topic/evaluate/', data);
    return response.data;
  },

  getQuizAttempts: async (enrollmentId: string | number): Promise<any[]> => {
    const response = await api.get('/quiz-attempts/by_enrollment/', {
      params: { enrollment_id: enrollmentId },
    });
    return response.data;
  },

  generateTopicMindMap: async (data: {
    lesson_id: string | number;
    topic_name: string;
  }): Promise<MindMapData> => {
    const response = await api.post<MindMapData>('/assessment/topic/mindmap/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },

  generateRemediationContent: async (data: {
    enrollment_id: string | number;
    lesson_id: string | number;
    topic_name: string;
    weak_areas: string[];
  }): Promise<RemediationResponse> => {
    const response = await api.post<RemediationResponse>('/assessment/topic/remediation/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },

  getSyllabus: async (enrollmentId: string | number): Promise<{
    enrollment_id: number;
    course_name: string;
    syllabus: Syllabus;
    generated_by_model: string;
    review_status?: string;
    prompt_version?: string;
    total_modules: number;
    total_topics: number;
    created_at: string;
  }> => {
    const response = await api.get(`/assessment/syllabus/${enrollmentId}/`);
    return response.data;
  },
};

// ============================================================================
// CODING LAB API
// ============================================================================

export const codingAPI = {
  generateProblem: async (data: {
    enrollment_id: string | number;
    module_id: string | number;
    topic_name: string;
    regenerate?: boolean;
  }): Promise<CodingProblem> => {
    const response = await api.post<CodingProblem>('/coding/problems/generate/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },
  getProblem: async (problemId: string | number): Promise<CodingProblem> => {
    const response = await api.get<CodingProblem>(`/coding/problems/${problemId}/`);
    return response.data;
  },
  submitCode: async (data: {
    enrollment_id: string | number;
    problem_id: string | number;
    source_code: string;
    language?: 'python';
  }): Promise<{ submission: CodeSubmission; task: CodeExecutionTask }> => {
    const response = await api.post('/coding/submissions/', { ...data, language: data.language || 'python' });
    return response.data;
  },
  getTaskStatus: async (taskId: string): Promise<CodeExecutionTask> => {
    const response = await api.get<CodeExecutionTask>(`/coding/tasks/${taskId}/`);
    return response.data;
  },
  getSubmissionResult: async (submissionId: string): Promise<CodeSubmission> => {
    const response = await api.get<CodeSubmission>(`/coding/submissions/${submissionId}/result/`);
    return response.data;
  },
  getSubmissionHistory: async (problemId: string | number): Promise<{ submissions: CodeSubmission[] }> => {
    const response = await api.get<{ submissions: CodeSubmission[] }>(`/coding/problems/${problemId}/submissions/`);
    return response.data;
  },
  generateSampleCode: async (data: {
    enrollment_id: string | number;
    module_id: string | number;
    topic_name: string;
    regenerate?: boolean;
  }): Promise<Resource> => {
    const response = await api.post<Resource>('/coding/samples/generate/', data, {
      timeout: AI_REQUEST_TIMEOUT_MS,
    });
    return response.data;
  },
  runSampleCode: async (data: { source_code: string; raw_input?: string }): Promise<SampleCodeRunResponse> => {
    const response = await api.post<SampleCodeRunResponse>('/coding/samples/run/', data);
    return response.data;
  },
  startInteractiveSampleCode: async (data: { source_code: string }): Promise<InteractiveSampleResponse> => {
    const response = await api.post<InteractiveSampleResponse>('/coding/samples/interactive/start/', data);
    return response.data;
  },
  sendInteractiveSampleInput: async (data: { session_id: string; user_input?: string }): Promise<InteractiveSampleResponse> => {
    const response = await api.post<InteractiveSampleResponse>('/coding/samples/interactive/input/', data);
    return response.data;
  },
  stopInteractiveSampleCode: async (data: { session_id: string }): Promise<InteractiveSampleResponse> => {
    const response = await api.post<InteractiveSampleResponse>('/coding/samples/interactive/stop/', data);
    return response.data;
  },
};

// ============================================================================
// PODCAST API
// ============================================================================

export const podcastAPI = {
  generatePersonaOptions: async (text: string, lessonId?: number): Promise<{
    options: Array<{ person1: string; person2: string }>;
  }> => {
    const response = await api.post('/podcast/personas/', { text, lesson_id: lessonId }, { timeout: AI_REQUEST_TIMEOUT_MS });
    return response.data;
  },
  generateScenarioOptions: async (
    text: string,
    personas?: { person1: string; person2: string },
    lessonId?: number
  ): Promise<{ options: string[] }> => {
    const response = await api.post('/podcast/scenarios/', { text, personas, lesson_id: lessonId }, { timeout: AI_REQUEST_TIMEOUT_MS });
    return response.data;
  },
  generatePodcast: async (data: {
    text?: string;
    instruction?: string;
    person1?: string;
    person2?: string;
    voice1?: string;
    voice2?: string;
    length_mode?: 'concise' | 'standard';
    format_mode?: PodcastFormatMode;
    lesson_id?: string | number;
    topic_name?: string;
    enrollment_id?: string | number;
  }): Promise<{
    resource_id?: number | null;
    audio_url: string;
    episode_title?: string;
    summary?: string;
    key_takeaways?: string[];
    chapters?: Array<{ title: string; start_seconds: number; end_seconds?: number }>;
    transcript?: Array<{ index?: number; speaker: string; voice?: string; chapter_title?: string; text: string; start_seconds: number; end_seconds: number }>;
    person1?: string;
    person2?: string;
    voice1?: string;
    voice2?: string;
    word_count?: number;
    turn_count?: number;
    duration_seconds?: number;
    review_status?: string;
    tts_model?: string;
    message: string;
  }> => {
    const response = await api.post('/podcast/generate/', data, { timeout: AI_REQUEST_TIMEOUT_MS });
    return response.data;
  },
};

// ============================================================================
// GROUNDED RAG CHATBOT API
// ============================================================================

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  id?: number;
  topic_name?: string;
  tutor_mode?: 'explain' | 'socratic';
  rewritten_query?: string;
  citations?: Citation[];
  created_at?: string;
}

export interface ChatResponse {
  response: string;
  citations: Citation[];
  grounded_in_material: boolean;
  tutor_mode?: 'explain' | 'socratic';
  difficulty_applied?: string;
  rewritten_query?: string;
  model?: string;
  prompt_version?: string;
}

export interface ChatHistoryResponse {
  messages: ChatMessage[];
}

export const chatAPI = {
  sendMessage: async (data: {
    message: string;
    enrollment_id: string | number;
    lesson_id?: string | number;
    topic_name?: string;
    scope?: 'course' | 'lesson';
    tutor_mode?: 'explain' | 'socratic';
    difficulty_override?: 'auto' | 'beginner' | 'intermediate' | 'advanced';
  }): Promise<ChatResponse> => {
    const response = await api.post<ChatResponse>('/chat/', data, { timeout: AI_REQUEST_TIMEOUT_MS });
    return response.data;
  },
  getChatHistory: async (enrollmentId: string | number, topicName?: string): Promise<ChatHistoryResponse> => {
    const response = await api.get<ChatHistoryResponse>('/chat/history/', {
      params: { enrollment_id: enrollmentId, ...(topicName ? { topic_name: topicName } : {}) },
    });
    return response.data;
  },
  clearChatHistory: async (enrollmentId: string | number): Promise<{ message: string; deleted_count: number }> => {
    const response = await api.delete('/chat/clear/', { params: { enrollment_id: enrollmentId } });
    return response.data;
  },
};

export type {
  User, LearningProfile, Course, Module, Lesson, Resource, Enrollment,
  Question, QuizAttempt, ModuleProgress, LearningRoadmap, DashboardData,
  PaginatedResponse, CodingProblem, CodeSubmission, CodeExecutionTask, Citation,
};

export default api;
