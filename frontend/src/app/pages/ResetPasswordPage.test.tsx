import { beforeEach, describe, expect, test, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import ResetPasswordPage from './ResetPasswordPage';

const confirmResetMock = vi.fn();

vi.mock('../../services/api', () => ({
  authAPI: {
    confirmPasswordReset: (...args: any[]) => confirmResetMock(...args),
  },
}));

describe('ResetPasswordPage', () => {
  beforeEach(() => {
    confirmResetMock.mockReset();
  });

  test('shows error when passwords do not match', async () => {
    render(
      <MemoryRouter initialEntries={['/reset-password?token=valid-tok']}>
        <ResetPasswordPage />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText(/new password/i), { target: { value: 'StrongPass!1' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'Different!2' } });
    fireEvent.click(screen.getByRole('button', { name: /update password/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/do not match/i);
    expect(confirmResetMock).not.toHaveBeenCalled();
  });

  test('submits reset token and shows completion state', async () => {
    confirmResetMock.mockResolvedValue({ detail: 'Password reset.' });
    render(
      <MemoryRouter initialEntries={['/reset-password?token=tok123']}>
        <ResetPasswordPage />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText(/new password/i), { target: { value: 'StrongPass!123' } });
    fireEvent.change(screen.getByLabelText(/confirm password/i), { target: { value: 'StrongPass!123' } });
    fireEvent.click(screen.getByRole('button', { name: /update password/i }));

    await waitFor(() => {
      expect(confirmResetMock).toHaveBeenCalledWith({
        token: 'tok123',
        new_password: 'StrongPass!123',
        confirm_password: 'StrongPass!123',
      });
    });
    expect(await screen.findByText(/your password has been updated/i)).toBeInTheDocument();
  });
});
