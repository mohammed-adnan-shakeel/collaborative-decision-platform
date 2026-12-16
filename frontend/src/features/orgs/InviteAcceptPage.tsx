import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useAuth } from '../../contexts/AuthContext';
import { AuthLayout } from '../../layouts/layouts';
import { Button, Spinner } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';
import type { InvitationPreviewResponse } from '../../lib/types';

export function InviteAcceptPage() {
  const [params] = useSearchParams();
  const token = params.get('token') || '';
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const [preview, setPreview] = useState<InvitationPreviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!token) { setError('Missing invitation token'); return; }
    if (!isAuthenticated) { return; }
    (async () => {
      try { setPreview(await api.invitations.preview(token)); }
      catch (err) { setError((err as { message?: string }).message || 'Invalid invitation'); }
    })();
  }, [token, isAuthenticated]);

  async function accept() {
    setBusy(true);
    try {
      const res = await api.invitations.accept(token);
      toast.show(`You joined as ${res.role}`, 'success');
      navigate(`/app/organizations/${res.organization_id}/decisions`);
    } catch (err) {
      toast.show((err as { message?: string }).message || 'Accept failed', 'error');
    } finally { setBusy(false); }
  }

  return (
    <AuthLayout title="Organization invitation">
      {error && <p style={{ color: 'var(--danger)' }}>{error}</p>}
      {!error && !isAuthenticated && (
        <div>
          <p>Please log in or create an account to accept this invitation.</p>
          <Button variant="primary" onClick={() => navigate(`/login?next=${encodeURIComponent(`/invitations/accept?token=${token}`)}`)}>
            Log in
          </Button>
        </div>
      )}
      {isAuthenticated && !preview && !error && <Spinner />}
      {preview && (
        <div>
          <p>You've been invited to join <strong>{preview.organization_name}</strong> as a <strong>{preview.role}</strong>.</p>
          <p className="small muted">Expires {new Date(preview.expires_at).toLocaleString()}</p>
          <Button variant="primary" onClick={accept} disabled={busy}>
            {busy ? 'Joining…' : 'Accept invitation'}
          </Button>
        </div>
      )}
    </AuthLayout>
  );
}