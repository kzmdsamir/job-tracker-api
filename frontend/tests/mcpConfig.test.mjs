import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as c from "../lib/mcpConfig.ts";
const API="https://api.example.com", MCP=`${API}/mcp`;
for (const [sel,scopes] of [["read","tracker:read"],["read-write","tracker:read tracker:write"]]) {
  const v1=JSON.parse(c.openCodeV1Config(MCP,sel));
  assert.equal(v1.mcp["job-tracker"].url,MCP); assert.equal(v1.mcp.servers,undefined);
  assert.equal(v1.mcp["job-tracker"].oauth.scope,scopes);
  const v2=JSON.parse(c.openCodeV2Config(MCP,sel));
  assert.equal(v2.mcp.servers["job-tracker"].url,MCP);
  assert.equal(v2.mcp.servers["job-tracker"].oauth.scope,scopes);
  assert.equal(v2.mcp.servers["job-tracker"].enabled,undefined);
  assert.equal(JSON.parse(c.cursorConfig(MCP,sel)).mcpServers["job-tracker"].url,MCP);
  const cl=JSON.parse(c.claudeDesktopConfig(MCP,sel)).mcpServers["job-tracker"];
  assert.equal(cl.command,"npx"); assert.ok(cl.args.includes("mcp-remote")); assert.ok(cl.args.includes(MCP));
  assert.equal(JSON.parse(cl.args.at(-1)).scope,scopes);
  const toml=c.codexConfig(MCP,sel);
  assert.ok(toml.includes("[mcp_servers.job-tracker]")); assert.ok(toml.includes(`url = "${MCP}"`));
  assert.ok(!toml.includes("{")); for(const s of scopes.split(" ")) assert.ok(toml.includes(`"${s}"`));
  const custom=JSON.parse(c.customAgentConfig(API,MCP,sel));
  assert.equal(custom.url,MCP);
  assert.equal(custom.auth.protectedResourceMetadata,`${API}/.well-known/oauth-protected-resource/mcp`);
  assert.deepEqual(custom.auth.scopes,scopes.split(" "));
  for (const out of [c.openCodeV1Config(MCP,sel),c.openCodeV2Config(MCP,sel),c.cursorConfig(MCP,sel),c.claudeDesktopConfig(MCP,sel),toml,c.customAgentConfig(API,MCP,sel)])
    assert.ok(!/jt_pat_[A-Za-z0-9]/.test(out), "no real PAT in remote snippet");
}
assert.ok(c.localStdioConfig(API).includes("<YOUR_JT_PAT>"));
// Mobile logout wiring (static verification)
const settings=readFileSync(new URL("../components/SettingsView.tsx",import.meta.url),"utf8");
const page=readFileSync(new URL("../app/page.tsx",import.meta.url),"utf8");
assert.ok(settings.includes("settingsMobileAccount")); assert.ok(settings.includes("onLogout()"));
assert.ok(page.includes("<SettingsView token={token} user={user} toast={toast} onLogout={logout} />"));
console.log("mcpConfig tests passed");
