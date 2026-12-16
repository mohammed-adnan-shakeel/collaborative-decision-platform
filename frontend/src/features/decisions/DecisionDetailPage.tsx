import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { useOrg } from "../../hooks/useOrg";
import { useAuth } from "../../contexts/AuthContext";
import {
  Badge,
  Button,
  ConfirmDialog,
  Field,
  Modal,
  Spinner,
  TextArea,
} from "../../components/ui";
import { useToast } from "../../contexts/ToastContext";
import { MarkdownView } from "../../components/MarkdownView";
import type { Verdict } from "../../lib/types";

export function DecisionDetailPage() {
  const { orgId, decisionId } = useParams();
  const { can, org } = useOrg(orgId);
  const { user } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const [reviewModal, setReviewModal] = useState<Verdict | null>(null);
  const [reviewComment, setReviewComment] = useState("");

  const { data: decision, isLoading } = useQuery({
    queryKey: ["decision", orgId, decisionId],
    queryFn: () => api.decisions.get(orgId!, decisionId!),
    enabled: !!orgId && !!decisionId,
  });
  const { data: reviews } = useQuery({
    queryKey: ["reviews", orgId, decisionId],
    queryFn: () => api.reviews.listForDecision(orgId!, decisionId!),
    enabled: !!orgId && !!decisionId,
  });
  const { data: versions } = useQuery({
    queryKey: ["versions", orgId, decisionId],
    queryFn: () => api.decisions.listVersions(orgId!, decisionId!),
    enabled: !!orgId && !!decisionId && !!decision,
  });
  useQuery({
    queryKey: ["comments", orgId, decisionId],
    queryFn: () => api.comments.list(orgId!, decisionId!),
    enabled: !!orgId && !!decisionId && !!decision,
  });

  const submit = useMutation({
    mutationFn: () => api.decisions.submit(orgId!, decisionId!),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["decision", orgId, decisionId] });
      toast.show("Submitted", "success");
    },
    onError: (err) => toast.show((err as Error).message, "error"),
  });
  const del = useMutation({
    mutationFn: () => api.decisions.delete(orgId!, decisionId!),
    onSuccess: () => {
      navigate(`/app/organizations/${orgId}/decisions`);
    },
  });
  const publish = useMutation({
    mutationFn: () => api.decisions.publish(orgId!, decisionId!),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["decision", orgId, decisionId] });
      toast.show("Published", "success");
    },
    onError: (err) => toast.show((err as Error).message, "error"),
  });
  const revokePublic = useMutation({
    mutationFn: () => api.decisions.revokePublic(orgId!, decisionId!),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["decision", orgId, decisionId] });
      toast.show("Public visibility revoked", "success");
      setConfirmRevoke(false);
    },
  });
  const submitReview = useMutation({
    mutationFn: (verdict: Verdict) =>
      api.reviews.submit(orgId!, decisionId!, {
        decision_version: decision!.current_version,
        verdict,
        comment: reviewComment || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["decision", orgId, decisionId] });
      qc.invalidateQueries({ queryKey: ["reviews", orgId, decisionId] });
      qc.invalidateQueries({ queryKey: ["reviews", "queue", orgId] });
      toast.show("Review submitted", "success");
      setReviewModal(null);
      setReviewComment("");
    },
    onError: (err) => toast.show((err as Error).message, "error"),
  });

  if (isLoading || !decision) return <Spinner large />;

  const isAuthor = decision.author_id === user?.id;
  const canEdit =
    decision.status === "draft" && (isAuthor || can("edit_others_draft"));
  const canSubmit =
    decision.status === "draft" && (isAuthor || can("edit_others_draft"));
  const canReview =
    decision.status === "in_review" && can("review_decision") && !isAuthor;
  const canPublish =
    (decision.status === "accepted" || decision.status === "superseded") &&
    can("manage_public_visibility") &&
    !decision.is_public;
  const canRevokePublic = decision.is_public && can("manage_public_visibility");
  const publicUrl = decision.public_slug
    ? `${window.location.origin}/public/decisions/${decision.public_slug}`
    : null;

  return (
    <div className="container-wide">
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          marginBottom: 16,
        }}
      >
        <div>
          <div className="small muted">
            DEC-{String(decision.sequence_num).padStart(4, "0")}
          </div>
          <h1 style={{ margin: "4px 0" }}>{decision.title}</h1>
          <div className="row-gap">
            <Badge variant={decision.status}>
              {decision.status.replace("_", " ")}
            </Badge>
            <Badge variant={decision.impact}>{decision.impact}</Badge>
            <span className="small muted">v{decision.current_version}</span>
            {decision.is_public && <Badge variant="accepted">public</Badge>}
          </div>
        </div>
        <div className="row-gap">
          {canEdit && (
            <Link
              to={`/app/organizations/${orgId}/decisions/${decisionId}/edit`}
              className="btn btn-sm"
            >
              Edit draft
            </Link>
          )}
          {canSubmit && (
            <Button
              size="sm"
              variant="primary"
              onClick={() => submit.mutate()}
              disabled={submit.isPending}
            >
              {submit.isPending ? "Submitting…" : "Submit for review"}
            </Button>
          )}
          {decision.status === "draft" &&
            (isAuthor || can("edit_others_draft")) && (
              <Button
                size="sm"
                variant="danger"
                onClick={() => setConfirmDelete(true)}
              >
                Delete draft
              </Button>
            )}
          {canPublish && (
            <Button
              size="sm"
              variant="primary"
              onClick={() => publish.mutate()}
              disabled={publish.isPending}
            >
              Publish
            </Button>
          )}
          {canRevokePublic && (
            <Button
              size="sm"
              variant="danger"
              onClick={() => setConfirmRevoke(true)}
            >
              Revoke public
            </Button>
          )}
        </div>
      </div>

      {decision.is_public && publicUrl && (
        <div className="card" style={{ marginBottom: 16 }}>
          <strong>Public URL:</strong>{" "}
          <a href={publicUrl} target="_blank" rel="noreferrer">
            {publicUrl}
          </a>
        </div>
      )}

      {canReview && (
        <div className="card" style={{ marginBottom: 16 }}>
          <h2 className="card-title">Submit review</h2>
          <div className="row-gap">
            <Button variant="primary" onClick={() => setReviewModal("approve")}>
              Approve
            </Button>
            <Button onClick={() => setReviewModal("request_changes")}>
              Request changes
            </Button>
            <Button variant="danger" onClick={() => setReviewModal("reject")}>
              Reject
            </Button>
          </div>
        </div>
      )}

      {decision.status === "rejected" && decision.rejection_reason && (
        <div
          className="card"
          style={{ marginBottom: 16, borderLeft: "3px solid var(--danger)" }}
        >
          <strong>Rejected:</strong> {decision.rejection_reason}
        </div>
      )}

      <div className="card">
        <h2 className="card-title">Context</h2>
        {decision.context_md ? (
          <MarkdownView source={decision.context_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Options considered</h2>
        {decision.options_md ? (
          <MarkdownView source={decision.options_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Decision</h2>
        {decision.decision_md ? (
          <MarkdownView source={decision.decision_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Consequences</h2>
        {decision.consequences_md ? (
          <MarkdownView source={decision.consequences_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>
      {decision.tags.length > 0 && (
        <div className="card">
          <h2 className="card-title">Tags</h2>
          <div className="row-gap" style={{ flexWrap: "wrap" }}>
            {decision.tags.map((t) => (
              <Badge key={t}>{t}</Badge>
            ))}
          </div>
        </div>
      )}

      {(reviews?.reviews.length ?? 0) > 0 && (
        <div className="card">
          <h2 className="card-title">Review history</h2>
          {reviews!.reviews.map((r) => (
            <div key={r.id} className="list-row">
              <div>
                <Badge
                  variant={
                    r.verdict === "approve"
                      ? "accepted"
                      : r.verdict === "reject"
                        ? "rejected"
                        : "draft"
                  }
                >
                  {r.verdict}
                </Badge>{" "}
                <span className="small muted">
                  v{r.decision_version} ·{" "}
                  {new Date(r.created_at).toLocaleString()}
                </span>
                {r.comment && <div style={{ marginTop: 4 }}>{r.comment}</div>}
              </div>
            </div>
          ))}
        </div>
      )}

      {(versions?.versions.length ?? 0) > 0 && (
        <div className="card">
          <h2 className="card-title">Version history</h2>
          {versions!.versions.map((v) => (
            <div key={v.id} className="list-row">
              <div>
                <strong>v{v.version_number}</strong>{" "}
                <span className="small muted">
                  {v.change_reason} · {new Date(v.created_at).toLocaleString()}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      <CommentsSection
        orgId={orgId!}
        decisionId={decisionId!}
        canComment={can("comment")}
      />

      <div className="row-gap" style={{ marginTop: 16 }}>
        <a
          className="btn btn-sm"
          href={api.decisions.exportUrl(orgId!, decisionId!, "markdown")}
          onClick={(e) => {
            e.preventDefault();
            handleDownload(orgId!, decisionId!, "markdown", toast);
          }}
        >
          Export Markdown
        </a>
        <a
          className="btn btn-sm"
          href={api.decisions.exportUrl(orgId!, decisionId!, "json")}
          onClick={(e) => {
            e.preventDefault();
            handleDownload(orgId!, decisionId!, "json", toast);
          }}
        >
          Export JSON
        </a>
      </div>

      {confirmDelete && (
        <ConfirmDialog
          title="Delete draft"
          message="This draft will be hidden from the registry."
          confirmLabel="Delete"
          danger
          onConfirm={() => del.mutateAsync()}
          onCancel={() => setConfirmDelete(false)}
        />
      )}
      {confirmRevoke && (
        <ConfirmDialog
          title="Revoke public access"
          message="The public page will stop working immediately."
          confirmLabel="Revoke"
          danger
          onConfirm={() => revokePublic.mutateAsync()}
          onCancel={() => setConfirmRevoke(false)}
        />
      )}
      {reviewModal && (
        <Modal
          title={`Review: ${reviewModal}`}
          onClose={() => setReviewModal(null)}
          actions={
            <>
              <Button onClick={() => setReviewModal(null)}>Cancel</Button>
              <Button
                variant={
                  reviewModal === "approve"
                    ? "primary"
                    : reviewModal === "reject"
                      ? "danger"
                      : "default"
                }
                disabled={submitReview.isPending}
                onClick={() => submitReview.mutate(reviewModal)}
              >
                {submitReview.isPending ? "Submitting…" : "Submit review"}
              </Button>
            </>
          }
        >
          <p className="small muted">
            You are reviewing version v{decision.current_version}.
          </p>
          <Field
            label={
              reviewModal === "approve"
                ? "Comment (optional)"
                : "Comment (required)"
            }
          >
            <TextArea
              rows={4}
              value={reviewComment}
              onChange={(e) => setReviewComment(e.target.value)}
            />
          </Field>
        </Modal>
      )}
      {org && org.status !== "active" && (
        <p className="small muted" style={{ marginTop: 16 }}>
          Organization status: {org.status}
        </p>
      )}
    </div>
  );
}

async function handleDownload(
  orgId: string,
  decisionId: string,
  format: "markdown" | "json",
  toast: { show: (m: string, k?: "success" | "error" | "info") => void },
) {
  try {
    const content = await api.decisions.exportFetch(orgId, decisionId, format);
    const blob = new Blob([content], {
      type: format === "markdown" ? "text/markdown" : "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `decision-${decisionId.slice(0, 8)}.${format === "markdown" ? "md" : "json"}`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    toast.show((err as Error).message, "error");
  }
}

function CommentsSection({
  orgId,
  decisionId,
  canComment,
}: {
  orgId: string;
  decisionId: string;
  canComment: boolean;
}) {
  const toast = useToast();
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["comments", orgId, decisionId],
    queryFn: () => api.comments.list(orgId, decisionId),
  });
  const [body, setBody] = useState("");
  const [replyTo, setReplyTo] = useState<string | null>(null);
  const create = useMutation({
    mutationFn: () =>
      api.comments.create(orgId, decisionId, body, replyTo || undefined),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["comments", orgId, decisionId] });
      setBody("");
      setReplyTo(null);
    },
    onError: (err) => toast.show((err as Error).message, "error"),
  });

  return (
    <div className="card">
      <h2 className="card-title">Discussion</h2>
      {!data || data.comments.length === 0 ? (
        <p className="muted">No comments yet.</p>
      ) : (
        <div style={{ marginBottom: 16 }}>
          {data.comments
            .filter((c) => !c.parent_comment_id)
            .map((c) => (
              <div key={c.id} style={{ marginBottom: 12 }}>
                <CommentRow
                  c={c}
                  canReply={canComment}
                  onReply={(id) => setReplyTo(id)}
                />
                {data.comments
                  .filter((r) => r.parent_comment_id === c.id)
                  .map((r) => (
                    <div key={r.id} style={{ marginLeft: 24, marginTop: 8 }}>
                      <CommentRow
                        c={r}
                        canReply={canComment}
                        onReply={(id) => setReplyTo(id)}
                      />
                    </div>
                  ))}
              </div>
            ))}
        </div>
      )}
      {canComment && (
        <div>
          {replyTo && (
            <div className="small muted" style={{ marginBottom: 4 }}>
              Replying to comment ·{" "}
              <button className="btn-link" onClick={() => setReplyTo(null)}>
                cancel
              </button>
            </div>
          )}
          <TextArea
            rows={3}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Add a comment…"
          />
          <Button
            style={{ marginTop: 8 }}
            variant="primary"
            onClick={() => create.mutate()}
            disabled={!body.trim() || create.isPending}
          >
            {create.isPending ? "Posting…" : "Post comment"}
          </Button>
        </div>
      )}
    </div>
  );
}

function CommentRow({
  c,
  canReply,
  onReply,
}: {
  c: {
    id: string;
    author: { full_name: string };
    body: string | null;
    is_deleted: boolean;
    created_at: string;
  };
  canReply: boolean;
  onReply: (id: string) => void;
}) {
  return (
    <div>
      <div className="small">
        <strong>{c.author.full_name}</strong>{" "}
        <span className="muted">{new Date(c.created_at).toLocaleString()}</span>
      </div>
      {c.is_deleted ? (
        <div className="muted" style={{ fontStyle: "italic" }}>
          (deleted)
        </div>
      ) : (
        <div className="pre-wrap">{c.body}</div>
      )}
      {canReply && !c.is_deleted && (
        <button
          className="btn-link small"
          onClick={() => onReply(c.id)}
          style={{ marginTop: 4 }}
        >
          Reply
        </button>
      )}
    </div>
  );
}
