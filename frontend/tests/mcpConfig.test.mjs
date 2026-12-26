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
// Settings polish / scrollbar regression checks (static)
const css=readFileSync(new URL("../app/globals.css",import.meta.url),"utf8");
assert.ok(css.includes("color-scheme:dark") && css.includes("color-scheme:light"));
assert.ok(!/html,body\{overflow-x:(hidden|clip)/.test(css), "no root overflow masking");
assert.ok(css.includes(".kanban::-webkit-scrollbar-track{background:transparent}"));
assert.ok(css.includes(".columnBody::-webkit-scrollbar-thumb"));
assert.ok(css.includes("scrollbar-color:var(--scroll-thumb) transparent"));
assert.ok(css.includes(".settingsWorkspace") && css.includes("grid-template-columns:minmax(0,1.05fr)"));
assert.ok(css.includes(".settingsModeScopeRow"));
assert.ok(css.includes("grid-template-columns:repeat(3,minmax(0,1fr))"), "mobile tabs fit, no clip");
assert.ok(css.includes(".mcpCodeViewer{white-space:pre-wrap;overflow-wrap:anywhere"));
assert.ok(settings.includes("settingsWorkspace") && settings.includes("onTabKeyDown"));
assert.ok(settings.includes("Manage your job tracker and connected AI agents."));
// Tabbed Settings workspace + desktop card hierarchy (static)
for (const t of ["Developer MCP","Personal Access Tokens","Connected Apps","Account"])
  assert.ok(settings.includes(t), `settings tab ${t}`);
assert.ok(settings.includes('settingsTab === "developer"') && settings.includes('settingsTab === "tokens"')
  && settings.includes('settingsTab === "apps"') && settings.includes('settingsTab === "account"'),
  "only active settings tab renders");
assert.ok(settings.includes("settingsNav") && settings.includes("onSettingsTabKeyDown"));
assert.ok(!settings.includes("Billing") && !settings.includes(">Team<"), "no fake tabs");
const card=readFileSync(new URL("../components/JobCard.tsx",import.meta.url),"utf8");
assert.ok(card.includes("cardMeta") && card.includes("nextText") && card.includes("title={tech.join"));
assert.ok(css.includes("@media (min-width:768px)") && css.includes(".jobCard{min-height:198px"));
assert.ok(css.includes(".jobCard .nextText{display:-webkit-box;-webkit-line-clamp:2"));
assert.ok(css.includes(".cardFoot{margin-top:auto"));
assert.ok(css.includes(".settingsNav button.active{color:var(--accent);border-bottom-color:var(--accent)}"));
// ui-ux corrective pass (issue #17)
assert.ok(css.includes(".column{width:312px;flex:0 0 312px"), "desktop columns 312px");
assert.ok(css.includes(".cardMeta .chipLoc,.cardMeta .chipMode{background:transparent"), "location/mode de-cluttered");
// issue #19: Archived switch inside Filters panel, no standalone pill anywhere
assert.ok(!page.includes("archivedToggle") && !css.includes(".archivedToggle"), "no standalone Archived pill");
const toolbar=readFileSync(new URL("../components/PipelineToolbar.tsx",import.meta.url),"utf8");
assert.ok(toolbar.includes('role="switch"') && toolbar.includes("Include archived jobs") && toolbar.includes("visibilityRow"), "visibility switch in filter panel");
assert.ok(toolbar.includes("showArchivedFilter && showArchived ? 1 : 0"), "badge counts archived");
assert.ok(toolbar.includes("setShowArchived?.(false)"), "reset clears archived");
assert.ok((page.match(/showArchivedFilter/g)||[]).length===1, "archived filter Jobs only");
assert.ok(page.includes('"pipeline", "jobs", "companies", "applications", "settings"'), "mobile nav incl Companies");
assert.ok(css.includes("grid-template-columns:repeat(5,minmax(0,1fr))"), "5-item bottom nav");
const analytics=readFileSync(new URL("../components/AnalyticsView.tsx",import.meta.url),"utf8");
assert.ok(analytics.includes("pageHead analyticsHead") && analytics.includes("analyticsWindow"), "period selector in header");
assert.ok(!page.includes("<h1>Analytics</h1>"), "single analytics heading");
console.log("mcpConfig tests passed");
