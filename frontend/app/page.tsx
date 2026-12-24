"use client";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { Application, Company, Job, Page, STATUSES, Stats, Status, User, api } from "../lib/api";

type AuthResponse = { access_token: string; token_type: string; user: User };
type Drawer = "job" | "company" | null;
type Tab = "jobs" | "companies" | "applications";
const emptyJob = { title: "", company_id: "", location: "", salary_min: "", salary_max: "", source_url: "", deadline: "" };
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const fmtDate = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
const relDays = (iso: string) => Math.round((new Date(iso + "T00:00:00").getTime() - new Date(new Date().toDateString()).getTime()) / 86400000);
const deadlineLabel = (iso: string) => { const d = relDays(iso); return d < 0 ? `Deadline passed ${-d}d ago` : d === 0 ? "Deadline today" : d === 1 ? "Deadline tomorrow" : `Deadline in ${d} days`; };

function Icon({ d }: { d: string }) {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}
const icons = {
  board: "M4 4h4v16H4zM10 4h4v10h-4zM16 4h4v13h-4z",
  briefcase: "M3 8h18v11H3zM9 8V5h6v3M3 13h18",
  building: "M5 21V4h9v17M14 9h5v12M2 21h20M8 8h2M8 12h2M8 16h2",
  send: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
  search: "M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM20 20l-3.8-3.8",
  plus: "M12 5v14M5 12h14",
  refresh: "M20 12a8 8 0 1 1-2.3-5.6M20 3v5h-5",
  x: "M6 6l12 12M18 6L6 18",
  logout: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  pin: "M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
};

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [auth, setAuth] = useState({ email: "", password: "", full_name: "" });
  const [stats, setStats] = useState<Stats | null>(null);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [companyForm, setCompanyForm] = useState({ name: "", website: "", location: "" });
  const [jobForm, setJobForm] = useState(emptyJob);
  const [editingJob, setEditingJob] = useState<number | null>(null);
  const [editingCompany, setEditingCompany] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [companyFilter, setCompanyFilter] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [view, setView] = useState<"board" | "list">("board");
  const [drawer, setDrawer] = useState<Drawer>(null);
  const [tab, setTab] = useState<Tab>("jobs");
  const [activeNav, setActiveNav] = useState("Pipeline");

  useEffect(() => { setToken(localStorage.getItem("job_tracker_token")); }, []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setDrawer(null); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const load = useCallback(async (activeToken = token) => {
    if (!activeToken) return;
    setLoading(true); setError("");
    try {
      const params = new URLSearchParams({ limit: "100" });
      if (search) params.set("q", search);
      if (statusFilter) params.set("status", statusFilter);
      if (companyFilter) params.set("company_id", companyFilter);
      const [me, s, c, j, a] = await Promise.all([
        api<User>("/auth/me", activeToken),
        api<Stats>("/stats", activeToken),
        api<Page<Company>>("/companies?limit=100", activeToken),
        api<Page<Job>>(`/jobs?${params}`, activeToken),
        api<Page<Application>>(`/applications?limit=100${statusFilter ? `&status=${statusFilter}` : ""}${search ? `&q=${encodeURIComponent(search)}` : ""}`, activeToken),
      ]);
      setUser(me); setStats(s); setCompanies(c.items); setJobs(j.items); setApplications(a.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load dashboard");
      if (String(e).includes("401") || String(e).toLowerCase().includes("credential")) { localStorage.removeItem("job_tracker_token"); setToken(null); }
    } finally { setLoading(false); }
  }, [token, search, statusFilter, companyFilter]);

  useEffect(() => { if (token) void load(token); }, [token]); // filters apply on Search
  useEffect(() => {
    if (!applications.length) return;
    const first = STATUSES.find((st) => applications.some((a) => a.status === st));
    if (first && first !== "saved" && window.innerWidth < 1024) document.querySelector(`.column[data-status="${first}"]`)?.scrollIntoView({ behavior: "smooth", inline: "start", block: "nearest" });
  }, [applications.length]); // eslint-disable-line react-hooks/exhaustive-deps

  async function submitAuth(e: FormEvent) {
    e.preventDefault(); setLoading(true); setError(""); setMessage("");
    try {
      const body = mode === "register" ? auth : { email: auth.email, password: auth.password };
      const data = await api<AuthResponse>(`/auth/${mode}`, null, { method: "POST", body: JSON.stringify(body) });
      localStorage.setItem("job_tracker_token", data.access_token);
      setToken(data.access_token); setUser(data.user);
    } catch (err) { setError(err instanceof Error ? err.message : "Auth failed"); }
    finally { setLoading(false); }
  }

  function logout() { localStorage.removeItem("job_tracker_token"); setToken(null); setUser(null); setStats(null); }
  async function run(action: () => Promise<void>, ok: string) {
    setLoading(true); setError(""); setMessage("");
    try { await action(); setMessage(ok); await load(token); }
    catch (e) { setError(e instanceof Error ? e.message : "Action failed"); }
    finally { setLoading(false); }
  }

  async function saveCompany(e: FormEvent) {
    e.preventDefault();
    const body = { name: companyForm.name, website: companyForm.website || null, location: companyForm.location || null };
    await run(async () => {
      await api(editingCompany ? `/companies/${editingCompany}` : "/companies", token, { method: editingCompany ? "PATCH" : "POST", body: JSON.stringify(body) });
      setCompanyForm({ name: "", website: "", location: "" }); setEditingCompany(null); setDrawer(null);
    }, editingCompany ? "Company updated." : "Company added.");
  }

  async function saveJob(e: FormEvent) {
    e.preventDefault();
    const body = {
      title: jobForm.title,
      company_id: jobForm.company_id ? Number(jobForm.company_id) : null,
      location: jobForm.location || null,
      salary_min: jobForm.salary_min ? Number(jobForm.salary_min) : null,
      salary_max: jobForm.salary_max ? Number(jobForm.salary_max) : null,
      source_url: jobForm.source_url || null,
      deadline: jobForm.deadline || null,
    };
    await run(async () => {
      await api(editingJob ? `/jobs/${editingJob}` : "/jobs", token, { method: editingJob ? "PATCH" : "POST", body: JSON.stringify(body) });
      setJobForm(emptyJob); setEditingJob(null); setDrawer(null);
    }, editingJob ? "Job updated." : "Job added.");
  }

  async function apply(job: Job) {
    await run(async () => {
      await api("/applications", token, { method: "POST", body: JSON.stringify({ job_id: job.id, status: "applied", applied_at: new Date().toISOString().slice(0, 10) }) });
    }, `Application added for ${job.title}.`);
  }

  const moveStatus = (app: Application, status: string) =>
    run(async () => api(`/applications/${app.id}`, token, { method: "PATCH", body: JSON.stringify({ status: status as Status }) }), "Pipeline status updated.");

  if (!token) return (
    <main className="authShell">
      <section className="authSide">
        <div className="brandRow"><span className="logoMark">JT</span><b>Job Tracker</b></div>
        <h1>Every application,<br />one pipeline.</h1>
        <ol className="stageList">
          {STATUSES.map((s) => <li key={s}><span className={`dot ${s}`} />{cap(s)}</li>)}
        </ol>
        
      </section>
      <section className="authPanel">
        <div className="authCard">
          <h2>{mode === "register" ? "Create your workspace" : "Welcome back"}</h2>
          <p className="sub">{mode === "register" ? "Start tracking in under a minute." : "Log in to your dashboard."}</p>
          {error && <p className="notice error">{error}</p>}
          <form className="form" onSubmit={submitAuth}>
            {mode === "register" && <label>Full name<input autoComplete="name" value={auth.full_name} onChange={(e) => setAuth({ ...auth, full_name: e.target.value })} /></label>}
            <label>Email<input type="email" autoComplete="email" required value={auth.email} onChange={(e) => setAuth({ ...auth, email: e.target.value })} /></label>
            <label>Password<input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} required minLength={mode === "register" ? 8 : 1} value={auth.password} onChange={(e) => setAuth({ ...auth, password: e.target.value })} /></label>
            <button className="btn primary block" disabled={loading}>{loading ? "Please wait" : mode === "register" ? "Create account" : "Log in"}</button>
          </form>
          <button className="linkBtn" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "No account yet? Register" : "Already registered? Log in"}
          </button>
          
        </div>
      </section>
    </main>
  );

  const initials = (user?.full_name || user?.email || "K").slice(0, 2).toUpperCase();
  const nav: { id: string; label: string; icon: string; tab?: Tab }[] = [
    { id: "pipeline", label: "Pipeline", icon: icons.board },
    { id: "records", label: "Jobs", icon: icons.briefcase, tab: "jobs" },
    { id: "records", label: "Companies", icon: icons.building, tab: "companies" },
    { id: "records", label: "Applications", icon: icons.send, tab: "applications" },
  ];
  const go = (id: string, t?: Tab, label?: string) => {
    if (t) setTab(t);
    if (label) setActiveNav(label);
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="appShell">
      <aside className="sidebar">
        <div className="brandRow"><span className="logoMark">JT</span><div><b>Job Tracker</b><small>Career workspace</small></div></div>
        <nav>
          {nav.map((n) => (
            <button key={n.label} className={activeNav === n.label ? "navItem active" : "navItem"} onClick={() => go(n.id, n.tab, n.label)}>
              <Icon d={n.icon} />{n.label}
            </button>
          ))}
        </nav>
        <div className="sideFoot">
          <div className="userRow"><span className="avatar">{initials}</span><div className="userMeta"><b>{user?.full_name || "kz"}</b><small>{user?.email || "Loading"}</small></div></div>
          <button className="btn quiet block" onClick={logout}><Icon d={icons.logout} />Log out</button>
        </div>
      </aside>

      <header className="mobileBar">
        <div className="brandRow"><span className="logoMark">JT</span><b>Job Tracker</b></div>
        <button className="iconBtn" aria-label="Log out" onClick={logout}><Icon d={icons.logout} /></button>
      </header>

      <main className="main">
        <div className="pageHead">
          <div>
            <h1>Pipeline</h1>
            <p className="sub">{stats ? `${stats.total_applications} application${stats.total_applications===1?'':'s'} · ${stats.upcoming_deadlines_7d} deadline${stats.upcoming_deadlines_7d===1?'':'s'} in the next 7 days` : "Loading your workspace"}</p>
          </div>
          <div className="headActions">
            <button className="btn quiet" onClick={() => load(token)} disabled={loading}><Icon d={icons.refresh} />{loading ? "Refreshing" : "Refresh"}</button>
            <button className="btn quiet" onClick={() => { setEditingCompany(null); setCompanyForm({ name: "", website: "", location: "" }); setDrawer("company"); }}><Icon d={icons.plus} />Company</button>
            <button className="btn primary" onClick={() => { setEditingJob(null); setJobForm(emptyJob); setDrawer("job"); }}><Icon d={icons.plus} />Add job</button>
          </div>
        </div>

        {error && <p className="notice error">{error}</p>}
        {message && <p className="notice ok">{message}</p>}


        <section className="toolbar">
          <div className="searchBox"><Icon d={icons.search} /><input aria-label="Search jobs and applications" placeholder="Search role, company, location" value={search} onChange={(e) => setSearch(e.target.value)} onKeyDown={(e) => e.key === "Enter" && load(token)} /></div>
          <select aria-label="Status filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{cap(s)}</option>)}
          </select>
          <select aria-label="Company filter" value={companyFilter} onChange={(e) => setCompanyFilter(e.target.value)}>
            <option value="">All companies</option>{companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <button className="btn primary" onClick={() => load(token)} disabled={loading}>Search</button>
          {(search || statusFilter || companyFilter) && <button className="btn quiet" onClick={() => { setSearch(""); setStatusFilter(""); setCompanyFilter(""); }}>Clear</button>}
          <div className="toggle" role="group" aria-label="View">
            <button className={view === "board" ? "active" : ""} onClick={() => setView("board")}>Board</button>
            <button className={view === "list" ? "active" : ""} onClick={() => setView("list")}>List</button>
          </div>
        </section>

        <section id="pipeline">
          {view === "board" ? (
            <div className="kanban" aria-label="Application board">
              {STATUSES.map((status) => {
                const cards = applications.filter((a) => a.status === status);
                return (
                  <div className={cards.length===0 ? "column isEmpty" : "column"} data-status={status} key={status}>
                    <header><span className={`dot ${status}`} /><b>{cap(status)}</b><span className="colCount">{stats?.by_status?.[status] ?? cards.length}</span></header>
                    <div className="columnBody">
                      {cards.length === 0 ? <p className="emptyCol">Nothing here yet</p> : cards.map((app) => (
                        <article className="jobCard" key={app.id}>
                          <div className="cardTop">
                            <span className="companyAvatar">{(app.job?.company?.name || app.job?.title || "J").slice(0, 1).toUpperCase()}</span>
                            <div><h3>{app.job?.title || `Job #${app.job_id}`}</h3><p>{app.job?.company?.name || "No company"}</p></div>
                          </div>
                          <div className="meta">
                            {app.job?.location && <span><Icon d={icons.pin} />{app.job.location}</span>}
                            {app.job?.deadline && <span className={relDays(app.job.deadline) <= 7 ? 'urgent' : ''}><Icon d={icons.clock} />{deadlineLabel(app.job.deadline)}</span>}
                            {app.applied_at && <span>Applied {fmtDate(app.applied_at)}</span>}
                          </div>
                          {app.next_step && <p className="nextStep"><span>Next</span>{app.next_step}</p>}
                          <select aria-label="Move application" value={app.status} onChange={(e) => moveStatus(app, e.target.value)}>
                            {STATUSES.map((s) => <option key={s} value={s}>{cap(s)}</option>)}
                          </select>
                        </article>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="tableWrap">
              <table>
                <thead><tr><th>Role</th><th>Company</th><th>Status</th><th>Applied</th><th>Deadline</th><th>Next step</th></tr></thead>
                <tbody>
                  {applications.length === 0 ? <tr><td colSpan={6} className="emptyCell">No applications yet. Add a job, then mark it applied.</td></tr>
                    : applications.map((app) => (
                      <tr key={app.id}>
                        <td><b>{app.job?.title || `Job #${app.job_id}`}</b></td>
                        <td>{app.job?.company?.name || "–"}</td>
                        <td><span className={`badge ${app.status}`}>{cap(app.status)}</span></td>
                        <td>{app.applied_at ? fmtDate(app.applied_at) : "–"}</td><td>{app.job?.deadline ? fmtDate(app.job.deadline) : "–"}</td><td>{app.next_step || "–"}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section id="records" className="records">
          <div className="tabs" role="tablist">
            {(["jobs", "companies", "applications"] as Tab[]).map((t) => (
              <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "active" : ""} onClick={() => setTab(t)}>
                {cap(t)} <span>{t === "jobs" ? jobs.length : t === "companies" ? companies.length : applications.length}</span>
              </button>
            ))}
          </div>

          {tab === "jobs" && (
            <div className="list">
              {jobs.length === 0 ? <p className="emptyState">No jobs match. Add your first job to start the pipeline.</p> : jobs.map((job) => (
                <div className="listRow" key={job.id}>
                  <div className="listMain">
                    <b>{job.title}</b>
                    <small>{job.company?.name || "No company"} · {job.location || "No location"}{job.deadline ? ` · ${deadlineLabel(job.deadline).toLowerCase()}` : ""}{(job.salary_min || job.salary_max) ? ` · ${job.salary_min ?? "?"} to ${job.salary_max ?? "?"}` : ""}</small>
                  </div>
                  <div className="rowActions">
                    {job.source_url && <a className="btn quiet small" href={job.source_url} target="_blank" rel="noreferrer">Source</a>}
                    <button className="btn quiet small" onClick={() => apply(job)}>Mark applied</button>
                    <button className="btn quiet small" onClick={() => { setEditingJob(job.id); setJobForm({ title: job.title, company_id: job.company_id ? String(job.company_id) : "", location: job.location || "", salary_min: job.salary_min ? String(job.salary_min) : "", salary_max: job.salary_max ? String(job.salary_max) : "", source_url: job.source_url || "", deadline: job.deadline || "" }); setDrawer("job"); }}>Edit</button>
                    <button className="btn danger small" onClick={() => confirm(`Delete ${job.title}?`) && run(async () => api(`/jobs/${job.id}`, token, { method: "DELETE" }), "Job deleted.")}>Delete</button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "companies" && (
            <div className="list">
              {companies.length === 0 ? <p className="emptyState">No companies yet.</p> : companies.map((c) => (
                <div className="listRow" key={c.id}>
                  <span className="companyAvatar">{c.name.slice(0, 1).toUpperCase()}</span>
                  <div className="listMain"><b>{c.name}</b><small>{c.location || "No location"}</small></div>
                  <div className="rowActions">
                    {c.website && <a className="btn quiet small" href={c.website} target="_blank" rel="noreferrer">Website</a>}
                    <button className="btn quiet small" onClick={() => { setEditingCompany(c.id); setCompanyForm({ name: c.name, website: c.website || "", location: c.location || "" }); setDrawer("company"); }}>Edit</button>
                    <button className="btn danger small" onClick={() => confirm(`Delete ${c.name}?`) && run(async () => api(`/companies/${c.id}`, token, { method: "DELETE" }), "Company deleted.")}>Delete</button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {tab === "applications" && (
            <div className="list">
              {applications.length === 0 ? <p className="emptyState">No applications yet.</p> : applications.map((app) => (
                <div className="listRow" key={app.id}>
                  <div className="listMain">
                    <b>{app.job?.title || `Job #${app.job_id}`}</b>
                    <small>{app.job?.company?.name || ""}{app.applied_at ? ` · applied ${fmtDate(app.applied_at)}` : ""}{app.next_step ? ` · ${app.next_step}` : ""}</small>
                  </div>
                  <div className="rowActions">
                    <select aria-label="Application status" value={app.status} onChange={(e) => moveStatus(app, e.target.value)}>
                      {STATUSES.map((s) => <option key={s} value={s}>{cap(s)}</option>)}
                    </select>
                    <button className="btn danger small" onClick={() => confirm("Delete this application?") && run(async () => api(`/applications/${app.id}`, token, { method: "DELETE" }), "Application deleted.")}>Delete</button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </main>

      <nav className="bottomNav" aria-label="Primary">
        {nav.map((n) => (
          <button key={n.label} className={activeNav === n.label ? "active" : ""} onClick={() => go(n.id, n.tab, n.label)}>
            <Icon d={n.icon} /><span>{n.label}</span>
          </button>
        ))}
      </nav>

      {drawer && (
        <div className="scrim" onClick={() => setDrawer(null)}>
          <aside className="drawer" role="dialog" aria-modal="true" aria-label={drawer === "job" ? "Job form" : "Company form"} onClick={(e) => e.stopPropagation()}>
            <div className="drawerHead">
              <h2>{drawer === "job" ? (editingJob ? "Edit job" : "Add job") : (editingCompany ? "Edit company" : "Add company")}</h2>
              <button className="iconBtn" aria-label="Close" onClick={() => setDrawer(null)}><Icon d={icons.x} /></button>
            </div>
            {drawer === "company" ? (
              <form className="form" onSubmit={saveCompany}>
                <label>Name *<input required autoFocus value={companyForm.name} onChange={(e) => setCompanyForm({ ...companyForm, name: e.target.value })} /></label>
                <label>Website<input placeholder="https://example.com" value={companyForm.website} onChange={(e) => setCompanyForm({ ...companyForm, website: e.target.value })} /></label>
                <label>Location<input value={companyForm.location} onChange={(e) => setCompanyForm({ ...companyForm, location: e.target.value })} /></label>
                <div className="drawerActions">
                  <button type="button" className="btn quiet" onClick={() => setDrawer(null)}>Cancel</button>
                  <button className="btn primary" disabled={loading}>{editingCompany ? "Save changes" : "Add company"}</button>
                </div>
              </form>
            ) : (
              <form className="form" onSubmit={saveJob}>
                <label>Title *<input required autoFocus value={jobForm.title} onChange={(e) => setJobForm({ ...jobForm, title: e.target.value })} /></label>
                <label>Company
                  <select value={jobForm.company_id} onChange={(e) => setJobForm({ ...jobForm, company_id: e.target.value })}>
                    <option value="">No company</option>{companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                  </select>
                </label>
                <label>Location<input value={jobForm.location} onChange={(e) => setJobForm({ ...jobForm, location: e.target.value })} /></label>
                <div className="formTwo">
                  <label>Salary min (BDT)<input type="number" min="0" value={jobForm.salary_min} onChange={(e) => setJobForm({ ...jobForm, salary_min: e.target.value })} /></label>
                  <label>Salary max (BDT)<input type="number" min="0" value={jobForm.salary_max} onChange={(e) => setJobForm({ ...jobForm, salary_max: e.target.value })} /></label>
                </div>
                <label>Source URL<input placeholder="https://example.com/job" value={jobForm.source_url} onChange={(e) => setJobForm({ ...jobForm, source_url: e.target.value })} /></label>
                <label>Deadline<input type="date" value={jobForm.deadline} onChange={(e) => setJobForm({ ...jobForm, deadline: e.target.value })} /></label>
                <div className="drawerActions">
                  <button type="button" className="btn quiet" onClick={() => setDrawer(null)}>Cancel</button>
                  <button className="btn primary" disabled={loading}>{editingJob ? "Save changes" : "Add job"}</button>
                </div>
              </form>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}
