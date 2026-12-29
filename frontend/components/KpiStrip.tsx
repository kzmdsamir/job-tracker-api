"use client";
import type { Application } from "../lib/api";
import { relDays } from "../lib/utils";

export default function KpiStrip({ applications }: { applications: Application[] }) {
  const active = applications.filter((a) => !["rejected", "accepted"].includes(a.status));
  const dueSoon = active.filter((a) => { if (!a.job?.deadline) return false; const days = relDays(a.job.deadline); return days >= 0 && days <= 7; });
  const overdue = active.filter((a) => a.job?.deadline && relDays(a.job.deadline) < 0).length;
  const interviews = applications.filter((a) => a.status === "interview").length;
  const appliedOrLater = applications.filter((a) => a.status !== "saved").length;
  const responded = applications.filter((a) => ["screening", "interview", "offer", "accepted", "rejected"].includes(a.status)).length;
  const rate = appliedOrLater ? Math.round((responded / appliedOrLater) * 100) : null;
  const cards = [
    { label: "Total active", value: String(active.length), hint: `${applications.length} tracked`, tone: "" },
    { label: "Due soon", value: String(dueSoon.length),
      hint: overdue > 0 ? `${overdue} overdue` : dueSoon.length ? "deadline within 7 days" : "nothing urgent",
      tone: overdue > 0 ? "danger" : dueSoon.length ? "warn" : "" },
    { label: "Interviews", value: String(interviews), hint: interviews ? "in interview stage" : "none scheduled yet", tone: interviews ? "good" : "" },
    { label: "Response rate", value: rate == null ? "—" : `${rate}%`, hint: appliedOrLater ? `${responded} of ${appliedOrLater} responded or reached an outcome` : "apply to start measuring", tone: "" },
  ];
  return (
    <section className="kpiStrip" aria-label="Pipeline summary">
      {cards.map((c) => (
        <div className={`kpi ${c.tone}`} key={c.label}>
          <span className="kpiLabel">{c.label}</span>
          <span className="kpiValue mono">{c.value}</span>
          <span className="kpiHint">{c.hint}</span>
        </div>
      ))}
    </section>
  );
}
