"use client";
import { useRef, useState } from "react";
import type { Application, Status } from "../lib/api";
import { deadlineInfo, extractTech, fmtDateShort, fmtSalary, hashHue, companyInitials, inferWorkMode } from "../lib/utils";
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
  const tech = extractTech(job?.title || "", job?.tags || []);
  const salary = job ? fmtSalary(job.salary_min, job.salary_max, job.currency || undefined) : null;
  const workMode = toDisplayWorkMode(job?.work_mode) || inferWorkMode(job?.location || null);
  const dl = job?.deadline ? deadlineInfo(job.deadline) : null;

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

      {(job?.location || workMode || salary || tech.length > 0) && (
        <div className="chipRow cardMeta">
          {job?.location && <span className="chip chipLoc" title={job.location}><Icon d={icons.pin} size={11} />{job.location}</span>}
          {workMode && workMode.toLowerCase() !== (job?.location || "").toLowerCase() && <span className="chip chipMode">{workMode}</span>}
          {tech.slice(0, 3).map((t, i) => <span className={`chip tech chipTech${i}`} key={t} title={t}>{t}</span>)}
          {tech.length > 3 && <span className="chip tech chipMoreMobile" title={tech.join(", ")}>+{tech.length - 3}</span>}
          {tech.length > 2 && <span className="chip tech chipMoreDesktop" title={tech.join(", ")}>+{tech.length - 2}</span>}
          {salary && <span className="chip mono">{salary}</span>}
        </div>
      )}

      {editingNext ? (
        <form className="nextEdit" onSubmit={(e) => { e.preventDefault(); setEditingNext(false); actions.onNextStep(app, nextText.trim()); }}>
          <input autoFocus aria-label="Next action" value={nextText} onChange={(e) => setNextText(e.target.value)} placeholder="Next action..." />
          <button type="submit" className="btn primary small">Save</button>
          <button type="button" className="btn quiet small" onClick={() => { setNextText(app.next_step || ""); setEditingNext(false); }}>Cancel</button>
        </form>
      ) : app.next_step ? (
        <button type="button" className="nextStrip" title={app.next_step} onClick={() => { setNextText(app.next_step || ""); setEditingNext(true); }} aria-label="Edit next action">
          <span className="nextLabel">Next</span><span className="nextText">{app.next_step}</span>
        </button>
      ) : (
        <button type="button" className="nextStrip empty" onClick={() => setEditingNext(true)}>+ Add next action</button>
      )}

      <div className="cardFoot">
        <div className="cardDates">
          {dl && <span className={`deadline ${dl.tone}`}><Icon d={icons.clock} size={11} />{dl.label}</span>}
          {app.applied_at && <span className="appliedDate mono">{app.status === "saved" ? "Saved" : "Applied"} {fmtDateShort(app.applied_at)}</span>}
          {app.follow_up_due_at && <span className="appliedDate mono">Follow up {fmtDateShort(app.follow_up_due_at)}</span>}
        </div>
        <StatusPillSelect status={app.status} label={`Status for ${job?.title || "job"}`} onChange={(s) => actions.onMove(app, s)} />
      </div>
    </article>
  );
}
