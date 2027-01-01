import { createSlice, createAsyncThunk, PayloadAction } from '@reduxjs/toolkit';
import {
  assessmentAPI,
  mediaJobsAPI,
  MultimediaJobResponse,
  resourceAPI,
  enrollmentAPI,
  progressAPI,
  Syllabus,
  AssessmentQuestion,
  Resource,
  MindMapData,
  DynamicScriptResponse,
  DynamicScriptBlock,
} from '../../services/api';

// ─── Types ───────────────────────────────────────────────────────────────────

interface TopicKey {
  moduleIndex: number;
  topicIndex: number;
}

function topicId(enrollmentId: string | number | null, moduleIndex: number, topicIndex: number): string {
  return `${enrollmentId}-${moduleIndex}-${topicIndex}`;
}

interface GeneratedContent {
  lessonId: string | number;
  content: string;
  reviewStatus?: string;
  reviewFeedback?: string;
  generatedAt: string;
}

interface GeneratedQuiz {
  quizSessionId?: string | null;
  questions: AssessmentQuestion[];
  generatedAt: string;
}

interface GeneratedDynamicScript {
  lessonId: string | number;
  schemaVersion: string;
  title: string;
  overview: string;
  blocks: DynamicScriptBlock[];
  generatedAt: string;
}

interface QuizResult {
  score: string;
  scorePercent: number;
  correctCount: number;
  totalQuestions: number;
  passed?: boolean;
  passThreshold?: number;
  masteryState?: string;
  lessonStatus?: string;
  attemptsCount?: number;
  bestQuizScore?: number | null;
  weakAreas: string[];
}

export interface TopicProgressMeta {
  status: 'not_started' | 'viewed' | 'quiz_attempted' | 'needs_review' | 'passed' | 'skipped' | 'completed';
  masteryState: 'not_started' | 'attempted' | 'familiar' | 'mastered';
  isCompleted: boolean;
  bestQuizScore?: number | null;
  attemptsCount?: number;
  skipAcknowledged?: boolean;
}

interface VideoTask {
  taskId: string;
  status: 'queued' | 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled';
  progressPercent?: number;
  progressMessage?: string;
  currentStage?: string;
  videoUrl?: string;
  error?: string;
}

function mapJobStatus(status: MultimediaJobResponse['status']): VideoTask['status'] {
  if (status === 'queued') return 'queued';
  if (status === 'completed') return 'completed';
  if (status === 'failed') return 'failed';
  if (status === 'cancelled') return 'cancelled';
  return 'processing';
}

interface RemediationItem {
  sub_topic: string;
  content: string;
  generatedAt: string;
}

export type ActiveResourceViewType = 'text' | 'video' | 'audio' | 'notes' | 'create-note' | 'dynamic-script' | 'code';

export interface ActiveResourceView {
  type: ActiveResourceViewType;
  resourceId?: string | number;
}

export interface SyllabusState {
  enrollmentId: string | number | null;
  courseName: string;
  syllabus: Syllabus | null;
  generatedByModel: string;
  loading: boolean;
  error: string | null;

  mindMapData: MindMapData | null;
  mindMapLoading: boolean;

  topicMindMapData: Record<string, MindMapData>;
  topicMindMapLoading: Record<string, boolean>;

  // Per-topic state keyed by "enrollmentId-moduleIndex-topicIndex"
  topicCompletion: Record<string, boolean>;
  topicMeta: Record<string, TopicProgressMeta>;
  generatedContent: Record<string, GeneratedContent>;
  generatedQuizzes: Record<string, GeneratedQuiz>;
  generatedDynamicScripts: Record<string, GeneratedDynamicScript>;
  quizResults: Record<string, QuizResult>;
  videoTasks: Record<string, VideoTask>;
  resources: Record<string, Resource[]>; // lessonId -> resources
  remediationContent: Record<string, RemediationItem[]>; // topicKey -> remediation notes
  activeResourceView: Record<string, ActiveResourceView>; // topicKey -> which resource is shown

