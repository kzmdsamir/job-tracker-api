"use client";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { API_URL, Application, Company, Job, Page, STATUSES, Stats, Status, User, api } from "../lib/api";

type AuthResponse = { access_token: string; token_type: string; user: User };
const emptyJob = { title: "", company_id: "", location: "", salary_min: "", salary_max: "", source_url: "", deadline: "" };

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

  useEffect(() => { setToken(localStorage.getItem("job_tracker_token")); }, []);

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

  useEffect(() => { if (token) void load(token); }, [token]); // initial load; filters use Search button

  async function submitAuth(e: FormEvent) {
    e.preventDefault(); setLoading(true); setError(""); setMessage("");
    try {
      const body = mode === "register" ? auth : { email: auth.email, password: auth.password };
      const data = await api<AuthResponse>(`/auth/${mode}`, null, { method: "POST", body: JSON.stringify(body) });
      localStorage.setItem("job_tracker_token", data.access_token);
      setToken(data.access_token); setUser(data.user); setMessage(mode === "register" ? "Account created." : "Logged in.");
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
      setCompanyForm({ name: "", website: "", location: "" }); setEditingCompany(null);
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
      setJobForm(emptyJob); setEditingJob(null);
    }, editingJob ? "Job updated." : "Job added.");
  }

  async function apply(job: Job) {
    await run(async () => {
      await api("/applications", token, { method: "POST", body: JSON.stringify({ job_id: job.id, status: "applied", applied_at: new Date().toISOString().slice(0, 10) }) });
    }, `Application added for ${job.title}.`);
  }

  if (!token) return (
    <main className="wrap"><section className="card auth">
      <div className="brand">Job Tracker</div>
      <p className="sub">Jobs, applications and pipeline in one dashboard.</p>
      <p className="muted">API: {API_URL}</p>
      {error && <p className="error">{error}</p>}{message && <p className="ok">{message}</p>}
      <form className="grid" onSubmit={submitAuth}>
        {mode === "register" && <label>Full name<input value={auth.full_name} onChange={e => setAuth({ ...auth, full_name: e.target.value })} /></label>}
        <label>Email<input type="email" required value={auth.email} onChange={e => setAuth({ ...auth, email: e.target.value })} /></label>
        <label>Password<input type="password" required minLength={mode === "register" ? 8 : 1} value={auth.password} onChange={e => setAuth({ ...auth, password: e.target.value })} /></label>
        <button className="btn" disabled={loading}>{loading ? "Please wait…" : mode === "register" ? "Create account" : "Login"}</button>
      </form>
      <p><button className="btn secondary small" onClick={() => setMode(mode === "login" ? "register" : "login")}>{mode === "login" ? "Need account? Register" : "Already registered? Login"}</button></p>
    </section></main>
  );

  return <main className="wrap">
    <header className="top"><div><div className="brand">Job Tracker Dashboard</div><div className="sub">{user?.email || "Loading user…"} · API {API_URL}</div></div>
      <div className="row"><button className="btn secondary" onClick={() => load(token)} disabled={loading}>Refresh</button><button className="btn secondary" onClick={logout}>Logout</button></div></header>
    {error && <p className="error">{error}</p>}{message && <p className="ok">{message}</p>}
    <section className="grid stats">
      {[["Jobs", stats?.total_jobs], ["Companies", stats?.total_companies], ["Applications", stats?.total_applications], ["Deadlines ≤7d", stats?.upcoming_deadlines_7d]].map(([label, value]) =>
        <div className="card stat" key={String(label)}><span className="muted">{label}</span><b>{value ?? "—"}</b></div>)}
    </section>

    <section className="card" style={{ marginTop: 16 }}><h2>Pipeline</h2><div className="pipeline">
      {STATUSES.map(s => <div className="pipe" key={s}><span className={`badge ${s}`}>{s}</span><b>{stats?.by_status?.[s] ?? 0}</b></div>)}
    </div></section>

    <section className="card" style={{ marginTop: 16 }}><h2>Search & filter</h2><div className="grid two">
      <label>Search jobs/applications<input placeholder="React, Dhaka, company…" value={search} onChange={e => setSearch(e.target.value)} /></label>
      <label>Status<select value={statusFilter} onChange={e => setStatusFilter(e.target.value)}><option value="">All statuses</option>{STATUSES.map(s => <option key={s} value={s}>{s}</option>)}</select></label>
      <label>Company<select value={companyFilter} onChange={e => setCompanyFilter(e.target.value)}><option value="">All companies</option>{companies.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <div className="row"><button className="btn" onClick={() => load(token)} disabled={loading}>Search</button><button className="btn secondary" onClick={() => { setSearch(""); setStatusFilter(""); setCompanyFilter(""); }}>Clear</button></div>
    </div></section>

    <div className="grid two" style={{ marginTop: 16 }}>
      <section className="card"><h2>{editingCompany ? "Edit company" : "Add company"}</h2>
        <form className="grid" onSubmit={saveCompany}>
          <label>Name<input required value={companyForm.name} onChange={e => setCompanyForm({ ...companyForm, name: e.target.value })} /></label>
          <label>Website<input placeholder="https://…" value={companyForm.website} onChange={e => setCompanyForm({ ...companyForm, website: e.target.value })} /></label>
          <label>Location<input value={companyForm.location} onChange={e => setCompanyForm({ ...companyForm, location: e.target.value })} /></label>
          <button className="btn" disabled={loading}>{editingCompany ? "Update company" : "Add company"}</button>
        </form>
        <h3>Companies ({companies.length})</h3>
        {companies.length === 0 ? <p className="muted">No companies yet.</p> : companies.map(c => <div className="item" key={c.id}>
          <div className="row between"><span className="title">{c.name}</span><span className="row">
            <button className="btn secondary small" onClick={() => { setEditingCompany(c.id); setCompanyForm({ name: c.name, website: c.website || "", location: c.location || "" }); }}>Edit</button>
            <button className="btn danger small" onClick={() => confirm(`Delete ${c.name}?`) && run(async () => api(`/companies/${c.id}`, token, { method: "DELETE" }), "Company deleted.")}>Delete</button></span></div>
          <div className="muted">{c.location || "No location"}{c.website ? <> · <a href={c.website} target="_blank">website</a></> : null}</div></div>)}
      </section>

      <section className="card"><h2>{editingJob ? "Edit job" : "Add job"}</h2>
        <form className="grid" onSubmit={saveJob}>
          <label>Title<input required value={jobForm.title} onChange={e => setJobForm({ ...jobForm, title: e.target.value })} /></label>
          <label>Company<select value={jobForm.company_id} onChange={e => setJobForm({ ...jobForm, company_id: e.target.value })}><option value="">No company</option>{companies.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label>Location<input value={jobForm.location} onChange={e => setJobForm({ ...jobForm, location: e.target.value })} /></label>
          <div className="grid two"><label>Salary min<input type="number" min="0" value={jobForm.salary_min} onChange={e => setJobForm({ ...jobForm, salary_min: e.target.value })} /></label>
          <label>Salary max<input type="number" min="0" value={jobForm.salary_max} onChange={e => setJobForm({ ...jobForm, salary_max: e.target.value })} /></label></div>
          <label>Source URL<input placeholder="https://…" value={jobForm.source_url} onChange={e => setJobForm({ ...jobForm, source_url: e.target.value })} /></label>
          <label>Deadline<input type="date" value={jobForm.deadline} onChange={e => setJobForm({ ...jobForm, deadline: e.target.value })} /></label>
          <button className="btn" disabled={loading}>{editingJob ? "Update job" : "Add job"}</button>
        </form>
      </section>
    </div>

    <section className="card" style={{ marginTop: 16 }}><h2>Jobs ({jobs.length})</h2>
      {jobs.length === 0 ? <p className="muted">No jobs match.</p> : jobs.map(job => <div className="item" key={job.id}>
        <div className="row between"><span className="title">{job.title}</span><span className="row">
          <button className="btn small" onClick={() => apply(job)}>Mark applied</button>
          <button className="btn secondary small" onClick={() => { setEditingJob(job.id); setJobForm({ title: job.title, company_id: job.company_id ? String(job.company_id) : "", location: job.location || "", salary_min: job.salary_min ? String(job.salary_min) : "", salary_max: job.salary_max ? String(job.salary_max) : "", source_url: job.source_url || "", deadline: job.deadline || "" }); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Edit</button>
          <button className="btn danger small" onClick={() => confirm(`Delete ${job.title}?`) && run(async () => api(`/jobs/${job.id}`, token, { method: "DELETE" }), "Job deleted.")}>Delete</button></span></div>
        <div className="muted">{job.company?.name || "No company"} · {job.location || "No location"}{job.deadline ? ` · deadline ${job.deadline}` : ""}{(job.salary_min || job.salary_max) ? ` · salary ${job.salary_min ?? "?"}–${job.salary_max ?? "?"}` : ""}{job.source_url ? <> · <a href={job.source_url} target="_blank">source</a></> : null}</div>
      </div>)}
    </section>

    <section className="card" style={{ marginTop: 16 }}><h2>Applications ({applications.length})</h2>
      {applications.length === 0 ? <p className="muted">No applications yet. Add a job, then Mark applied.</p> : applications.map(app => <div className="item" key={app.id}>
        <div className="row between"><span className="title">{app.job?.title || `Job #${app.job_id}`}</span><span className={`badge ${app.status}`}>{app.status}</span></div>
        <div className="muted">{app.job?.company?.name || ""}{app.applied_at ? ` · applied ${app.applied_at}` : ""}{app.next_step ? ` · next: ${app.next_step}` : ""}</div>
        <div className="row" style={{ marginTop: 10 }}>
          <select aria-label="Application status" value={app.status} onChange={e => run(async () => api(`/applications/${app.id}`, token, { method: "PATCH", body: JSON.stringify({ status: e.target.value as Status }) }), "Pipeline status updated.")} style={{ maxWidth: 220 }}>
            {STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
          </select>
          <button className="btn danger small" onClick={() => confirm("Delete this application?") && run(async () => api(`/applications/${app.id}`, token, { method: "DELETE" }), "Application deleted.")}>Delete</button>
        </div></div>)}
    </section>
  </main>;
}
