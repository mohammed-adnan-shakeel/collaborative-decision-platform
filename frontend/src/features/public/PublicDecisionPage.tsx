import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { api } from "../../lib/api";
import { PublicLayout } from "../../layouts/layouts";
import { Badge, Spinner } from "../../components/ui";
import { MarkdownView } from "../../components/MarkdownView";

export function PublicDecisionPage() {
  const { slug } = useParams();
  const { data, isLoading, error } = useQuery({
    queryKey: ["public", slug],
    queryFn: () => api.public.getDecision(slug!),
    enabled: !!slug,
    retry: false,
  });

  if (isLoading)
    return (
      <PublicLayout>
        <Spinner large />
      </PublicLayout>
    );
  if (error || !data) {
    return (
      <PublicLayout>
        <div className="card">
          <h1 style={{ marginTop: 0 }}>Decision not found</h1>
          <p className="muted">
            This decision is either not public or has been revoked.
          </p>
          <Link to="/">Go home</Link>
        </div>
      </PublicLayout>
    );
  }

  return (
    <PublicLayout>
      <div className="card">
        <div className="small muted">
          DEC-{String(data.sequence_num).padStart(4, "0")}
        </div>
        <h1 style={{ margin: "4px 0" }}>{data.title}</h1>
        <div className="row-gap" style={{ marginBottom: 16 }}>
          <Badge variant={data.status}>{data.status.replace("_", " ")}</Badge>
          <Badge variant={data.impact}>{data.impact}</Badge>
          <span className="small muted">{data.organization.name}</span>
          <span className="small muted">· {data.author.full_name}</span>
          {data.accepted_at && (
            <span className="small muted">
              · accepted {new Date(data.accepted_at).toLocaleDateString()}
            </span>
          )}
        </div>
        {data.superseded_by_public_slug && (
          <div
            className="card"
            style={{ borderLeft: "3px solid var(--warning)", marginBottom: 16 }}
          >
            This decision has been superseded.{" "}
            <Link to={`/public/decisions/${data.superseded_by_public_slug}`}>
              View successor →
            </Link>
          </div>
        )}
      </div>
      <div className="card">
        <h2 className="card-title">Context</h2>
        {data.context_md ? (
          <MarkdownView source={data.context_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Options considered</h2>
        {data.options_md ? (
          <MarkdownView source={data.options_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Decision</h2>
        {data.decision_md ? (
          <MarkdownView source={data.decision_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Consequences</h2>
        {data.consequences_md ? (
          <MarkdownView source={data.consequences_md} />
        ) : (
          <span className="muted">(empty)</span>
        )}
      </div>
      {data.tags.length > 0 && (
        <div className="card">
          <h2 className="card-title">Tags</h2>
          <div className="row-gap" style={{ flexWrap: "wrap" }}>
            {data.tags.map((t) => (
              <Badge key={t}>{t}</Badge>
            ))}
          </div>
        </div>
      )}
    </PublicLayout>
  );
}
