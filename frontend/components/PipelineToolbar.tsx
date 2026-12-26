"use client";
import { useEffect, useRef, useState } from "react";
import type { Company } from "../lib/api";
import { STATUSES } from "../lib/api";
import { STAGE_LABEL } from "../lib/utils";
import { Icon, icons } from "./ui";

export interface Filters { q: string; status: string; company: string; workMode: string; deadline: string }
export const EMPTY_FILTERS: Filters = { q: "", status: "", company: "", workMode: "", deadline: "" };

export default function PipelineToolbar({ filters, setFilters, companies, view, setView, showViewToggle = true, showArchived, setShowArchived, showArchivedFilter = false }: {
  filters: Filters; setFilters: (f: Filters) => void; companies: Company[];
  view: "board" | "list"; setView: (v: "board" | "list") => void; showViewToggle?: boolean;
  showArchived?: boolean; setShowArchived?: (value: boolean) => void; showArchivedFilter?: boolean;
}) {
  const [localQ, setLocalQ] = useState(filters.q);
  const [showFilters, setShowFilters] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);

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
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const activeCount = [filters.status, filters.company, filters.workMode, filters.deadline].filter(Boolean).length + (showArchivedFilter && showArchived ? 1 : 0);
  const set = (patch: Partial<Filters>) => setFilters({ ...filters, ...patch });

  const filterControls = (
    <>
      <label className="filterPill">
        <span className="srOnly">Status filter</span>
        <select value={filters.status} onChange={(e) => set({ status: e.target.value })}>
          <option value="">Status</option>
          {STATUSES.map((s) => <option key={s} value={s}>{STAGE_LABEL[s]}</option>)}
        </select>
      </label>
      <label className="filterPill">
        <span className="srOnly">Company filter</span>
        <select value={filters.company} onChange={(e) => set({ company: e.target.value })}>
          <option value="">Company</option>
          {companies.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
      </label>
      <label className="filterPill">
        <span className="srOnly">Work mode filter</span>
        <select value={filters.workMode} onChange={(e) => set({ workMode: e.target.value })}>
          <option value="">Work mode</option>
          <option>On-site</option><option>Hybrid</option><option>Remote</option><option value="unset">Not set</option>
        </select>
      </label>
      <label className="filterPill">
        <span className="srOnly">Deadline filter</span>
        <select value={filters.deadline} onChange={(e) => set({ deadline: e.target.value })}>
          <option value="">Deadline</option>
          <option value="overdue">Overdue</option>
          <option value="week">Next 7 days</option>
          <option value="month">Next 30 days</option>
          <option value="none">No deadline</option>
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
      {activeCount > 0 && (
        <button type="button" className="resetLink" onClick={() => { setFilters({ ...EMPTY_FILTERS, q: filters.q }); setShowArchived?.(false); }}>Reset filters</button>
      )}
    </>
  );

  return (
    <section className="toolbar" aria-label="Pipeline tools">
      <div className="searchBox">
        <Icon d={icons.search} />
        <input ref={searchRef} type="search" aria-label="Search role, company, location"
          placeholder="Search role, company, location..." value={localQ}
          onChange={(e) => setLocalQ(e.target.value)} />
        {localQ
          ? <button type="button" className="searchClear" aria-label="Clear search" onClick={() => setLocalQ("")}><Icon d={icons.x} size={13} /></button>
          : <kbd className="kbd" aria-hidden="true">/</kbd>}
      </div>
      <button type="button" className="btn quiet filterToggle" aria-expanded={showFilters} onClick={() => setShowFilters(!showFilters)}>
        <Icon d={icons.filter} />Filters
        {activeCount > 0 && <span className="countBadge mono">{activeCount}</span>}
      </button>
      <div className={`filterRow ${showFilters ? "open" : ""}`}>{filterControls}</div>
      {showViewToggle && <div className="toggle" role="group" aria-label="View">
        <button type="button" className={view === "board" ? "active" : ""} aria-pressed={view === "board"} onClick={() => setView("board")}>Board</button>
        <button type="button" className={view === "list" ? "active" : ""} aria-pressed={view === "list"} onClick={() => setView("list")}>List</button>
      </div>}
    </section>
  );
}
