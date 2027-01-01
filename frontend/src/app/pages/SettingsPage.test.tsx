import { describe, expect, test, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import SettingsPage from './SettingsPage';

vi.mock('../components/Sidebar', () => ({
  Sidebar: () => <aside>Sidebar</aside>,
}));

vi.mock('../../hooks/useAuth', () => ({
  useAuth: () => ({
    user: {
      id: 1,
      email: 'learner@example.com',
      first_name: 'Test',
      last_name: 'Learner',
      full_name: 'Test Learner',
      bio: '',
      notify_email: true,
      notify_push: false,
      notify_course_updates: true,
      language: 'en',
      theme: 'light',
      date_joined: '2026-01-01T00:00:00Z',
      is_staff: false,
    },
    handleLogout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

describe('Settings page premium structure', () => {
  test('shows sectioned preferences heading', () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    expect(screen.getByText(/preferences center/i)).toBeInTheDocument();
  });

  test('shows profile and notifications navigation labels', () => {
    render(
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    );

    expect(screen.getByRole('link', { name: /profile/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /notifications/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /security/i })).toBeInTheDocument();
  });
});
