export type McpScopeSelection = "read" | "read-write";
export const scopesFor = (s: McpScopeSelection): string =>
  s === "read-write" ? "tracker:read tracker:write" : "tracker:read";
const j = (v: unknown) => JSON.stringify(v, null, 2);

export function openCodeV1Config(mcpUrl: string, scope: McpScopeSelection): string {
  return j({ $schema: "https://opencode.ai/config.json", mcp: { "job-tracker": {
    type: "remote", url: mcpUrl, enabled: true, timeout: 45000,
    oauth: { scope: scopesFor(scope) } } } });
}
export function openCodeV2Config(mcpUrl: string, scope: McpScopeSelection): string {
  return j({ $schema: "https://opencode.ai/config.json", mcp: { servers: { "job-tracker": {
    type: "remote", url: mcpUrl,
    timeout: { startup: 45000, catalog: 45000 },
    oauth: { scope: scopesFor(scope) } } } } });
}
export function cursorConfig(mcpUrl: string, _scope: McpScopeSelection): string {
  // Cursor discovers OAuth (DCR+PKCE) from the 401 challenge; an auth block
  // is only for pre-registered clients, so scope is set on the consent screen.
  return j({ mcpServers: { "job-tracker": { url: mcpUrl } } });
}
export function claudeDesktopConfig(mcpUrl: string, _scope: McpScopeSelection): string {
  return j({ mcpServers: { "job-tracker": { command: "npx",
    args: ["-y", "mcp-remote", mcpUrl, "--static-oauth-client-metadata", JSON.stringify({ scope: scopesFor(_scope) })] } } });
}
export function codexConfig(mcpUrl: string, scope: McpScopeSelection): string {
  return `[mcp_servers.job-tracker]\nurl = "${mcpUrl}"\nstartup_timeout_sec = 45\ntool_timeout_sec = 60\nscopes = [${scopesFor(scope).split(" ").map((s) => `"${s}"`).join(", ")}]\n`;
}
export function customAgentConfig(apiUrl: string, mcpUrl: string, scope: McpScopeSelection): string {
  return j({ name: "job-tracker", transport: "streamable-http", url: mcpUrl,
    auth: { type: "oauth2", flow: "authorization_code", pkce: "S256",
      scopes: scopesFor(scope).split(" "),
      protectedResourceMetadata: `${apiUrl}/.well-known/oauth-protected-resource/mcp` } });
}
export function localStdioConfig(apiUrl: string): string {
  return j({ mcpServers: { "job-tracker": {
    command: "/absolute/path/to/job-tracker-api/mcp_server/.venv/bin/python",
    args: ["/absolute/path/to/job-tracker-api/mcp_server/server.py"],
    env: { JOB_TRACKER_API_URL: apiUrl, JOB_TRACKER_PAT: "<YOUR_JT_PAT>" } } } });
}
