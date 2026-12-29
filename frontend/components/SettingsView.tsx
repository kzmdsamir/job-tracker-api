"use client";
import { FormEvent, KeyboardEvent, useCallback, useEffect, useState } from "react";
import {
  API_URL, CreatedPersonalAccessToken, MCP_URL, OAuthClient, PersonalAccessToken,
  SCOPE_LABELS, Scope, api,
} from "../lib/api";
import { McpScopeSelection, claudeDesktopConfig, codexConfig, cursorConfig, customAgentConfig, localStdioConfig, openCodeV1Config, openCodeV2Config, scopesFor } from "../lib/mcpConfig";
import { User } from "../lib/api";
import { ConfirmDialog, EmptyState, Icon, Spinner, icons } from "./ui";

type ToastFn = (text: string, tone?: "ok" | "error") => void;
const CLIENT_TABS: [string, string][] = [["opencode","OpenCode"],["cursor","Cursor"],["claude","Claude Desktop"],["codex","Codex"],["custom","Custom Agent"]];
const SETTINGS_TABS: [string, string, string][] = [
  ["developer", "Developer MCP", icons.settings],
  ["tokens", "Personal Access Tokens", icons.key],
  ["apps", "Connected Apps", icons.shield],
  ["account", "Account", icons.eye],
];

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


