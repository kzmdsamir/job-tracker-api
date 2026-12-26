"use client";
import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  API_URL, CreatedPersonalAccessToken, MCP_URL, OAuthClient, PersonalAccessToken,
  SCOPE_LABELS, Scope, api,
} from "../lib/api";
import { ConfirmDialog, EmptyState, Icon, Spinner, icons } from "./ui";

type ToastFn = (text: string, tone?: "ok" | "error") => void;

function fmtWhen(iso: string | null | undefined, empty = "Never") {
  if (!iso) return empty;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

function ScopeChips({ scopes }: { scopes: string[] }) {
  if (!scopes?.length) return <span className="mutedCell">No scopes</span>;
  return (
    <span className="chipRow">
      {scopes.map((s) => (
        <span className="chip tech" key={s} title={s}>{SCOPE_LABELS[s] || s}</span>
      ))}
    </span>
  );
}

async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch { return false; }
  }
}

const LOCAL_CMD = "/absolute/path/to/job-tracker-api/mcp_server/.venv/bin/python";
const LOCAL_ARG = "/absolute/path/to/job-tracker-api/mcp_server/server.py";

function snippets(mode: "remote" | "local") {
  if (mode === "remote") {
    return [
      {
        id: "cursor-remote", name: "Cursor", hint: "~/.cursor/mcp.json — sign in with OAuth when prompted",
        code: JSON.stringify({ mcpServers: { "job-tracker": { url: MCP_URL } } }, null, 2),
      },
      {
        id: "claude-remote", name: "Claude Desktop", hint: "claude_desktop_config.json — mcp-remote opens your browser for OAuth sign-in",
        code: JSON.stringify({
          mcpServers: {
            "job-tracker": { command: "npx", args: ["-y", "mcp-remote", MCP_URL] },
          },
        }, null, 2),
      },
      {
        id: "opencode-remote", name: "OpenCode", hint: "opencode.json — sign in with OAuth when prompted",
        code: JSON.stringify({
          $schema: "https://opencode.ai/config.json",
          mcp: { "job-tracker": { type: "remote", url: MCP_URL, enabled: true } },
        }, null, 2),
      },
    ];
  }
  const env = { JOB_TRACKER_API_URL: API_URL, JOB_TRACKER_PAT: "<YOUR_JT_PAT>" };
  return [
    {
      id: "cursor-local", name: "Cursor", hint: "~/.cursor/mcp.json — replace the path and PAT placeholder",
      code: JSON.stringify({
        mcpServers: { "job-tracker": { command: LOCAL_CMD, args: [LOCAL_ARG], env } },
      }, null, 2),
    },
    {
      id: "claude-local", name: "Claude Desktop", hint: "claude_desktop_config.json — replace the path and PAT placeholder",
      code: JSON.stringify({
        mcpServers: { "job-tracker": { command: LOCAL_CMD, args: [LOCAL_ARG], env } },
      }, null, 2),
    },
    {
      id: "opencode-local", name: "OpenCode", hint: "opencode.json — replace the path and PAT placeholder",
      code: JSON.stringify({
        $schema: "https://opencode.ai/config.json",
        mcp: {
          "job-tracker": {
            type: "local", command: [LOCAL_CMD, LOCAL_ARG], environment: env, enabled: true,
          },
        },
      }, null, 2),
    },
  ];
}

