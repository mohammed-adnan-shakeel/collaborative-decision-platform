import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { Badge, Button, ConfirmDialog, EmptyState, Select, Spinner } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';
import { useState } from 'react';

export function MembersPage() {
  const { orgId } = useParams();
  const { can } = useOrg(orgId);
  const toast = useToast();
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ['members', orgId],
    queryFn: () => api.members.list(orgId!),
    enabled: !!orgId,
  });
  const [toRemove, setToRemove] = useState<string | null>(null);

  const changeRole = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: string }) => api.members.changeRole(orgId!, userId, role),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['members', orgId] }); toast.show('Role updated', 'success'); },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });
  const remove = useMutation({
    mutationFn: (userId: string) => api.members.remove(orgId!, userId),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['members', orgId] }); toast.show('Member removed', 'success'); setToRemove(null); },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  if (isLoading) return <Spinner large />;
  if (!data) return null;
  const canManage = can('change_roles');

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Members</h1>
      {data.members.length === 0 ? (
        <EmptyState title="No members" />
      ) : (
        <div className="card">
          {data.members.map((m) => (
            <div key={m.user_id} className="list-row">
              <div>
                <div style={{ fontWeight: 500 }}>{m.full_name}</div>
                <div className="small muted">{m.email}</div>
              </div>
              <div className="row-gap">
                {canManage ? (
                  <Select
                    value={m.role}
                    onChange={(e) => changeRole.mutate({ userId: m.user_id, role: e.target.value })}
                    aria-label={`Role for ${m.email}`}
                  >
                    <option value="owner">owner</option>
                    <option value="reviewer">reviewer</option>
                    <option value="member">member</option>
                    <option value="viewer">viewer</option>
                  </Select>
                ) : <Badge>{m.role}</Badge>}
                {canManage && (
                  <Button size="sm" variant="danger" onClick={() => setToRemove(m.user_id)}>
                    Remove
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
      {toRemove && (
        <ConfirmDialog
          title="Remove member"
          message="They will lose access to this organization immediately."
          confirmLabel="Remove"
          danger
          onConfirm={() => remove.mutateAsync(toRemove)}
          onCancel={() => setToRemove(null)}
        />
      )}
    </div>
  );
}