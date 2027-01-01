import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../services/http';
import { AudioEpisodePlayer } from './AudioEpisodePlayer';
import { EducationalVideoPlayer } from './EducationalVideoPlayer';

describe('Phase C multimedia players', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    Object.defineProperty(URL, 'createObjectURL', {
      writable: true,
      value: vi.fn(() => 'blob:mock-media-url'),
    });
    Object.defineProperty(URL, 'revokeObjectURL', {
      writable: true,
      value: vi.fn(),
    });
    vi.spyOn(api, 'get').mockResolvedValue({ data: new Blob(['mock-vtt']) } as any);
    vi.spyOn(api, 'post').mockImplementation((_url: string, body: any) =>
      Promise.resolve({
        data: { stream_url: `${body?.url || '/api/media/stream.mp4'}?uid=1&exp=9999999999&sig=mock_sig` },
      } as any)
    );
  });

  it('renders AudioEpisodePlayer with signed Range stream token, synced transcript, chapters, and speed controls', async () => {
    const { container } = render(
      <AudioEpisodePlayer
        audioUrl="/api/media/podcasts/ep1.mp3"
        title="Bayes Deep Dive"
        summary="How prior probability shapes posterior beliefs."
        keyTakeaways={['Always include the base rate.']}
        person1="Dr. Maya"
        person2="Alex"
        chapters={[{ title: '1. Hook & Objective', start_seconds: 0, end_seconds: 25 }]}
        transcript={[
          { speaker: 'Dr. Maya', text: 'Let us examine base rates.', start_seconds: 0, end_seconds: 12 },
          { speaker: 'Alex', text: 'Why is a 90% test only 9% likely?', start_seconds: 12, end_seconds: 25 },
        ]}
        durationSeconds={25}
        ttsModel="gemini-3.8-flash-lite-tts"
      />
    );

    expect(screen.getByText('Bayes Deep Dive')).toBeInTheDocument();
    expect(screen.getByText('Always include the base rate.')).toBeInTheDocument();
    expect(screen.getByText('Let us examine base rates.')).toBeInTheDocument();
    expect(screen.getByText('gemini-3.8-flash-lite-tts')).toBeInTheDocument();
    await waitFor(() => {
      expect(container.querySelector('audio')?.getAttribute('src')).toBe(
        '/api/media/podcasts/ep1.mp3?uid=1&exp=9999999999&sig=mock_sig'
      );
    });
    expect(api.post).toHaveBeenCalledWith(
      '/media/stream-token/',
      { url: '/api/media/podcasts/ep1.mp3' }
    );

    fireEvent.click(screen.getByRole('button', { name: /Chapters \(1\)/i }));
    expect(screen.getByText('1. Hook & Objective')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '1.5×' })).toBeInTheDocument();
  });

  it('renders EducationalVideoPlayer with authenticated MP4 + WebVTT captions track, QA badge, and scene chapters', async () => {
    const { container } = render(
      <EducationalVideoPlayer
        videoUrl="/api/media/videos/v1.mp4"
        captionsUrl="/api/media/videos/v1.vtt"
        title="Gradient Descent Explained"
        learningObjective="Understand convex loss minimization."
        chapters={[{ scene_id: 's1', scene_type: 'math_plot', title: 'Loss Curve', start_seconds: 0, end_seconds: 15 }]}
        transcript={[{ scene_id: 's1', chapter_title: 'Loss Curve', text: 'Notice the global minimum.', start_seconds: 0, end_seconds: 15 }]}
        qualityReport={{ passed: true, distinct_scene_types: ['title_intro', 'equation_derivation', 'math_plot'] }}
      />
    );

    expect(screen.getByText('3 scene layouts')).toBeInTheDocument();
    expect(screen.getByText('Captions (CC)')).toBeInTheDocument();
    expect(screen.getByText('Loss Curve')).toBeInTheDocument();
    await waitFor(() => {
      expect(container.querySelector('video')?.getAttribute('src')).toBe(
        '/api/media/videos/v1.mp4?uid=1&exp=9999999999&sig=mock_sig'
      );
      expect(container.querySelector('track[kind="captions"]')?.getAttribute('src')).toBe('blob:mock-media-url');
    });
    expect(screen.getByText(/Viewing does not auto-award mastery/i)).toBeInTheDocument();
  });
});
