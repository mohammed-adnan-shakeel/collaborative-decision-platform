import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props { children: ReactNode; }
interface State { hasError: boolean; error?: Error; }

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Client-side error logging hook. Replace with Sentry/Cloud Logging in prod.
    console.error('Unhandled render error', { error: error.message, componentStack: info.componentStack });
  }

  render(): ReactNode {
    if (!this.state.hasError) return this.props.children;
    return (
      <div style={{ padding: 32, maxWidth: 560, margin: '0 auto' }}>
        <div className="card">
          <h1 style={{ marginTop: 0 }}>Something went wrong</h1>
          <p className="muted">An unexpected error occurred while rendering this page.</p>
          <div className="row-gap" style={{ marginTop: 16 }}>
            <button className="btn btn-primary" onClick={() => window.location.reload()}>
              Reload page
            </button>
            <a className="btn" href="/app/organizations">Back to organizations</a>
          </div>
        </div>
      </div>
    );
  }
}