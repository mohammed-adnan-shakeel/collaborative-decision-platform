import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { Badge, EmptyState, Spinner } from '../../components/ui';

export function ReviewWorkspacePage() {
  const { orgId } = useParams();
  const { data, isLoading } = useQuery({
    queryKey: ['reviews', 'queue', orgId],
    queryFn: () => api.reviews.queue(orgId!),
    enabled: !!orgId,
  });
  if (isLoading) return <Spinner large />;
  if (!data || data.decisions.length === 0) {
    return (
      <div className="container-wide">
        <h1 style={{ marginTop: 0 }}>Review queue</h1>
        <EmptyState title="Nothing to review" description="Decisions submitted for review by others will appear here." />
      </div>
    );
  }
  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Review queue</h1>
      <div className="card">
        {data.decisions.map((item) => (
          <div key={item.decision.id} className="list-row">
            <div>
              <Link to={`/app/organizations/${orgId}/decisions/${item.decision.id}`} style={{ fontWeight: 500 }}>
                DEC-{String(item.decision.sequence_num).padStart(4, '0')} · {item.decision.title}
              </Link>
              <div className="small muted" style={{ marginTop: 4 }}>
                <Badge variant={item.decision.impact}>{item.decision.impact}</Badge>{' '}
                v{item.decision.current_version}
                {item.my_verdict_on_current_version && (
                  <span style={{ marginLeft: 8 }}>
                    <Badge variant="accepted">you: {item.my_verdict_on_current_version}</Badge>
                  </span>
                )}
              </div>
            </div>
            <div className="small muted">
              submitted {item.decision.submitted_at ? new Date(item.decision.submitted_at).toLocaleDateString() : '—'}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}