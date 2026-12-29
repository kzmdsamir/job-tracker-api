"use client";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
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
  resultCount, totalCount, resultLabel = "jobs", showShowingInChips = true, onAddJob, trailing,
}: {
  filters: Filters; setFilters: (f: Filters) => void; companies: Company[]; jobs?: Job[];
  view: "board" | "list"; setView: (v: "board" | "list") => void; showViewToggle?: boolean;
  /* Issue #24: when set, the toolbar owns the single "Add job" action,
     grouped with Board/List + Filters (Pipeline desktop). */
  onAddJob?: () => void;
  /* Extra control grouped with Filter (Jobs sort) so mobile stays 2 rows. */
  trailing?: ReactNode;
  showArchived?: boolean; setShowArchived?: (value: boolean) => void; showArchivedFilter?: boolean;
  resultCount?: number; totalCount?: number; resultLabel?: string; showShowingInChips?: boolean;
}) {
  const [localQ, setLocalQ] = useState(filters.q);
  const [filterOpen, setFilterOpen] = useState(false);
  const filterBtnRef = useRef<HTMLButtonElement>(null);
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
      if (e.key === "Escape") setFilterOpen(false);
    };
    const outside = (e: MouseEvent) => {
      if (barRef.current && !barRef.current.contains(e.target as Node)) setFilterOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", outside);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", outside);
    };
  }, []);
  useEffect(() => {
    // Lock scroll only for the mobile bottom-sheet presentation.
    const mobile = window.matchMedia("(max-width: 767px)").matches;
    document.body.style.overflow = filterOpen && mobile ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [filterOpen]);
  const closeFilter = () => { setFilterOpen(false); filterBtnRef.current?.focus(); };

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

  const filterSections = (
    <>
      {facets.map((f) => (
        <div className="filterSection" key={f.key}>
          <h3>{f.label}
            {filters[f.key].length > 0 && <span className="countBadge mono">{filters[f.key].length}</span>}
          </h3>
          <FacetPanel label={f.label} options={f.options} selected={filters[f.key]}
            searchable={f.searchable} onToggle={(v) => toggleIn(f.key, v)} />
        </div>
      ))}
      <div className="filterSection">
        <h3>More{moreCount > 0 && <span className="countBadge mono">{moreCount}</span>}</h3>
        {moreControls}
      </div>
    </>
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

      {showShowingInChips && activeCount > 0 && resultCount != null && totalCount != null && (
        <span className="showingCount toolbarShowing">Showing <span className="mono">{resultCount}</span> of <span className="mono">{totalCount}</span> {resultLabel}</span>
      )}

      {/* Issue #26: Filter + Board/List + Add job form one action group
          pinned to the toolbar's far right; search stays on the left.
          Desktop Filter opens a popover; mobile opens a bottom sheet. */}
      <div className="toolbarActions">
      <div className="filterWrap">
        <button ref={filterBtnRef} type="button"
          className={`btn quiet filterBtn ${activeCount ? "active" : ""}`}
          aria-haspopup="dialog" aria-expanded={filterOpen}
          onClick={() => setFilterOpen(!filterOpen)}>
          <Icon d={icons.filter} size={15} />Filter
          {activeCount > 0 && <span className="countBadge mono">{activeCount}</span>}
          <Icon d={icons.chevD} size={12} />
        </button>
        {filterOpen && (
          <div className="filterPopover" role="dialog" aria-label="Filters">
            <div className="filterGrid">{filterSections}</div>
            <div className="filterPopoverFoot">
              <button type="button" className="resetLink" onClick={clearAll} disabled={activeCount === 0}>Clear all</button>
              {resultCount != null && totalCount != null && (
                <span className="showingCount">Showing <span className="mono">{resultCount}</span> of <span className="mono">{totalCount}</span> {resultLabel}</span>
              )}
              <button type="button" className="btn primary small" onClick={closeFilter}>Done</button>
            </div>
          </div>
        )}
      </div>

      {trailing}
      {(showViewToggle || onAddJob) && (
        <div className="toolbarCluster">
          {showViewToggle && (
            <div className="toggle iconToggle" role="group" aria-label="View">
              <button type="button" className={view === "board" ? "active" : ""}
                aria-label="Board view" aria-pressed={view === "board"} title="Board view"
                onClick={() => setView("board")}><Icon d={icons.board} size={16} /></button>
              <button type="button" className={view === "list" ? "active" : ""}
                aria-label="List view" aria-pressed={view === "list"} title="List view"
                onClick={() => setView("list")}><Icon d={icons.list} size={16} /></button>
            </div>
          )}
          {onAddJob && (
            <button type="button" className="btn primary toolbarAdd" onClick={onAddJob}>
              <Icon d={icons.plus} size={15} />Add job
            </button>
          )}
        </div>
      )}
      </div>

      {filterOpen && (
        <div className="sheetScrim" onClick={closeFilter}>
          <div className="filterSheet" role="dialog" aria-modal="true" aria-label="Filters"
            onClick={(e) => e.stopPropagation()}>
            <div className="filterSheetHead">
              <h2>Filter{activeCount > 0 && <span className="countBadge mono">{activeCount}</span>}</h2>
              <button type="button" className="iconBtn" aria-label="Close filters"
                onClick={closeFilter}><Icon d={icons.x} /></button>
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
              <button type="button" className="btn primary" onClick={closeFilter}>
                Show {resultCount != null ? <span className="mono">{resultCount}</span> : ""} {resultLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
