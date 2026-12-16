import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { Badge, EmptyState, Input, Select, Spinner } from '../../components/ui';

export function SearchPage() {
  const { orgId } = useParams();
  const [q, setQ] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [status, setStatus] = useState('');
  const [impact, setImpact] = useState('');
  const [sort, setSort] = useState('relevance');

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 250);
    return () => clearTimeout(t);
  }, [q]);

  const { data, isFetching, isError, error } = useQuery({
    queryKey: ['search', orgId, debouncedQ, status, impact, sort],
    queryFn: () => api.search(orgId!, debouncedQ, {
      status: status || undefined, impact: impact || undefined, sort,
    }),
    enabled: !!debouncedQ.trim() && !!orgId,
  });

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Search</h1>
      <div className="card" style={{ marginBottom: 16 }}>
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search title, context, decision, consequences…" />
        <div className="row-gap" style={{ marginTop: 8, flexWrap: 'wrap' }}>
          <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Status">
            <option value="">All statuses</option>
            <option value="draft">draft</option>
            <option value="in_review">in review</option>
            <option value="accepted">accepted</option>
            <option value="rejected">rejected</option>
            <option value="superseded">superseded</option>
          </Select>
          <Select value={impact} onChange={(e) => setImpact(e.target.value)} aria-label="Impact">
            <option value="">All impacts</option>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="critical">critical</option>
          </Select>
          <Select value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
            <option value="relevance">Relevance</option>
            <option value="created_at_desc">Newest</option>
            <option value="created_at_asc">Oldest</option>
          </Select>
        </div>
      </div>
      {isFetching && <Spinner />}
      {isError && <p style={{ color: 'var(--danger)' }}>{(error as Error).message}</p>}
      {data && data.decisions.length === 0 && !isFetching && (
        <EmptyState title="No matches" description="Try a different query or fewer filters." />
      )}
      {data && data.decisions.length > 0 && (
        <div className="card">
          <div className="small muted" style={{ marginBottom: 8 }}>{data.total} result(s)</div>
          {data.decisions.map((d) => (
            <div key={d.id} className="list-row">
              <div>
                <Link to={`/app/organizations/${orgId}/decisions/${d.id}`} style={{ fontWeight: 500 }}>
                  DEC-{String(d.sequence_num).padStart(4, '0')} · {d.title}
                </Link>
                <div className="small muted" style={{ marginTop: 4 }}>
                  <Badge variant={d.status}>{d.status.replace('_', ' ')}</Badge>{' '}
                  <Badge variant={d.impact}>{d.impact}</Badge>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}