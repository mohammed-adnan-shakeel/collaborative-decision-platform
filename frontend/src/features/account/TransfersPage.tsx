import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../../lib/api';
import { useToast } from '../../contexts/ToastContext';
import { Button, EmptyState, Spinner } from '../../components/ui';

export function TransfersPage() {
  const toast = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ['pending-transfers'],
    queryFn: () => api.orgs.pendingTransfers(),
  });
  const accept = useMutation({
    mutationFn: (orgId: string) => api.orgs.acceptTransfer(orgId),
    onSuccess: (_, orgId) => {
      qc.invalidateQueries({ queryKey: ['pending-transfers'] });
      qc.invalidateQueries({ queryKey: ['orgs'] });
      toast.show('You are now the owner', 'success');
      navigate(`/app/organizations/${orgId}/decisions`);
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });
  const decline = useMutation({
    mutationFn: (orgId: string) => api.orgs.declineTransfer(orgId),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['pending-transfers'] }); toast.show('Declined', 'success'); },
  });

  if (isLoading) return <Spinner large />;
  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Pending ownership transfers</h1>
      {(!data || data.transfers.length === 0) ? (
        <EmptyState title="No pending transfers" />
      ) : (
        <div className="card">
          {data.transfers.map((t) => (
            <div key={t.organization_id} className="list-row">
              <div>
                <div style={{ fontWeight: 500 }}>{t.organization_name}</div>
                <div className="small muted">from {t.from_user_full_name} ({t.from_user_email}) · expires {new Date(t.expires_at).toLocaleString()}</div>
              </div>
              <div className="row-gap">
                <Button size="sm" variant="primary" onClick={() => accept.mutate(t.organization_id)}>Accept</Button>
                <Button size="sm" onClick={() => decline.mutate(t.organization_id)}>Decline</Button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}