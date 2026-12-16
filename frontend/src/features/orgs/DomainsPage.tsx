import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { Badge, Button, ConfirmDialog, Field, Input, Spinner } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';

export function DomainsPage() {
  const { orgId } = useParams();
  const { can } = useOrg(orgId);
  const toast = useToast();
  const qc = useQueryClient();
  const [domain, setDomain] = useState('');
  const [challenge, setChallenge] = useState<{ record_name: string; record_value: string; id: string } | null>(null);
  const [toRemove, setToRemove] = useState<string | null>(null);

  const { data, isLoading } = useQuery({
    queryKey: ['domains', orgId],
    queryFn: () => api.domains.list(orgId!),
    enabled: !!orgId,
  });

  const create = useMutation({
    mutationFn: (d: string) => api.domains.create(orgId!, d),
    onSuccess: (c) => {
      setChallenge({ record_name: c.record_name, record_value: c.record_value, id: c.id });
      qc.invalidateQueries({ queryKey: ['domains', orgId] });
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  const verify = useMutation({
    mutationFn: (id: string) => api.domains.verify(orgId!, id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['domains', orgId] });
      qc.invalidateQueries({ queryKey: ['org', orgId] });
      toast.show('Domain verified', 'success');
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  const remove = useMutation({
    mutationFn: (id: string) => api.domains.remove(orgId!, id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['domains', orgId] });
      qc.invalidateQueries({ queryKey: ['org', orgId] });
      toast.show('Domain removed', 'success');
      setToRemove(null);
    },
  });

  if (isLoading) return <Spinner large />;
  const canManage = can('verify_domain');

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Domain verification</h1>
      {canManage && (
        <div className="card">
          <h2 className="card-title">Add a domain</h2>
          <div className="row-gap" style={{ alignItems: 'flex-end' }}>
            <Field label="Domain" hint="e.g. acme.com (consumer email domains not allowed)">
              <Input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="acme.com" />
            </Field>
            <Button variant="primary" onClick={() => create.mutate(domain)} disabled={!domain || create.isPending}>
              {create.isPending ? 'Generating…' : 'Create challenge'}
            </Button>
          </div>
          {challenge && (
            <div style={{ marginTop: 16, padding: 12, background: 'var(--bg-alt)', borderRadius: 'var(--radius)' }}>
              <p className="small" style={{ marginTop: 0 }}>Add a DNS TXT record with these values, then click Verify:</p>
              <div><strong>TXT name:</strong> <code>{challenge.record_name}</code></div>
              <div><strong>TXT value:</strong> <code>{challenge.record_value}</code></div>
              <Button size="sm" variant="primary" style={{ marginTop: 8 }}
                onClick={() => verify.mutate(challenge.id)} disabled={verify.isPending}>
                {verify.isPending ? 'Checking…' : 'Verify now'}
              </Button>
            </div>
          )}
        </div>
      )}
      <div className="card" style={{ marginTop: 16 }}>
        <h2 className="card-title">Domains</h2>
        {(!data || data.domains.length === 0) ? (
          <p className="muted">No domains yet.</p>
        ) : data.domains.map((d) => (
          <div key={d.id} className="list-row">
            <div>
              <div style={{ fontWeight: 500 }}>{d.domain}</div>
              <div className="small muted">
                <Badge variant={d.status === 'verified' ? 'accepted' : 'draft'}>{d.status}</Badge>{' '}
                expires {new Date(d.expires_at).toLocaleString()}
              </div>
            </div>
            {canManage && d.status !== 'removed' && (
              <Button size="sm" variant="danger" onClick={() => setToRemove(d.id)}>Remove</Button>
            )}
          </div>
        ))}
      </div>
      {toRemove && (
        <ConfirmDialog
          title="Remove domain"
          message="Verification will be revoked. Auto-join for this domain will also be disabled."
          confirmLabel="Remove" danger
          onConfirm={() => remove.mutateAsync(toRemove)}
          onCancel={() => setToRemove(null)}
        />
      )}
    </div>
  );
}