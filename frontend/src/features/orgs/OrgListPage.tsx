import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../../lib/api';
import { Badge, EmptyState, Spinner } from '../../components/ui';

export function OrgListPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['orgs'],
    queryFn: () => api.orgs.list(),
  });
  if (isLoading) return <Spinner large />;
  const orgs = data?.organizations || [];
  return (
    <div className="container-wide">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20 }}>
        <h1 style={{ margin: 0, fontSize: 22 }}>Your organizations</h1>
        <Link to="/app/organizations/new" className="btn btn-primary">New organization</Link>
      </div>
      {orgs.length === 0 ? (
        <EmptyState
          title="No organizations yet"
          description="Create one to start recording decisions."
          action={<Link to="/app/organizations/new" className="btn btn-primary">Create organization</Link>}
        />
      ) : (
        <div className="card">
          {orgs.map((o) => (
            <div key={o.id} className="list-row">
              <div>
                <Link to={`/app/organizations/${o.id}/decisions`} style={{ fontWeight: 600 }}>
                  {o.name}
                </Link>
                <div className="small muted">/{o.slug} · <Badge>{o.my_role}</Badge>
                  {o.is_verified_org && <span style={{ marginLeft: 6 }}><Badge variant="accepted">Verified</Badge></span>}
                  {o.status !== 'active' && <span style={{ marginLeft: 6 }}><Badge variant="rejected">{o.status}</Badge></span>}
                </div>
              </div>
              <Link to={`/app/organizations/${o.id}/decisions`} className="btn btn-sm">Open</Link>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}