import { type ReactNode } from 'react';
import { Link, NavLink, useNavigate, useParams } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { useOrg } from '../hooks/useOrg';
import { Button } from '../components/ui';

export function AuthLayout({ children, title }: { children: ReactNode; title: string }) {
  return (
    <div className="layout-auth">
      <div className="container" style={{ width: '100%', maxWidth: 420 }}>
        <div style={{ textAlign: 'center', marginBottom: 24 }}>
          <Link to="/" style={{ fontSize: 20, fontWeight: 700, color: 'var(--text)' }}>
            CDAP
          </Link>
          <div className="muted small">Decision & Architecture Log</div>
        </div>
        <div className="card">
          <h1 className="card-title">{title}</h1>
          {children}
        </div>
      </div>
    </div>
  );
}

export function PublicLayout({ children }: { children: ReactNode }) {
  return (
    <div className="layout-public">
      <div className="container-wide">
        <div style={{ marginBottom: 24 }}>
          <Link to="/" style={{ fontSize: 16, fontWeight: 600, color: 'var(--text)' }}>CDAP</Link>
          <span className="muted small" style={{ marginLeft: 8 }}>Public decision</span>
        </div>
        {children}
      </div>
    </div>
  );
}

export function AppLayout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const { orgId } = useParams();
  const { org } = useOrg(orgId);

  async function handleLogout() {
    await logout();
    navigate('/login');
  }

  return (
    <div className="layout-app">
      <nav>
        <div style={{ marginBottom: 24 }}>
          <Link to="/app" style={{ fontSize: 16, fontWeight: 700, color: 'var(--text)' }}>CDAP</Link>
        </div>
        {org && (
          <div className="nav-section">
            <h4>Organization</h4>
            <div style={{ marginBottom: 8, fontWeight: 500 }}>{org.name}</div>
            <div className="small muted" style={{ marginBottom: 8 }}>Your role: {org.my_role}</div>
            <NavLink to={`/app/organizations/${org.id}/decisions`} className="nav-link">Decisions</NavLink>
            <NavLink to={`/app/organizations/${org.id}/reviews`} className="nav-link">Reviews</NavLink>
            <NavLink to={`/app/organizations/${org.id}/search`} className="nav-link">Search</NavLink>
            <NavLink to={`/app/organizations/${org.id}/members`} className="nav-link">Members</NavLink>
            <NavLink to={`/app/organizations/${org.id}/invitations`} className="nav-link">Invitations</NavLink>
            <NavLink to={`/app/organizations/${org.id}/domains`} className="nav-link">Domains</NavLink>
            <NavLink to={`/app/organizations/${org.id}/audit`} className="nav-link">Audit</NavLink>
            <NavLink to={`/app/organizations/${org.id}/settings`} className="nav-link">Settings</NavLink>
          </div>
        )}
        <div className="nav-section">
          <h4>Account</h4>
          <NavLink to="/app/organizations" className="nav-link" end>All organizations</NavLink>
          <NavLink to="/app/account" className="nav-link">Account</NavLink>
          <NavLink to="/app/transfers" className="nav-link">Pending transfers</NavLink>
        </div>
        <div style={{ marginTop: 32, fontSize: 12, color: 'var(--muted)' }}>
          <div>{user?.email}</div>
          <Button size="sm" onClick={handleLogout} style={{ marginTop: 8 }}>Log out</Button>
        </div>
      </nav>
      <main>{children}</main>
    </div>
  );
}