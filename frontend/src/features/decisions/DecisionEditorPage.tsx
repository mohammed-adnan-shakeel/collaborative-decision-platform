import { useEffect } from 'react';
import { useForm, Controller } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../../lib/api';
import { useOrg } from '../../hooks/useOrg';
import { useAuth } from '../../contexts/AuthContext';
import { Button, Field, Input, Select, Spinner, TagInput, TextArea } from '../../components/ui';
import { useToast } from '../../contexts/ToastContext';
import type { DecisionInfo } from '../../lib/types';

const schema = z.object({
  title: z.string().min(1).max(500),
  impact: z.enum(['low', 'medium', 'high', 'critical']),
  context_md: z.string(),
  options_md: z.string(),
  decision_md: z.string(),
  consequences_md: z.string(),
  tags: z.array(z.string()),
});

type FormValues = z.infer<typeof schema>;

export function DecisionEditorPage() {
  const { orgId, decisionId } = useParams();
  const isEdit = !!decisionId;
  const { can } = useOrg(orgId);
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: existing, isLoading } = useQuery({
    queryKey: ['decision', orgId, decisionId],
    queryFn: () => api.decisions.get(orgId!, decisionId!),
    enabled: isEdit && !!decisionId,
  });

  const { register, handleSubmit, control, reset, formState: { errors } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: '', impact: 'medium',
      context_md: '', options_md: '', decision_md: '', consequences_md: '',
      tags: [],
    },
  });

  useEffect(() => {
    if (existing) {
      reset({
        title: existing.title,
        impact: existing.impact,
        context_md: existing.context_md,
        options_md: existing.options_md,
        decision_md: existing.decision_md,
        consequences_md: existing.consequences_md,
        tags: existing.tags,
      });
    }
  }, [existing, reset]);

  const saveDraft = useMutation({
    mutationFn: async (values: FormValues): Promise<DecisionInfo> => {
      if (isEdit) {
        return api.decisions.update(orgId!, decisionId!, existing!.version_lock, values);
      }
      return api.decisions.create(orgId!, values);
    },
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['decisions', orgId] });
      qc.invalidateQueries({ queryKey: ['decision', orgId, d.id] });
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  const submitForReview = useMutation({
    mutationFn: async (id: string) => api.decisions.submit(orgId!, id),
    onSuccess: (_d, id) => {
      qc.invalidateQueries({ queryKey: ['decisions', orgId] });
      qc.invalidateQueries({ queryKey: ['decision', orgId, id] });
      toast.show('Submitted for review', 'success');
      navigate(`/app/organizations/${orgId}/decisions/${id}`);
    },
    onError: (err) => toast.show((err as Error).message, 'error'),
  });

  if (isEdit && isLoading) return <Spinner large />;
  if (isEdit && existing && existing.status !== 'draft') {
    return (
      <div className="container">
        <p>This decision is not a draft and cannot be edited. Current status: <strong>{existing.status}</strong>.</p>
      </div>
    );
  }
  if (isEdit && existing) {
    const isAuthor = existing.author_id === user?.id;
    const canEdit = isAuthor || can('edit_others_draft');
    if (!canEdit) {
      return <div className="container"><p>You don't have permission to edit this draft.</p></div>;
    }
  }

  async function onSubmit(values: FormValues) {
    const d = await saveDraft.mutateAsync(values);
      toast.show('Saved', 'success');
      if (!isEdit) navigate(`/app/organizations/${orgId}/decisions/${d.id}`);
  }

  async function onSubmitAndSubmit(values: FormValues) {
    const d = await saveDraft.mutateAsync(values);
    await submitForReview.mutateAsync(d.id);
  }

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>{isEdit ? 'Edit draft' : 'New decision'}</h1>
      <form className="card">
        <Field label="Title" error={errors.title?.message}>
          <Input {...register('title')} />
        </Field>
        <Field label="Impact" error={errors.impact?.message}>
          <Select {...register('impact')}>
            <option value="low">low</option>
            <option value="medium">medium</option>
            <option value="high">high</option>
            <option value="critical">critical</option>
          </Select>
        </Field>
        <Field label="Context" error={errors.context_md?.message} hint="Markdown supported">
          <TextArea rows={5} {...register('context_md')} />
        </Field>
        <Field label="Options considered" error={errors.options_md?.message}>
          <TextArea rows={5} {...register('options_md')} />
        </Field>
        <Field label="Decision" error={errors.decision_md?.message}>
          <TextArea rows={5} {...register('decision_md')} />
        </Field>
        <Field label="Consequences" error={errors.consequences_md?.message}>
          <TextArea rows={5} {...register('consequences_md')} />
        </Field>
        <Field label="Tags">
          <Controller
            control={control} name="tags"
            render={({ field }) => (
              <TagInput value={field.value} onChange={field.onChange} />
            )}
          />
        </Field>
        <div className="row-gap" style={{ marginTop: 16 }}>
          <Button type="button" onClick={handleSubmit(onSubmit)} disabled={saveDraft.isPending}>
            {saveDraft.isPending ? 'Saving…' : 'Save draft'}
          </Button>
          <Button type="button" variant="primary"
            onClick={handleSubmit(onSubmitAndSubmit)}
            disabled={saveDraft.isPending || submitForReview.isPending}>
            {submitForReview.isPending ? 'Submitting…' : 'Save and submit for review'}
          </Button>
        </div>
      </form>
    </div>
  );
}