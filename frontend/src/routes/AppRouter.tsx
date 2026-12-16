import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AppLayout } from '../layouts/layouts';
import { useAuth } from '../contexts/AuthContext';
import { Spinner } from '../components/ui';
import { LoginPage, RegisterPage, VerifyEmailPage, ForgotPasswordPage, ResetPasswordPage, GoogleCallbackPage } from '../features/auth/pages';
import { OrgListPage } from '../features/orgs/OrgListPage';
import { CreateOrgPage } from '../features/orgs/CreateOrgPage';
import { MembersPage } from '../features/orgs/MembersPage';
import { InvitationsPage } from '../features/orgs/InvitationsPage';
import { InviteAcceptPage } from '../features/orgs/InviteAcceptPage';
import { DomainsPage } from '../features/orgs/DomainsPage';
import { OrgSettingsPage } from '../features/orgs/SettingsPage';
import { DecisionListPage } from '../features/decisions/DecisionListPage';
import { DecisionEditorPage } from '../features/decisions/DecisionEditorPage';
import { DecisionDetailPage } from '../features/decisions/DecisionDetailPage';
import { ReviewWorkspacePage } from '../features/decisions/ReviewWorkspacePage';
import { SearchPage } from '../features/search/SearchPage';
import { AuditPage } from '../features/audit/AuditPage';
import { AccountPage } from '../features/account/AccountPage';
import { TransfersPage } from '../features/account/TransfersPage';
import { PublicDecisionPage } from '../features/public/PublicDecisionPage';
import { type ReactNode } from 'react';

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  const location = useLocation();
  if (isLoading) return <div className="layout-auth"><Spinner large /></div>;
  if (!isAuthenticated) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname + location.search)}`} replace />;
  return <>{children}</>;
}

function PublicOnlyRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) return <div className="layout-auth"><Spinner large /></div>;
  if (isAuthenticated) return <Navigate to="/app/organizations" replace />;
  return <>{children}</>;
}

function AppScoped({ children }: { children: ReactNode }) {
  return <ProtectedRoute><AppLayout>{children}</AppLayout></ProtectedRoute>;
}

export function AppRouter() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to="/app/organizations" replace />} />
      <Route path="/login" element={<PublicOnlyRoute><LoginPage /></PublicOnlyRoute>} />
      <Route path="/register" element={<PublicOnlyRoute><RegisterPage /></PublicOnlyRoute>} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/forgot-password" element={<PublicOnlyRoute><ForgotPasswordPage /></PublicOnlyRoute>} />
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/auth/complete" element={<GoogleCallbackPage />} />
      <Route path="/invitations/accept" element={<InviteAcceptPage />} />
      <Route path="/public/decisions/:slug" element={<PublicDecisionPage />} />

      <Route path="/app" element={<Navigate to="/app/organizations" replace />} />
      <Route path="/app/organizations" element={<AppScoped><OrgListPage /></AppScoped>} />
      <Route path="/app/organizations/new" element={<AppScoped><CreateOrgPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/decisions" element={<AppScoped><DecisionListPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/decisions/new" element={<AppScoped><DecisionEditorPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/decisions/:decisionId" element={<AppScoped><DecisionDetailPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/decisions/:decisionId/edit" element={<AppScoped><DecisionEditorPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/reviews" element={<AppScoped><ReviewWorkspacePage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/search" element={<AppScoped><SearchPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/audit" element={<AppScoped><AuditPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/members" element={<AppScoped><MembersPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/invitations" element={<AppScoped><InvitationsPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/domains" element={<AppScoped><DomainsPage /></AppScoped>} />
      <Route path="/app/organizations/:orgId/settings" element={<AppScoped><OrgSettingsPage /></AppScoped>} />
      <Route path="/app/account" element={<AppScoped><AccountPage /></AppScoped>} />
      <Route path="/app/transfers" element={<AppScoped><TransfersPage /></AppScoped>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}