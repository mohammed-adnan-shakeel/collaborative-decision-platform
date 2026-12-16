import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { Badge, Button, ConfirmDialog, Field, Input, Select, Spinner } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';

export function InvitationsPage() {
  const { orgId } = useParams();
  const { can } = useOrg(orgId);
  const toast = useToast();
  const qc = useQueryClient();
  const [email, setEmail] = useState('');
  const [role, setRole] = useState('member');
  const [toRevoke, setToRevoke] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ['invitations', orgId],
    queryFn: () => api.invitations.list(orgId!),
    enabled: !!orgId,
  });

  const create = useMutation({
    mutationFn: () => api.invitations.create(orgId!, { email, role }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['invitations', orgId] });
      toast.show('Invitation sent', 'success');
      setEmail('');
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  const revoke = useMutation({
    mutationFn: (id: string) => api.invitations.revoke(orgId!, id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['invitations', orgId] });
      toast.show('Invitation revoked', 'success');
      setToRevoke(null);
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  if (isLoading) return <Spinner large />;
  const canInvite = can('invite');
  const isOwner = can('change_roles');

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Invitations</h1>
      {canInvite && (
        <div className="card">
          <h2 className="card-title">Send invitation</h2>
          <div className="row-gap" style={{ alignItems: 'flex-end' }}>
            <Field label="Email">
              <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            </Field>
            <Field label="Role">
              <Select value={role} onChange={(e) => setRole(e.target.value)}>
                <option value="member">member</option>
                <option value="viewer">viewer</option>
                {isOwner && <option value="reviewer">reviewer</option>}
              </Select>
            </Field>
            <Button variant="primary" onClick={() => create.mutate()} disabled={!email || create.isPending}>
              {create.isPending ? 'Sending…' : 'Send'}
            </Button>
          </div>
        </div>
      )}
      <div className="card" style={{ marginTop: 16 }}>
        <h2 className="card-title">Pending invitations</h2>
        {(!data || data.invitations.length === 0) ? (
          <p className="muted">No invitations yet.</p>
        ) : (
          data.invitations.map((inv) => (
            <div key={inv.id} className="list-row">
              <div>
                <div style={{ fontWeight: 500 }}>{inv.email}</div>
                <div className="small muted">
                  <Badge>{inv.role}</Badge>{' '}
                  used {inv.used_count}/{inv.max_uses} · expires {new Date(inv.expires_at).toLocaleDateString()}
                  {inv.revoked_at && <span style={{ marginLeft: 8 }}><Badge variant="rejected">revoked</Badge></span>}
                </div>
              </div>
              {!inv.revoked_at && canInvite && (
                <Button size="sm" variant="danger" onClick={() => setToRevoke(inv.id)}>Revoke</Button>
              )}
            </div>
          ))
        )}
      </div>
      {toRevoke && (
        <ConfirmDialog
          title="Revoke invitation"
          message="The recipient will not be able to use this invitation."
          confirmLabel="Revoke" danger
          onConfirm={() => revoke.mutateAsync(toRevoke)}
          onCancel={() => setToRevoke(null)}
        />
      )}
    </div>
  );
}