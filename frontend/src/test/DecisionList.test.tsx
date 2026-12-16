import { describe, it, expect, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { renderWithProviders } from './helpers';
import { DecisionListPage } from '../features/decisions/DecisionListPage';

describe('DecisionListPage', () => {
  it('renders list from API', async () => {
    vi.stubGlobal('fetch', vi.fn((url: string) => {
      if (url.includes('/organizations/org-1')) {
        return Promise.resolve(new Response(JSON.stringify({
          decisions: [
            {
              id: 'd1', organization_id: 'org-1', sequence_num: 1,
              title: 'Adopt PostgreSQL', status: 'accepted', impact: 'high',
              context_md: '', options_md: '', decision_md: '', consequences_md: '',
              author_id: 'u1', current_version: 1, version_lock: 1,
              is_public: false, public_slug: null,
              supersedes_decision_id: null, superseded_by_id: null,
              rejection_reason: null, tags: [],
              created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
              submitted_at: null, accepted_at: null, rejected_at: null, superseded_at: null,
            },
          ],
          total: 1, limit: 20, offset: 0,
        }), { status: 200, headers: { 'content-type': 'application/json' } }));
      }
      return Promise.resolve(new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } }));
    }));

    renderWithProviders(
      <Routes>
        <Route path="/org/:orgId/decisions" element={<DecisionListPage />} />
      </Routes>,
      { route: '/org/org-1/decisions' }
    );

    await waitFor(() => expect(screen.getByText(/Adopt PostgreSQL/)).toBeInTheDocument());
    expect(screen.getByText(/DEC-0001/)).toBeInTheDocument();
  });
});