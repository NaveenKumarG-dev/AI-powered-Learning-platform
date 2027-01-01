import { describe, expect, test, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { ProtectedRoute } from './ProtectedRoute';

const mockUseAuth = vi.fn();

vi.mock('../../hooks/useAuth', () => ({
  useAuth: () => mockUseAuth(),
}));

function renderWithRoutes(requireStaff = false) {
  return render(
    <MemoryRouter initialEntries={['/secret']}>
      <Routes>
        <Route path="/login" element={<div>Login View</div>} />
        <Route path="/dashboard" element={<div>Dashboard View</div>} />
        <Route
          path="/secret"
          element={
            <ProtectedRoute requireStaff={requireStaff}>
              <div>Secret Content</div>
            </ProtectedRoute>
          }
        />
      </Routes>
    </MemoryRouter>
  );
}

describe('ProtectedRoute authorization guard', () => {
  test('redirects unauthenticated users to /login', () => {
    mockUseAuth.mockReturnValue({ isAuthenticated: false, user: null });
    renderWithRoutes();
    expect(screen.getByText('Login View')).toBeInTheDocument();
  });

  test('redirects non-staff learners away from staff-only routes', () => {
    mockUseAuth.mockReturnValue({ isAuthenticated: true, user: { id: 2, is_staff: false } });
    renderWithRoutes(true);
    expect(screen.getByText('Dashboard View')).toBeInTheDocument();
  });

  test('allows staff users into staff-only routes', () => {
    mockUseAuth.mockReturnValue({ isAuthenticated: true, user: { id: 1, is_staff: true } });
    renderWithRoutes(true);
    expect(screen.getByText('Secret Content')).toBeInTheDocument();
  });
});
