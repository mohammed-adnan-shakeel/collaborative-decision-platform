import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { Button, EmptyState, Input, Spinner } from "../../components/ui";

export function AuditPage() {
  const { orgId } = useParams();
  const { can } = useOrg(orgId);
  const [action, setAction] = useState('');
  const [entityType, setEntityType] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 100;

  const { data, isLoading } = useQuery({
    queryKey: ['audit', orgId, action, entityType, offset],
    queryFn: () => api.audit.list(orgId!, {
      action: action || undefined, entity_type: entityType || undefined,
      limit, offset,
    }),
    enabled: !!orgId && can('view_audit'),
  });

  if (!can('view_audit')) {
    return (
      <div className="container-wide">
        <h1 style={{ marginTop: 0 }}>Audit</h1>
        <p className="muted">Your role does not have permission to view audit logs.</p>
      </div>
    );
  }
  if (isLoading) return <Spinner large />;

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Audit log</h1>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row-gap">
          <Input value={action} onChange={(e) => { setAction(e.target.value); setOffset(0); }} placeholder="Filter by action (e.g. decision.created)" />
          <Input value={entityType} onChange={(e) => { setEntityType(e.target.value); setOffset(0); }} placeholder="Filter by entity type" />
        </div>
      </div>
      {(!data || data.entries.length === 0) ? (
        <EmptyState title="No audit entries" />
      ) : (
        <>
          <div className="card">
            {data.entries.map((e) => (
              /* existing row render unchanged */
              <div key={e.id} className="list-row">
                <div>
                  <div><strong>{e.action}</strong> <span className="small muted">{e.entity_type}{e.entity_id ? ` · ${e.entity_id.slice(0, 8)}` : ''}</span></div>
                  <div className="small muted">{new Date(e.created_at).toLocaleString()}{e.correlation_id ? ` · corr ${e.correlation_id.slice(0, 8)}` : ''}</div>
                </div>
              </div>
            ))}
          </div>
          {data.total > limit && (
            <div style={{ marginTop: 16, display: 'flex', justifyContent: 'center', gap: 8 }}>
              <Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>Previous</Button>
              <span className="small muted" style={{ alignSelf: 'center' }}>
                {offset + 1}–{Math.min(offset + limit, data.total)} of {data.total}
              </span>
              <Button size="sm" disabled={offset + limit >= data.total} onClick={() => setOffset(offset + limit)}>Next</Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}