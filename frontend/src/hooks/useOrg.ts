import { useQuery } from '@tanstack/react-query';
import { api } from '../lib/api';
import { can, type Permission } from '../lib/permissions';
import type { OrganizationResponse, SettingsResponse } from '../lib/types';

export function useOrg(orgId: string | undefined) {
  const orgQuery = useQuery({
    queryKey: ['org', orgId],
    queryFn: () => api.orgs.get(orgId!),
    enabled: !!orgId,
    retry: (count, err) => {
      if ((err as { status?: number }).status === 404 || (err as { status?: number }).status === 403) return false;
      return count < 2;
    },
  });
  const settingsQuery = useQuery({
    queryKey: ['org-settings', orgId],
    queryFn: () => api.orgs.getSettings(orgId!),
    enabled: !!orgId && !!orgQuery.data,
  });

  const org: OrganizationResponse | undefined = orgQuery.data;
  const settings: SettingsResponse | undefined = settingsQuery.data;
  const canDo = (p: Permission) => can(org?.my_role, p, settings);

  return {
    org, settings,
    isLoading: orgQuery.isLoading || settingsQuery.isLoading,
    error: orgQuery.error,
    can: canDo,
    refetch: () => { orgQuery.refetch(); settingsQuery.refetch(); },
  };
}