  // Loading state per operation
  contentLoading: Record<string, boolean>;
  cacheHydrating: Record<string, boolean>;
  contentErrors: Record<string, string>;
  quizLoading: Record<string, boolean>;
  quizErrors: Record<string, string>;
  dynamicScriptLoading: Record<string, boolean>;
  dynamicScriptErrors: Record<string, string>;
  quizEvaluating: Record<string, boolean>;
  videoLoading: Record<string, boolean>;
  videoErrors: Record<string, string>;
  resourcesLoading: Record<string, boolean>; // lessonId -> loading
  remediationLoading: Record<string, boolean>;
}

const initialState: SyllabusState = {
  enrollmentId: null,
  courseName: '',
  syllabus: null,
  generatedByModel: '',
  loading: false,
  error: null,
  mindMapData: null,
  mindMapLoading: false,
  topicMindMapData: {},
  topicMindMapLoading: {},
  topicCompletion: {},
  topicMeta: {},
  generatedContent: {},
  generatedQuizzes: {},
  generatedDynamicScripts: {},
  quizResults: {},
  videoTasks: {},
  resources: {},
  remediationContent: {},
  activeResourceView: {},
  contentLoading: {},
  cacheHydrating: {},
  contentErrors: {},
  quizLoading: {},
  quizErrors: {},
  dynamicScriptLoading: {},
  dynamicScriptErrors: {},
  quizEvaluating: {},
  videoLoading: {},
  videoErrors: {},
  resourcesLoading: {},
  remediationLoading: {},
};

// ─── Async Thunks ────────────────────────────────────────────────────────────

export const fetchSyllabus = createAsyncThunk(
  'syllabus/fetchSyllabus',
  async (enrollmentId: string | number, { rejectWithValue }) => {
    try {
      const response = await assessmentAPI.getSyllabus(enrollmentId);
      return response;
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to fetch syllabus'
      );
    }
  }
);

export const generateCourseMindMap = createAsyncThunk(
  'syllabus/generateCourseMindMap',
  async (enrollmentId: string | number, { rejectWithValue }) => {
    try {
      const response = await enrollmentAPI.generateMindMap(enrollmentId);
      return response;
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to generate mind map'
      );
    }
  }
);

