import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mediaJobsAPI, podcastAPI } from '../../services/api';
import authReducer from '../../store/slices/authSlice';
import syllabusReducer from '../../store/slices/syllabusSlice';
import LoginPage from '../pages/LoginPage';
import { PodcastDialog } from './ui/podcast-dialog';

describe('Phase E frontend remediation checks', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('LoginPage exposes email input type, autocomplete, and accessible password toggle', () => {
    const store = configureStore({ reducer: { auth: authReducer, syllabus: syllabusReducer } });
    render(
      <Provider store={store}>
        <MemoryRouter>
          <LoginPage />
        </MemoryRouter>
      </Provider>
    );

    const emailInput = screen.getByLabelText(/email/i);
    expect(emailInput).toHaveAttribute('type', 'email');
    expect(emailInput).toHaveAttribute('autocomplete', 'email');

    const toggleBtn = screen.getByRole('button', { name: /show password/i });
    expect(toggleBtn).toHaveAttribute('aria-pressed', 'false');
    fireEvent.click(toggleBtn);
    expect(screen.getByRole('button', { name: /hide password/i })).toHaveAttribute('aria-pressed', 'true');
  });

  it('PodcastDialog offers all 4 formats, creates MultimediaJob, and supports cancellation', async () => {
    vi.spyOn(podcastAPI, 'generatePersonaOptions').mockResolvedValue({
      options: [{ person1: 'Host A', person2: 'Host B' }],
    });
    vi.spyOn(podcastAPI, 'generateScenarioOptions').mockResolvedValue({
      options: ['Deep intuitive walkthrough'],
    });
    const createSpy = vi.spyOn(mediaJobsAPI, 'create').mockResolvedValue({
      id: 'job-e-123',
      job_type: 'podcast',
      topic: 'Bayes Theorem',
      status: 'queued',
      execution_backend: 'local_thread',
      progress_percent: 5,
      progress_message: 'Queued...',
      current_stage: 'queued',
      stages_completed: [],
      cancel_requested: false,
      error_message: '',
      created_at: new Date().toISOString(),
    });
    const cancelSpy = vi.spyOn(mediaJobsAPI, 'cancel').mockResolvedValue({
      id: 'job-e-123',
      job_type: 'podcast',
      topic: 'Bayes Theorem',
      status: 'cancelled',
      execution_backend: 'local_thread',
      progress_percent: 5,
      progress_message: 'Cancelled',
      current_stage: 'cancelled',
      stages_completed: [],
      cancel_requested: true,
      error_message: '',
      created_at: new Date().toISOString(),
    });

    render(
      <PodcastDialog
        open
        onOpenChange={() => undefined}
        content="Bayes theorem relates prior, likelihood, and posterior probabilities."
        topicName="Bayes Theorem"
        lessonId={10}
        enrollmentId={2}
      />
    );

    const personaBtn = await screen.findByText(/Host A ↔ Host B/i);
    fireEvent.click(personaBtn);

    await screen.findByText('Quick Concept');
    expect(screen.getByText('Detailed Discussion')).toBeInTheDocument();
    expect(screen.getByText('Guided Revision')).toBeInTheDocument();
    expect(screen.getByText('Misconception Focus')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Misconception Focus'));
    fireEvent.click(screen.getByText('Deep intuitive walkthrough'));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          job_type: 'podcast',
          format_mode: 'misconception_focus',
        })
      );
    });

    const cancelBtn = await screen.findByRole('button', { name: /cancel job/i });
    fireEvent.click(cancelBtn);
    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledWith('job-e-123');
    });
  });
});
