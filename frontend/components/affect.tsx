"use client";
/*
 * Selective affectUI integration (issue #28) — free components only,
 * inspected live in the affectUI registry (2026-12-29/30):
 *   Card (Clean)  /r/card-clean.json    pad 16, gap 12, 13px/20px text,
 *                 hairline border + soft shadow, radius 10, header
 *                 icon + title + muted description + action, footer
 *                 min-h 28 with a 1px separator and NO gray tray.
 *   Badge         /r/badge.json         soft-tint tones (neutral, info,
 *                 success, warning, danger, purple), small height,
 *                 optional dot / live pulse / count.
 *   Avatar        /r/avatar.json        square shape radius 30%, soft-hue
 *                 initials across 8 hues, sizes 20/24/32/40.
 *   Dropdown Menu /r/dropdown-menu.json look adapted onto the existing
 *                 OverflowMenu in ui.tsx (soft panel, gliding hover,
 *                 danger item, divider, keyboard + typeahead) — the
 *                 portal/Escape behaviour there is kept, not replaced.
 * Adapted to Job Tracker indigo identity via --aui-* tokens in
 * globals.css. No Tailwind, no Pro components, no new dependencies.
 */
import type { ComponentPropsWithRef, CSSProperties, ReactNode } from "react";
import { companyInitials, hashHue } from "../lib/utils";

/* ---------- Card (Clean) ---------- */

export function AuiCard({ className, children, ...rest }: ComponentPropsWithRef<"article">) {
  return (
    <article className={["auiCard", className].filter(Boolean).join(" ")} {...rest}>
      {children}
    </article>
  );
}

export function AuiCardHeader({ icon, title, description, action }: {
  icon?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="auiCardHead">
      {icon}
      <div className="auiCardTitles">
        <h3>{title}</h3>
        {description ? <p>{description}</p> : null}
      </div>
      {action ? <div className="auiCardAction">{action}</div> : null}
    </div>
  );
}

export function AuiCardContent({ className, children, ...rest }: ComponentPropsWithRef<"div">) {
  return (
    <div className={["auiCardBody", className].filter(Boolean).join(" ")} {...rest}>
      {children}
    </div>
  );
}

/* Transparent footer: 1px top separator only, never a filled tray. */
export function AuiCardFooter({ className, children, ...rest }: ComponentPropsWithRef<"div">) {
  return (
    <div className={["auiCardFoot", className].filter(Boolean).join(" ")} {...rest}>
      {children}
    </div>
  );
}

/* ---------- Badge ---------- */

export type AuiBadgeTone = "neutral" | "info" | "success" | "warning" | "danger" | "purple";

export function AuiBadge({ tone = "neutral", dot, live, count, className, title, children }: {
  tone?: AuiBadgeTone;
  dot?: boolean;
  live?: boolean;
  count?: number;
  className?: string;
  title?: string;
  children: ReactNode;
}) {
  return (
    <span
      className={["auiBadge", `tone-${tone}`, className].filter(Boolean).join(" ")}
      title={title}
    >
      {(dot || live) && <span className={`auiBadgeDot${live ? " live" : ""}`} aria-hidden="true" />}
      {count != null && <span className="auiBadgeCount mono">{count}</span>}
      {children}
    </span>
  );
}

/* ---------- Avatar ---------- */

/* 8 soft hues (affectUI avatar palette), picked deterministically by name.
   The hue travels as a CSS variable; globals.css resolves it to a light
   tint + deep ink in light theme and a deep tint + pale ink in dark theme,
   so initials stay readable in both (never white on pastel). */
const AVATAR_HUES = [238, 262, 210, 172, 142, 32, 350, 318];

export function AuiAvatar({ name, shape = "square", size = 32, className }: {
  name: string;
  shape?: "square" | "circle";
  size?: 20 | 24 | 32 | 40 | number;
  className?: string;
}) {
  const hue = AVATAR_HUES[hashHue(name || "?") % AVATAR_HUES.length];
  const style = {
    "--aui-hue": hue,
    width: size,
    height: size,
    fontSize: Math.max(9, Math.round(size * 0.36)),
  } as CSSProperties;
  return (
    <span
      className={["auiAvatar", shape === "circle" ? "isCircle" : "", className].filter(Boolean).join(" ")}
      style={style}
      aria-hidden="true"
    >
      {companyInitials(name)}
    </span>
  );
}