export default function SettingsView({ token, toast }: { token: string; toast: ToastFn }) {
  const [pats, setPats] = useState<PersonalAccessToken[]>([]);
  const [clients, setClients] = useState<OAuthClient[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [label, setLabel] = useState("");
  const [write, setWrite] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState("");
  const [created, setCreated] = useState<CreatedPersonalAccessToken | null>(null);
  const [copied, setCopied] = useState("");
  const [revoking, setRevoking] = useState<string>("");
  const [confirm, setConfirm] = useState<null | {
    title: string; body: string; label: string; action: () => void;
  }>(null);
  const [configMode, setConfigMode] = useState<"remote" | "local">("remote");

  const load = useCallback(async () => {
    setLoading(true);
    const [patRes, clientRes] = await Promise.allSettled([
      api<PersonalAccessToken[]>("/auth/tokens", token),
      api<OAuthClient[]>("/oauth/clients", token),
    ]);
    const errors: string[] = [];
    if (patRes.status === "fulfilled") setPats(Array.isArray(patRes.value) ? patRes.value : []);
    else errors.push(patRes.reason instanceof Error ? patRes.reason.message : "Could not load tokens");
    if (clientRes.status === "fulfilled") setClients(Array.isArray(clientRes.value) ? clientRes.value : []);
    else errors.push(clientRes.reason instanceof Error ? clientRes.reason.message : "Could not load connected agents");
    setLoadError(errors.join(" · "));
    setLoading(false);
  }, [token]);

  useEffect(() => { void load(); }, [load]);

  async function onCopy(id: string, text: string, what: string) {
    if (await copyText(text)) {
      setCopied(id);
      toast(`${what} copied.`);
      setTimeout(() => setCopied((c) => (c === id ? "" : c)), 2500);
    } else {
      toast("Copy failed — select the text and copy it manually.", "error");
    }
  }

  async function createPat(e: FormEvent) {
    e.preventDefault();
    const name = label.trim();
    if (!name) { setCreateError("Give the token a label, e.g. “Cursor laptop”."); return; }
    const scopes: Scope[] = write ? ["tracker:read", "tracker:write"] : ["tracker:read"];
    setCreating(true); setCreateError("");
    try {
      const data = await api<CreatedPersonalAccessToken>("/auth/tokens", token, {
        method: "POST", body: JSON.stringify({ label: name, scopes }),
      });
      setCreated(data);
      setLabel(""); setWrite(false);
      const { token: _raw, ...listed } = data;
      setPats((list) => [listed, ...list.filter((p) => p.id !== data.id)]);
      toast("Token created. Copy it now — it is shown only once.");
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Could not create token.");
    } finally { setCreating(false); }
  }

  function askRevokePat(pat: PersonalAccessToken) {
    setConfirm({
      title: `Revoke “${pat.label}”?`,
      body: "Any agent using this token will immediately lose access. This cannot be undone.",
      label: "Revoke token",
      action: () => void revokePat(pat),
    });
  }
  async function revokePat(pat: PersonalAccessToken) {
    setConfirm(null);
    setRevoking(`pat-${pat.id}`);
    try {
      await api(`/auth/tokens/${pat.id}`, token, { method: "DELETE" });
      setPats((list) => list.map((p) =>
        p.id === pat.id ? { ...p, revoked_at: new Date().toISOString() } : p));
      if (created?.id === pat.id) setCreated(null);
      toast("Token revoked.");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not revoke token.", "error");
    } finally { setRevoking(""); }
  }

  function askRevokeClient(client: OAuthClient) {
    setConfirm({
      title: `Disconnect “${client.client_name || client.client_id}”?`,
      body: "This agent will immediately lose access to your tracker. It can ask to connect again later.",
      label: "Disconnect agent",
      action: () => void revokeClient(client),
    });
  }
  async function revokeClient(client: OAuthClient) {
    setConfirm(null);
    setRevoking(`oauth-${client.client_id}`);
    try {
      await api(`/oauth/clients/${encodeURIComponent(client.client_id)}`, token, { method: "DELETE" });
      setClients((list) => list.map((c) =>
        c.client_id === client.client_id ? { ...c, revoked_at: new Date().toISOString() } : c));
      toast("Agent disconnected.");
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not disconnect agent.", "error");
    } finally { setRevoking(""); }
  }

  return (
    <>
      <div className="pageHead">
        <div>
          <h1>Settings</h1>
          <p className="sub">Connected AI agents &amp; tokens for your job pipeline.</p>
        </div>
        <div className="headActions">
          <button type="button" className="btn quiet" onClick={() => void load()} disabled={loading} aria-label="Refresh settings">
            <Icon d={icons.refresh} /><span className="hideMobile">{loading ? "Refreshing" : "Refresh"}</span>
          </button>
        </div>
      </div>

      {loadError && <p className="notice error" role="alert">{loadError}</p>}

      <section className="panel settingsPanel" aria-labelledby="agents-heading">
        <div className="settingsHead">
          <span className="emptyMark" aria-hidden="true"><Icon d={icons.shield} size={20} /></span>
          <div>
            <h2 id="agents-heading">Connected AI Agents &amp; Tokens</h2>
            <p className="sub">
              Let an AI agent read or update your pipeline over MCP. Remote agents sign in
              with OAuth; local agents use a personal access token (PAT). Revoke anything
              you no longer use — access stops immediately.
            </p>
          </div>
        </div>

        <h3 className="settingsSubhead">Create a personal access token</h3>
        <form className="patForm" onSubmit={createPat}>
          <label className="patLabelField">
            Label
            <input value={label} maxLength={80} placeholder="e.g. Cursor laptop"
              autoComplete="off" onChange={(e) => setLabel(e.target.value)} />
          </label>
          <fieldset className="scopeFieldset">
            <legend>Permissions</legend>
            <label className="checkRow">
              <input type="checkbox" checked disabled aria-describedby="scope-read-hint" />
              <span>
                <b>{SCOPE_LABELS["tracker:read"]}</b>
                <small id="scope-read-hint" className="mono">tracker:read — always included</small>
              </span>
            </label>
            <label className="checkRow">
              <input type="checkbox" checked={write} onChange={(e) => setWrite(e.target.checked)}
                aria-describedby="scope-write-hint" />
              <span>
                <b>{SCOPE_LABELS["tracker:write"]}</b>
                <small id="scope-write-hint" className="mono">tracker:write — includes read</small>
              </span>
            </label>
          </fieldset>
          <button className="btn primary patCreateBtn" disabled={creating}>
            {creating ? <><Spinner />Creating</> : <><Icon d={icons.key} />Create token</>}
          </button>
        </form>
        {createError && <p className="notice error" role="alert">{createError}</p>}

        {created?.token && (
          <div className="tokenOnce" role="alert">
            <b>Copy “{created.label}” now — this token is shown only once.</b>
            <p>
              Store it in your MCP host&apos;s environment/secret settings. Never paste it
              into Git, chat, or screenshots. If you lose it, revoke it and create a new one.
            </p>
            <div className="tokenOnceRow">
              <code className="mono tokenValue">{created.token}</code>
              <button type="button" className="btn primary small"
                onClick={() => void onCopy("created-token", created.token, "Token")}>
                <Icon d={copied === "created-token" ? icons.check : icons.copy} size={14} />
                {copied === "created-token" ? "Copied" : "Copy token"}
              </button>
              <button type="button" className="btn quiet small" onClick={() => setCreated(null)}>
                I&apos;ve saved it
              </button>
            </div>
          </div>
        )}

        <h3 className="settingsSubhead">Your tokens</h3>
        {loading && pats.length === 0 ? (
          <p className="sub" aria-busy="true"><Spinner /> Loading tokens…</p>
        ) : pats.length === 0 ? (
          <EmptyState title="No tokens yet"
            body="Create a PAT above for a local MCP agent, or connect a remote agent with OAuth below." />
        ) : (
          <ul className="agentList">
            {pats.map((pat) => (
              <li className="agentRow" key={pat.id}>
                <div className="agentMain">
                  <b>{pat.label}</b>
                  <span className="mono agentId">{pat.token_prefix}…</span>
                  <ScopeChips scopes={pat.scopes} />
                  <small>
                    Created {fmtWhen(pat.created_at)} · Last used {fmtWhen(pat.last_used_at)}
                    {pat.expires_at ? ` · Expires ${fmtWhen(pat.expires_at)}` : ""}
                    {pat.revoked_at ? ` · Revoked ${fmtWhen(pat.revoked_at)}` : ""}
                  </small>
                </div>
                {pat.revoked_at
                  ? <span className="pill st-rejected"><span className="dot" aria-hidden="true" />Revoked</span>
                  : (
                    <button type="button" className="btn danger small"
                      disabled={revoking === `pat-${pat.id}`}
                      aria-label={`Revoke token ${pat.label}`}
                      onClick={() => askRevokePat(pat)}>
                      {revoking === `pat-${pat.id}` ? <Spinner /> : "Revoke"}
                    </button>
                  )}
              </li>
            ))}
          </ul>
        )}

        <h3 className="settingsSubhead">Connected agents (OAuth)</h3>
        {loading && clients.length === 0 ? (
          <p className="sub" aria-busy="true"><Spinner /> Loading connected agents…</p>
        ) : clients.length === 0 ? (
          <EmptyState title="No agents connected yet"
            body="Add the remote MCP server to your AI tool using a config below, then approve the sign-in request here in your browser." />
        ) : (
          <ul className="agentList">
            {clients.map((client) => (
              <li className="agentRow" key={client.client_id}>
                <div className="agentMain">
                  <b>{client.client_name || "Unnamed agent"}</b>
                  <span className="mono agentId">{client.client_id}</span>
                  <ScopeChips scopes={client.scopes} />
                  {client.redirect_uris?.length > 0 && (
                    <small className="redirectList">
                      Redirects: {client.redirect_uris.map((uri) => (
                        <span className="mono" key={uri}>{uri}</span>
                      ))}
                    </small>
                  )}
                  <small>
                    Connected {fmtWhen(client.created_at)} · Last used {fmtWhen(client.last_used_at)}
                    {client.revoked_at ? ` · Revoked ${fmtWhen(client.revoked_at)}` : ""}
                  </small>
                </div>
                {client.revoked_at
                  ? <span className="pill st-rejected"><span className="dot" aria-hidden="true" />Revoked</span>
                  : (
                    <button type="button" className="btn danger small"
                      disabled={revoking === `oauth-${client.client_id}`}
                      aria-label={`Disconnect ${client.client_name || client.client_id}`}
                      onClick={() => askRevokeClient(client)}>
                      {revoking === `oauth-${client.client_id}` ? <Spinner /> : "Revoke"}
                    </button>
                  )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel settingsPanel" aria-labelledby="config-heading">
        <h2 id="config-heading">Connect an AI tool</h2>
        <p className="sub configIntro">
          {configMode === "remote"
            ? <>Remote MCP at <span className="mono breakAll">{MCP_URL}</span> — no token to copy; the tool opens your browser so you can approve access.</>
            : <>Local stdio MCP from this repo — create a PAT above and replace <span className="mono">&lt;YOUR_JT_PAT&gt;</span> and the absolute path. Never commit the real token.</>}
        </p>
        <div className="segmented configToggle" role="group" aria-label="Connection type">
          <button type="button" className={configMode === "remote" ? "active" : ""}
            aria-pressed={configMode === "remote"} onClick={() => setConfigMode("remote")}>
            Remote (OAuth)
          </button>
          <button type="button" className={configMode === "local" ? "active" : ""}
            aria-pressed={configMode === "local"} onClick={() => setConfigMode("local")}>
            Local (PAT)
          </button>
        </div>
        <div className="snippetGrid">
          {snippets(configMode).map((s) => (
            <article className="snippetCard" key={s.id}>
              <div className="snippetHead">
                <div>
                  <h3>{s.name}</h3>
                  <small>{s.hint}</small>
                </div>
                <button type="button" className="btn quiet small"
                  aria-label={`Copy ${s.name} ${configMode} config`}
                  onClick={() => void onCopy(s.id, s.code, `${s.name} config`)}>
                  <Icon d={copied === s.id ? icons.check : icons.copy} size={14} />
                  {copied === s.id ? "Copied" : "Copy"}
                </button>
              </div>
              <pre className="snippetCode mono" tabIndex={0} aria-label={`${s.name} config`}><code>{s.code}</code></pre>
            </article>
          ))}
        </div>
      </section>

      {confirm && (
        <ConfirmDialog title={confirm.title} body={confirm.body} confirmLabel={confirm.label}
          onCancel={() => setConfirm(null)} onConfirm={confirm.action} />
      )}
    </>
  );
}