function CodeBlock({ id, title, scope, code, copied, onCopy }: {
  id: string; title: string; scope: McpScopeSelection; code: string; copied: string;
  onCopy: (id: string, text: string, what: string) => Promise<void>;
}) {
  return (
    <article className="snippetCard settingsCodeCard">
      <div className="snippetHead">
        <div><h3>{title}</h3><small className="mono">{scopesFor(scope)}</small></div>
        <button type="button" className="btn quiet small" aria-label={`Copy ${title} config`}
          onClick={() => void onCopy(id, code, `${title} config`)}>
          <Icon d={copied === id ? icons.check : icons.copy} size={14} />{copied === id ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="snippetCode mono mcpCodeViewer" tabIndex={0} aria-label={`${title} config`}><code>{code}</code></pre>
    </article>
  );
}

export default function SettingsView({ token, user, toast, onLogout }: { token: string; user: User | null; toast: ToastFn; onLogout: () => void }) {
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
  const [scopeSel, setScopeSel] = useState<McpScopeSelection>("read");
  const [clientTab, setClientTab] = useState("opencode");
  const [ocVersion, setOcVersion] = useState<"v1" | "v2">("v1");
  const [settingsTab, setSettingsTab] = useState("developer");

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
  useEffect(() => {
    document.getElementById(`settings-tab-${settingsTab}`)
      ?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [settingsTab]);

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

  function onSettingsTabKeyDown(e: KeyboardEvent<HTMLButtonElement>) {
    const i = SETTINGS_TABS.findIndex(([id]) => id === settingsTab);
    let next = -1;
    if (e.key === "ArrowRight") next = (i + 1) % SETTINGS_TABS.length;
    else if (e.key === "ArrowLeft") next = (i - 1 + SETTINGS_TABS.length) % SETTINGS_TABS.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = SETTINGS_TABS.length - 1;
    if (next < 0) return;
    e.preventDefault();
    const id = SETTINGS_TABS[next][0];
    setSettingsTab(id);
    document.getElementById(`settings-tab-${id}`)?.focus();
  }

  function onTabKeyDown(e: KeyboardEvent<HTMLButtonElement>) {
    const i = CLIENT_TABS.findIndex(([id]) => id === clientTab);
    let next = -1;
    if (e.key === "ArrowRight") next = (i + 1) % CLIENT_TABS.length;
    else if (e.key === "ArrowLeft") next = (i - 1 + CLIENT_TABS.length) % CLIENT_TABS.length;
    else if (e.key === "Home") next = 0;
    else if (e.key === "End") next = CLIENT_TABS.length - 1;
    if (next < 0) return;
    e.preventDefault();
    const id = CLIENT_TABS[next][0];
    setClientTab(id);
    document.getElementById(`tab-${id}`)?.focus();
  }

  return (
    <>
      <div className="pageHead">
        <div>
          <h1>Settings</h1>
          <p className="sub">Manage your job tracker and connected AI agents.</p>
        </div>
        <div className="headActions">
          <button type="button" className="btn quiet" onClick={() => void load()} disabled={loading} aria-label="Refresh settings">
            <Icon d={icons.refresh} /><span className="hideMobile">{loading ? "Refreshing" : "Refresh"}</span>
          </button>
        </div>
      </div>

      {loadError && <p className="notice error" role="alert">{loadError}</p>}

      <div className="settingsNav" role="tablist" aria-label="Settings sections">
        {SETTINGS_TABS.map(([id, label, icon]) => (
          <button key={id} type="button" role="tab" id={`settings-tab-${id}`}
            aria-selected={settingsTab === id} aria-controls={`settings-panel-${id}`}
            tabIndex={settingsTab === id ? 0 : -1}
            className={settingsTab === id ? "active" : ""}
            onClick={() => setSettingsTab(id)} onKeyDown={onSettingsTabKeyDown}>
            <Icon d={icon} size={15} />{label}
          </button>
        ))}
      </div>

      {settingsTab === "developer" && (
      <section className="panel settingsPanel" role="tabpanel" id="settings-panel-developer" aria-labelledby="settings-tab-developer">
        <div className="settingsHead">
          <span className="emptyMark" aria-hidden="true"><Icon d={icons.shield} size={20} /></span>
          <div>
            <h2 id="agents-heading">Connected AI Agents &amp; Tokens</h2>
            <p className="sub">Connect an AI tool over MCP — remote via OAuth, local via a PAT.</p>
          </div>
        </div>

        

        <div className="settingsOverview">
          <div className="settingsOverviewMain">
            <small>Remote MCP endpoint</small>
            <span className="mono breakAll endpointUrl">{MCP_URL}</span>
            <span className="chipRow">
              <span className="chip tech">Streamable HTTP</span>
              <span className="chip tech">OAuth 2.1</span>
            </span>
          </div>
          <button type="button" className="btn quiet small" onClick={() => void onCopy("mcp-url", MCP_URL, "MCP endpoint")}>
            <Icon d={copied === "mcp-url" ? icons.check : icons.copy} size={14} />{copied === "mcp-url" ? "Copied" : "Copy"}
          </button>
        </div>

        <h3 className="settingsSubhead">Connect an AI tool</h3>
        <div className="settingsModeScopeRow">
        <div className="settingsModeCol">
          <span className="settingsFieldLabel" id="settings-mode-label">Connection Mode</span>
          <div className="segmented configToggle" role="group" aria-labelledby="settings-mode-label">
            <button type="button" className={configMode === "remote" ? "active" : ""} aria-pressed={configMode === "remote"} onClick={() => setConfigMode("remote")}>Remote (OAuth)</button>
            <button type="button" className={configMode === "local" ? "active" : ""} aria-pressed={configMode === "local"} onClick={() => setConfigMode("local")}>Local (PAT)</button>
          </div>
          <small className="settingsModeHint">{configMode === "remote"
            ? "Recommended. Your AI tool signs in through the browser — no token to copy."
            : "For tools on your own machine, using a personal access token you create below."}</small>
        </div>
        <div className="settingsScopeCol">
          <span className="settingsFieldLabel" id="settings-scope-label">Permissions</span>
        <div className="settingsScope" role="radiogroup" aria-labelledby="settings-scope-label">
          <button type="button" role="radio" aria-checked={scopeSel === "read"} className={scopeSel === "read" ? "settingsScopeCard active" : "settingsScopeCard"} onClick={() => { setScopeSel("read"); setWrite(false); }}>
            <span className="settingsScopeHead">
              <span className="settingsScopeIcon" aria-hidden="true"><Icon d={icons.eye} size={16} /></span>
              <b>Read-only</b>
            </span>
            <span className="settingsScopeChip mono">tracker:read</span>
            <small>View pipeline, jobs, deadlines &amp; analytics.</small>
          </button>
          <button type="button" role="radio" aria-checked={scopeSel === "read-write"} className={scopeSel === "read-write" ? "settingsScopeCard active" : "settingsScopeCard"} onClick={() => { setScopeSel("read-write"); setWrite(true); }}>
            <span className="settingsScopeHead">
              <span className="settingsScopeIcon" aria-hidden="true"><Icon d={icons.edit} size={16} /></span>
              <b>Read + Write</b>
              <span className="settingsScopeTag">No hard delete</span>
            </span>
            <span className="settingsScopeChip mono">tracker:read tracker:write</span>
            <small>Read access, plus create, move, note &amp; archive.</small>
          </button>
        </div>
        </div>
        </div>

        {configMode === "local" ? (
          <div className="settingsClientPanel"><div className="settingsWorkspace">
            <p className="sub">Create a PAT in the Personal Access Tokens tab with the selected scope, copy it once, then point your tool at <span className="mono">mcp_server/server.py</span> with your real Python path. Pass <span className="mono">JOB_TRACKER_API_URL</span> and <span className="mono">JOB_TRACKER_PAT</span> via environment — never commit a real PAT to Git.</p>
            <CodeBlock id="local-stdio" title="Local stdio · JSON" scope={scopeSel} code={localStdioConfig(API_URL)} copied={copied} onCopy={onCopy} />
          </div></div>
        ) : (
          <>
            <div className="settingsTabs" role="tablist" aria-label="AI client">
              {CLIENT_TABS.map(([id,label]) => (
                <button key={id} type="button" role="tab" id={`tab-${id}`} aria-selected={clientTab === id} aria-controls={`panel-${id}`}
                  tabIndex={clientTab === id ? 0 : -1} className={clientTab === id ? "active" : ""} onClick={() => setClientTab(id)} onKeyDown={onTabKeyDown}>{label}</button>
              ))}
            </div>
            <div className="settingsClientPanel" role="tabpanel" id={`panel-${clientTab}`} aria-labelledby={`tab-${clientTab}`}>
              {clientTab === "opencode" && <>
                <div className="segmented configToggle" role="group" aria-label="OpenCode version">
                  <button type="button" className={ocVersion === "v1" ? "active" : ""} aria-pressed={ocVersion === "v1"} onClick={() => setOcVersion("v1")}>OpenCode V1.x</button>
                  <button type="button" className={ocVersion === "v2" ? "active" : ""} aria-pressed={ocVersion === "v2"} onClick={() => setOcVersion("v2")}>OpenCode V2.x</button>
                </div>
              <div className="settingsWorkspace">
                <ol className="settingsSteps">
                  <li>Check version: <span className="mono">opencode --version</span> (1.18.32 → V1.x).</li>
                  <li>Open <span className="mono">~/.config/opencode/opencode.json</span> (Windows: <span className="mono">%USERPROFILE%\.config\opencode\opencode.json</span>) and merge only the <span className="mono">job-tracker</span> entry — do not overwrite other settings.</li>
                  <li>Run <span className="mono">opencode mcp auth job-tracker</span>, approve in browser{ocVersion === "v2" ? ", or use /mcps inside OpenCode" : ""}.</li>
                  <li>Verify: <span className="mono">opencode mcp list</span>, then ask “Use job-tracker get_pipeline_summary”. Disconnect: <span className="mono">opencode mcp logout job-tracker</span>.</li>
                </ol>
                <CodeBlock id={`opencode-${ocVersion}`} title={`OpenCode ${ocVersion === "v1" ? "V1" : "V2"} · JSON`} scope={scopeSel}
                  code={ocVersion === "v1" ? openCodeV1Config(MCP_URL, scopeSel) : openCodeV2Config(MCP_URL, scopeSel)} copied={copied} onCopy={onCopy} />
                <details className="settingsHow"><summary>Troubleshooting</summary><p>Authentication required: run <span className="mono">opencode mcp auth job-tracker</span> again and approve. Server missing: filename must be <span className="mono">opencode.json</span> (not .jso), valid JSON, and V1/V2 structure must match your version. Callback failed / invalid redirect URI: retry sign-in; 127.0.0.1 and localhost are different redirects. Insufficient permissions: re-auth and approve Read + Write on the consent screen. Revoked here: sign in again to reconnect. Cold start: open <span className="mono">{API_URL}/health</span> first (~30–45s). Debug: <span className="mono">opencode mcp debug job-tracker</span>.</p></details>
              </div></>}
              {clientTab === "cursor" && <div className="settingsWorkspace">
                <ol className="settingsSteps">
                  <li>Open <span className="mono">~/.cursor/mcp.json</span> (global) or <span className="mono">.cursor/mcp.json</span> (project) and merge the entry.</li>
                  <li>Save, reload Cursor, enable job-tracker in MCP settings, complete browser OAuth (choose scope on consent screen).</li>
                  <li>Verify with a read-only prompt: “Use job-tracker get_pipeline_summary”.</li>
                </ol>
                <CodeBlock id="cursor" title="Cursor · JSON" scope={scopeSel} code={cursorConfig(MCP_URL, scopeSel)} copied={copied} onCopy={onCopy} />
                <details className="settingsHow"><summary>Troubleshooting</summary><p>Authentication required or callback failed: toggle the server off/on in MCP settings and complete browser sign-in. Server missing: check valid JSON in <span className="mono">mcp.json</span> and reload the window. Insufficient permissions: disconnect, reconnect, approve the wider scope. Revoked here: reconnect to ask again. Cold start may take ~30–45s on first call.</p></details>
              </div>}
              {clientTab === "claude" && <div className="settingsWorkspace">
                <ol className="settingsSteps">
                  <li>Recommended: Claude Customize → Connectors → Add custom connector, paste the endpoint above, approve OAuth.</li>
                  <li>Or edit <span className="mono">~/Library/Application Support/Claude/claude_desktop_config.json</span> (macOS) / <span className="mono">%APPDATA%\Claude\claude_desktop_config.json</span> (Windows). This file is stdio-only, so <span className="mono">npx mcp-remote</span> bridges it to the remote OAuth endpoint — Node.js/npx required.</li>
                  <li>Fully restart Claude Desktop, approve browser sign-in, verify: “Use job-tracker get_pipeline_summary”.</li>
                </ol>
                <CodeBlock id="claude" title="Claude Desktop · JSON" scope={scopeSel} code={claudeDesktopConfig(MCP_URL, scopeSel)} copied={copied} onCopy={onCopy} />
                <details className="settingsHow"><summary>Troubleshooting</summary><p><span className="mono">spawn npx ENOENT</span>: install Node.js or use the absolute npx path. Authentication required: approve the browser sign-in after restart. Server missing: valid JSON, then quit fully (closing the window is not a restart). Insufficient permissions or revoked here: remove the connector and add it again, approving the scope you need. Cold start may take ~30–45s.</p></details>
              </div>}
              {clientTab === "codex" && <div className="settingsWorkspace">
                <ol className="settingsSteps">
                  <li>Run <span className="mono">codex mcp add job-tracker --url {MCP_URL}</span> or merge the TOML into <span className="mono">~/.codex/config.toml</span> (trusted project: <span className="mono">.codex/config.toml</span>). Never overwrite the whole file.</li>
                  <li>Sign in: <span className="mono">codex mcp login job-tracker --scopes {scopesFor(scopeSel).replaceAll(" ", ",")}</span> (headless: add <span className="mono">--no-browser</span>).</li>
                  <li>Verify: <span className="mono">codex mcp list</span> or <span className="mono">/mcp</span> in session. Disconnect: <span className="mono">codex mcp logout job-tracker</span>.</li>
                </ol>
                <CodeBlock id="codex" title="Codex · TOML" scope={scopeSel} code={codexConfig(MCP_URL, scopeSel)} copied={copied} onCopy={onCopy} />
                <details className="settingsHow"><summary>Troubleshooting</summary><p>Codex config is TOML, not JSON — pasting JSON does nothing. Table name is <span className="mono">mcp_servers</span> with underscore. Authentication required: <span className="mono">codex mcp login job-tracker</span>. Insufficient permissions: log in again with <span className="mono">--scopes</span>. Revoked here: log in again to reconnect. Cold start may take ~30–45s.</p></details>
              </div>}
              {clientTab === "custom" && <div className="settingsWorkspace">
                <dl className="settingsSpec">
                  <div><dt>Server Endpoint</dt><dd className="mono breakAll">{MCP_URL}</dd></div>
                  <div><dt>Transport</dt><dd>Streamable HTTP</dd></div>
                  <div><dt>Auth Protocol</dt><dd>OAuth 2.1 (Authorization Code + PKCE S256)</dd></div>
                  <div><dt>Protected Resource Metadata (RFC 9728)</dt><dd className="mono breakAll">{API_URL}/.well-known/oauth-protected-resource/mcp</dd></div>
                  <div><dt>Supported Scopes</dt><dd className="mono">tracker:read · tracker:write (selected: {scopesFor(scopeSel)})</dd></div>
                  <div><dt>Alternative Local Transport</dt><dd className="mono">stdio via mcp_server/server.py + JOB_TRACKER_PAT</dd></div>
                </dl>
                <p className="sub">Capabilities: 12 Tools, 3 Resources, 3 Prompts. No hard delete via MCP. Checklist: point client at URL → discover RFC 9728 metadata → PKCE S256 OAuth (or local stdio PAT) → call <span className="mono">get_tracker_identity</span> first.</p>
                <CodeBlock id="custom" title="Custom Agent · JSON" scope={scopeSel} code={customAgentConfig(API_URL, MCP_URL, scopeSel)} copied={copied} onCopy={onCopy} />
              </div>}
            </div>
          </>
        )}

        <details className="settingsHow">
          <summary>How MCP &amp; OAuth work</summary>
          <p>One backend, three doors: <b>Web App</b> (this browser), <b>Remote MCP</b> (<span className="mono">/mcp</span>, OAuth 2.1 for any AI tool), and <b>Local MCP</b> (<span className="mono">stdio</span>, a PAT on your machine). Remote OAuth does not require copying or pasting a Personal Access Token — a tool is connected only after you approve its sign-in. First call after idle may take ~30–45s to wake the free-tier server.</p>
        </details>
        <details className="settingsHow">
          <summary>Security &amp; permission details</summary>
          <p>The browser OAuth consent screen is the final authority for granted permissions; editing config alone does not grant scopes. Selected: <span className="mono">{scopesFor(scopeSel)}</span>. Logging out signs out this browser only and never revokes AI tokens; revoking a PAT or connected app stops that tool immediately. MCP has no hard delete.</p>
        </details>
        <details className="settingsHow">
          <summary>Troubleshooting</summary>
          <p>Authentication required: sign in again from your AI tool and approve. Callback failed: retry — 127.0.0.1 and localhost are different redirects. Insufficient permissions: reconnect and approve Read + Write. Cold start: open <span className="mono">{API_URL}/health</span> first (~30–45s). Client-specific fixes are under each client tab above.</p>
        </details>

      </section>
      )}

      {settingsTab === "tokens" && (
      <section className="panel settingsPanel" role="tabpanel" id="settings-panel-tokens" aria-labelledby="settings-tab-tokens">
        <h2>Personal Access Tokens</h2>
        <p className="sub">Tokens for local MCP agents on your own machine. A raw token is shown only once at creation.</p>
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
              <input type="checkbox" checked={write} onChange={(e) => { setWrite(e.target.checked); setScopeSel(e.target.checked ? "read-write" : "read"); }}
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
            body="Create a PAT above for a local MCP agent, or connect a remote agent with OAuth from the Developer MCP tab." />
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

      </section>
      )}

      {settingsTab === "apps" && (
      <section className="panel settingsPanel" role="tabpanel" id="settings-panel-apps" aria-labelledby="settings-tab-apps">
        <h2>Connected Apps</h2>
        <p className="sub">AI agents connected with OAuth. Revoking stops access immediately; the agent can ask to connect again later.</p>
        <h3 className="settingsSubhead">Connected agents (OAuth)</h3>
        {loading && clients.length === 0 ? (
          <p className="sub" aria-busy="true"><Spinner /> Loading connected agents…</p>
        ) : clients.length === 0 ? (
          <EmptyState title="No agents connected yet"
            body="Add the remote MCP server to your AI tool using a config in the Developer MCP tab, then approve the sign-in request here in your browser." />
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
      )}

      {settingsTab === "account" && (
      <section className="panel settingsPanel settingsAccount settingsMobileAccount" role="tabpanel" id="settings-panel-account" aria-labelledby="settings-tab-account">
        <h2 id="account-heading">Account</h2>
        <div className="settingsAccountRow">
          <span className="avatar" aria-hidden="true">{(user?.full_name || user?.email || "K").replace(/[^A-Za-z]/g, "").slice(0, 2).toUpperCase() || "K"}</span>
          <div><b>{user?.full_name || "Account"}</b><small>{user?.email || ""}</small></div>
        </div>
        <p className="sub">Logging out signs out of this browser only and does not revoke connected AI agents or tokens.</p>
        <button type="button" className="btn danger settingsLogoutBtn" onClick={() => onLogout()}>
          <Icon d={icons.logout} />Log out
        </button>
      </section>
      )}

      {confirm && (
        <ConfirmDialog title={confirm.title} body={confirm.body} confirmLabel={confirm.label}
          onCancel={() => setConfirm(null)} onConfirm={confirm.action} />
      )}
    </>
  );
}
