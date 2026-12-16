import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { Button, ConfirmDialog, Field, Input, Select, Spinner } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';
import { useState } from 'react';

export function OrgSettingsPage() {
  const { orgId } = useParams();
  const { org, settings, can } = useOrg(orgId);
  const toast = useToast();
  const qc = useQueryClient();
  const [name, setName] = useState(org?.name || '');
  const [confirmDelete, setConfirmDelete] = useState(false);

  const update = useMutation({
    mutationFn: (data: { name?: string }) => api.orgs.update(orgId!, data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['org', orgId] }); toast.show('Saved', 'success'); },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });
  const updateSettings = useMutation({
    mutationFn: (data: Record<string, unknown>) => api.orgs.updateSettings(orgId!, data as never),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['org-settings', orgId] }); toast.show('Settings updated', 'success'); },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });
  const suspend = useMutation({
    mutationFn: () => api.orgs.suspend(orgId!),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['org', orgId] }); toast.show('Suspended', 'success'); },
  });
  const restore = useMutation({
    mutationFn: () => api.orgs.restore(orgId!),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['org', orgId] }); toast.show('Restored', 'success'); },
  });
  const requestDelete = useMutation({
    mutationFn: () => api.orgs.requestDelete(orgId!),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['org', orgId] }); toast.show('Deletion scheduled in 30 days', 'success'); setConfirmDelete(false); },
  });
  const cancelDelete = useMutation({
    mutationFn: () => api.orgs.cancelDelete(orgId!),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['org', orgId] }); toast.show('Deletion cancelled', 'success'); },
  });

  if (!org || !settings) return <Spinner large />;
  const canManage = can('manage_settings');
  const isOwner = can('suspend_org');

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Organization settings</h1>
      {canManage && (
        <div className="card">
          <h2 className="card-title">Profile</h2>
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Button variant="primary" onClick={() => update.mutate({ name })} disabled={update.isPending}>Save name</Button>
        </div>
      )}
      <div className="card">
        <h2 className="card-title">Policies</h2>
        <label style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
          <input type="checkbox" checked={settings.allow_reviewer_invites}
            disabled={!canManage || updateSettings.isPending}
            onChange={(e) => updateSettings.mutate({ allow_reviewer_invites: e.target.checked })} />
          <span>Allow reviewers to invite members (members & viewers only)</span>
        </label>
        <label style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
          <input type="checkbox" checked={settings.allow_owner_edit_others_draft}
            disabled={!canManage || updateSettings.isPending}
            onChange={(e) => updateSettings.mutate({ allow_owner_edit_others_draft: e.target.checked })} />
          <span>Allow owners to edit other members' drafts</span>
        </label>
        <label style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
          <input type="checkbox" checked={settings.allow_reviewer_audit_view}
            disabled={!canManage || updateSettings.isPending}
            onChange={(e) => updateSettings.mutate({ allow_reviewer_audit_view: e.target.checked })} />
          <span>Allow reviewers to view audit logs</span>
        </label>
        <label style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
          <input type="checkbox" checked={settings.auto_join_enabled}
            disabled={!canManage || !org.is_verified_org || updateSettings.isPending}
            onChange={(e) => updateSettings.mutate({ auto_join_enabled: e.target.checked })} />
          <span>Auto-join verified-domain users (requires verified domain)</span>
        </label>
        <Field label="Auto-join role">
          <Select value={settings.auto_join_role}
            disabled={!canManage || !settings.auto_join_enabled || updateSettings.isPending}
            onChange={(e) => updateSettings.mutate({ auto_join_role: e.target.value })}>
            <option value="viewer">viewer</option>
            <option value="member">member</option>
            <option value="reviewer">reviewer</option>
          </Select>
        </Field>
      </div>
      {isOwner && (
        <div className="card">
          <h2 className="card-title">Danger zone</h2>
          {org.status === 'active' && (
            <Button variant="danger" onClick={() => suspend.mutate()} disabled={suspend.isPending}>
              Suspend organization
            </Button>
          )}
          {org.status === 'suspended' && (
            <Button onClick={() => restore.mutate()} disabled={restore.isPending}>
              Restore organization
            </Button>
          )}
          {org.status === 'active' && (
            <Button variant="danger" style={{ marginLeft: 8 }} onClick={() => setConfirmDelete(true)}>
              Request deletion
            </Button>
          )}
          {org.status === 'pending_deletion' && (
            <Button onClick={() => cancelDelete.mutate()} disabled={cancelDelete.isPending}>
              Cancel deletion
            </Button>
          )}
        </div>
      )}
      {confirmDelete && (
        <ConfirmDialog
          title="Delete organization"
          message="The organization will be scheduled for deletion in 30 days. You can cancel during this window."
          confirmLabel="Schedule deletion" danger
          onConfirm={() => requestDelete.mutateAsync()}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
    </div>
  );
}