import { describe, expect, test, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import syllabusReducer from '../../store/slices/syllabusSlice';
import { TopicQuizOverlay } from './TopicQuizOverlay';

const skipTopicMock = vi.fn().mockResolvedValue({
  lesson_id: 10,
  status: 'skipped',
  mastery_state: 'not_started',
  is_completed: false,
  skip_acknowledged: true,
});

vi.mock('../../services/api', async (importOriginal) => {
  const actual = await importOriginal<any>();
  return {
    ...actual,
    assessmentAPI: {
      ...actual.assessmentAPI,
      skipTopic: (...args: any[]) => skipTopicMock(...args),
    },
  };
});

describe('TopicQuizOverlay mastery gating (PQA-01)', () => {
  test('failed quiz hides Continue Anyway, shows Retry Quiz & Skip Ahead (Not Mastered)', async () => {
    const preloaded = {
      syllabus: {
        enrollmentId: 5,
        courseName: 'Linear Algebra',
        syllabus: {
          course_name: 'Linear Algebra',
          difficulty_level: 'beginner',
          total_modules: 2,
          modules: [
            { module_name: 'M1', order: 1, topics: [{ topic_name: 'Vectors' }] },
            { module_name: 'M2', order: 2, topics: [{ topic_name: 'Eigen' }] },
          ],
        },
        generatedByModel: 'gemini',
        loading: false,
        error: null,
        mindMapData: null,
        mindMapLoading: false,
        topicMindMapData: {},
        topicMindMapLoading: {},
        topicCompletion: {},
        topicMeta: {},
        generatedContent: {
          '5-0-0': { lessonId: 10, content: 'Notes', generatedAt: '2026-01-01T00:00:00Z' },
        },
        generatedQuizzes: {},
        generatedDynamicScripts: {},
        quizResults: {
          '5-0-0': {
            score: '1/5',
            scorePercent: 20,
            correctCount: 1,
            totalQuestions: 5,
            passed: false,
            passThreshold: 80,
            weakAreas: ['Vector norms'],
          },
        },
        videoTasks: {},
        resources: {},
        remediationContent: {},
        activeResourceView: {},
        contentLoading: {},
        cacheHydrating: {},
        contentErrors: {},
        quizLoading: {},
        dynamicScriptLoading: {},
        dynamicScriptErrors: {},
        quizEvaluating: {},
        videoLoading: {},
        resourcesLoading: {},
        remediationLoading: {},
      },
    };

    const store = configureStore({
      reducer: { syllabus: syllabusReducer },
      preloadedState: preloaded,
    } as any);
    const onOpenChange = vi.fn();
    const onComplete = vi.fn();

    render(
      <Provider store={store}>
        <TopicQuizOverlay
          open={true}
          onOpenChange={onOpenChange}
          enrollmentId={5}
          moduleIndex={0}
          topicIndex={0}
          onComplete={onComplete}
        />
      </Provider>
    );

    expect(await screen.findByText(/Needs Review — Retry Required/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /continue anyway/i })).toBeNull();
    expect(screen.queryByRole('button', { name: /mark as complete/i })).toBeNull();
    expect(screen.getByRole('button', { name: /retry quiz/i })).toBeInTheDocument();

    const skipBtn = screen.getByRole('button', { name: /skip ahead \(not mastered\)/i });
    fireEvent.click(skipBtn);

    await waitFor(() => {
      expect(skipTopicMock).toHaveBeenCalledWith({ enrollment_id: 5, lesson_id: 10 });
    });
    expect(onComplete).not.toHaveBeenCalled();
    expect(store.getState().syllabus.topicCompletion['5-0-0']).toBe(false);
  });
});
