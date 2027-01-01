import { describe, expect, test, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import authReducer from '../store/slices/authSlice';
import courseReducer from '../store/slices/courseSlice';
import syllabusReducer from '../store/slices/syllabusSlice';
import progressReducer from '../store/slices/progressSlice';
import { router } from './routes';

vi.mock('./pages/PopularCoursesPage', () => ({
  default: () => <div data-testid="popular-courses-dest">Popular Courses Catalog</div>,
}));

function renderRoute(initialEntry: string) {
  const store = configureStore({
    reducer: {
      auth: authReducer,
      course: courseReducer,
      syllabus: syllabusReducer,
      progress: progressReducer,
    },
    preloadedState: {
      auth: {
        user: { id: 1, email: 'ada@example.com', first_name: 'Ada', last_name: 'L', full_name: 'Ada L', date_joined: '', is_staff: false },
        token: 'fake-access-token',
        isAuthenticated: true,
        loading: false,
        error: null,
        sessionChecked: true,
      },
    },
  } as any);
  const memRouter = createMemoryRouter(router.routes, {
    initialEntries: [initialEntry],
  });
  return render(
    <Provider store={store}>
      <RouterProvider router={memRouter} />
    </Provider>
  );
}

describe('Legacy prototype routes removed (PQA-02)', () => {
  test.each([
    '/course-entry',
    '/learning-preference',
    '/assessment',
    '/learning-path',
    '/final-quiz',
  ])('redirects legacy route %s to /courses/popular', async (legacyPath) => {
    renderRoute(legacyPath);
    expect(await screen.findByTestId('popular-courses-dest')).toBeInTheDocument();
  });
});
