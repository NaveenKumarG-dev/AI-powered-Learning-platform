import { describe, expect, test, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { Sidebar } from './Sidebar';

vi.mock('../../hooks/useAuth', () => ({
  useAuth: () => ({
    user: null,
    handleLogout: vi.fn(),
  }),
}));

describe('Sidebar premium shell', () => {
  test('renders branded learnpath marker for editorial shell', () => {
    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    );

    expect(screen.getAllByText('LearnPath').length).toBeGreaterThanOrEqual(1);
  });

  test('renders quick access label to support grouped navigation', () => {
    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    );

    expect(
      screen.getByRole('heading', { name: /quick access/i })
    ).toBeInTheDocument();
  });

  test('opens and closes mobile drawer via toggle button and Escape key', () => {
    render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>
    );

    const openBtn = screen.getByRole('button', { name: /open navigation menu/i });
    fireEvent.click(openBtn);
    expect(screen.getByRole('dialog', { name: /navigation menu/i })).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: /navigation menu/i })).toBeNull();
  });
});
