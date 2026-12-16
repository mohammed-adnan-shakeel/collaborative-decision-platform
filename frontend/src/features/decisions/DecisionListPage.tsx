import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { Badge, Button, EmptyState, Select, Spinner } from '../../components/ui';

export function DecisionListPage() {
  const { orgId } = useParams();
  const { can } = useOrg(orgId);
  const [status, setStatus] = useState<string>('');
  const [impact, setImpact] = useState<string>('');
  const [sort, setSort] = useState('created_at_desc');
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const { data, isLoading } = useQuery({
    queryKey: ['decisions', orgId, status, impact, sort, offset],
    queryFn: () => api.decisions.list(orgId!, {
      status: status || undefined,
      impact: impact || undefined,
      sort, limit, offset,
    }),
    enabled: !!orgId,
  });

  return (
    <div className="container-wide">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <h1 style={{ margin: 0 }}>Decisions</h1>
        {can('create_decision') && (
          <Link to={`/app/organizations/${orgId}/decisions/new`} className="btn btn-primary">
            New decision
          </Link>
        )}
      </div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row-gap" style={{ flexWrap: 'wrap' }}>
          <Select value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }} aria-label="Status filter">
            <option value="">All statuses</option>
            <option value="draft">draft</option>
            <option value="in_review">in review</option>
            <option value="accepted">accepted</option>
            <option value="rejected">rejected</option>
            <option value="superseded">superseded</option>
          </Select>
          <Select value={impact} onChange={(e) => { setImpact(e.target.value); setOffset(0); }} aria-label="Impact filter">
            <option value="">All impacts</option>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="critical">critical</option>
          </Select>
          <Select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
            <option value="created_at_desc">Newest</option>
            <option value="created_at_asc">Oldest</option>
            <option value="sequence_num_asc">Sequence ↑</option>
            <option value="sequence_num_desc">Sequence ↓</option>
            <option value="title_asc">Title A→Z</option>
            <option value="title_desc">Title Z→A</option>
          </Select>
        </div>
      </div>
      {isLoading ? <Spinner large /> : !data || data.decisions.length === 0 ? (
        <EmptyState title="No decisions" description="Create the first decision to get started." />
      ) : (
        <>
          <div className="card">
            {data.decisions.map((d) => (
              <div key={d.id} className="list-row">
                <div>
                  <Link to={`/app/organizations/${orgId}/decisions/${d.id}`} style={{ fontWeight: 500 }}>
                    DEC-{String(d.sequence_num).padStart(4, '0')} · {d.title}
                  </Link>
                  <div className="small muted" style={{ marginTop: 4 }}>
                    <Badge variant={d.status}>{d.status.replace('_', ' ')}</Badge>{' '}
                    <Badge variant={d.impact}>{d.impact}</Badge>{' '}
                    v{d.current_version}{d.is_public && <> · <Badge variant="accepted">public</Badge></>}
                  </div>
                </div>
                <div className="small muted">{new Date(d.updated_at).toLocaleDateString()}</div>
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