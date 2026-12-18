import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useAuth } from "../../contexts/AuthContext";
import { Badge, Button, ConfirmDialog, Spinner } from "../../components/ui";
import { useToast } from "../../contexts/ToastContext";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

export function AccountPage() {
  const { user } = useAuth();
  const toast = useToast();
  const qc = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const [toRevoke, setToRevoke] = useState<string | null>(null);
  const [linkingGoogle, setLinkingGoogle] = useState(false);

  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => api.auth.listSessions(),
  });
  const methods = useQuery({
    queryKey: ["auth-methods"],
    queryFn: () => api.auth.listAuthMethods(),
  });

  const hasGoogle = Boolean(
    methods.data?.methods.some((m) => m.provider === "google"),
  );

  useEffect(() => {
    const linked = searchParams.get("linked");
    const oauthError =
      searchParams.get("oauth_error") || searchParams.get("error");

    if (!linked && !oauthError) return;

    if (linked === "ok") {
      toast.show("Google account linked.", "success");
      qc.invalidateQueries({ queryKey: ["auth-methods"] });
    } else if (oauthError) {
      toast.show(oauthError, "error");
    }

    setLinkingGoogle(false);
    setSearchParams({}, { replace: true });
  }, [searchParams, setSearchParams, qc, toast]);

  const revoke = useMutation({
    mutationFn: (id: string) => api.auth.revokeSession(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sessions"] });
      toast.show("Session revoked", "success");
      setToRevoke(null);
    },
    onError: (err) => toast.show((err as Error).message, "error"),
  });
  const revokeAll = useMutation({
    mutationFn: () => api.auth.revokeAllOtherSessions(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sessions"] });
      toast.show("Other sessions revoked", "success");
    },
  });
  const removeMethod = useMutation({
    mutationFn: (p: string) => api.auth.removeAuthMethod(p),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["auth-methods"] });
      toast.show("Auth method removed", "success");
    },
    onError: (err) => toast.show((err as Error).message, "error"),
  });

  async function handleLinkGoogle() {
    if (linkingGoogle) return;
    setLinkingGoogle(true);
    try {
      await api.auth.googleLinkStart();
    } catch (err) {
      toast.show(
        (err as Error).message || "Failed to start Google account linking",
        "error",
      );
      setLinkingGoogle(false);
    }
  }

  if (!user) return <Spinner large />;

  return (
    <div className="container-wide">
      <h1 style={{ marginTop: 0 }}>Account</h1>
      <div className="card">
        <h2 className="card-title">Profile</h2>
        <div>
          <strong>Name:</strong> {user.full_name}
        </div>
        <div>
          <strong>Email:</strong> {user.email}{" "}
          {user.is_email_verified && <Badge variant="accepted">verified</Badge>}
        </div>
        <div className="small muted" style={{ marginTop: 8 }}>
          Member since {new Date(user.created_at).toLocaleDateString()}
        </div>
      </div>

      <div className="card">
        <h2 className="card-title">Authentication methods</h2>
        {methods.isLoading ? (
          <Spinner />
        ) : (
          <>
            {methods.data?.methods.map((m) => (
              <div key={m.provider} className="list-row">
                <div>
                  <Badge>{m.provider}</Badge>
                </div>
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => removeMethod.mutate(m.provider)}
                  disabled={removeMethod.isPending}
                >
                  Remove
                </Button>
              </div>
            ))}
            {!hasGoogle && (
              <div style={{ marginTop: 8 }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={handleLinkGoogle}
                  disabled={linkingGoogle}
                >
                  {linkingGoogle ? "Redirecting…" : "Link Google account"}
                </button>
              </div>
            )}
          </>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Active sessions</h2>
        {sessions.isLoading ? (
          <Spinner />
        ) : (
          <>
            {sessions.data?.sessions.map((s) => (
              <div key={s.id} className="list-row">
                <div>
                  <div>
                    {s.user_agent || "(unknown device)"}{" "}
                    {s.is_current && <Badge variant="accepted">current</Badge>}
                  </div>
                  <div className="small muted">
                    Created {new Date(s.created_at).toLocaleString()} · expires{" "}
                    {new Date(s.expires_at).toLocaleString()}
                  </div>
                </div>
                {!s.is_current && (
                  <Button
                    size="sm"
                    variant="danger"
                    onClick={() => setToRevoke(s.id)}
                  >
                    Revoke
                  </Button>
                )}
              </div>
            ))}
            <Button
              size="sm"
              style={{ marginTop: 8 }}
              variant="danger"
              onClick={() => revokeAll.mutate()}
              disabled={revokeAll.isPending}
            >
              Revoke all other sessions
            </Button>
          </>
        )}
      </div>

      <div className="card">
        <h2 className="card-title">Pending ownership transfers</h2>
        <Link to="/app/transfers" className="btn btn-sm">
          View pending transfers
        </Link>
      </div>

      {toRevoke && (
        <ConfirmDialog
          title="Revoke session"
          message="The device will be signed out immediately."
          confirmLabel="Revoke"
          danger
          onConfirm={() => revoke.mutateAsync(toRevoke)}
          onCancel={() => setToRevoke(null)}
        />
      )}
    </div>
  );
}
