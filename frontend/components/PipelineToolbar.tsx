"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Company, Job } from "../lib/api";
import { STATUSES } from "../lib/api";
import { STAGE_LABEL } from "../lib/utils";
import { Icon, icons } from "./ui";

/* V4 faceted filters (issue #20). Multi-select facets are arrays; an empty
   array means "no restriction". "__none__" honestly selects NULL rows for
   industry / job_function (shown as "Not specified") — never inferred. */
export interface Filters {
  q: string;
  status: string;
  deadline: string;
  industries: string[];
  locations: string[];
  functions: string[];
  workModes: string[];
  companies: string[];
  tag: string;
  salary: string; // "" | "has" | "none"
  currency: string;
}
export const EMPTY_FILTERS: Filters = {
  q: "", status: "", deadline: "",
  industries: [], locations: [], functions: [], workModes: [], companies: [],
  tag: "", salary: "", currency: "",
};
export const NOT_SPECIFIED = "__none__";

type FacetKey = "industries" | "locations" | "functions" | "workModes" | "companies";
interface Option { value: string; label: string }

function distinct(values: (string | null | undefined)[]): string[] {
  const seen = new Map<string, string>();
  for (const v of values) {
    const t = (v || "").trim();
    if (t && !seen.has(t.toLowerCase())) seen.set(t.toLowerCase(), t);
  }
  return [...seen.values()].sort((a, b) => a.localeCompare(b));
}

