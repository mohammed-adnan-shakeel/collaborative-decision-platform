import { describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderWithProviders } from './helpers';
import { LoginPage } from '../features/auth/pages';
import { AuthProvider } from '../contexts/AuthContext';
import { ReactNode } from 'react';

function withAuth(ui: ReactNode) {
  return <AuthProvider>{ui}</AuthProvider>;
}

describe('LoginPage', () => {
  it('renders email and password fields', () => {
    renderWithProviders(withAuth(<LoginPage />));
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
  });

  it('shows validation errors on invalid submit', async () => {
    const user = userEvent.setup();
    renderWithProviders(withAuth(<LoginPage />));
    await user.click(screen.getByRole('button', { name: /log in/i }));
    expect(await screen.findByText(/invalid email/i)).toBeInTheDocument();
  });

  it('calls fetch on valid submit', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: 'invalid_credentials', message: 'nope' } }), { status: 401, headers: { 'content-type': 'application/json' } }));
    vi.stubGlobal('fetch', fetchMock);
    const user = userEvent.setup();
    renderWithProviders(withAuth(<LoginPage />));
    await user.type(screen.getByLabelText(/email/i), 'alice@example.com');
    await user.type(screen.getByLabelText(/password/i), 'secret');
    await user.click(screen.getByRole('button', { name: /log in/i }));
    expect(fetchMock).toHaveBeenCalled();
  });
});