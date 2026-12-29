"use client";
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Application, Company, Job, Note, Page, STATUSES, Stats, Status, User, api, ApiError, SESSION_EXPIRED_EVENT } from "../lib/api";
import {
  JobExtras, NEXT_STAGE, STAGE_LABEL, deadlineInfo, fmtDate, fmtSalary,
  inferWorkMode, loadExtras, relDays, todayISO,
} from "../lib/utils";
import { ConfirmDialog, DeadlineBadge, EmptyState, Icon, OverflowMenu, SkeletonBoard, Spinner, StatusPill, StatusPillSelect, Toast, Toasts, icons } from "../components/ui";
import KpiStrip from "../components/KpiStrip";
import PipelineToolbar, { EMPTY_FILTERS, Filters, NOT_SPECIFIED } from "../components/PipelineToolbar";
import JobCard from "../components/JobCard";
import KanbanColumn from "../components/KanbanColumn";
import AddJobDrawer, { EMPTY_JOB_FORM, JobFormState } from "../components/AddJobDrawer";
import SettingsView from "../components/SettingsView";
import { AuiAvatar, AuiBadge, AuiCard, AuiCardContent, AuiCardFooter, AuiCardHeader } from "../components/affect";
import AnalyticsView from "../components/AnalyticsView";
import {
  LEGACY_EXTRAS_SYNCED_KEY, executeLegacyExtrasSync, hasLegacyExtras,
  planLegacyExtrasSync, toApiWorkMode, toDisplayWorkMode,
} from "../lib/extrasSync";