function FacetPanel({ label, options, selected, onToggle, searchable }: {
  label: string; options: Option[]; selected: string[];
  onToggle: (value: string) => void; searchable?: boolean;
}) {
  const [q, setQ] = useState("");
  const shown = q
    ? options.filter((o) => o.label.toLowerCase().includes(q.trim().toLowerCase()))
    : options;
  return (
    <div className="facetPanel">
      {searchable && (
        <input type="search" className="facetSearch" aria-label={`Search ${label}`}
          placeholder={`Search ${label.toLowerCase()}...`} value={q}
          onChange={(e) => setQ(e.target.value)} />
      )}
      <div className="facetOptions" role="group" aria-label={label}>
        {shown.length === 0 && <p className="facetEmpty">No options yet. Add values when editing a job.</p>}
        {shown.map((o) => (
          <label key={o.value} className="facetOption">
            <input type="checkbox" checked={selected.includes(o.value)}
              onChange={() => onToggle(o.value)} />
            <span>{o.label}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

export default function PipelineToolbar({
  filters, setFilters, companies, jobs = [], view, setView,
  showViewToggle = true, showArchived, setShowArchived, showArchivedFilter = false,
  resultCount, totalCount, resultLabel = "jobs", showShowingInChips = true, onAddJob,
}: {
  filters: Filters; setFilters: (f: Filters) => void; companies: Company[]; jobs?: Job[];
  view: "board" | "list"; setView: (v: "board" | "list") => void; showViewToggle?: boolean;
  /* Issue #24: when set, the toolbar owns the single "Add job" action,
     grouped with Board/List + Filters (Pipeline desktop). */
  onAddJob?: () => void;
  showArchived?: boolean; setShowArchived?: (value: boolean) => void; showArchivedFilter?: boolean;
  resultCount?: number; totalCount?: number; resultLabel?: string; showShowingInChips?: boolean;
}) {
  const [localQ, setLocalQ] = useState(filters.q);
  const [openFacet, setOpenFacet] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const barRef = useRef<HTMLElement>(null);

  useEffect(() => { setLocalQ(filters.q); }, [filters.q]);
  useEffect(() => {
    const t = setTimeout(() => { if (localQ !== filters.q) setFilters({ ...filters, q: localQ }); }, 200);
    return () => clearTimeout(t);
  }, [localQ]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (e.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        e.preventDefault(); searchRef.current?.focus();
      }
      if (e.key === "Escape") { setOpenFacet(null); setSheetOpen(false); }
    };
    const outside = (e: MouseEvent) => {
      if (barRef.current && !barRef.current.contains(e.target as Node)) setOpenFacet(null);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", outside);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", outside);
    };
  }, []);
  useEffect(() => {
    document.body.style.overflow = sheetOpen ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [sheetOpen]);

  const set = (patch: Partial<Filters>) => setFilters({ ...filters, ...patch });
  const toggleIn = (key: FacetKey, value: string) => {
    const cur = filters[key];
    set({ [key]: cur.includes(value) ? cur.filter((v) => v !== value) : [...cur, value] } as Partial<Filters>);
  };

  const facets: { key: FacetKey; label: string; options: Option[]; searchable?: boolean }[] = useMemo(() => {
    const withNone = (vals: string[], hasNull: boolean): Option[] => [
      ...vals.map((v) => ({ value: v, label: v })),
      ...(hasNull ? [{ value: NOT_SPECIFIED, label: "Not specified" }] : []),
    ];
    return [
      { key: "industries", label: "Industry", searchable: true,
        options: withNone(distinct(jobs.map((j) => j.industry)), jobs.some((j) => !j.industry)) },
      { key: "locations", label: "Location", searchable: true,
        options: distinct(jobs.map((j) => j.location)).map((v) => ({ value: v, label: v })) },
      { key: "functions", label: "Function", searchable: true,
        options: withNone(distinct(jobs.map((j) => j.job_function)), jobs.some((j) => !j.job_function)) },
      { key: "workModes", label: "Work style",
        options: ["On-site", "Hybrid", "Remote"].map((v) => ({ value: v, label: v }))
          .concat([{ value: "unset", label: "Not specified" }]) },
      { key: "companies", label: "Company", searchable: true,
        options: companies.map((c) => ({ value: String(c.id), label: c.name })) },
    ];
  }, [jobs, companies]);

  const tagOptions = useMemo(() => distinct(jobs.flatMap((j) => j.tags || [])), [jobs]);
  const currencyOptions = useMemo(() => distinct(jobs.map((j) => j.currency)), [jobs]);
  const moreCount = [filters.status, filters.deadline, filters.tag, filters.salary, filters.currency]
    .filter(Boolean).length + (showArchivedFilter && showArchived ? 1 : 0);
  const facetCount = facets.reduce((n, f) => n + filters[f.key].length, 0);
  const activeCount = facetCount + moreCount;

  const clearAll = () => {
    // Clear resets facets + archived visibility; search text and sort stay.
    setFilters({ ...EMPTY_FILTERS, q: filters.q });
    setShowArchived?.(false);
  };

  const chips: { label: string; remove: () => void }[] = [];
  for (const f of facets) {
    for (const v of filters[f.key]) {
      const label = f.options.find((o) => o.value === v)?.label || v;
      chips.push({ label: f.key === "workModes" || f.key === "companies" ? label : `${f.label}: ${label}`,
        remove: () => toggleIn(f.key, v) });
    }
  }
  if (filters.status) chips.push({ label: STAGE_LABEL[filters.status as keyof typeof STAGE_LABEL] || filters.status, remove: () => set({ status: "" }) });
  if (filters.deadline) chips.push({ label: `Deadline: ${filters.deadline}`, remove: () => set({ deadline: "" }) });
  if (filters.tag) chips.push({ label: `#${filters.tag}`, remove: () => set({ tag: "" }) });
  if (filters.salary) chips.push({ label: filters.salary === "has" ? "Has salary" : "No salary listed", remove: () => set({ salary: "" }) });
  if (filters.currency) chips.push({ label: filters.currency, remove: () => set({ currency: "" }) });
  if (showArchivedFilter && showArchived) chips.push({ label: "Archived included", remove: () => setShowArchived?.(false) });

  const moreControls = (
    <div className="moreControls">
      <label className="moreField">Status
        <select value={filters.status} onChange={(e) => set({ status: e.target.value })}>
          <option value="">Any status</option>
          {STATUSES.map((s) => <option key={s} value={s}>{STAGE_LABEL[s]}</option>)}
        </select>
      </label>
      <label className="moreField">Deadline
        <select value={filters.deadline} onChange={(e) => set({ deadline: e.target.value })}>
          <option value="">Any deadline</option>
          <option value="overdue">Overdue</option>
          <option value="week">Next 7 days</option>
          <option value="month">Next 30 days</option>
          <option value="none">No deadline</option>
        </select>
      </label>
      <label className="moreField">Tag / skill
        <select value={filters.tag} onChange={(e) => set({ tag: e.target.value })}>
          <option value="">Any tag</option>
          {tagOptions.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
      </label>
      <label className="moreField">Salary
        <select value={filters.salary} onChange={(e) => set({ salary: e.target.value })}>
          <option value="">Any salary</option>
          <option value="has">Has salary</option>
          <option value="none">No salary listed</option>
        </select>
      </label>
      <label className="moreField">Currency
        <select value={filters.currency} onChange={(e) => set({ currency: e.target.value })}>
          <option value="">Any currency</option>
          {currencyOptions.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
      {showArchivedFilter && (
        <div className="visibilityRow">
          <span className="visibilityLabel">Visibility</span>
          <span className="visibilityText"><b>Include archived jobs</b><small>Show previously archived roles.</small></span>
          <button type="button" role="switch" aria-checked={!!showArchived} aria-label="Include archived jobs"
            className={`visibilitySwitch ${showArchived ? "on" : ""}`}
            onClick={() => setShowArchived?.(!showArchived)}>
            <span className="visibilityKnob" aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );

  return (
    <section className="toolbar facetToolbar" aria-label="Search and filters" ref={barRef}>
      <div className="searchBox">
        <Icon d={icons.search} />
        <input ref={searchRef} type="search" aria-label="Search role, company, location"
          placeholder="Search role, company, location..." value={localQ}
          onChange={(e) => setLocalQ(e.target.value)} />
        {localQ
          ? <button type="button" className="searchClear" aria-label="Clear search" onClick={() => setLocalQ("")}><Icon d={icons.x} size={13} /></button>
          : <kbd className="kbd" aria-hidden="true">/</kbd>}
      </div>

      <button type="button" className="btn quiet filterToggle" aria-haspopup="dialog"
        aria-expanded={sheetOpen} onClick={() => setSheetOpen(true)}>
        <Icon d={icons.filter} />Filters
        {activeCount > 0 && <span className="countBadge mono">{activeCount}</span>}
      </button>

      <div className="facetRow">
        {facets.map((f) => (
          <div className="facetWrap" key={f.key}>
            <button type="button" className={`facetBtn ${filters[f.key].length ? "active" : ""}`}
              aria-haspopup="true" aria-expanded={openFacet === f.key}
              onClick={() => setOpenFacet(openFacet === f.key ? null : f.key)}>
              {f.label}
              {filters[f.key].length > 0 && <span className="countBadge mono">{filters[f.key].length}</span>}
              <Icon d={icons.chevD} size={12} />
            </button>
            {openFacet === f.key && (
              <div className="facetPopover" role="dialog" aria-label={`${f.label} filter`}>
                <FacetPanel label={f.label} options={f.options} selected={filters[f.key]}
                  searchable={f.searchable} onToggle={(v) => toggleIn(f.key, v)} />
                {filters[f.key].length > 0 && (
                  <button type="button" className="resetLink" onClick={() => set({ [f.key]: [] } as Partial<Filters>)}>
                    Clear {f.label.toLowerCase()}
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
        <div className="facetWrap">
          <button type="button" className={`facetBtn ${moreCount ? "active" : ""}`}
            aria-haspopup="true" aria-expanded={openFacet === "more"}
            onClick={() => setOpenFacet(openFacet === "more" ? null : "more")}>
            More
            {moreCount > 0 && <span className="countBadge mono">{moreCount}</span>}
            <Icon d={icons.chevD} size={12} />
          </button>
          {openFacet === "more" && (
            <div className="facetPopover morePopover" role="dialog" aria-label="More filters">
              {moreControls}
            </div>
          )}
        </div>
        {activeCount > 0 && (
          <button type="button" className="resetLink" onClick={clearAll}>Clear all</button>
        )}
      </div>

      {/* Issue #24: Board/List, Filters (facet row / mobile sheet above) and
          Add job read as one grouped cluster at the toolbar's right edge. */}
      {(showViewToggle || onAddJob) && (
        <div className="toolbarCluster">
          {showViewToggle && (
            <div className="toggle iconToggle" role="group" aria-label="View">
              <button type="button" className={view === "board" ? "active" : ""}
                aria-label="Board view" aria-pressed={view === "board"} title="Board view"
                onClick={() => setView("board")}><Icon d={icons.board} size={17} /><span className="toggleLabel">Board</span></button>
              <button type="button" className={view === "list" ? "active" : ""}
                aria-label="List view" aria-pressed={view === "list"} title="List view"
                onClick={() => setView("list")}><Icon d={icons.list} size={17} /><span className="toggleLabel">List</span></button>
            </div>
          )}
          {onAddJob && (
            <button type="button" className="btn primary toolbarAdd" onClick={onAddJob}>
              <Icon d={icons.plus} />Add job
            </button>
          )}
        </div>
      )}

      {chips.length > 0 && (
        <div className="appliedChips" aria-label="Applied filters">
          {chips.map((c) => (
            <button key={c.label} type="button" className="appliedChip"
              aria-label={`Remove filter ${c.label}`} onClick={c.remove}>
              {c.label}<Icon d={icons.x} size={12} />
            </button>
          ))}
          <button type="button" className="resetLink" onClick={clearAll}>Clear all</button>
          {showShowingInChips && resultCount != null && totalCount != null && (
            <span className="showingCount">Showing <span className="mono">{resultCount}</span> of <span className="mono">{totalCount}</span> {resultLabel}</span>
          )}
        </div>
      )}

      {sheetOpen && (
        <div className="sheetScrim" onClick={() => setSheetOpen(false)}>
          <div className="filterSheet" role="dialog" aria-modal="true" aria-label="Filters"
            onClick={(e) => e.stopPropagation()}>
            <div className="filterSheetHead">
              <h2>Filters{activeCount > 0 && <span className="countBadge mono">{activeCount}</span>}</h2>
              <button type="button" className="iconBtn" aria-label="Close filters"
                onClick={() => setSheetOpen(false)}><Icon d={icons.x} /></button>
            </div>
            <div className="filterSheetBody">
              {facets.map((f) => (
                <details className="sheetSection" key={f.key} open={filters[f.key].length > 0}>
                  <summary>{f.label}
                    {filters[f.key].length > 0 && <span className="countBadge mono">{filters[f.key].length}</span>}
                  </summary>
                  <FacetPanel label={f.label} options={f.options} selected={filters[f.key]}
                    searchable={f.searchable} onToggle={(v) => toggleIn(f.key, v)} />
                </details>
              ))}
              <details className="sheetSection" open={moreCount > 0}>
                <summary>More{moreCount > 0 && <span className="countBadge mono">{moreCount}</span>}</summary>
                {moreControls}
              </details>
            </div>
            <div className="filterSheetFoot">
              <button type="button" className="btn quiet" onClick={clearAll}>Clear all</button>
              <button type="button" className="btn primary" onClick={() => setSheetOpen(false)}>
                Show {resultCount != null ? <span className="mono">{resultCount}</span> : ""} {resultLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
