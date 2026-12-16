import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { api } from '../../lib/api';
import { Button, Field, Input } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';

const schema = z.object({
  name: z.string().min(1).max(200),
  slug: z.string().min(3).max(100).regex(/^[a-z0-9][a-z0-9-]{1,98}[a-z0-9]$/, 'Lowercase letters, numbers, dashes'),
});

export function CreateOrgPage() {
  const toast = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { register, handleSubmit, formState: { errors } } = useForm<{ name: string; slug: string }>({ resolver: zodResolver(schema) });

  const mutation = useMutation({
    mutationFn: (data: { name: string; slug: string }) => api.orgs.create(data),
    onSuccess: (org) => {
      qc.invalidateQueries({ queryKey: ['orgs'] });
      toast.show('Organization created', 'success');
      navigate(`/app/organizations/${org.id}/decisions`);
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  return (
    <div className="container">
      <h1 style={{ marginTop: 0 }}>New organization</h1>
      <form className="card" onSubmit={handleSubmit((data) => mutation.mutate(data))}>
        <Field label="Name" error={errors.name?.message}>
          <Input {...register('name')} />
        </Field>
        <Field label="Slug" error={errors.slug?.message} hint="Lowercase letters, numbers, dashes (3–100 chars)">
          <Input {...register('slug')} />
        </Field>
        <Button type="submit" variant="primary" disabled={mutation.isPending}>
          {mutation.isPending ? 'Creating…' : 'Create'}
        </Button>
      </form>
    </div>
  );
}