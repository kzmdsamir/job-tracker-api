"use client";
import { useRef, useState } from "react";
import type { Application, Status } from "../lib/api";
import { deadlineInfo, extractTech, fmtDateShort, fmtSalary, hashHue, companyInitials, inferWorkMode, relDays } from "../lib/utils";
import { toDisplayWorkMode } from "../lib/extrasSync";
import { Icon, PortalMenu, StatusPillSelect, icons } from "./ui";

export interface CardActions {
  onMove: (app: Application, s: Status) => void;
  onEdit: (app: Application) => void;
  onDuplicate: (app: Application) => void;
  onDelete: (app: Application) => void;
  onNextStep: (app: Application, text: string) => void;
}

export default function JobCard({ app, actions, dragging, onDragStart, onDragEnd }: {
  app: Application; actions: CardActions;
  dragging?: boolean; onDragStart?: () => void; onDragEnd?: () => void;
}) {
  const [menu, setMenu] = useState(false);
  const [editingNext, setEditingNext] = useState(false);
  const [nextText, setNextText] = useState(app.next_step || "");
  const menuBtnRef = useRef<HTMLButtonElement>(null);
  const job = app.job;
  const companyName = job?.company?.name || "No company";
  const hue = hashHue(companyName);
  const workModeRaw = toDisplayWorkMode(job?.work_mode) || inferWorkMode(job?.location || null);
  // Dedupe: work style / location words never reappear as tag pills.
  const tech = extractTech(job?.title || "", job?.tags || []).filter((t) => {
    const l = t.toLowerCase();
    return !["remote", "hybrid", "onsite", "on-site"].includes(l)
      && l !== (workModeRaw || "").toLowerCase()
      && l !== (job?.location || "").toLowerCase();
  });
  const salary = job ? fmtSalary(job.salary_min, job.salary_max, job.currency || undefined) : null;
  const workMode = workModeRaw;
  const followOverdue = app.follow_up_due_at ? relDays(app.follow_up_due_at) < 0 : false;
  const dl = job?.deadline ? deadlineInfo(job.deadline) : null;
  // Empty string for missing/unparseable dates: omit, never "Invalid Date".
  const appliedDate = app.applied_at ? fmtDateShort(app.applied_at) : "";
  const followUpDate = app.follow_up_due_at ? fmtDateShort(app.follow_up_due_at) : "";

  return (
    <article className={`jobCard ${dragging ? "dragging" : ""} ${menu ? "is-menu-open" : ""}`} draggable
      onDragStart={(e) => { e.dataTransfer.setData("text/plain", String(app.id)); e.dataTransfer.effectAllowed = "move"; onDragStart?.(); }}
      onDragEnd={onDragEnd} aria-label={`${job?.title || "Job"} at ${companyName}`}>
      <div className="cardTop">
        <span className="monogram" style={{ background: `hsl(${hue} 65% 90%)`, color: `hsl(${hue} 55% 32%)` }} aria-hidden="true">
          {companyInitials(companyName)}
        </span>
        <div className="cardTitles">
          <h3>{job?.title || `Job #${app.job_id}`}</h3>
          <p>{companyName}</p>
        </div>
        <div className="cardMenu">
          <button ref={menuBtnRef} type="button" className="iconBtn small dotsBtn" aria-label={`Actions for ${job?.title || "job"}`} aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu(!menu)}>
            <Icon d={icons.dots} />
          </button>
          <PortalMenu anchorRef={menuBtnRef} open={menu} onClose={() => setMenu(false)} align="right" role="menu" label={`Actions for ${job?.title || "job"}`}>
              <button type="button" role="menuitem" className="menuItem" onClick={() => { setMenu(false); actions.onEdit(app); }}><Icon d={icons.eye} size={14} />View details</button>
              {job?.source_url && <a role="menuitem" className="menuItem" href={job.source_url} target="_blank" rel="noreferrer" onClick={() => setMenu(false)}><Icon d={icons.external} size={14} />Open job link</a>}
              <button type="button" role="menuitem" className="menuItem" onClick={() => { setMenu(false); actions.onEdit(app); }}><Icon d={icons.edit} size={14} />Edit</button>
              <button type="button" role="menuitem" className="menuItem" onClick={() => { setMenu(false); actions.onDuplicate(app); }}><Icon d={icons.copy} size={14} />Duplicate</button>
              <button type="button" role="menuitem" className="menuItem dangerItem" onClick={() => { setMenu(false); actions.onDelete(app); }}><Icon d={icons.trash} size={14} />Delete</button>
          </PortalMenu>
        </div>
      </div>

      {/* Dedicated salary row (issue #24): full width under the title, so a
          long title and the salary can never collide or squeeze each other. */}
      {salary && (
        <div className="cardSalaryRow">
          <span className="cardSalary mono" title={`Salary ${salary}`}>{salary}</span>
        </div>
      )}

      {((job?.location || workMode) || tech.length > 0) && (
        <div className="cardMetaBlock">
          {(job?.location || workMode) && (
            <div className="cardMeta">
              {job?.location && workMode?.toLowerCase() !== job.location.toLowerCase() && (
                <span className="metaLoc" title={job.location}><Icon d={icons.pin} size={11} />{job.location}</span>
              )}
              {workMode && <span className="metaMode">{workMode}</span>}
            </div>
          )}
          {/* Tags on their own row (capped 2 + "+N") so they never ragged-wrap
              onto the end of the location/work-mode line. */}
          {tech.length > 0 && (
            <div className="cardTags">
              {tech.slice(0, 2).map((t) => <span className="chip tech" key={t} title={t}>{t}</span>)}
              {tech.length > 2 && <span className="chip tech chipMore" title={tech.join(", ")} aria-label={`${tech.length - 2} more tags: ${tech.slice(2).join(", ")}`}>+{tech.length - 2}</span>}
            </div>
          )}
        </div>
      )}

      {editingNext ? (
        <form className="nextEdit" onSubmit={(e) => { e.preventDefault(); setEditingNext(false); actions.onNextStep(app, nextText.trim()); }}>
          <input autoFocus aria-label="Next action" value={nextText} onChange={(e) => setNextText(e.target.value)} placeholder="Next action..." />
          <button type="submit" className="btn primary small">Save</button>
          <button type="button" className="btn quiet small" onClick={() => { setNextText(app.next_step || ""); setEditingNext(false); }}>Cancel</button>
        </form>
      ) : app.next_step ? (
        <button type="button" className={`nextStrip ${followOverdue ? "overdue" : ""}`} title={app.next_step} onClick={() => { setNextText(app.next_step || ""); setEditingNext(true); }} aria-label="Edit next action">
          <span className="nextLabel">Next</span><span className="nextText">{app.next_step}</span>
        </button>
      ) : (
        <button type="button" className="nextStrip empty" onClick={() => setEditingNext(true)}>+ Add next step</button>
      )}

      <div className="cardFoot">
        <div className="cardDates">
          {dl && <span className={`deadline ${dl.tone}`}><Icon d={icons.clock} size={11} />{dl.label}</span>}
          {appliedDate && <span className="appliedDate mono">{app.status === "saved" ? "Saved" : "Applied"} {appliedDate}</span>}
          {followUpDate && <span className="appliedDate mono">Follow up {followUpDate}</span>}
        </div>
        <StatusPillSelect status={app.status} label={`Status for ${job?.title || "job"}`} onChange={(s) => actions.onMove(app, s)} />
      </div>
    </article>
  );
}
