"use client";
/*
 * Selective affectUI integration (free MIT "card-clean" pattern,
 * https://www.affectui.com/r/card-clean.json — inspected 2026-12-29).
 * Adapted to Job Tracker tokens: single elevated surface, hairline border,
 * transparent footer with a 1px separator (never the gray tray footer).
 * No Tailwind, no Pro components, no extra dependencies.
 */
import type { ComponentPropsWithRef, ReactNode } from "react";

export function AuiCard({ className, children, ...rest }: ComponentPropsWithRef<"div">) {
  return <div className={["auiCard", className].filter(Boolean).join(" ")} {...rest}>{children}</div>;
}

export function AuiCardHeader({ icon, title, description, action }: {
  icon?: ReactNode; title: ReactNode; description?: ReactNode; action?: ReactNode;
}) {
  return (
    <div className="auiCardHead">
      {icon}
      <div className="auiCardTitles"><b>{title}</b>{description ? <small>{description}</small> : null}</div>
      {action ? <div className="auiCardAction">{action}</div> : null}
    </div>
  );
}

export function AuiCardContent({ className, children, ...rest }: ComponentPropsWithRef<"div">) {
  return <div className={["auiCardBody", className].filter(Boolean).join(" ")} {...rest}>{children}</div>;
}

export function AuiCardFooter({ className, children, ...rest }: ComponentPropsWithRef<"div">) {
  return <div className={["auiCardFoot", className].filter(Boolean).join(" ")} {...rest}>{children}</div>;
}

export function AuiBadge({ className, children }: { className?: string; children: ReactNode }) {
  return <span className={["auiBadge", className].filter(Boolean).join(" ")}>{children}</span>;
}
