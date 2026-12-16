import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { renderWithProviders } from './helpers';
import { AuthProvider } from '../contexts/AuthContext';
import { type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuthStub();
  const location = useLocation();
  if (isLoading) return <div>loading</div>;
  if (!isAuthenticated) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  return <>{children}</>;
}

// Use real hook path via context
import { useAuth } from '../contexts/AuthContext';
function useAuthStub() { return useAuth(); }

describe('ProtectedRoute', () => {
  it('redirects unauthenticated users to /login', async () => {
    // Simulate no refresh cookie: refresh returns 401
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 401 })));

    renderWithProviders(
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<div>login page</div>} />
          <Route path="/secret" element={<ProtectedRoute><div>secret</div></ProtectedRoute>} />
        </Routes>
      </AuthProvider>,
      { route: '/secret' }
    );
    await waitFor(() => expect(screen.getByText('login page')).toBeInTheDocument());
  });
});