export const generateTopicMindMap = createAsyncThunk(
  'syllabus/generateTopicMindMap',
  async (
    data: {
      lessonId: string | number;
      topicName: string;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.generateTopicMindMap({
        lesson_id: data.lessonId,
        topic_name: data.topicName,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to generate topic mind map'
      );
    }
  }
);

export const fetchCachedTopicContent = createAsyncThunk(
  'syllabus/fetchCachedTopicContent',
  async (
    data: {
      enrollmentId: string | number;
      moduleId: string | number;
      topicName: string;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.getTopicContent({
        enrollment_id: data.enrollmentId,
        module_id: data.moduleId,
        topic_name: data.topicName,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to check cached content'
      );
    }
  }
);

export const skipTopicAhead = createAsyncThunk(
  'syllabus/skipTopicAhead',
  async (
    data: {
      enrollmentId: string | number;
      lessonId: string | number;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.skipTopic({
        enrollment_id: data.enrollmentId,
        lesson_id: data.lessonId,
      });
      return {
        ...response,
        enrollmentId: data.enrollmentId,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to skip topic'
      );
    }
  }
);

export const generateTopicContent = createAsyncThunk(
  'syllabus/generateTopicContent',
  async (
    data: {
      enrollmentId: string | number;
      moduleId: string | number;
      topicName: string;
      moduleIndex: number;
      topicIndex: number;
      regenerate?: boolean;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.generateTopicContent({
        enrollment_id: data.enrollmentId,
        module_id: data.moduleId,
        topic_name: data.topicName,
        regenerate: data.regenerate,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to generate content'
      );
    }
  }
);

export const generateTopicQuiz = createAsyncThunk(
  'syllabus/generateTopicQuiz',
  async (
    data: {
      lessonId: string | number;
      topicName: string;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.generateTopicQuiz({
        lesson_id: data.lessonId,
        topic_name: data.topicName,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to generate quiz'
      );
    }
  }
);

export const generateDynamicScript = createAsyncThunk(
  'syllabus/generateDynamicScript',
  async (
    data: {
      enrollmentId: string | number;
      moduleId: string | number;
      topicName: string;
      moduleIndex: number;
      topicIndex: number;
      regenerate?: boolean;
    },
    { rejectWithValue }
  ) => {
    try {
      const response: DynamicScriptResponse = await assessmentAPI.generateDynamicScript({
        enrollment_id: data.enrollmentId,
        module_id: data.moduleId,
        topic_name: data.topicName,
        regenerate: data.regenerate,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to generate dynamic script'
      );
    }
  }
);

export const evaluateTopicQuiz = createAsyncThunk(
  'syllabus/evaluateTopicQuiz',
  async (
    data: {
      enrollmentId: string | number;
      moduleId: string | number;
      lessonId?: string | number;
      quizSessionId?: string | null;
      questionIds: Array<string | number>;
      answers: string[];
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.evaluateTopicQuiz({
        enrollment_id: data.enrollmentId,
        module_id: data.moduleId,
        lesson_id: data.lessonId,
        quiz_session_id: data.quizSessionId ?? undefined,
        question_ids: data.questionIds as number[],
        answers: data.answers,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to evaluate quiz'
      );
    }
  }
);

export const generateVideo = createAsyncThunk(
  'syllabus/generateVideo',
  async (
    data: {
      topicName: string;
      lessonId?: string | number;
      enrollmentId?: string | number;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const job = await mediaJobsAPI.create({
        job_type: 'video',
        topic: data.topicName,
        lesson_id: data.lessonId,
        enrollment_id: data.enrollmentId,
      });
      return {
        job,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to start video generation'
      );
    }
  }
);

export const pollVideoStatus = createAsyncThunk(
  'syllabus/pollVideoStatus',
  async (
    data: {
      taskId: string;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const job = await mediaJobsAPI.get(data.taskId);
      return {
        job,
        taskId: data.taskId,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.detail || error.response?.data?.error || 'Failed to check video status'
      );
    }
  }
);

export const cancelVideoJob = createAsyncThunk(
  'syllabus/cancelVideoJob',
  async (
    data: {
      taskId: string;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const job = await mediaJobsAPI.cancel(data.taskId);
      return {
        job,
        taskId: data.taskId,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.detail || error.response?.data?.error || 'Failed to cancel video job'
      );
    }
  }
);

export const fetchResources = createAsyncThunk(
  'syllabus/fetchResources',
  async (lessonId: string | number, { rejectWithValue }) => {
    try {
      const resources = await resourceAPI.listByLesson(lessonId);
      return { lessonId, resources };
    } catch (error: any) {
      console.error('❌ Failed to fetch resources:', error);
      return rejectWithValue(
        error.response?.data?.error || 'Failed to fetch resources'
      );
    }
  }
);

export const generateRemediationContent = createAsyncThunk(
  'syllabus/generateRemediationContent',
  async (
    data: {
      enrollmentId: string | number;
      lessonId: string | number;
      topicName: string;
      weakAreas: string[];
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const response = await assessmentAPI.generateRemediationContent({
        enrollment_id: data.enrollmentId,
        lesson_id: data.lessonId,
        topic_name: data.topicName,
        weak_areas: data.weakAreas,
      });
      return {
        ...response,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to generate remediation content'
      );
    }
  }
);

export const createNote = createAsyncThunk(
  'syllabus/createNote',
  async (
    data: {
      lessonId: string | number;
      title: string;
      content: string;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      const resource = await resourceAPI.createNote({
        lesson: data.lessonId,
        title: data.title,
        content_text: data.content,
      });
      return {
        resource,
        lessonId: data.lessonId,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to create note'
      );
    }
  }
);

export const fetchLessonProgress = createAsyncThunk(
  'syllabus/fetchLessonProgress',
  async (enrollmentId: string | number, { rejectWithValue }) => {
    try {
      const progress = await progressAPI.getLessonProgressByEnrollment(enrollmentId);
      return { enrollmentId, progress };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to fetch lesson progress'
      );
    }
  }
);

export const saveLessonCompletion = createAsyncThunk(
  'syllabus/saveLessonCompletion',
  async (
    data: {
      enrollmentId: string | number;
      lessonId: string | number;
      isCompleted: boolean;
      moduleIndex: number;
      topicIndex: number;
    },
    { rejectWithValue }
  ) => {
    try {
      await progressAPI.markLessonComplete({
        enrollment_id: data.enrollmentId,
        lesson_id: data.lessonId,
        is_completed: data.isCompleted,
      });
      return {
        enrollmentId: data.enrollmentId,
        moduleIndex: data.moduleIndex,
        topicIndex: data.topicIndex,
        isCompleted: data.isCompleted,
      };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to save lesson completion'
      );
    }
  }
);

export const fetchQuizAttempts = createAsyncThunk(
  'syllabus/fetchQuizAttempts',
  async (enrollmentId: string | number, { rejectWithValue }) => {
    try {
      const attempts = await assessmentAPI.getQuizAttempts(enrollmentId);
      return { enrollmentId, attempts };
    } catch (error: any) {
      return rejectWithValue(
        error.response?.data?.error || 'Failed to fetch quiz attempts'
      );
    }
  }
);

// ─── Slice ───────────────────────────────────────────────────────────────────

const syllabusSlice = createSlice({
  name: 'syllabus',
  initialState,
  reducers: {
    clearSyllabus: () => initialState,
    toggleTopicCompletion: (state, action: PayloadAction<TopicKey>) => {
      const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
      state.topicCompletion[key] = !state.topicCompletion[key];
    },
    markTopicComplete: (state, action: PayloadAction<TopicKey>) => {
      const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
      state.topicCompletion[key] = true;
    },
    setSyllabusFromEvaluation: (
      state,
      action: PayloadAction<{
        enrollmentId: string | number;
        courseName: string;
        syllabus: Syllabus;
      }>
    ) => {
      state.enrollmentId = action.payload.enrollmentId;
      state.courseName = action.payload.courseName;
      state.syllabus = action.payload.syllabus;
    },
    setActiveResourceView: (
      state,
      action: PayloadAction<{
        moduleIndex: number;
        topicIndex: number;
        view: ActiveResourceView | null;
      }>
    ) => {
      const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
      if (action.payload.view) {
        state.activeResourceView[key] = action.payload.view;
      } else {
        delete state.activeResourceView[key];
      }
    },
  },
  extraReducers: (builder) => {
    // fetchSyllabus
    builder
      .addCase(fetchSyllabus.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(fetchSyllabus.fulfilled, (state, action) => {
        state.loading = false;
        state.enrollmentId = action.payload.enrollment_id;
        state.courseName = action.payload.course_name;
        state.syllabus = action.payload.syllabus;
        state.generatedByModel = action.payload.generated_by_model;
      })
      .addCase(fetchSyllabus.rejected, (state, action) => {
        state.loading = false;
        state.error = action.payload as string;
      });

    // fetchCachedTopicContent (read-only hydration — 0 LLM calls)
    builder
      .addCase(fetchCachedTopicContent.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.cacheHydrating[key] = true;
      })
      .addCase(fetchCachedTopicContent.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        state.cacheHydrating[key] = false;
        if (action.payload.exists && action.payload.lesson_id && action.payload.content) {
          state.generatedContent[key] = {
            lessonId: action.payload.lesson_id,
            content: action.payload.content,
            reviewStatus: action.payload.review_status,
            reviewFeedback: action.payload.review_feedback,
            generatedAt: new Date().toISOString(),
          };
          if (Array.isArray(action.payload.remediation_notes) && action.payload.remediation_notes.length > 0) {
            state.remediationContent[key] = action.payload.remediation_notes.map((n: any) => ({
              sub_topic: n.sub_topic,
              content: n.content,
              generatedAt: new Date().toISOString(),
            }));
          }
          if (action.payload.lesson_progress) {
            const lp = action.payload.lesson_progress;
            state.topicCompletion[key] = !!lp.is_completed && lp.mastery_state === 'mastered';
            state.topicMeta[key] = {
              status: lp.status,
              masteryState: lp.mastery_state,
              isCompleted: !!lp.is_completed,
              bestQuizScore: lp.best_quiz_score,
              attemptsCount: lp.attempts_count,
              skipAcknowledged: lp.skip_acknowledged,
            };
          }
        }
      })
      .addCase(fetchCachedTopicContent.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.cacheHydrating[key] = false;
      });

    // skipTopicAhead (clearly separated from mastery!)
    builder.addCase(skipTopicAhead.fulfilled, (state, action) => {
      const key = topicId(action.payload.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
      state.topicCompletion[key] = false;
      state.topicMeta[key] = {
        status: 'skipped',
        masteryState: (action.payload.mastery_state as TopicProgressMeta['masteryState']) || 'not_started',
        isCompleted: false,
        skipAcknowledged: true,
        bestQuizScore: state.topicMeta[key]?.bestQuizScore ?? null,
        attemptsCount: state.topicMeta[key]?.attemptsCount ?? 0,
      };
    });

    // generateTopicContent
    builder
      .addCase(generateTopicContent.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.contentLoading[key] = true;
        delete state.contentErrors[key];
      })
      .addCase(generateTopicContent.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        state.contentLoading[key] = false;
        state.generatedContent[key] = {
          lessonId: action.payload.lesson_id,
          content: action.payload.content,
          reviewStatus: action.payload.review_status,
          reviewFeedback: action.payload.review_feedback,
          generatedAt: new Date().toISOString(),
        };
        if (action.payload.lesson_progress) {
          const lp = action.payload.lesson_progress;
          state.topicCompletion[key] = !!lp.is_completed && lp.mastery_state === 'mastered';
          state.topicMeta[key] = {
            status: lp.status,
            masteryState: lp.mastery_state,
            isCompleted: !!lp.is_completed,
            bestQuizScore: lp.best_quiz_score,
            attemptsCount: lp.attempts_count,
            skipAcknowledged: lp.skip_acknowledged,
          };
        }
      })
      .addCase(generateTopicContent.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.contentLoading[key] = false;
        state.contentErrors[key] = action.payload as string;
      });

    // generateTopicQuiz
    builder
      .addCase(generateTopicQuiz.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.quizLoading[key] = true;
        delete state.quizErrors[key];
      })
      .addCase(generateTopicQuiz.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        state.quizLoading[key] = false;
        state.generatedQuizzes[key] = {
          quizSessionId: action.payload.quiz_session_id ?? null,
          questions: action.payload.questions,
          generatedAt: new Date().toISOString(),
        };
      })
      .addCase(generateTopicQuiz.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.quizLoading[key] = false;
        state.quizErrors[key] = (action.payload as string) || 'Failed to generate quiz';
      });

    // generateDynamicScript
    builder
      .addCase(generateDynamicScript.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.dynamicScriptLoading[key] = true;
        delete state.dynamicScriptErrors[key];
      })
      .addCase(generateDynamicScript.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        state.dynamicScriptLoading[key] = false;
        state.generatedDynamicScripts[key] = {
          lessonId: action.payload.lesson_id,
          schemaVersion: action.payload.schema_version,
          title: action.payload.title,
          overview: action.payload.overview,
          blocks: action.payload.blocks,
          generatedAt: new Date().toISOString(),
        };
      })
      .addCase(generateDynamicScript.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.dynamicScriptLoading[key] = false;
        state.dynamicScriptErrors[key] = action.payload as string;
      });

    // evaluateTopicQuiz
    builder
      .addCase(evaluateTopicQuiz.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.quizEvaluating[key] = true;
        delete state.quizErrors[key];
      })
      .addCase(evaluateTopicQuiz.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        const ev = action.payload.evaluation;
        const passed = typeof ev.passed === 'boolean' ? ev.passed : ev.score_percent >= (ev.pass_threshold ?? 80);
        state.quizEvaluating[key] = false;
        // Single-use QuizSession is consumed on evaluation; retries must fetch a fresh quiz session.
        if (state.generatedQuizzes[key]) {
          state.generatedQuizzes[key].quizSessionId = null;
        }
        state.quizResults[key] = {
          score: ev.score,
          scorePercent: ev.score_percent,
          correctCount: ev.correct_count,
          totalQuestions: ev.total_questions,
          passed,
          passThreshold: ev.pass_threshold ?? 80,
          masteryState: ev.mastery_state,
          lessonStatus: ev.lesson_status,
          attemptsCount: ev.attempts_count,
          bestQuizScore: ev.best_quiz_score,
          weakAreas: ev.weak_areas,
        };
        // PQA-01: ONLY set topicCompletion=true when quiz actually passes the mastery threshold!
        state.topicCompletion[key] = !!passed;
        state.topicMeta[key] = {
          status: (ev.lesson_status as TopicProgressMeta['status']) || (passed ? 'completed' : 'needs_review'),
          masteryState: (ev.mastery_state as TopicProgressMeta['masteryState']) || (passed ? 'mastered' : 'attempted'),
          isCompleted: !!passed,
          bestQuizScore: ev.best_quiz_score ?? ev.score_percent,
          attemptsCount: ev.attempts_count ?? ((state.topicMeta[key]?.attemptsCount ?? 0) + 1),
          skipAcknowledged: false,
        };
      })
      .addCase(evaluateTopicQuiz.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.quizEvaluating[key] = false;
        state.quizErrors[key] = (action.payload as string) || 'Failed to evaluate quiz';
      });

    // generateVideo (unified MultimediaJob API)
    builder
      .addCase(generateVideo.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.videoLoading[key] = true;
        delete state.videoErrors[key];
      })
      .addCase(generateVideo.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        const job = action.payload.job;
        state.videoLoading[key] = false;
        state.videoTasks[key] = {
          taskId: job.id,
          status: mapJobStatus(job.status),
          progressPercent: job.progress_percent,
          progressMessage: job.progress_message,
          currentStage: job.current_stage,
          videoUrl: job.artifact_url || undefined,
          error: job.error_message || undefined,
        };
      })
      .addCase(generateVideo.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.videoLoading[key] = false;
        state.videoErrors[key] = (action.payload as string) || 'Failed to start video generation';
      });

    // pollVideoStatus
    builder
      .addCase(pollVideoStatus.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        const job = action.payload.job;
        state.videoTasks[key] = {
          taskId: job.id,
          status: mapJobStatus(job.status),
          progressPercent: job.progress_percent,
          progressMessage: job.progress_message,
          currentStage: job.current_stage,
          videoUrl: job.artifact_url || undefined,
          error: job.status === 'failed' ? (job.error_message || 'Video generation failed') : undefined,
        };
      })
      .addCase(pollVideoStatus.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.videoErrors[key] = (action.payload as string) || 'Failed to check video status';
      });

    // cancelVideoJob
    builder.addCase(cancelVideoJob.fulfilled, (state, action) => {
      const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
      const job = action.payload.job;
      state.videoTasks[key] = {
        taskId: job.id,
        status: mapJobStatus(job.status),
        progressPercent: job.progress_percent,
        progressMessage: job.progress_message || 'Cancelled by user.',
        currentStage: job.current_stage,
      };
    });

    // fetchResources
    builder
      .addCase(fetchResources.pending, (state, action) => {
        state.resourcesLoading[action.meta.arg] = true;
      })
      .addCase(fetchResources.fulfilled, (state, action) => {
        state.resourcesLoading[action.payload.lessonId] = false;
        state.resources[action.payload.lessonId] = action.payload.resources;
      })
      .addCase(fetchResources.rejected, (state, action) => {
        state.resourcesLoading[action.meta.arg] = false;
      });

    // generateRemediationContent
    builder
      .addCase(generateRemediationContent.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.remediationLoading[key] = true;
      })
      .addCase(generateRemediationContent.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        state.remediationLoading[key] = false;
        const notes = action.payload.remediation_notes.map((note: any) => ({
          sub_topic: note.sub_topic,
          content: note.content,
          generatedAt: new Date().toISOString(),
        }));
        // Append to existing remediation notes (don't overwrite)
        const existing = state.remediationContent[key] || [];
        state.remediationContent[key] = [...existing, ...notes];
      })
      .addCase(generateRemediationContent.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.remediationLoading[key] = false;
      });

    // createNote — add the new resource into the resources array for the lesson
    builder
      .addCase(createNote.fulfilled, (state, action) => {
        const { resource, lessonId } = action.payload;
        const existing = state.resources[lessonId] || [];
        state.resources[lessonId] = [...existing, resource];
      });

    // fetchLessonProgress — load completion status from backend
    builder
      .addCase(fetchLessonProgress.fulfilled, (state, action) => {
        const { enrollmentId, progress } = action.payload;
        // progress is an array of { enrollment, lesson, is_completed, lesson_title, module_id }
        progress.forEach((item: any) => {
          // We need to find the module and topic indices from the lesson
          // For now, we'll store by lesson ID and reconstruct the key when needed
          if (!state.syllabus) return;
          
          state.syllabus.modules.forEach((module, mIdx) => {
            module.topics.forEach((topic, tIdx) => {
              if (topic.topic_name === item.lesson_title) {
                const key = topicId(enrollmentId, mIdx, tIdx);
                const mastered =
                  !!item.is_completed &&
                  (!item.mastery_state || item.mastery_state === 'mastered');
                state.topicCompletion[key] = mastered;
                state.topicMeta[key] = {
                  status: item.status || (mastered ? 'completed' : 'not_started'),
                  masteryState: item.mastery_state || (mastered ? 'mastered' : 'not_started'),
                  isCompleted: !!item.is_completed,
                  bestQuizScore: item.best_quiz_score != null ? Number(item.best_quiz_score) : null,
                  attemptsCount: item.attempts_count ?? 0,
                  skipAcknowledged: !!item.skip_acknowledged,
                };
              }
            });
          });
        });
      });

    // saveLessonCompletion — update local state after saving to backend
    builder
      .addCase(saveLessonCompletion.fulfilled, (state, action) => {
        const { enrollmentId, moduleIndex, topicIndex, isCompleted } = action.payload;
        const key = topicId(enrollmentId, moduleIndex, topicIndex);
        state.topicCompletion[key] = isCompleted;
      });

    // fetchQuizAttempts — populate quiz results from database
    builder
      .addCase(fetchQuizAttempts.fulfilled, (state, action) => {
        const { attempts } = action.payload;
        
        // attempts is an array of { id, enrollment, module, lesson, score_percent, ... }
        // We need to map lesson.id to moduleIndex/topicIndex using generatedContent
        attempts.forEach((attempt: any) => {
          if (!attempt.lesson?.id || !state.syllabus) return;
          
          // Find the topic by matching lesson ID in generatedContent
          Object.entries(state.generatedContent).forEach(([topicKey, content]) => {
            if (content.lessonId === attempt.lesson.id) {
              // This is the correct topic for this quiz attempt
              state.quizResults[topicKey] = {
                score: `${attempt.correct_answers}/${attempt.total_questions}`,
                scorePercent: parseFloat(attempt.score_percent),
                correctCount: attempt.correct_answers,
                totalQuestions: attempt.total_questions,
                weakAreas: attempt.weak_areas || [],
              };
            }
          });
        });
      });

    // generateCourseMindMap
    builder
      .addCase(generateCourseMindMap.pending, (state) => {
        state.mindMapLoading = true;
      })
      .addCase(generateCourseMindMap.fulfilled, (state, action) => {
        state.mindMapLoading = false;
        state.mindMapData = action.payload;
      })
      .addCase(generateCourseMindMap.rejected, (state, action) => {
        state.mindMapLoading = false;
        state.error = action.payload as string;
      });

    // generateTopicMindMap
    builder
      .addCase(generateTopicMindMap.pending, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.topicMindMapLoading[key] = true;
      })
      .addCase(generateTopicMindMap.fulfilled, (state, action) => {
        const key = topicId(state.enrollmentId, action.payload.moduleIndex, action.payload.topicIndex);
        state.topicMindMapLoading[key] = false;
        state.topicMindMapData[key] = action.payload;
      })
      .addCase(generateTopicMindMap.rejected, (state, action) => {
        const key = topicId(state.enrollmentId, action.meta.arg.moduleIndex, action.meta.arg.topicIndex);
        state.topicMindMapLoading[key] = false;
      });
  },
});

