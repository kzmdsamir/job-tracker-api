"use client";
import { useCallback, useEffect, useState } from "react";
import { AnalyticsOverview, api } from "../lib/api";
import { STAGE_LABEL } from "../lib/utils";
import { EmptyState, Spinner, StatusPill } from "./ui";
import type { Status } from "../lib/api";

const FUNNEL_STAGES = ["applied", "screening", "interview", "offer", "accepted"] as const;
const WINDOWS = [
  { value: "7", label: "7d" },
  { value: "30", label: "30d" },
  { value: "90", label: "90d" },
  { value: "all", label: "All" },
] as const;

function pct(rate: number | null): string {
  return rate == null ? "—" : `${Math.round(rate * 100)}%`;
}

export default function AnalyticsView({
  token, onOpenStale,
}: {
  token: string;
  onOpenStale: (title: string) => void;
}) {
  const [windowDays, setWindowDays] = useState<string>("30");
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const overview = await api<AnalyticsOverview>(
        `/analytics/overview?window_days=${windowDays}&stale_days=14`, token,
      );
      setData(overview);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load analytics");
    } finally {
      setLoading(false);
    }
  }, [token, windowDays]);

  useEffect(() => { void load(); }, [load]);

  if (loading && !data) {
    return (
      <div aria-busy="true" aria-label="Loading analytics">
        <section className="kpiStrip analyticsKpis">
          {[0, 1, 2, 3].map((i) => (
            <div className="kpi skeleton" key={i} aria-hidden="true">
              <span className="sk skLine w40" /><span className="sk skLine w60" /><span className="sk skLine w80" />
            </div>
          ))}
        </section>
        <section className="panel analyticsPanel skeleton" aria-hidden="true">
          <span className="sk skLine w40" /><span className="sk skLine w80" /><span className="sk skLine w60" />
        </section>
      </div>
    );
  }
  if (error && !data) {
    return (
      <EmptyState title="Analytics unavailable" body={error}
        action={<button type="button" className="btn quiet" onClick={() => void load()}>Retry</button>} />
    );
  }
  if (!data) return null;

  const response = data.overall_response_rate;
  const activeFunnel = FUNNEL_STAGES.reduce(
    (sum, stage) => sum + (data.by_stage[stage] || 0), 0,
  );
  // Conversion bars count applications that ever reached a stage. The
  // fallback keeps the preview honest against an older backend: Applied
  // is the applied cohort and later bars are conversion numerators.
  const reachedCounts: Record<string, number> = data.reached_stage_counts || {
    applied: data.applied_cohort_size,
    screening: data.conversions.applied_to_screening?.numerator || 0,
    interview: data.conversions.screening_to_interview?.numerator || 0,
    offer: data.conversions.interview_to_offer?.numerator || 0,
    accepted: data.by_stage.accepted || 0,
  };
  const maxFunnel = Math.max(1, ...FUNNEL_STAGES.map((s) => reachedCounts[s] || 0));
  const archivedExcluded = data.archived_in_window_count ?? data.archived_count;
  const breakdown = data.response_breakdown;
  const maxVelocity = Math.max(
    1, ...data.weekly_velocity.map((w) => w.applications_submitted),
  );

  const cards = [
    {
      label: "Response rate",
      value: pct(response.rate),
      hint: response.status === "insufficient_data"
        ? "insufficient data yet"
        : `${response.display} responded or reached an outcome`,
      tone: "",
    },
    {
      label: "In funnel now",
      value: String(activeFunnel),
      hint: `${data.cohort_size} in cohort · ${data.by_stage.saved || 0} saved · ${data.by_stage.rejected || 0} rejected · ${archivedExcluded} archived excluded`,
      tone: "",
    },
    {
      label: "Median reply time",
      value: data.median_days_to_first_response == null
        ? "—" : `${data.median_days_to_first_response}d`,
      hint: data.median_status === "insufficient_data"
        ? "insufficient data yet"
        : `from ${data.median_sample_size} first response${data.median_sample_size === 1 ? "" : "s"}`,
      tone: "",
    },
    {
      label: "Stale (>14d)",
      value: String(data.stale_total),
      hint: data.stale_total ? "no employer response — follow up or archive" : "nothing ghosted",
      tone: data.stale_total ? "warn" : "good",
    },
  ];

  return (
    <>
      <div className="pageHead analyticsHead">
        <div><h1>Analytics</h1><p className="sub">Event-backed, from your own pipeline. Exact ratios, no invented metrics.</p></div>
        <div className="toggle analyticsWindow" role="group" aria-label="Analytics window">
          {WINDOWS.map((w) => (
            <button key={w.value} type="button"
              className={windowDays === w.value ? "active" : ""}
              aria-pressed={windowDays === w.value}
              onClick={() => setWindowDays(w.value)}>
              {w.label}
            </button>
          ))}
        </div>
        {loading && <span className="sub"><Spinner /> Updating…</span>}
      </div>

      <section className="kpiStrip analyticsKpis" aria-label="Analytics headline">
        {cards.map((c) => (
          <div className={`kpi ${c.tone}`} key={c.label}>
            <span className="kpiLabel">{c.label}</span>
            <span className="kpiValue mono">{c.value}</span>
            <span className="kpiHint">{c.hint}</span>
          </div>
        ))}
      </section>

      {data.cohort_size === 0 && (
        <EmptyState title="No data in this period" body="No applications fall in the selected window yet. Try a longer period, or mark a job applied to start the funnel." />
      )}
      <section className="panel analyticsPanel">
        <h2>Conversion funnel</h2>
        <p className="sub analyticsFunnelNote">
          Bars show applications that reached each stage. Current snapshot: {data.by_stage.applied || 0} Applied · {data.by_stage.rejected || 0} Rejected.
        </p>
        {FUNNEL_STAGES.map((stage) => {
          const n = reachedCounts[stage] || 0;
          return (
            <div className="funnelRow" key={stage}>
              <span className="funnelLabel">
                <span className={`dot st-${stage}`} />{STAGE_LABEL[stage]}
              </span>
              <span className="funnelBar">
                <span className={`funnelFill st-bg-${stage}`}
                  style={{ width: `${Math.round((n / maxFunnel) * 100)}%` }} />
              </span>
              <span className="mono funnelNum">{n}</span>
            </div>
          );
        })}
        <div className="chipRow" style={{ marginTop: 10 }}>
          {Object.entries(data.conversions).map(([key, ratio]) => (
            <span className="chip" key={key}>
              {key.replaceAll("_", " ")}: <span className="mono">
                {ratio.status === "insufficient_data" ? "insufficient data"
                  : `${pct(ratio.rate)} (${ratio.display})`}
              </span>
            </span>
          ))}
        </div>
        <p className="sub analyticsFunnelNote">
          {breakdown
            ? <>Response {response.display} = {breakdown.progressed_to_screening_or_later} progressed to Screening or later + {breakdown.rejected_without_screening} rejected without Screening + {breakdown.employer_reply_without_stage_change} employer {breakdown.employer_reply_without_stage_change === 1 ? "reply" : "replies"} without a stage change.</>
            : <>Overall response includes progression, rejection, or an explicit employer reply; Applied to Screening counts progression only.</>}
        </p>
      </section>

      <section className="panel analyticsPanel">
        <h2>Applications per week</h2>
        <div className="velocityBars" aria-label="Weekly application velocity">
          {data.weekly_velocity.map((week) => (
            <div className="velocityCol" key={week.week_start}
              title={`${week.week_start}: ${week.applications_submitted}`}>
              <span className="mono velocityNum">{week.applications_submitted}</span>
              <span className="velocityBar"
                style={{ height: `${Math.max(4, Math.round((week.applications_submitted / maxVelocity) * 64))}px` }} />
              <span className="velocityLabel mono">{week.week_start.slice(5)}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="panel analyticsPanel">
        <h2>Work mode</h2>
        {data.work_mode_breakdown.filter((row) => row.count > 0).length === 0
          ? <p className="sub">No applied applications in this window yet.</p>
          : data.work_mode_breakdown.filter((row) => row.count > 0).map((row) => (
            <div className="listRow flat" key={row.key}>
              <div className="listMain"><b style={{ textTransform: "capitalize" }}>{row.key}</b></div>
              <span className="chip mono">{row.count} applied</span>
              <span className="chip mono">
                response {row.response_rate.status === "insufficient_data"
                  ? "—" : `${pct(row.response_rate.rate)} (${row.response_rate.display})`}
              </span>
            </div>
          ))}
        {data.tag_breakdown.length > 0 && (
          <div className="chipRow" style={{ marginTop: 10 }}>
            {data.tag_breakdown.map((row) => (
              <span className="chip" key={row.key}>
                #{row.key} <span className="mono">{row.count}</span>
              </span>
            ))}
          </div>
        )}
      </section>

      <section className="panel analyticsPanel">
        <h2>Stale / ghosted</h2>
        {data.stale_applications.length === 0
          ? <p className="sub">Nothing stale. Every applied application has moved recently.</p>
          : data.stale_applications.map((item) => (
            <button type="button" className="listRow flat staleRow" key={item.application_id}
              onClick={() => onOpenStale(item.title)}>
              <div className="listMain">
                <b>{item.title}</b>
                <small>{item.company?.name || "No company"} · last movement {item.last_activity_date}</small>
              </div>
              <span className="chip mono">{item.days_stale}d stale</span>
              <StatusPill status={item.stage as Status} />
            </button>
          ))}
      </section>

      <p className="sub">{data.methodology}</p>
    </>
  );
}
