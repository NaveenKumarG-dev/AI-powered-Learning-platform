import { createSlice, createAsyncThunk, PayloadAction } from '@reduxjs/toolkit';
import { quizAPI, roadmapAPI } from '../../services/api';
import { Question, QuizAttempt, LearningRoadmap } from '../../types/api';

interface QuizState {
  questions: Question[];
  currentAttempt: QuizAttempt | null;
  userAnswers: { [questionId: number]: string };
  roadmap: LearningRoadmap | null;
  loading: boolean;
  error: string | null;
}

const initialState: QuizState = {
  questions: [],
  currentAttempt: null,
  userAnswers: {},
  roadmap: null,
  loading: false,
  error: null,
};

export const fetchQuestions = createAsyncThunk(
  'quiz/fetchQuestions',
  async (params: Record<string, unknown>, { rejectWithValue }) => {
    try {
      const response = await quizAPI.getQuestions(params);
      return response.results;
    } catch (error: any) {
      return rejectWithValue(error.response?.data || 'Failed to fetch questions');
    }
  }
);

export const fetchRoadmap = createAsyncThunk(
  'quiz/fetchRoadmap',
  async (params: { enrollment_id: number }, { rejectWithValue }) => {
    try {
      const response = await roadmapAPI.list(params);
      return response.results[0] || null;
    } catch (error: any) {
      return rejectWithValue(error.response?.data || 'Failed to fetch roadmap');
    }
  }
);

const quizSlice = createSlice({
  name: 'quiz',
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null;
    },
    setAnswer: (state, action: PayloadAction<{ questionId: number; answer: string }>) => {
      state.userAnswers[action.payload.questionId] = action.payload.answer;
    },
    clearAnswers: (state) => {
      state.userAnswers = {};
    },
    resetQuiz: (state) => {
      state.questions = [];
      state.currentAttempt = null;
      state.userAnswers = {};
      state.error = null;
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchQuestions.pending, (state) => {
        state.loading = true;
      })
      .addCase(fetchQuestions.fulfilled, (state, action: PayloadAction<Question[]>) => {
        state.loading = false;
        state.questions = action.payload;
      })
      .addCase(fetchQuestions.rejected, (state, action) => {
        state.loading = false;
        state.error = action.payload as string;
      });

    builder
      .addCase(fetchRoadmap.pending, (state) => {
        state.loading = true;
      })
      .addCase(
        fetchRoadmap.fulfilled,
        (state, action: PayloadAction<LearningRoadmap | null>) => {
          state.loading = false;
          state.roadmap = action.payload;
        }
      )
      .addCase(fetchRoadmap.rejected, (state, action) => {
        state.loading = false;
        state.error = action.payload as string;
      });
  },
});

export const { clearError, setAnswer, clearAnswers, resetQuiz } = quizSlice.actions;
export default quizSlice.reducer;