export const {
  clearSyllabus,
  toggleTopicCompletion,
  markTopicComplete,
  setSyllabusFromEvaluation,
  setActiveResourceView,
} = syllabusSlice.actions;

// ─── Selectors ───────────────────────────────────────────────────────────────

export const selectTopicContent = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.generatedContent[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export const selectTopicQuiz = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.generatedQuizzes[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export const selectDynamicScript = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.generatedDynamicScripts[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;

export const selectDynamicScriptLoading = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => !!state.syllabus.dynamicScriptLoading[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export const selectDynamicScriptError = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.dynamicScriptErrors[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;

export const selectQuizResult = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.quizResults[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export const selectVideoTask = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.videoTasks[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

const EMPTY_RESOURCES: Resource[] = [];
const EMPTY_REMEDIATION: RemediationItem[] = [];

export const selectResources = (
  state: { syllabus: SyllabusState },
  lessonId: string | number
) => state.syllabus.resources[lessonId] ?? EMPTY_RESOURCES;

export const selectIsTopicComplete = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => !!state.syllabus.topicCompletion[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export const selectRemediationContent = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.remediationContent[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] ?? EMPTY_REMEDIATION;

export const selectTopicContentError = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.contentErrors[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export const selectQuizError = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.quizErrors[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;

export const selectVideoError = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => state.syllabus.videoErrors[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;

export const selectRemediationLoading = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
) => !!state.syllabus.remediationLoading[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

/**
 * A module is unlocked if:
 *  - It is module 0 (always unlocked), OR
 *  - ALL topics in the previous module are mastered (`topicCompletion[key] === true`)
 *    (skipped topics are NOT treated as mastered and never unlock mastery-gated modules).
 */
export const selectIsModuleUnlocked = (
  state: { syllabus: SyllabusState },
  moduleIndex: number
): boolean => {
  if (moduleIndex === 0) return true;

  const { syllabus, topicCompletion, enrollmentId } = state.syllabus;
  if (!syllabus) return false;

  const prevModule = syllabus.modules[moduleIndex - 1];
  if (!prevModule) return false;

  for (let t = 0; t < prevModule.topics.length; t++) {
    const key = topicId(enrollmentId, moduleIndex - 1, t);
    if (!topicCompletion[key]) return false;
  }

  return true;
};

export const selectTopicMeta = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
): TopicProgressMeta | null =>
  state.syllabus.topicMeta[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;

/**
 * Returns the best (highest) quiz score percent for the given module,
 * looking at all topic-level quizResults within that module.
 * Returns undefined if no quiz has been taken yet.
 */
export const selectModuleBestScore = (
  state: { syllabus: SyllabusState },
  moduleIndex: number
): number | undefined => {
  const { syllabus, quizResults, enrollmentId } = state.syllabus;
  if (!syllabus) return undefined;
  const mod = syllabus.modules[moduleIndex];
  if (!mod) return undefined;

  let best: number | undefined;
  for (let t = 0; t < mod.topics.length; t++) {
    const result = quizResults[topicId(enrollmentId, moduleIndex, t)];
    if (result) {
      if (best === undefined || result.scorePercent > best) {
        best = result.scorePercent;
      }
    }
  }
  return best;
};

export const selectActiveResourceView = (
  state: { syllabus: SyllabusState },
  moduleIndex: number,
  topicIndex: number
): ActiveResourceView | null =>
  state.syllabus.activeResourceView[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;

export const selectMindMapData = (state: { syllabus: SyllabusState }) => state.syllabus.mindMapData;
export const selectMindMapLoading = (state: { syllabus: SyllabusState }) => state.syllabus.mindMapLoading;

export const selectTopicMindMapData = (state: { syllabus: SyllabusState }, moduleIndex: number, topicIndex: number) =>
  state.syllabus.topicMindMapData[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)] || null;
export const selectTopicMindMapLoading = (state: { syllabus: SyllabusState }, moduleIndex: number, topicIndex: number) =>
  !!state.syllabus.topicMindMapLoading[topicId(state.syllabus.enrollmentId, moduleIndex, topicIndex)];

export default syllabusSlice.reducer;
