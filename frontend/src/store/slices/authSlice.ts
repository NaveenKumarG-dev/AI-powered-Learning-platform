import { createSlice, createAsyncThunk, PayloadAction } from '@reduxjs/toolkit';
import { authAPI, userAPI } from '../../services/api';
import { setAccessToken } from '../../services/http';
import { parseError } from '../../utils/errorHandler';
import {
  User,
  LearningProfile,
  LoginCredentials,
  RegisterData,
  AuthResponse,
  ApiError,
} from '../../types/api';

function safeReadUser(): User | null {
  try {
    const raw = localStorage.getItem('user');
    if (!raw) return null;
    return JSON.parse(raw) as User;
  } catch {
    localStorage.removeItem('user');
    return null;
  }
}

interface AuthState {
  user: User | null;
  accessToken: string | null;
  isAuthenticated: boolean;
  loading: boolean;
  error: string | ApiError | null;
}

const initialUser = safeReadUser();

const initialState: AuthState = {
  user: initialUser,
  accessToken: null,
  isAuthenticated: Boolean(initialUser),
  loading: false,
  error: null,
};

export const register = createAsyncThunk(
  'auth/register',
  async (data: RegisterData, { rejectWithValue }) => {
    try {
      return await authAPI.register(data);
    } catch (error: any) {
      const parsed = parseError(error);
      return rejectWithValue({
        message: parsed.message,
        errorCode: parsed.errorCode,
        details: parsed.details,
        isNetworkError: parsed.isNetworkError,
        isTimeoutError: parsed.isTimeoutError,
      });
    }
  }
);

export const login = createAsyncThunk(
  'auth/login',
  async (credentials: LoginCredentials, { rejectWithValue }) => {
    try {
      return await authAPI.login(credentials);
    } catch (error: any) {
      const parsed = parseError(error);
      return rejectWithValue({
        message: parsed.message,
        errorCode: parsed.errorCode,
        details: parsed.details,
        isNetworkError: parsed.isNetworkError,
        isTimeoutError: parsed.isTimeoutError,
      });
    }
  }
);

export const logout = createAsyncThunk('auth/logout', async () => {
  try {
    await authAPI.logout();
  } catch {
    // Ignore logout errors; always clear local state.
  }
});

export const fetchUserProfile = createAsyncThunk('auth/fetchUserProfile', async (_, { rejectWithValue }) => {
  try {
    return await userAPI.getProfile();
  } catch (error: any) {
    const parsed = parseError(error);
    return rejectWithValue({ message: parsed.message, errorCode: parsed.errorCode, details: parsed.details });
  }
});

export const updateUserProfile = createAsyncThunk(
  'auth/updateUserProfile',
  async (data: Partial<User>, { rejectWithValue }) => {
    try {
      return await userAPI.updateProfile(data);
    } catch (error: any) {
      const parsed = parseError(error);
      return rejectWithValue({ message: parsed.message, errorCode: parsed.errorCode, details: parsed.details });
    }
  }
);

export const updateLearningProfile = createAsyncThunk(
  'auth/updateLearningProfile',
  async (data: Partial<LearningProfile>, { rejectWithValue }) => {
    try {
      return await userAPI.updateLearningProfile(data);
    } catch (error: any) {
      const parsed = parseError(error);
      return rejectWithValue({ message: parsed.message, errorCode: parsed.errorCode, details: parsed.details });
    }
  }
);

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    clearError: (state) => {
      state.error = null;
    },
    setAccess: (state, action: PayloadAction<string | null>) => {
      state.accessToken = action.payload;
      setAccessToken(action.payload);
      if (action.payload) state.isAuthenticated = true;
    },
    clearSession: (state) => {
      state.user = null;
      state.accessToken = null;
      state.isAuthenticated = false;
      setAccessToken(null);
      localStorage.removeItem('user');
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(register.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(register.fulfilled, (state, action: PayloadAction<AuthResponse>) => {
        state.loading = false;
        state.user = action.payload.user;
        state.accessToken = action.payload.access;
        state.isAuthenticated = true;
        setAccessToken(action.payload.access);
        localStorage.setItem('user', JSON.stringify(action.payload.user));
      })
      .addCase(register.rejected, (state, action) => {
        state.loading = false;
        state.error = (action.payload as ApiError) || 'An error occurred during registration.';
      })
      .addCase(login.pending, (state) => {
        state.loading = true;
        state.error = null;
      })
      .addCase(login.fulfilled, (state, action: PayloadAction<AuthResponse>) => {
        state.loading = false;
        state.user = action.payload.user;
        state.accessToken = action.payload.access;
        state.isAuthenticated = true;
        setAccessToken(action.payload.access);
        localStorage.setItem('user', JSON.stringify(action.payload.user));
      })
      .addCase(login.rejected, (state, action) => {
        state.loading = false;
        state.error = (action.payload as ApiError) || 'An error occurred during login.';
      })
      .addCase(logout.fulfilled, (state) => {
        state.user = null;
        state.accessToken = null;
        state.isAuthenticated = false;
        setAccessToken(null);
        localStorage.removeItem('user');
      })
      .addCase(fetchUserProfile.fulfilled, (state, action: PayloadAction<User>) => {
        state.loading = false;
        state.user = action.payload;
        state.isAuthenticated = true;
        localStorage.setItem('user', JSON.stringify(action.payload));
      })
      .addCase(updateUserProfile.fulfilled, (state, action: PayloadAction<User>) => {
        state.loading = false;
        state.user = action.payload;
        localStorage.setItem('user', JSON.stringify(action.payload));
      })
      .addCase(updateLearningProfile.fulfilled, (state, action: PayloadAction<LearningProfile>) => {
        state.loading = false;
        if (state.user) {
          state.user.learning_profile = action.payload;
          localStorage.setItem('user', JSON.stringify(state.user));
        }
      });
  },
});

export const { clearError, setAccess, clearSession } = authSlice.actions;
export default authSlice.reducer;
