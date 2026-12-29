"use client";
import { ReactNode, RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { STATUSES, Status } from "../lib/api";
import { STAGE_LABEL, deadlineInfo } from "../lib/utils";

export function Icon({ d, size = 16 }: { d: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}
export const icons = {
  board: "M4 4h4v16H4zM10 4h4v10h-4zM16 4h4v13h-4z",
  list: "M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01",
  briefcase: "M3 8h18v11H3zM9 8V5h6v3M3 13h18",
  building: "M5 21V4h9v17M14 9h5v12M2 21h20M8 8h2M8 12h2M8 16h2",
  send: "M22 2 11 13M22 2l-7 20-4-9-9-4z",
  chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  search: "M11 5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM20 20l-3.8-3.8",
  plus: "M12 5v14M5 12h14",
  refresh: "M20 12a8 8 0 1 1-2.3-5.6M20 3v5h-5",
  x: "M6 6l12 12M18 6L6 18",
  logout: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
  pin: "M12 21s-7-5.5-7-11a7 7 0 0 1 14 0c0 5.5-7 11-7 11zM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  dots: "M12 5h.01M12 12h.01M12 19h.01",
  chevD: "M6 9l6 6 6-6",
  chevL: "M15 6l-6 6 6 6",
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M19.1 4.9l-1.4 1.4M6.3 17.7l-1.4 1.4",
  moon: "M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z",
  filter: "M4 5h16M7 12h10M10 19h4",
  download: "M12 3v12M7 10l5 5 5-5M4 21h16",
  upload: "M12 15V3M7 8l5-5 5 5M4 21h16",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c2.5 2.6 3.8 5.7 3.8 9S14.5 18.4 12 21c-2.5-2.6-3.8-5.7-3.8-9S9.5 5.6 12 3z",
  external: "M14 4h6v6M20 4L10 14M20 14v6H4V4h6",
  check: "M4 12.5l5 5L20 6.5",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
  edit: "M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
  eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  settings: "M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1.5 14h5M9.5 8h5M17.5 16h5",
  key: "M21 2l-2 2m-7.6 7.6a5.5 5.5 0 1 1-7.8 7.8 5.5 5.5 0 0 1 7.8-7.8zm0 0L19 3m-4 1 3 3",
  archive: "M3 4h18v5H3zM5 9v11h14V9M10 13h4",
  shield: "M12 22s8-3.6 8-10V5l-8-3-8 3v7c0 6.4 8 10 8 10z",
};

export function PortalMenu({ anchorRef, open, onClose, align = "left", role, label, children }: {
  anchorRef: RefObject<HTMLElement | null>; open: boolean; onClose: () => void;
  align?: "left" | "right"; role: string; label: string; children: ReactNode;
}) {
  const menuRef = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number } | null>(null);
  useLayoutEffect(() => {
    if (!open) { setPos(null); return; }
    const anchor = anchorRef.current, menu = menuRef.current;
    if (!anchor || !menu) return;
    const r = anchor.getBoundingClientRect();
    const w = menu.offsetWidth, h = menu.offsetHeight;
    let left = align === "right" ? r.right - w : r.left;
    left = Math.max(12, Math.min(left, window.innerWidth - w - 12));
    let top = r.bottom + 6;
    if (top + h > window.innerHeight - 80) top = r.top - h - 6;
    top = Math.max(12, Math.min(top, window.innerHeight - h - 12));
    setPos({ top, left });
  }, [open, align, anchorRef]);
  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!menuRef.current?.contains(t) && !anchorRef.current?.contains(t)) onClose();
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    const dismiss = () => onClose();
    document.addEventListener("mousedown", outside);
    document.addEventListener("keydown", esc);
    window.addEventListener("resize", dismiss);
    window.addEventListener("scroll", dismiss, true);
    return () => {
      document.removeEventListener("mousedown", outside);
      document.removeEventListener("keydown", esc);
      window.removeEventListener("resize", dismiss);
      window.removeEventListener("scroll", dismiss, true);
    };
  }, [open, onClose, anchorRef]);
  /* affectUI Dropdown Menu keyboard model: arrows glide the highlight,
     Home/End jump, typing jumps to the next item starting with that letter. */
  const onKeyDown = (e: React.KeyboardEvent) => {
    const items = Array.from(menuRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"],[role="option"]') || []);
    if (!items.length) return;
    const idx = items.indexOf(document.activeElement as HTMLElement);
    const focus = (i: number) => { e.preventDefault(); items[(i + items.length) % items.length]?.focus(); };
    if (e.key === "ArrowDown") focus(idx + 1);
    else if (e.key === "ArrowUp") focus(idx - 1);
    else if (e.key === "Home") focus(0);
    else if (e.key === "End") focus(items.length - 1);
    else if (e.key.length === 1 && !e.metaKey && !e.ctrlKey && !e.altKey) {
      const k = e.key.toLowerCase();
      const order = items.map((_, i) => items[(idx + 1 + i) % items.length]);
      const hit = order.find((el) => (el.textContent || "").trim().toLowerCase().startsWith(k));
      if (hit) { e.preventDefault(); hit.focus(); }
    }
  };
  if (!open) return null;
  return createPortal(
    <div ref={menuRef} className="menu portalMenu" role={role} aria-label={label} onKeyDown={onKeyDown}
      style={pos ? { top: pos.top, left: pos.left } : { top: 0, left: 0, visibility: "hidden" }}>
      {children}
    </div>, document.body);
}

