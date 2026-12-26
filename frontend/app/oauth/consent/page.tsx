"use client";
import { useEffect, useState } from "react";
import { ApiError, AuthorizeRequest, SCOPE_LABELS, api } from "../../../lib/api";
import { Icon, Spinner, icons } from "../../../components/ui";

export default function OAuthConsentPage() {
  const [booted, setBooted] = useState(false);
  const [requestId, setRequestId] = useState("");
  const [token, setToken] = useState<string | null>(null);
  const [request, setRequest] = useState<AuthorizeRequest | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [acting, setActing] = useState<"" | "approve" | "deny">("");

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("request_id") || "";
    const saved = localStorage.getItem("job_tracker_token");
    setRequestId(id);
    setToken(saved);
    setBooted(true);
    if (!id || !saved) return;
    setLoading(true);
    api<AuthorizeRequest>(`/oauth/authorize-requests/${encodeURIComponent(id)}`, saved)
      .then(setRequest)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) {
          localStorage.removeItem("job_tracker_token");
          setToken(null);
          setError("Your session expired. Log in again, then reopen this connection link.");
        } else {
          setError(e instanceof Error ? e.message : "This connection request could not be loaded. It may have expired — start again from your AI tool.");
        }
      })
      .finally(() => setLoading(false));
  }, []);

  async function decide(action: "approve" | "deny") {
    if (!token || !requestId || acting) return;
    setActing(action);
    setError("");
    try {
      const data = await api<{ redirect_url: string }>(
        `/oauth/authorize-requests/${encodeURIComponent(requestId)}/${action}`,
        token,
        { method: "POST" },
      );
      if (!data?.redirect_url) throw new Error("The server did not return a redirect. Start again from your AI tool.");
      window.location.href = data.redirect_url;
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        localStorage.removeItem("job_tracker_token");
        setToken(null);
        setError("Your session expired. Log in again, then reopen this connection link.");
      } else {
        setError(e instanceof Error ? e.message : "Something went wrong. Please try again.");
      }
      setActing("");
    }
  }

  return (
    <main className="consentShell">
      <section className="consentCard" aria-labelledby="consent-heading">
        <div className="brandRow">
          <span className="logoMark">JT</span>
          <div><b>Job Tracker</b><small>Connected AI agents</small></div>
        </div>

        {!booted || loading ? (
          <div aria-busy="true">
            <h1 id="consent-heading">Loading connection request…</h1>
            <p className="sub"><Spinner /> Checking who is asking for access.</p>
          </div>
        ) : !requestId ? (
          <div>
            <h1 id="consent-heading">Missing connection request</h1>
            <p className="notice error" role="alert">
              This link has no <span className="mono">request_id</span>. Start the connection
              again from your AI tool so it can send you a fresh link.
            </p>
            <a className="btn quiet block" href="/">Go to Job Tracker</a>
          </div>
        ) : !token ? (
          <div>
            <h1 id="consent-heading">Log in to continue</h1>
            {error && <p className="notice error" role="alert">{error}</p>}
            <p className="sub consentIntro">
              An AI agent is asking to connect to your Job Tracker. Log in first, then
              reopen this exact connection link to review and approve it — keep this tab
              or link handy so the request (<span className="mono breakAll">{requestId}</span>)
              is not lost. Requests expire, so if it stops working, start again from your AI tool.
            </p>
            <a className="btn primary block" href="/">Log in to Job Tracker</a>
          </div>
        ) : error && !request ? (
          <div>
            <h1 id="consent-heading">Request unavailable</h1>
            <p className="notice error" role="alert">{error}</p>
            <a className="btn quiet block" href="/">Go to Job Tracker</a>
          </div>
        ) : request ? (
          <div>
            <h1 id="consent-heading">
              Connect {request.client_name || "this AI agent"}?
            </h1>
            <p className="sub consentIntro">
              <b>{request.client_name || "An AI agent"}</b> is asking for access to your
              Job Tracker account. Only approve if you started this connection yourself.
              You can revoke access any time in Settings.
            </p>

            <h2 className="consentSubhead">It will be able to:</h2>
            <ul className="scopeList">
              {(request.scopes?.length ? request.scopes : []).map((scope) => (
                <li key={scope}>
                  <Icon d={icons.check} size={15} />
                  <span>
                    <b>{SCOPE_LABELS[scope] || scope}</b>
                    <small className="mono">{scope}</small>
                  </span>
                </li>
              ))}
              {!request.scopes?.length && <li>No permissions were requested.</li>}
            </ul>

            <dl className="consentMeta">
              <div>
                <dt>Redirect URI</dt>
                <dd className="mono breakAll">{request.redirect_uri}</dd>
              </div>
              {request.resource && (
                <div>
                  <dt>Resource</dt>
                  <dd className="mono breakAll">{request.resource}</dd>
                </div>
              )}
              {request.expires_at && (
                <div>
                  <dt>Request expires</dt>
                  <dd>{new Date(request.expires_at).toLocaleString()}</dd>
                </div>
              )}
            </dl>

            {error && <p className="notice error" role="alert">{error}</p>}

            <div className="consentActions">
              <button type="button" className="btn quiet" disabled={Boolean(acting)}
                onClick={() => void decide("deny")}>
                {acting === "deny" ? <><Spinner />Denying</> : "Deny"}
              </button>
              <button type="button" className="btn primary" disabled={Boolean(acting)}
                onClick={() => void decide("approve")}>
                {acting === "approve" ? <><Spinner />Approving</> : "Approve access"}
              </button>
            </div>
            <p className="sub consentFoot">
              Approving sends you back to the agent to finish connecting. Denying sends
              you back without granting access.
            </p>
          </div>
        ) : null}
      </section>
    </main>
  );
}