type AuthResponse = { access_token: string; token_type: string; user: User };
type View = "pipeline" | "jobs" | "companies" | "applications" | "analytics" | "settings";
const NAV: { id: View; label: string; icon: string }[] = [
  { id: "pipeline", label: "Pipeline", icon: icons.board },
  { id: "jobs", label: "Jobs", icon: icons.briefcase },
  { id: "companies", label: "Companies", icon: icons.building },
  { id: "applications", label: "Applications", icon: icons.send },
  { id: "analytics", label: "Analytics", icon: icons.chart },
  { id: "settings", label: "Settings", icon: icons.settings },
];
const BOTTOM_NAV = NAV.filter((n) => ["pipeline", "jobs", "companies", "applications", "settings"].includes(n.id));

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [booted, setBooted] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [auth, setAuth] = useState({ email: "", password: "", full_name: "" });
  const [stats, setStats] = useState<Stats | null>(null);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [legacyExtras, setLegacyExtras] = useState<Record<string, JobExtras>>({});
  const [legacySynced, setLegacySynced] = useState(true);
  const [syncingLegacy, setSyncingLegacy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [skeletonVisible, setSkeletonVisible] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [view, setView] = useState<View>("pipeline");
  const [boardView, setBoardView] = useState<"board" | "list">("board");
  const [filters, setFilters] = useState<Filters>(EMPTY_FILTERS);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerInitial, setDrawerInitial] = useState<JobFormState>(EMPTY_JOB_FORM);
  const [editingJobId, setEditingJobId] = useState<number | null>(null);
  const [companyDrawer, setCompanyDrawer] = useState<null | { id: number | null; name: string; website: string; location: string }>(null);
  const [confirm, setConfirm] = useState<null | { title: string; body: string; label: string; action: () => void }>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [dragId, setDragId] = useState<number | null>(null);
  const [collapsed, setCollapsed] = useState(false);
  const [companyQ, setCompanyQ] = useState("");
  const [appQ, setAppQ] = useState("");
  const [appStatus, setAppStatus] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [jobSort, setJobSort] = useState("newest");
  const [activeStage, setActiveStage] = useState<Status>("saved");
  const boardRef = useRef<HTMLDivElement>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const toastId = useRef(0);
  const importRef = useRef<HTMLInputElement>(null);

  const toast = useCallback((text: string, tone: "ok" | "error" = "ok", undo?: () => void) => {
    const id = ++toastId.current;
    setToasts((t) => [...t.slice(-3), { id, text, tone, undo }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), undo ? 8000 : 4200);
  }, []);

  useEffect(() => {
    setToken(localStorage.getItem("job_tracker_token"));
    setLegacyExtras(loadExtras());
    setLegacySynced(localStorage.getItem(LEGACY_EXTRAS_SYNCED_KEY) === "true");
    setCollapsed(localStorage.getItem("jt_sidebar") === "collapsed");
    setTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
    const hash = window.location.hash.replace("#", "");
    if (NAV.some((n) => n.id === hash)) setView(hash as View);
    setBooted(true);
  }, []);

  useEffect(() => {
    const onExpired = () => {
      localStorage.removeItem("job_tracker_token");
      setToken(null); setUser(null); setStats(null); setJobs([]); setApplications([]); setCompanies([]);
      setDrawerOpen(false); setConfirm(null); setMode("login");
      setError("Session expired. Your data is safe — please log in again.");
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, []);

  const load = useCallback(async (activeToken = token) => {
    if (!activeToken) return;
    setLoading(true); setLoadError("");
    try {
      const [me, s, c, j, a] = await Promise.all([
        api<User>("/auth/me", activeToken),
        api<Stats>("/stats", activeToken),
        api<Page<Company>>("/companies?limit=100", activeToken),
        api<Page<Job>>("/jobs?limit=100&include_archived=true", activeToken),
        api<Page<Application>>("/applications?limit=100&include_archived=true", activeToken),
      ]);
      setUser(me); setStats(s); setCompanies(c.items); setJobs(j.items); setApplications(a.items);
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Could not load dashboard";
      if (e instanceof ApiError && e.status === 401) { /* session-expired listener clears token + redirects to login */ }
      /* Issue #24: inline error with Retry (cards stay put on refresh)
         instead of a toast that disappears with no way back. */
      else setLoadError(msg);
    } finally { setLoading(false); }
  }, [token]);

  /* Issue #24 anti-flash: only show the skeleton if the first load is still
     running after 150ms; fast loads go straight to cards. A refresh with
     cards already on screen never swaps them for skeletons. */
  const initialLoading = loading && applications.length === 0;
  useEffect(() => {
    if (!initialLoading) { setSkeletonVisible(false); return; }
    const t = setTimeout(() => setSkeletonVisible(true), 150);
    return () => clearTimeout(t);
  }, [initialLoading]);

  useEffect(() => { if (token) void load(token); }, [token]); // eslint-disable-line react-hooks/exhaustive-deps

  /* #add-job hash opens drawer; closing clears it */
  const openDrawer = useCallback((initial: JobFormState, jobId: number | null) => {
    setDrawerInitial(initial); setEditingJobId(jobId); setDrawerOpen(true);
    if (window.location.hash !== "#add-job") history.pushState(null, "", "#add-job");
  }, []);
  const closeDrawer = useCallback(() => {
    setDrawerOpen(false); setEditingJobId(null);
    if (window.location.hash === "#add-job") history.pushState(null, "", window.location.pathname + window.location.search);
  }, []);
  useEffect(() => {
    if (!token) return;
    const syncFromHash = () => {
      const hash = window.location.hash.replace("#", "");
      if (hash === "add-job") {
        setDrawerOpen((open) => { if (!open) { setDrawerInitial(EMPTY_JOB_FORM); setEditingJobId(null); } return true; });
      } else {
        setDrawerOpen(false); setEditingJobId(null);
        if (NAV.some((n) => n.id === hash)) { setView(hash as View); window.scrollTo({ top: 0 }); }
        else if (!hash) { setView("pipeline"); window.scrollTo({ top: 0 }); }
      }
    };
    syncFromHash();
    window.addEventListener("hashchange", syncFromHash);
    window.addEventListener("popstate", syncFromHash);
    return () => { window.removeEventListener("hashchange", syncFromHash); window.removeEventListener("popstate", syncFromHash); };
  }, [token]);

  const goView = (v: View) => { setView(v); history.pushState(null, "", `#${v}`); window.scrollTo({ top: 0 }); };

  function toggleTheme() {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    localStorage.setItem("jt_theme", next);
  }
  function toggleSidebar() {
    setCollapsed((c) => { localStorage.setItem("jt_sidebar", c ? "open" : "collapsed"); return !c; });
  }
  const legacyPlan = useMemo(
    () => planLegacyExtrasSync(legacyExtras, jobs, applications),
    [legacyExtras, jobs, applications],
  );
  const showLegacySync =
    Boolean(token && user) && !legacySynced && hasLegacyExtras(legacyExtras);

  async function syncLegacyExtras() {
    if (!token || syncingLegacy) return;
    setSyncingLegacy(true);
    try {
      const result = await executeLegacyExtrasSync(legacyPlan, {
        patchJob: (jobId, patch) =>
          api(`/jobs/${jobId}`, token, { method: "PATCH", body: JSON.stringify(patch) }),
        patchApplication: (applicationId, patch) =>
          api(`/applications/${applicationId}`, token, {
            method: "PATCH", body: JSON.stringify(patch),
          }),
        listNoteBodies: async (applicationId) => {
          const page = await api<Page<Note>>(
            `/applications/${applicationId}/notes?limit=100`, token,
          );
          return page.items.map((note) => note.body);
        },
        createNote: (applicationId, body) =>
          api(`/applications/${applicationId}/notes`, token, {
            method: "POST", body: JSON.stringify({ body }),
          }),
      });
      // Keep the raw legacy backup intact; only record that sync succeeded.
      localStorage.setItem(LEGACY_EXTRAS_SYNCED_KEY, "true");
      setLegacySynced(true);
      toast(
        `Local details synced: ${result.jobPatches + result.applicationPatches} record${result.jobPatches + result.applicationPatches === 1 ? "" : "s"} updated, ${result.notesCreated} note${result.notesCreated === 1 ? "" : "s"} saved.`,
      );
      await load(token);
    } catch (e) {
      toast(
        e instanceof Error
          ? `Sync did not finish: ${e.message}. Local backup kept; try again.`
          : "Sync did not finish. Local backup kept; try again.",
        "error",
      );
    } finally { setSyncingLegacy(false); }
  }

  async function submitAuth(e: FormEvent) {
    e.preventDefault(); setLoading(true); setError("");
    try {
      const body = mode === "register" ? auth : { email: auth.email, password: auth.password };
      const data = await api<AuthResponse>(`/auth/${mode}`, null, { method: "POST", body: JSON.stringify(body) });
      localStorage.setItem("job_tracker_token", data.access_token);
      setToken(data.access_token); setUser(data.user);
      toast(mode === "register" ? "Account created." : "Welcome back.");
    } catch (err) { setError(err instanceof Error ? err.message : "Auth failed"); }
    finally { setLoading(false); }
  }
  function logout() {
    localStorage.removeItem("job_tracker_token");
    setToken(null); setUser(null); setStats(null); setJobs([]); setApplications([]); setCompanies([]);
  }

  const appByJob = useMemo(() => new Map(applications.map((a) => [a.job_id, a])), [applications]);

  /* Optimistic status move with rollback */
  const moveStatus = useCallback(async (app: Application, status: Status) => {
    if (app.status === status) return;
    const prev = applications;
    setApplications((list) => list.map((a) => (a.id === app.id ? { ...a, status } : a)));
    try {
      const updated = await api<Application>(`/applications/${app.id}`, token, { method: "PATCH", body: JSON.stringify({ status }) });
      setApplications((list) => list.map((a) => (a.id === app.id ? { ...updated, job: a.job } : a)));
      toast(`Moved to ${STAGE_LABEL[status]}.`);
      void api<Stats>("/stats", token).then(setStats).catch(() => {});
    } catch (e) {
      setApplications(prev);
      toast(e instanceof Error ? `Move failed: ${e.message}` : "Move failed, restored.", "error");
    }
  }, [applications, token, toast]);

  async function patchNextStep(app: Application, text: string) {
    const prev = applications;
    setApplications((list) => list.map((a) => (a.id === app.id ? { ...a, next_step: text || null } : a)));
    try {
      await api(`/applications/${app.id}`, token, { method: "PATCH", body: JSON.stringify({ next_step: text || null }) });
      toast("Next action saved.");
    } catch (e) { setApplications(prev); toast("Could not save next action.", "error"); }
  }

  function formForJob(job: Job): JobFormState {
    const app = appByJob.get(job.id);
    const ex = legacySynced ? {} : legacyExtras[String(job.id)] || {};
    return {
      title: job.title, companyName: job.company?.name || "", companyWebsite: job.company?.website || "",
      location: job.location || "",
      workMode: toDisplayWorkMode(job.work_mode) || inferWorkMode(job.location, ex) || "On-site",
      stage: app?.status || "saved", appliedAt: app?.applied_at || "", deadline: job.deadline || "",
      salaryMin: job.salary_min != null ? String(job.salary_min) : "",
      salaryMax: job.salary_max != null ? String(job.salary_max) : "",
      currency: job.currency || ex.currency || "BDT",
      tags: job.tags?.length ? job.tags : ex.tags || [],
      nextStep: app?.next_step || "",
      reminder: app?.follow_up_due_at || ex.reminder || "",
      sourceUrl: job.source_url || "", notes: job.description || "",
      industry: job.industry || "", jobFunction: job.job_function || "",
    };
  }

  async function saveJobForm(form: JobFormState, addAnother: boolean): Promise<boolean> {
    setSaving(true);
    try {
      /* Resolve company: existing by name, else create */
      let company = companies.find((c) => c.name.toLowerCase() === form.companyName.trim().toLowerCase());
      if (!company) {
        company = await api<Company>("/companies", token, {
          method: "POST",
          body: JSON.stringify({ name: form.companyName.trim(), website: form.companyWebsite || null, location: form.location || null }),
        });
      } else if (form.companyWebsite && form.companyWebsite !== company.website) {
        company = await api<Company>(`/companies/${company.id}`, token, { method: "PATCH", body: JSON.stringify({ website: form.companyWebsite }) });
      }
      const body = {
        title: form.title.trim(), company_id: company.id, location: form.location || null,
        salary_min: form.salaryMin ? Number(form.salaryMin) : null,
        salary_max: form.salaryMax ? Number(form.salaryMax) : null,
        source_url: form.sourceUrl || null, deadline: form.deadline || null,
        work_mode: toApiWorkMode(form.workMode),
        tags: form.tags, currency: form.currency || null,
        industry: form.industry.trim() || null, job_function: form.jobFunction.trim() || null,
        description: form.notes.trim() || null,
      };
      const job = editingJobId
        ? await api<Job>(`/jobs/${editingJobId}`, token, { method: "PATCH", body: JSON.stringify(body) })
        : await api<Job>("/jobs", token, { method: "POST", body: JSON.stringify(body) });

      const existingApp = appByJob.get(job.id);
      const appBody = {
        status: form.stage,
        // Omit applied_at when entering Applied without an explicit date:
        // the backend defaults it in the user's stored timezone.
        ...(form.appliedAt ? { applied_at: form.appliedAt } : {}),
        follow_up_due_at: form.reminder || null,
        next_step: form.nextStep || null,
      };
      if (existingApp) {
        await api(`/applications/${existingApp.id}`, token, { method: "PATCH", body: JSON.stringify(appBody) });
      } else {
        await api("/applications", token, { method: "POST", body: JSON.stringify({ job_id: job.id, ...appBody }) });
      }
      toast(editingJobId ? "Job updated." : `Added to ${STAGE_LABEL[form.stage]}.`);
      await load(token);
      if (!addAnother) closeDrawer();
      return true;
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not save job.", "error");
      return false;
    } finally { setSaving(false); }
  }

  async function duplicateApp(app: Application) {
    if (!app.job) return;
    try {
      const job = await api<Job>("/jobs", token, {
        method: "POST",
        body: JSON.stringify({
          title: app.job.title, company_id: app.job.company_id, location: app.job.location,
          salary_min: app.job.salary_min, salary_max: app.job.salary_max,
          source_url: app.job.source_url, deadline: app.job.deadline,
          work_mode: app.job.work_mode, tags: app.job.tags,
          currency: app.job.currency, industry: app.job.industry, job_function: app.job.job_function, description: app.job.description,
        }),
      });
      await api("/applications", token, { method: "POST", body: JSON.stringify({ job_id: job.id, status: "saved" }) });
      toast("Duplicated into Saved.");
      await load(token);
    } catch (e) { toast("Duplicate failed.", "error"); }
  }

  function askDeleteJob(job: Job, app?: Application) {
    setConfirm({
      title: `Delete “${job.title}”?`,
      body: "The job and its application will be removed from your pipeline. You can undo right after.",
      label: "Delete job",
      action: () => void deleteJob(job, app),
    });
  }
  async function deleteJob(job: Job, app?: Application) {
    setConfirm(null);
    try {
      if (app) await api(`/applications/${app.id}`, token, { method: "DELETE" });
      await api(`/jobs/${job.id}`, token, { method: "DELETE" });
      await load(token);
      toast("Job deleted.", "ok", () => void restoreJob(job, app));
    } catch { toast("Delete failed.", "error"); }
  }
  async function restoreJob(job: Job, app?: Application) {
    try {
      const restored = await api<Job>("/jobs", token, {
        method: "POST",
        body: JSON.stringify({
          title: job.title, company_id: job.company_id, location: job.location,
          salary_min: job.salary_min, salary_max: job.salary_max, source_url: job.source_url, deadline: job.deadline,
          work_mode: job.work_mode, tags: job.tags, currency: job.currency,
          industry: job.industry, job_function: job.job_function, description: job.description,
        }),
      });
      if (app) await api("/applications", token, {
        method: "POST",
        body: JSON.stringify({ job_id: restored.id, status: app.status, applied_at: app.applied_at, follow_up_due_at: app.follow_up_due_at, next_step: app.next_step }),
      });
      toast("Job restored.");
      await load(token);
    } catch { toast("Undo failed.", "error"); }
  }
  function askDeleteCompany(c: Company) {
    setConfirm({
      title: `Delete “${c.name}”?`, body: "Jobs linked to this company will keep their records without a company.",
      label: "Delete company",
      action: async () => {
        setConfirm(null);
        try { await api(`/companies/${c.id}`, token, { method: "DELETE" }); toast("Company deleted."); await load(token); }
        catch { toast("Delete failed.", "error"); }
      },
    });
  }
  function askDeleteApplication(app: Application) {
    setConfirm({
      title: "Delete this application?", body: "The job stays in your Jobs list; only the pipeline entry is removed.",
      label: "Delete application",
      action: async () => {
        setConfirm(null);
        try {
          await api(`/applications/${app.id}`, token, { method: "DELETE" });
          await load(token);
          toast("Application deleted.", "ok", async () => {
            try {
              await api("/applications", token, { method: "POST", body: JSON.stringify({ job_id: app.job_id, status: app.status, applied_at: app.applied_at, follow_up_due_at: app.follow_up_due_at, next_step: app.next_step }) });
              toast("Application restored."); await load(token);
            } catch { toast("Undo failed.", "error"); }
          });
        } catch { toast("Delete failed.", "error"); }
      },
    });
  }

  async function toggleArchive(app: Application) {
    const archiving = !app.archived_at;
    try {
      await api(`/applications/${app.id}/${archiving ? "archive" : "unarchive"}`,
        token, { method: "POST", body: JSON.stringify({}) });
      toast(archiving ? "Archived. Find it under Jobs → Filters → Include archived jobs." : "Restored from archive.");
      await load(token);
    } catch (e) {
      toast(e instanceof Error ? e.message : "Archive failed.", "error");
    }
  }

  async function saveCompany(e: FormEvent) {
    e.preventDefault();
    if (!companyDrawer) return;
    setSaving(true);
    try {
      const body = { name: companyDrawer.name.trim(), website: companyDrawer.website || null, location: companyDrawer.location || null };
      if (companyDrawer.id) await api(`/companies/${companyDrawer.id}`, token, { method: "PATCH", body: JSON.stringify(body) });
      else await api("/companies", token, { method: "POST", body: JSON.stringify(body) });
      toast(companyDrawer.id ? "Company updated." : "Company added.");
      setCompanyDrawer(null);
      await load(token);
    } catch (err) { toast(err instanceof Error ? err.message : "Could not save company.", "error"); }
    finally { setSaving(false); }
  }

  async function markApplied(job: Job) {
    try {
      await api("/applications", token, { method: "POST", body: JSON.stringify({ job_id: job.id, status: "applied" }) });
      toast(`Marked applied: ${job.title}`);
      await load(token);
    } catch (e) { toast(e instanceof Error ? e.message : "Could not mark applied.", "error"); }
  }

  function exportData() {
    const blob = new Blob([JSON.stringify({ exported_at: new Date().toISOString(), companies, jobs, applications }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "job-tracker-export.json";
    a.click();
    URL.revokeObjectURL(a.href);
    toast("Export downloaded.");
  }
  async function importData(file: File) {
    try {
      const data = JSON.parse(await file.text());
      const importedJobs: Job[] = Array.isArray(data.jobs) ? data.jobs : [];
      if (!importedJobs.length) { toast("No jobs found in that file.", "error"); return; }
      const companyByName = new Map(companies.map((c) => [c.name.toLowerCase(), c]));
      let count = 0;
      for (const j of importedJobs) {
        let companyId: number | null = null;
        const name = j.company?.name;
        if (name) {
          let c = companyByName.get(name.toLowerCase());
          if (!c) {
            c = await api<Company>("/companies", token, { method: "POST", body: JSON.stringify({ name, website: j.company?.website || null, location: j.company?.location || null }) });
            companyByName.set(name.toLowerCase(), c);
          }
          companyId = c.id;
        }
        const job = await api<Job>("/jobs", token, {
          method: "POST",
          body: JSON.stringify({ title: j.title, company_id: companyId, location: j.location, salary_min: j.salary_min, salary_max: j.salary_max, source_url: j.source_url, deadline: j.deadline, work_mode: j.work_mode || null, tags: j.tags || [], currency: j.currency || null, industry: j.industry || null, job_function: j.job_function || null, description: j.description || null }),
        });
        const app = (data.applications || []).find((a: Application) => a.job_id === j.id);
        await api("/applications", token, {
          method: "POST",
          body: JSON.stringify({ job_id: job.id, status: app?.status || "saved", applied_at: app?.applied_at || null, follow_up_due_at: app?.follow_up_due_at || null, next_step: app?.next_step || null }),
        });
        count++;
      }
      toast(`Imported ${count} job${count === 1 ? "" : "s"}.`);
      await load(token);
    } catch { toast("Import failed. Use a Job Tracker export file.", "error"); }
  }

  /* Filtering: single source of truth, client-side over loaded data */
  const matches = useCallback((job: Job | null, status?: Status) => {
    if (!job) return false;
    const q = filters.q.trim().toLowerCase();
    if (q && !`${job.title} ${job.company?.name || ""} ${job.location || ""}`.toLowerCase().includes(q)) return false;
    if (filters.status && status !== filters.status) return false;
    if (filters.companies.length && !filters.companies.includes(String(job.company_id))) return false;
    if (filters.industries.length) {
      const ok = filters.industries.some((v) =>
        v === NOT_SPECIFIED ? !job.industry : (job.industry || "").toLowerCase() === v.toLowerCase());
      if (!ok) return false;
    }
    if (filters.functions.length) {
      const ok = filters.functions.some((v) =>
        v === NOT_SPECIFIED ? !job.job_function : (job.job_function || "").toLowerCase() === v.toLowerCase());
      if (!ok) return false;
    }
    if (filters.locations.length) {
      const loc = (job.location || "").trim().toLowerCase();
      if (!filters.locations.some((v) => v.trim().toLowerCase() === loc)) return false;
    }
    if (filters.workModes.length) {
      const wm = toDisplayWorkMode(job.work_mode) ||
        inferWorkMode(job.location, legacySynced ? undefined : legacyExtras[String(job.id)]);
      const ok = filters.workModes.some((v) => (v === "unset" ? !wm : wm === v));
      if (!ok) return false;
    }
    if (filters.tag && !(job.tags || []).some((x) => x.toLowerCase() === filters.tag.toLowerCase())) return false;
    if (filters.salary === "has" && job.salary_min == null && job.salary_max == null) return false;
    if (filters.salary === "none" && (job.salary_min != null || job.salary_max != null)) return false;
    if (filters.currency && (job.currency || "").toUpperCase() !== filters.currency.toUpperCase()) return false;
    if (filters.deadline) {
      if (filters.deadline === "none") { if (job.deadline) return false; }
      else if (!job.deadline) return false;
      else {
        const d = relDays(job.deadline);
        if (filters.deadline === "overdue" && d >= 0) return false;
        if (filters.deadline === "week" && (d < 0 || d > 7)) return false;
        if (filters.deadline === "month" && (d < 0 || d > 30)) return false;
      }
    }
    return true;
  }, [filters, legacyExtras, legacySynced]);

  const filteredApps = useMemo(() => applications.filter((a) => !a.archived_at && matches(a.job, a.status)), [applications, matches]);
  const filteredJobs = useMemo(() => {
    const list = jobs.filter((j) =>
      (showArchived || !appByJob.get(j.id)?.archived_at) &&
      matches(j, appByJob.get(j.id)?.status));
    const byDeadline = (a: Job, b: Job) => (a.deadline || "9999").localeCompare(b.deadline || "9999");
    if (jobSort === "deadline") return [...list].sort(byDeadline);
    if (jobSort === "title") return [...list].sort((a, b) => a.title.localeCompare(b.title));
    if (jobSort === "company") return [...list].sort((a, b) => (a.company?.name || "").localeCompare(b.company?.name || ""));
    if (jobSort === "applied") return [...list].sort((a, b) => (appByJob.get(b.id)?.applied_at || "").localeCompare(appByJob.get(a.id)?.applied_at || ""));
    if (jobSort === "updated") return [...list].sort((a, b) => (appByJob.get(b.id)?.updated_at || b.created_at).localeCompare(appByJob.get(a.id)?.updated_at || a.created_at));
    return [...list].sort((a, b) => b.id - a.id);
  }, [jobs, matches, appByJob, jobSort, showArchived]);
  const filteredCompanies = useMemo(() => {
    const q = companyQ.trim().toLowerCase();
    return q ? companies.filter((c) => `${c.name} ${c.location || ""}`.toLowerCase().includes(q)) : companies;
  }, [companies, companyQ]);
  const filteredApplications = useMemo(() => {
    const q = appQ.trim().toLowerCase();
    return applications.filter((a) =>
      (showArchived || !a.archived_at) &&
      (!appStatus || a.status === appStatus) &&
      (!q || `${a.job?.title || ""} ${a.job?.company?.name || ""} ${a.job?.location || ""}`.toLowerCase().includes(q)));
  }, [applications, appQ, appStatus, showArchived]);

  if (!booted) return <main className="authShell"><div className="authPanel"><p className="sub">Loading...</p></div></main>;

  if (!token) return (
    <main className="authShell">
      <section className="authSide">
        <div className="brandRow"><span className="logoMark">JT</span><b>Job Tracker</b></div>
        <h1>Every application,<br />one pipeline.</h1>
        <ol className="stageList">
          {STATUSES.map((s) => <li key={s}><span className={`dot st-${s}`} />{STAGE_LABEL[s]}</li>)}
        </ol>
      </section>
      <section className="authPanel">
        <div className="authCard">
          <h2>{mode === "register" ? "Create your workspace" : "Welcome back"}</h2>
          <p className="sub">{mode === "register" ? "Start tracking in under a minute." : "Log in to your dashboard."}</p>
          {error && <p className="notice error" role="alert">{error}</p>}
          <form className="form" onSubmit={submitAuth}>
            {mode === "register" && <label>Full name<input autoComplete="name" value={auth.full_name} onChange={(e) => setAuth({ ...auth, full_name: e.target.value })} /></label>}
            <label>Email<input type="email" autoComplete="email" required value={auth.email} onChange={(e) => setAuth({ ...auth, email: e.target.value })} /></label>
            <label>Password<input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} required minLength={mode === "register" ? 8 : 1} value={auth.password} onChange={(e) => setAuth({ ...auth, password: e.target.value })} /></label>
            <button className="btn primary block" disabled={loading}>{loading ? <><Spinner />Please wait</> : mode === "register" ? "Create account" : "Log in"}</button>
          </form>
          <button type="button" className="linkBtn" onClick={() => setMode(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "No account yet? Register" : "Already registered? Log in"}
          </button>
          <button type="button" className="linkBtn" onClick={toggleTheme} aria-label="Toggle theme">
            {theme === "light" ? "Dark mode" : "Light mode"}
          </button>
        </div>
      </section>
      <Toasts toasts={toasts} dismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />
    </main>
  );

  const initials = (user?.full_name || user?.email || "K").replace(/[^A-Za-z]/g, "").slice(0, 2).toUpperCase() || "K";
  const activeCount = applications.filter((a) => !a.archived_at && !["rejected", "accepted"].includes(a.status)).length;
  const dueTomorrow = applications.filter((a) => !a.archived_at && a.job?.deadline && relDays(a.job.deadline) === 1).length;
  const dueSoonCount = applications.filter((a) => !a.archived_at && a.job?.deadline && relDays(a.job.deadline) >= 0 && relDays(a.job.deadline) <= 7).length;
  const subtitle = `${activeCount} active application${activeCount === 1 ? "" : "s"}`
    + (dueTomorrow ? ` · ${dueTomorrow} due tomorrow` : dueSoonCount ? ` · ${dueSoonCount} due within 7 days` : "");

  const cardActions = {
    onMove: (app: Application, s: Status) => void moveStatus(app, s),
    onEdit: (app: Application) => { if (app.job) openDrawer(formForJob(app.job), app.job.id); },
    onDuplicate: (app: Application) => void duplicateApp(app),
    onDelete: (app: Application) => { if (app.job) askDeleteJob(app.job, app); },
    onNextStep: (app: Application, text: string) => void patchNextStep(app, text),
  };

  return (
    <div className={`appShell ${collapsed ? "collapsed" : ""}`}>
      <aside className="sidebar">
        <div className="brandRow">
          <span className="logoMark">JT</span>
          {!collapsed && <div><b>Job Tracker</b><small>Career workspace</small></div>}
          <button type="button" className="iconBtn small collapseBtn" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} onClick={toggleSidebar}>
            <Icon d={icons.chevL} size={14} />
          </button>
        </div>
        <nav aria-label="Primary">
          {NAV.map((n) => (
            <button key={n.id} type="button" className={view === n.id ? "navItem active" : "navItem"}
              aria-current={view === n.id ? "page" : undefined} title={n.label} onClick={() => goView(n.id)}>
              <Icon d={n.icon} />{!collapsed && n.label}
              {!collapsed && n.id === "pipeline" && <span className="navCount mono">{activeCount}</span>}
            </button>
          ))}
        </nav>
        <div className="sideFoot">
          <button type="button" className="navItem" onClick={toggleTheme} aria-label="Toggle theme" title="Toggle theme">
            <Icon d={theme === "light" ? icons.moon : icons.sun} />{!collapsed && (theme === "light" ? "Dark mode" : "Light mode")}
          </button>
          <div className="userRow">
            <span className="avatar" aria-hidden="true">{initials}</span>
            {!collapsed && <div className="userMeta"><b>{user?.full_name || "kz"}</b><small>{user?.email || "Loading"}</small></div>}
          </div>
          <button type="button" className="btn quiet block" onClick={logout} title="Log out">
            <Icon d={icons.logout} />{!collapsed && "Log out"}
          </button>
        </div>
      </aside>

      <header className="mobileBar">
        <div className="brandRow"><span className="logoMark">JT</span><b>Job Tracker</b></div>
        <div className="mobileBarActions">
          <button type="button" className="iconBtn" aria-label="Analytics" title="Analytics" onClick={() => goView("analytics")}><Icon d={icons.chart} /></button>
          <button type="button" className="iconBtn" aria-label="Toggle theme" onClick={toggleTheme}><Icon d={theme === "light" ? icons.moon : icons.sun} /></button>
          <button type="button" className="btn primary small" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}><Icon d={icons.plus} size={14} />Add job</button>
        </div>
      </header>

      <main className="main">
        {showLegacySync && (
          <section className="syncBanner" role="status">
            <div>
              <b>Found local job details not yet saved to the cloud</b>
              <p>
                Work mode, tags, notes, and reminders from this browser can be
                synced safely. Existing cloud values will not be overwritten,
                and the local backup stays in place.
              </p>
            </div>
            <button type="button" className="btn primary" disabled={syncingLegacy}
              onClick={() => void syncLegacyExtras()}>
              {syncingLegacy ? <><Spinner />Syncing</> : "Sync now"}
            </button>
          </section>
        )}
        {loadError && applications.length > 0 && (
          <section className="loadErrorBar" role="alert">
            <p><b>Could not refresh.</b> {loadError} Your cards below are unchanged.</p>
            <button type="button" className="btn quiet" disabled={loading} onClick={() => void load(token)}>
              <Icon d={icons.refresh} size={14} />{loading ? "Retrying" : "Retry"}
            </button>
          </section>
        )}
        {view === "pipeline" && (
          <>
            <div className="pageHead">
              <div><h1>Pipeline</h1><p className="sub">{loading && !stats ? "Loading your workspace" : subtitle}</p></div>
              <div className="headActions">
                <button type="button" className="btn quiet" onClick={() => void load(token)} disabled={loading} aria-label="Refresh">
                  <Icon d={icons.refresh} /><span className="hideMobile">{loading ? "Refreshing" : "Refresh"}</span>
                </button>
                <button type="button" className="btn quiet" onClick={exportData} aria-label="Export data as JSON">
                  <Icon d={icons.download} /><span className="hideMobile">Export</span>
                </button>
                <button type="button" className="btn quiet" onClick={() => importRef.current?.click()} aria-label="Import JSON" title="Import JSON">
                  <Icon d={icons.upload} /><span className="hideMobile">Import</span>
                </button>
                <input ref={importRef} type="file" accept="application/json" className="srOnly" aria-label="Import file"
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) void importData(f); e.target.value = ""; }} />
                {/* Issue #24: no Add job here — the toolbar cluster owns the
                    single Pipeline "Add job" (mobile keeps the top-bar one). */}
              </div>
            </div>

            <KpiStrip applications={applications.filter((a) => !a.archived_at)} />
            <PipelineToolbar filters={filters} setFilters={setFilters} companies={companies} jobs={jobs} view={boardView} setView={setBoardView} resultCount={filteredApps.length} totalCount={applications.filter((a) => !a.archived_at).length} resultLabel="applications" onAddJob={() => openDrawer(EMPTY_JOB_FORM, null)} />

            {loadError && applications.length === 0 && !loading ? (
              <EmptyState title="Could not load your pipeline" body={loadError}
                action={<button type="button" className="btn primary" onClick={() => void load(token)}><Icon d={icons.refresh} size={14} />Retry</button>} />
            ) : initialLoading ? (
              skeletonVisible ? <SkeletonBoard />
                : <div className="boardPlaceholder" aria-busy="true"><span className="srOnly" role="status">Loading pipeline</span></div>
            ) : boardView === "board" ? (
              <>
                <div className="stageJump" aria-label="Jump to stage">
                  {STATUSES.map((s) => {
                    const n = filteredApps.filter((a) => a.status === s).length;
                    return (
                      <button key={s} type="button" className={`stageJumpPill ${activeStage === s ? "active" : ""}`}
                        aria-pressed={activeStage === s}
                        onClick={() => { setActiveStage(s); const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches; document.querySelector(`.column[data-status="${s}"]`)?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", inline: "start", block: "nearest" }); }}>
                        <span className={`dot st-${s}`} />{STAGE_LABEL[s]} <span className="mono">{n}</span>
                      </button>
                    );
                  })}
                </div>
                <div className={`kanban ${loading ? "isRefreshing" : ""}`} aria-label="Application board" aria-busy={loading} ref={boardRef}
                  onScroll={() => {
                    const board = boardRef.current; if (!board) return;
                    let best: Status = activeStage; let bestDist = Infinity;
                    board.querySelectorAll<HTMLElement>(".column").forEach((col) => {
                      const dist = Math.abs(col.offsetLeft - board.scrollLeft - 16);
                      if (dist < bestDist) { bestDist = dist; best = col.dataset.status as Status; }
                    });
                    if (best !== activeStage) setActiveStage(best);
                  }}>
                  {STATUSES.map((status) => {
                    const cards = filteredApps.filter((a) => a.status === status);
                    return (
                      <KanbanColumn key={status} status={status} count={cards.length}
                        onAdd={(s) => openDrawer({ ...EMPTY_JOB_FORM, stage: s, appliedAt: s !== "saved" ? todayISO() : "" }, null)}
                        onDropApp={(id, s) => { const app = applications.find((a) => a.id === id); if (app) void moveStatus(app, s); }}>
                        {cards.map((app) => (
                          <JobCard key={app.id} app={app}
                            actions={cardActions} dragging={dragId === app.id}
                            onDragStart={() => setDragId(app.id)} onDragEnd={() => setDragId(null)} />
                        ))}
                      </KanbanColumn>
                    );
                  })}
                </div>
                {applications.length === 0 && (
                  <EmptyState title="Your pipeline is empty" body="Add your first job and move it from Saved to Offer, one stage at a time."
                    action={<button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}><Icon d={icons.plus} />Add your first job</button>} />
                )}
                {applications.length > 0 && filteredApps.length === 0 && (
                  <EmptyState title="No matches" body="Nothing matches the current search and filters."
                    action={<button type="button" className="btn quiet" onClick={() => { setFilters({ ...EMPTY_FILTERS, q: filters.q }); setShowArchived(false); }}>Reset filters</button>} />
                )}
              </>
            ) : (
              <>
              <div className="tableWrap listTable">
                <table>
                  <colgroup><col className="colRole" /><col className="colStatus" /><col className="colDate" /><col className="colDate" /><col className="colNext" /><col className="colActions" /></colgroup>
                  <thead><tr><th>Role &amp; Company</th><th>Status</th><th>Applied</th><th>Deadline</th><th>Next Step</th><th aria-label="Actions" /></tr></thead>
                  <tbody>
                    {filteredApps.length === 0
                      ? <tr><td colSpan={6}><EmptyState title="No applications" body="Add a job to start your pipeline."
                          action={<button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}>Add job</button>} /></td></tr>
                      : filteredApps.map((app) => (
                        <tr key={app.id}>
                          <td><b>{app.job?.title || `Job #${app.job_id}`}</b>
                            <small className="cellSub">{app.job?.company?.name || "No company"}{app.job?.location ? ` · ${app.job.location}` : ""}</small></td>
                          <td><StatusPillSelect status={app.status} label={`Status for ${app.job?.title || "job"}`} onChange={(s) => void moveStatus(app, s)} /></td>
                          <td className="mono">{app.applied_at ? fmtDate(app.applied_at) : "–"}</td>
                          <td>{app.job?.deadline ? <DeadlineBadge iso={app.job.deadline} /> : "–"}</td>
                          <td className="nextCell">{app.next_step || "–"}</td>
                          <td><div className="rowActions">
                            {app.job && <button type="button" className="btn quiet small" onClick={() => openDrawer(formForJob(app.job!), app.job!.id)}>Edit</button>}
                            {app.job && <OverflowMenu label={`More actions for ${app.job.title}`} items={[{ label: "Delete", icon: icons.trash, danger: true, onClick: () => askDeleteJob(app.job!, app) }]} />}
                          </div></td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              <div className="listCards">
                {filteredApps.length === 0
                  ? <EmptyState title="No applications" body="Add a job to start your pipeline."
                      action={<button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}>Add job</button>} />
                  : filteredApps.map((app) => (
                    <AuiCard className="mobileCard" key={app.id}>
                      <AuiCardHeader
                        icon={<AuiAvatar name={app.job?.company?.name || app.job?.title || "Job"} shape="square" size={40} />}
                        title={app.job?.title || `Job #${app.job_id}`}
                        description={app.job?.company?.name || "No company"}
                        action={<StatusPillSelect status={app.status} label={`Status for ${app.job?.title || "job"}`} onChange={(s) => void moveStatus(app, s)} />}
                      />
                      <AuiCardContent>
                        <div className="mobileCardMeta">
                          {app.applied_at && <AuiBadge tone="neutral">Applied&nbsp;<span className="mono">{fmtDate(app.applied_at)}</span></AuiBadge>}
                          {app.job?.deadline && <DeadlineBadge iso={app.job.deadline} />}
                          {(app.job?.tags || []).slice(0, 2).map((tag) => <AuiBadge tone="purple" key={tag}>{tag}</AuiBadge>)}
                          {(app.job?.tags || []).length > 2 && <AuiBadge tone="neutral" title={(app.job?.tags || []).join(", ")}>+{(app.job?.tags || []).length - 2}</AuiBadge>}
                        </div>
                        {app.next_step && <p className="nextCallout" title={app.next_step}><span>Next</span><span className="nextText">{app.next_step}</span></p>}
                      </AuiCardContent>
                      <AuiCardFooter>
                        <div className="rowActions">
                          {app.job && <button type="button" className="btn quiet small" onClick={() => openDrawer(formForJob(app.job!), app.job!.id)}>Edit</button>}
                          {app.job && <OverflowMenu label={`More actions for ${app.job.title}`} items={[{ label: "Delete", icon: icons.trash, danger: true, onClick: () => askDeleteJob(app.job!, app) }]} />}
                        </div>
                      </AuiCardFooter>
                    </AuiCard>
                  ))}
              </div>
              </>
            )}
          </>
        )}

        {view === "jobs" && (
          <>
            <div className="pageHead">
              <div><h1>Jobs</h1><p className="sub"><span className="mono">{jobs.length}</span> tracked role{jobs.length === 1 ? "" : "s"}</p></div>
              <div className="headActions">
                <button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}><Icon d={icons.plus} />Add job</button>
              </div>
            </div>
            <PipelineToolbar filters={filters} setFilters={setFilters} companies={companies} jobs={jobs} view={boardView} setView={setBoardView} showViewToggle={false} showArchived={showArchived} setShowArchived={setShowArchived} showArchivedFilter resultCount={filteredJobs.length} totalCount={jobs.length} resultLabel="jobs" showShowingInChips={false} />
            <div className="sortRow">
              <span className="showingCount">Showing <span className="mono">{filteredJobs.length}</span> of <span className="mono">{jobs.length}</span> jobs</span>
              <label className="filterPill sortPill"><span className="srOnly">Sort jobs</span>
                <select aria-label="Sort jobs" value={jobSort} onChange={(e) => setJobSort(e.target.value)}>
                  <option value="newest">Sort: Newest</option>
                  <option value="deadline">Sort: Deadline</option>
                  <option value="title">Sort: Role A–Z</option>
                  <option value="company">Sort: Company A–Z</option>
                  <option value="applied">Sort: Newest applied</option>
                  <option value="updated">Sort: Recently updated</option>
                </select>
              </label>
            </div>
            <div className="tableWrap desktopTable">
              <table className="dataTable">
                <colgroup><col style={{ width: "28%" }} /><col style={{ width: "14%" }} /><col style={{ width: "12%" }} /><col style={{ width: "11%" }} /><col style={{ width: "11%" }} /><col style={{ width: "24%" }} /></colgroup>
                <thead><tr><th>Company &amp; Role</th><th>Location / Mode</th><th>Salary</th><th>Deadline</th><th>Stage</th><th>Next Action</th></tr></thead>
                <tbody>
                  {filteredJobs.length === 0
                    ? <tr><td colSpan={6}><EmptyState title="No jobs found" body="Add a job, or clear the current filters."
                        action={<button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}>Add job</button>} /></td></tr>
                    : filteredJobs.map((job) => {
                      const app = appByJob.get(job.id);
                      const salary = fmtSalary(job.salary_min, job.salary_max, job.currency || undefined);
                      const next = app ? NEXT_STAGE[app.status] : undefined;
                      const mode = toDisplayWorkMode(job.work_mode) || inferWorkMode(job.location);
                      return (
                        <tr key={job.id}>
                          <td><div className="roleCell">
                            <AuiAvatar name={job.company?.name || job.title} shape="square" size={32} />
                            <div className="listMain"><b title={job.title}>{job.title}</b><small>{job.company?.name || "No company"}</small></div>
                          </div></td>
                          <td>{job.location || mode || <span className="mutedCell">—</span>}{job.location && mode && mode.toLowerCase() !== job.location.toLowerCase() && <small className="cellSub">{mode}</small>}</td>
                          <td className="mono">{salary || <span className="mutedCell">—</span>}</td>
                          <td>{job.deadline ? <DeadlineBadge iso={job.deadline} /> : <span className="mutedCell">—</span>}</td>
                          <td>{app ? <StatusPillSelect status={app.status} label={`Status for ${job.title}`} onChange={(st) => void moveStatus(app, st)} /> : <span className="mutedCell">Not tracked</span>}</td>
                          <td><div className="rowActions">
                            {!app && <button type="button" className="btn quiet small" onClick={() => void markApplied(job)}>Mark applied</button>}
                            {app && next && app.status !== "saved" && <button type="button" className="btn quiet small" onClick={() => void moveStatus(app, next)}>Move to {STAGE_LABEL[next]}</button>}
                            {app && app.status === "saved" && <button type="button" className="btn quiet small" onClick={() => void moveStatus(app, "applied")}>Mark applied</button>}
                            <button type="button" className="btn quiet small" onClick={() => openDrawer(formForJob(job), job.id)}>Edit</button>
                            <OverflowMenu label={`More actions for ${job.title}`} items={[
                              ...(job.source_url ? [{ label: "Open source", icon: icons.external, href: job.source_url }] : []),
                              ...(app ? [{ label: app.archived_at ? "Unarchive" : "Archive", icon: icons.archive, onClick: () => void toggleArchive(app) }] : []),
                              { label: "Delete", icon: icons.trash, danger: true, onClick: () => askDeleteJob(job, app) },
                            ]} />
                          </div></td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
              <div className="tableFoot"><span>Showing <span className="mono">{filteredJobs.length}</span> of <span className="mono">{jobs.length}</span></span>
                {filteredJobs.length !== jobs.length && <button type="button" className="resetLink" onClick={() => { setFilters({ ...EMPTY_FILTERS, q: filters.q }); setShowArchived(false); }}>Reset filters</button>}</div>
            </div>
            <div className="list mobileList">
              {filteredJobs.length === 0
                ? <EmptyState title="No jobs found" body="Add a job, or clear the current filters."
                    action={<button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}>Add job</button>} />
                : filteredJobs.map((job) => {
                  const app = appByJob.get(job.id);
                  const salary = fmtSalary(job.salary_min, job.salary_max, job.currency || undefined);
                  const next = app ? NEXT_STAGE[app.status] : undefined;
                  const mode = toDisplayWorkMode(job.work_mode) || inferWorkMode(job.location);
                  const tags = (job.tags || []).filter((tag) => !["remote", "hybrid", "onsite", "on-site"].includes(tag.toLowerCase()));
                  return (
                    <AuiCard className="mobileCard" key={job.id}>
                      <AuiCardHeader
                        icon={<AuiAvatar name={job.company?.name || job.title} shape="square" size={40} />}
                        title={job.title}
                        description={job.company?.name || "No company"}
                        action={app ? <StatusPill status={app.status} /> : undefined}
                      />
                      <AuiCardContent>
                        <div className="mobileCardMeta">
                          {salary && <span className="cardSalary mono">{salary}</span>}
                          {job.location && mode?.toLowerCase() !== job.location.toLowerCase() && <span className="metaLoc"><Icon d={icons.pin} size={11} />{job.location}</span>}
                          {mode && <span className="metaMode">{mode}</span>}
                          {job.deadline && <DeadlineBadge iso={job.deadline} />}
                        </div>
                        {tags.length > 0 && (
                          <div className="mobileCardMeta">
                            {tags.slice(0, 2).map((tag) => <AuiBadge tone="purple" key={tag}>{tag}</AuiBadge>)}
                            {tags.length > 2 && <AuiBadge tone="neutral" title={tags.join(", ")}>+{tags.length - 2}</AuiBadge>}
                          </div>
                        )}
                        {app?.next_step && <p className="nextCallout" title={app.next_step}><span>Next</span><span className="nextText">{app.next_step}</span></p>}
                      </AuiCardContent>
                      <AuiCardFooter>
                        <div className="rowActions">
                          {!app && <button type="button" className="btn quiet small" onClick={() => void markApplied(job)}>Mark applied</button>}
                          {app && next && app.status !== "saved" && (
                            <button type="button" className="btn quiet small" onClick={() => void moveStatus(app, next)}>Move to {STAGE_LABEL[next]}</button>
                          )}
                          {app && app.status === "saved" && (
                            <button type="button" className="btn quiet small" onClick={() => void moveStatus(app, "applied")}>Mark applied</button>
                          )}
                          <button type="button" className="btn quiet small" onClick={() => openDrawer(formForJob(job), job.id)}>Edit</button>
                          <OverflowMenu label={`More actions for ${job.title}`} items={[
                            ...(job.source_url ? [{ label: "Open source", icon: icons.external, href: job.source_url }] : []),
                            ...(app ? [{ label: app.archived_at ? "Unarchive" : "Archive", icon: icons.archive, onClick: () => void toggleArchive(app) }] : []),
                            { label: "Delete", icon: icons.trash, danger: true, dividerBefore: true, onClick: () => askDeleteJob(job, app) },
                          ]} />
                        </div>
                      </AuiCardFooter>
                    </AuiCard>
                  );
                })}
            </div>
          </>
        )}

        {view === "companies" && (
          <>
            <div className="pageHead">
              <div><h1>Companies</h1><p className="sub"><span className="mono">{companies.length}</span> compan{companies.length === 1 ? "y" : "ies"} in your workspace</p></div>
              <div className="headActions">
                <button type="button" className="btn primary" onClick={() => setCompanyDrawer({ id: null, name: "", website: "", location: "" })}>
                  <Icon d={icons.plus} />Add company
                </button>
              </div>
            </div>
            <section className="toolbar" aria-label="Company tools">
              <div className="searchBox">
                <Icon d={icons.search} />
                <input type="search" aria-label="Search companies" placeholder="Search company or location..."
                  value={companyQ} onChange={(e) => setCompanyQ(e.target.value)} />
                {companyQ && <button type="button" className="searchClear" aria-label="Clear company search" onClick={() => setCompanyQ("")}><Icon d={icons.x} size={13} /></button>}
              </div>
            </section>
            <div className="companyGrid">
              {filteredCompanies.length === 0
                ? <EmptyState title={companies.length ? "No companies match" : "No companies yet"}
                    body={companies.length ? "Try a different company name or location." : "Companies are created automatically when you add a job, or add one here."}
                    action={companies.length
                      ? <button type="button" className="btn quiet" onClick={() => setCompanyQ("")}>Clear search</button>
                      : <button type="button" className="btn primary" onClick={() => setCompanyDrawer({ id: null, name: "", website: "", location: "" })}>Add company</button>} />
                : filteredCompanies.map((c) => {
                  const companyJobs = jobs.filter((j) => j.company_id === c.id);
                  const companyApps = applications.filter((a) => companyJobs.some((j) => j.id === a.job_id));
                  const activeCount = companyApps.filter((a) => !["rejected", "accepted"].includes(a.status)).length;
                  const stageCounts = STATUSES.map((st) => ({ st, n: companyApps.filter((a) => a.status === st).length })).filter((x) => x.n > 0);
                  const host = c.website ? c.website.replace(/^https?:\/\//, "").replace(/\/$/, "") : null;
                  return (
                    <AuiCard className="companyCard" key={c.id}>
                      <AuiCardHeader
                        icon={<AuiAvatar name={c.name} shape="square" size={40} />}
                        title={c.name}
                        description={c.location || host || undefined}
                        action={<>
                          {c.website && <a className="iconBtn small" href={c.website} target="_blank" rel="noreferrer" aria-label={`${c.name} website`} title="Open website"><Icon d={icons.globe} size={15} /></a>}
                          <OverflowMenu label={`More actions for ${c.name}`} items={[
                            ...(c.website ? [{ label: "Open website", icon: icons.external, href: c.website }] : []),
                            { label: "Edit company", icon: icons.edit, onClick: () => setCompanyDrawer({ id: c.id, name: c.name, website: c.website || "", location: c.location || "" }) },
                            { label: "Delete", icon: icons.trash, danger: true, dividerBefore: true, onClick: () => askDeleteCompany(c) },
                          ]} />
                        </>}
                      />
                      <AuiCardContent>
                        <div className="companyMetrics">
                          <AuiBadge tone="info" dot count={activeCount}>active</AuiBadge>
                          <AuiBadge tone="neutral" count={companyJobs.length}>total jobs</AuiBadge>
                          {stageCounts.map(({ st, n }) => (
                            <AuiBadge key={st} className={`st-${st}`} dot count={n}>{STAGE_LABEL[st]}</AuiBadge>
                          ))}
                        </div>
                      </AuiCardContent>
                      <AuiCardFooter>
                        <div className="rowActions">
                          <button type="button" className="btn quiet small" onClick={() => openDrawer({ ...EMPTY_JOB_FORM, companyName: c.name, companyWebsite: c.website || "", location: c.location || "" }, null)}>
                            <Icon d={icons.plus} size={13} />Add job
                          </button>
                          <button type="button" className="btn quiet small" onClick={() => setCompanyDrawer({ id: c.id, name: c.name, website: c.website || "", location: c.location || "" })}>Edit</button>
                        </div>
                      </AuiCardFooter>
                    </AuiCard>
                  );
                })}
            </div>
          </>
        )}

        {view === "applications" && (
          <>
            <div className="pageHead">
              <div><h1>Applications</h1><p className="sub"><span className="mono">{applications.length}</span> total · <span className="mono">{activeCount}</span> active{dueSoonCount ? <> · <span className="mono">{dueSoonCount}</span> due in 7d</> : null}</p></div>
              <div className="headActions">
                <button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}><Icon d={icons.plus} />Add job</button>
              </div>
            </div>
            <section className="toolbar" aria-label="Application tools">
              <div className="searchBox">
                <Icon d={icons.search} />
                <input type="search" aria-label="Search applications" placeholder="Search role, company, location..."
                  value={appQ} onChange={(e) => setAppQ(e.target.value)} />
                {appQ && <button type="button" className="searchClear" aria-label="Clear application search" onClick={() => setAppQ("")}><Icon d={icons.x} size={13} /></button>}
              </div>
              <label className="filterPill"><span className="srOnly">Application status filter</span>
                <select aria-label="Application status filter" value={appStatus} onChange={(e) => setAppStatus(e.target.value)}>
                  <option value="">All statuses</option>
                  {STATUSES.map((st) => <option key={st} value={st}>{STAGE_LABEL[st]}</option>)}
                </select>
              </label>
              {(appQ || appStatus || showArchived) && <button type="button" className="resetLink" onClick={() => { setAppQ(""); setAppStatus(""); setShowArchived(false); }}>Reset filters</button>}
            </section>
            <div className="tableWrap desktopTable">
              <table className="dataTable">
                <colgroup><col style={{ width: "28%" }} /><col style={{ width: "12%" }} /><col style={{ width: "12%" }} /><col style={{ width: "20%" }} /><col style={{ width: "12%" }} /><col style={{ width: "16%" }} /></colgroup>
                <thead><tr><th>Role &amp; Company</th><th>Applied Date</th><th>Deadline</th><th>Next Step</th><th>Status</th><th aria-label="Actions" /></tr></thead>
                <tbody>
                  {filteredApplications.length === 0
                    ? <tr><td colSpan={6}><EmptyState title={applications.length ? "No applications match" : "No applications yet"}
                        body={applications.length ? "Try a different search or status." : "Add a job and mark it applied to see it here."} /></td></tr>
                    : filteredApplications.map((app) => (
                      <tr key={app.id}>
                        <td><div className="roleCell">
                          <AuiAvatar name={app.job?.company?.name || app.job?.title || "Job"} shape="square" size={32} />
                          <div className="listMain"><b title={app.job?.title}>{app.job?.title || `Job #${app.job_id}`}</b><small>{app.job?.company?.name || "No company"}{app.archived_at ? " · Archived" : ""}</small></div>
                        </div></td>
                        <td className="mono">{app.applied_at ? fmtDate(app.applied_at) : <span className="mutedCell">—</span>}</td>
                        <td>{app.job?.deadline ? <DeadlineBadge iso={app.job.deadline} /> : <span className="mutedCell">—</span>}</td>
                        <td>{app.next_step ? <span className="truncate" title={app.next_step}>{app.next_step}</span> : <span className="mutedCell">—</span>}</td>
                        <td><StatusPillSelect status={app.status} label={`Status for ${app.job?.title || "job"}`} onChange={(st) => void moveStatus(app, st)} /></td>
                        <td><div className="rowActions">
                          {app.job && <button type="button" className="btn quiet small" onClick={() => openDrawer(formForJob(app.job!), app.job!.id)}>Edit</button>}
                          <OverflowMenu label={`More actions for ${app.job?.title || "application"}`} items={[
                            { label: app.archived_at ? "Unarchive" : "Archive", icon: icons.archive, onClick: () => void toggleArchive(app) },
                            { label: "Delete", icon: icons.trash, danger: true, onClick: () => askDeleteApplication(app) },
                          ]} />
                        </div></td>
                      </tr>
                    ))}
                </tbody>
              </table>
              <div className="tableFoot"><span>Showing <span className="mono">{filteredApplications.length}</span> of <span className="mono">{applications.length}</span></span>
                {filteredApplications.length !== applications.length && <button type="button" className="resetLink" onClick={() => { setAppQ(""); setAppStatus(""); }}>Reset filters</button>}</div>
            </div>
            <div className="list mobileList">
              {filteredApplications.length === 0
                ? <EmptyState title={applications.length ? "No applications match" : "No applications yet"}
                    body={applications.length ? "Try a different search or status." : "Add a job and mark it applied to see it here."}
                    action={applications.length
                      ? <button type="button" className="btn quiet" onClick={() => { setAppQ(""); setAppStatus(""); }}>Reset filters</button>
                      : <button type="button" className="btn primary" onClick={() => openDrawer(EMPTY_JOB_FORM, null)}>Add job</button>} />
                : filteredApplications.map((app) => {
                  const salary = app.job ? fmtSalary(app.job.salary_min, app.job.salary_max, app.job.currency || undefined) : null;
                  const tags = (app.job?.tags || []).filter((tag) => !["remote", "hybrid", "onsite", "on-site"].includes(tag.toLowerCase()));
                  return (
                  <AuiCard className="mobileCard" key={app.id}>
                    <AuiCardHeader
                      icon={<AuiAvatar name={app.job?.company?.name || app.job?.title || "Job"} shape="square" size={40} />}
                      title={app.job?.title || `Job #${app.job_id}`}
                      description={`${app.job?.company?.name || "No company"}${app.archived_at ? " · Archived" : ""}`}
                      action={<StatusPillSelect status={app.status} label={`Status for ${app.job?.title || "job"}`} onChange={(s) => void moveStatus(app, s)} />}
                    />
                    <AuiCardContent>
                      <div className="mobileCardMeta">
                        {app.applied_at && <AuiBadge tone="neutral">Applied&nbsp;<span className="mono">{fmtDate(app.applied_at)}</span></AuiBadge>}
                        {app.job?.deadline && <DeadlineBadge iso={app.job.deadline} />}
                        {salary && <span className="cardSalary mono">{salary}</span>}
                        {app.job?.location && <span className="metaLoc"><Icon d={icons.pin} size={11} />{app.job.location}</span>}
                      </div>
                      {tags.length > 0 && (
                        <div className="mobileCardMeta">
                          {tags.slice(0, 2).map((tag) => <AuiBadge tone="purple" key={tag}>{tag}</AuiBadge>)}
                          {tags.length > 2 && <AuiBadge tone="neutral" title={tags.join(", ")}>+{tags.length - 2}</AuiBadge>}
                        </div>
                      )}
                      {app.next_step && <p className="nextCallout" title={app.next_step}><span>Next</span><span className="nextText">{app.next_step}</span></p>}
                    </AuiCardContent>
                    <AuiCardFooter>
                      <div className="rowActions">
                        {app.job && <button type="button" className="btn quiet small" onClick={() => openDrawer(formForJob(app.job!), app.job!.id)}>Edit</button>}
                        <OverflowMenu label={`More actions for ${app.job?.title || "application"}`} items={[
                          { label: app.archived_at ? "Unarchive" : "Archive", icon: icons.archive, onClick: () => void toggleArchive(app) },
                          { label: "Delete", icon: icons.trash, danger: true, dividerBefore: true, onClick: () => askDeleteApplication(app) },
                        ]} />
                      </div>
                    </AuiCardFooter>
                  </AuiCard>
                  );
                })}
            </div>
          </>
        )}

        {view === "analytics" && token && (
          <>
            <AnalyticsView token={token} onOpenStale={(title) => { setAppQ(title); goView("applications"); }} />
          </>
        )}

        {view === "settings" && token && <SettingsView token={token} user={user} toast={toast} onLogout={logout} />}
      </main>

      <nav className="bottomNav" aria-label="Primary">
        {BOTTOM_NAV.map((n) => (
          <button key={n.id} type="button" aria-label={n.label} className={view === n.id ? "active" : ""} aria-current={view === n.id ? "page" : undefined} onClick={() => goView(n.id)}>
            <Icon d={n.icon} /><span className="bottomNavLabel">{n.label}</span>{n.id === "applications" && <span className="bottomNavLabelShort" aria-hidden="true">Apps</span>}
          </button>
        ))}
      </nav>

      {drawerOpen && (
        <AddJobDrawer initial={drawerInitial} editing={editingJobId != null} companies={companies}
          industries={[...new Set(jobs.map((j) => j.industry).filter(Boolean) as string[])].sort()}
          functions={[...new Set(jobs.map((j) => j.job_function).filter(Boolean) as string[])].sort()}
          saving={saving} onClose={closeDrawer} onSave={saveJobForm} />
      )}

      {companyDrawer && (
        <div className="scrim" onClick={() => setCompanyDrawer(null)}>
          <aside className="drawer narrow" role="dialog" aria-modal="true" aria-label={companyDrawer.id ? "Edit company" : "Add company"} onClick={(e) => e.stopPropagation()}>
            <div className="drawerHead">
              <h2>{companyDrawer.id ? "Edit company" : "Add company"}</h2>
              <button type="button" className="iconBtn" aria-label="Close" onClick={() => setCompanyDrawer(null)}><Icon d={icons.x} /></button>
            </div>
            <form className="form drawerBody" onSubmit={saveCompany}>
              <label>Name *<input required autoFocus value={companyDrawer.name}
                onChange={(e) => setCompanyDrawer({ ...companyDrawer, name: e.target.value })} /></label>
              <label>Website<input placeholder="https://example.com" value={companyDrawer.website}
                onChange={(e) => setCompanyDrawer({ ...companyDrawer, website: e.target.value })} /></label>
              <label>Location<input value={companyDrawer.location}
                onChange={(e) => setCompanyDrawer({ ...companyDrawer, location: e.target.value })} /></label>
              <div className="drawerActions">
                <button type="button" className="btn quiet" onClick={() => setCompanyDrawer(null)}>Cancel</button>
                <button className="btn primary" disabled={saving}>{saving ? <><Spinner />Saving</> : companyDrawer.id ? "Save changes" : "Add company"}</button>
              </div>
            </form>
          </aside>
        </div>
      )}

      {confirm && (
        <ConfirmDialog title={confirm.title} body={confirm.body} confirmLabel={confirm.label}
          onCancel={() => setConfirm(null)} onConfirm={confirm.action} />
      )}
      <Toasts toasts={toasts} dismiss={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />
    </div>
  );
}