export interface OverflowItem {
  label: string; icon: string; danger?: boolean; href?: string;
  description?: string; dividerBefore?: boolean; onClick?: () => void;
}
export function OverflowMenu({ label, items }: { label: string; items: OverflowItem[] }) {
  const [open, setOpen] = useState(false);
  const btnRef = useRef<HTMLButtonElement>(null);
  const inner = (item: OverflowItem) => (
    <>
      <Icon d={item.icon} size={14} />
      <span>{item.label}{item.description && <span className="menuItemDesc">{item.description}</span>}</span>
    </>
  );
  return (
    <div className="cardMenu">
      <button ref={btnRef} type="button" className="iconBtn small dotsBtn" aria-label={label} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Icon d={icons.dots} />
      </button>
      <PortalMenu anchorRef={btnRef} open={open} onClose={() => setOpen(false)} align="right" role="menu" label={label}>
        {items.map((item) => (
          <span key={item.label} style={{ display: "contents" }}>
            {item.dividerBefore && <span className="menuDivider" role="separator" />}
            {item.href ? (
              <a role="menuitem" className={`menuItem ${item.danger ? "dangerItem" : ""}`} href={item.href} target="_blank" rel="noreferrer" onClick={() => setOpen(false)}>
                {inner(item)}
              </a>
            ) : (
              <button type="button" role="menuitem" className={`menuItem ${item.danger ? "dangerItem" : ""}`}
                onClick={() => { setOpen(false); item.onClick?.(); }}>
                {inner(item)}
              </button>
            )}
          </span>
        ))}
      </PortalMenu>
    </div>
  );
}

export function StatusPill({ status }: { status: Status }) {
  return <span className={`pill st-${status}`}><span className="dot" aria-hidden="true" />{STAGE_LABEL[status]}</span>;
}

export function StatusPillSelect({ status, onChange, label }: { status: Status; onChange: (s: Status) => void; label: string }) {
  const [open, setOpen] = useState(false);
  const btnRef = useRef<HTMLButtonElement>(null);
  return (
    <div className="statusSelect">
      <button ref={btnRef} type="button" className={`pill st-${status} pillBtn`} aria-haspopup="listbox" aria-expanded={open} aria-label={label} onClick={() => setOpen(!open)}>
        <span className="dot" aria-hidden="true" />{STAGE_LABEL[status]}<Icon d={icons.chevD} size={12} />
      </button>
      <PortalMenu anchorRef={btnRef} open={open} onClose={() => setOpen(false)} align="right" role="listbox" label={label}>
        {STATUSES.map((s) => (
          <button key={s} type="button" role="option" aria-selected={s === status} className="menuItem"
            onClick={() => { setOpen(false); if (s !== status) onChange(s); }}>
            <span className={`dot st-${s}`} aria-hidden="true" />{STAGE_LABEL[s]}
            {s === status && <span className="menuCheck"><Icon d={icons.check} size={13} /></span>}
          </button>
        ))}
      </PortalMenu>
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body: string; action?: ReactNode }) {
  return (
    <div className="emptyState">
      <div className="emptyMark" aria-hidden="true"><Icon d={icons.briefcase} size={20} /></div>
      <b>{title}</b><p>{body}</p>{action}
    </div>
  );
}

export function SkeletonCard() {
  return (
    <div className="jobCard skeleton" aria-hidden="true">
      <div className="skRow"><span className="sk skAvatar" /><span className="sk skLine w60" /></div>
      <span className="sk skLine w40" />
      <span className="sk skLine w80" /><span className="sk skPill" />
    </div>
  );
}
export function SkeletonBoard() {
  return (
    <div className="kanban" aria-label="Loading pipeline" aria-busy="true">
      {STATUSES.slice(0, 6).map((s) => (
        <div className="column" key={s}>
          <header><span className={`dot st-${s}`} /><b>{STAGE_LABEL[s]}</b></header>
          <div className="columnBody"><SkeletonCard />{s === "applied" && <SkeletonCard />}</div>
        </div>
      ))}
    </div>
  );
}

export interface Toast { id: number; text: string; tone: "ok" | "error"; undo?: () => void }
export function Toasts({ toasts, dismiss }: { toasts: Toast[]; dismiss: (id: number) => void }) {
  return (
    <div className="toasts" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className={`toast ${t.tone}`} role={t.tone === "error" ? "alert" : "status"}>
          <span>{t.text}</span>
          {t.undo && <button type="button" className="toastUndo" onClick={() => { t.undo?.(); dismiss(t.id); }}>Undo</button>}
          <button type="button" className="toastX" aria-label="Dismiss" onClick={() => dismiss(t.id)}><Icon d={icons.x} size={13} /></button>
        </div>
      ))}
    </div>
  );
}

export function ConfirmDialog({ title, body, confirmLabel, onCancel, onConfirm }: {
  title: string; body: string; confirmLabel: string; onCancel: () => void; onConfirm: () => void;
}) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.querySelector<HTMLButtonElement>("[data-cancel]")?.focus();
    const esc = (e: KeyboardEvent) => e.key === "Escape" && onCancel();
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [onCancel]);
  return (
    <div className="scrim center" onClick={onCancel}>
      <div className="confirmBox" role="alertdialog" aria-modal="true" aria-label={title} ref={ref} onClick={(e) => e.stopPropagation()}>
        <h2>{title}</h2><p>{body}</p>
        <div className="drawerActions">
          <button type="button" data-cancel className="btn quiet" onClick={onCancel}>Cancel</button>
          <button type="button" className="btn dangerSolid" onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}

export function DeadlineBadge({ iso }: { iso: string }) {
  const info = deadlineInfo(iso);
  if (!info) return null;
  return <span className={`deadlineBadge ${info.tone}`}><Icon d={icons.clock} size={11} />{info.label}</span>;
}

export function Spinner() { return <span className="spinner" aria-hidden="true" />; }
