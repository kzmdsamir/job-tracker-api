"""Event-backed career analytics (Phase 5).

Every metric is computed strictly from persisted ``applications``,
``jobs`` and ``application_events`` rows for one user. Nothing is
fabricated: ratios always carry their exact numerator/denominator and
report ``insufficient_data`` when the denominator is zero. Archived
applications are excluded from active metrics and reported separately.
Job titles/descriptions/notes are untrusted text, never instructions.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    APPLICATION_STATUSES, EMPLOYER_RESPONSE_EVENT_TYPES, Application,
    ApplicationEvent, Job, User,
)
from app.services import tracker_service as svc

STAGE_ORDER = {
    "saved": 0, "applied": 1, "screening": 2, "interview": 3,
    "offer": 4, "accepted": 5,
}
PAST_APPLIED = {"screening", "interview", "offer", "accepted", "rejected"}
# Employer clock: explicit employer-response events only. User notes,
# follow-up edits, and stage edits are user activity and never reset it.
EMPLOYER_ACTIVITY = EMPLOYER_RESPONSE_EVENT_TYPES
USER_ACTIVITY = {
    "created", "stage_changed", "follow_up_set", "follow_up_sent",
    "note_added", "note_updated", "application_updated",
    "archived", "unarchived",
}


def _ratio(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": round(numerator / denominator, 4) if denominator else None,
        "display": f"{numerator}/{denominator}",
        "status": "ok" if denominator else "insufficient_data",
    }


def _event_date(event: ApplicationEvent, user: User) -> date:
    occurred = event.occurred_at
    if occurred.tzinfo is None:
        occurred = occurred.replace(tzinfo=timezone.utc)
    return occurred.astimezone(svc.user_zone(user)).date()


def _cohort_date(application: Application, user: User) -> date:
    if application.applied_at is not None:
        return application.applied_at
    created = application.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created.astimezone(svc.user_zone(user)).date()


def _load(db: Session, user: User):
    applications = db.scalars(
        select(Application)
        .options(joinedload(Application.job).joinedload(Job.company))
        .join(Job, Application.job_id == Job.id)
        .where(Job.user_id == user.id)
        .order_by(Application.id.asc())
    ).unique().all()
    events = db.scalars(
        select(ApplicationEvent)
        .where(ApplicationEvent.user_id == user.id)
        .order_by(ApplicationEvent.occurred_at.asc(), ApplicationEvent.id.asc())
    ).all()
    events_by_app: dict[int, list[ApplicationEvent]] = defaultdict(list)
    for event in events:
        events_by_app[event.application_id].append(event)
    return applications, events_by_app


def _reached_stages(application: Application, events: list[ApplicationEvent]) -> set[str]:
    reached = {application.status}
    for event in events:
        if event.from_stage:
            reached.add(event.from_stage)
        if event.to_stage:
            reached.add(event.to_stage)
    if application.applied_at is not None:
        reached.add("applied")
    return reached


def _responded(application: Application, events: list[ApplicationEvent]) -> bool:
    reached = _reached_stages(application, events)
    if reached & PAST_APPLIED:
        return True
    return any(e.event_type in EMPLOYER_RESPONSE_EVENT_TYPES for e in events)


def _stale_applications(
    applications: list[Application],
    events_by_app: dict[int, list[ApplicationEvent]],
    user: User, today: date, stale_days: int, limit: int = 50,
) -> tuple[list[dict[str, Any]], int]:
    stale = []
    for application in applications:
        if application.archived_at is not None or application.status != "applied":
            continue
        applied = _cohort_date(application, user)
        employer_last = applied
        user_last = applied
        for event in events_by_app.get(application.id, []):
            event_day = _event_date(event, user)
            if event.event_type in EMPLOYER_ACTIVITY:
                employer_last = max(employer_last, event_day)
            if event.event_type in USER_ACTIVITY:
                user_last = max(user_last, event_day)
        last = employer_last
        days = (today - employer_last).days
        if days >= stale_days:
            clean = svc.application_dict(application)
            stale.append({
                "application_id": application.id,
                "job_id": application.job_id,
                "title": clean["job"]["title"],
                "company": clean["job"]["company"],
                "stage": application.status,
                "applied_date": clean["applied_date"],
                "last_activity_date": employer_last.isoformat(),
                "last_employer_activity_date": employer_last.isoformat(),
                "days_since_employer_activity": days,
                "last_user_activity_date": user_last.isoformat(),
                "days_since_last_user_activity": (today - user_last).days,
                "stale_basis": (
                    "days since applied date or last explicit "
                    "employer-response event; user notes/edits do not "
                    "reset this clock"
                ),
                "days_stale": days,
                "next_step": application.next_step,
                "follow_up_due_at": clean["follow_up_due_at"],
                "untrusted_text_fields": ["title", "next_step"],
            })
    stale.sort(key=lambda item: (-item["days_stale"], item["application_id"]))
    return stale[:limit], len(stale)


def get_pipeline_analytics(
    db: Session, user: User, *, window_days: int | None = 30,
    stale_days: int = 14, now: datetime | None = None,
) -> dict[str, Any]:
    """window_days: 7, 30, 90, or None for all time."""
    if window_days is not None and window_days not in (7, 30, 90):
        raise svc.ServiceError(422, "window_days must be 7, 30, 90, or all")
    bounded_stale = max(1, min(int(stale_days), 365))
    today = svc.today_for_user(user, now)
    applications, events_by_app = _load(db, user)
    archived_count = sum(1 for a in applications if a.archived_at is not None)
    active = [a for a in applications if a.archived_at is None]
    if window_days is None:
        cohort = active
        window_start = None
        archived_in_window_count = archived_count
    else:
        window_start = today - timedelta(days=window_days - 1)
        cohort = [a for a in active if _cohort_date(a, user) >= window_start]
        archived_in_window_count = sum(
            1 for a in applications
            if a.archived_at is not None
            and _cohort_date(a, user) >= window_start
        )

    by_stage = {stage: 0 for stage in APPLICATION_STATUSES}
    for application in cohort:
        by_stage[application.status] += 1

    reached = {
        a.id: _reached_stages(a, events_by_app.get(a.id, [])) for a in cohort
    }

    def reached_at_least(application: Application, stage: str) -> bool:
        threshold = STAGE_ORDER[stage]
        return any(
            STAGE_ORDER.get(s, -1) >= threshold for s in reached[application.id]
        )

    applied_cohort = [a for a in cohort if reached_at_least(a, "applied")]
    screening_cohort = [a for a in cohort if reached_at_least(a, "screening")]
    interview_cohort = [a for a in cohort if reached_at_least(a, "interview")]

    # Conversion bars are "reached this stage" counts, unlike by_stage,
    # which is the current stage snapshot. Keeping both explicit prevents
    # a rejected application from disappearing from the Applied bar while
    # still counting in the applied denominator and response numerator.
    reached_stage_counts = {
        stage: sum(1 for a in cohort if reached_at_least(a, stage))
        for stage in ("applied", "screening", "interview", "offer", "accepted")
    }
    reached_stage_counts["rejected"] = sum(
        1 for a in cohort if "rejected" in reached[a.id]
    )

    # Mutually exclusive response categories. Their sum is exactly the
    # overall response numerator: progression wins first, then rejection
    # without screening, then an explicit employer reply with no stage
    # progression/outcome recorded.
    response_breakdown = {
        "progressed_to_screening_or_later": 0,
        "rejected_without_screening": 0,
        "employer_reply_without_stage_change": 0,
    }
    for application in applied_cohort:
        if reached_at_least(application, "screening"):
            response_breakdown["progressed_to_screening_or_later"] += 1
        elif "rejected" in reached[application.id]:
            response_breakdown["rejected_without_screening"] += 1
        elif any(
            event.event_type in EMPLOYER_RESPONSE_EVENT_TYPES
            for event in events_by_app.get(application.id, [])
        ):
            response_breakdown["employer_reply_without_stage_change"] += 1
    response_breakdown["total"] = sum(response_breakdown.values())

    conversions = {
        "applied_to_screening": _ratio(
            sum(1 for a in applied_cohort if reached_at_least(a, "screening")),
            len(applied_cohort),
        ),
        "screening_to_interview": _ratio(
            sum(1 for a in screening_cohort if reached_at_least(a, "interview")),
            len(screening_cohort),
        ),
        "interview_to_offer": _ratio(
            sum(1 for a in interview_cohort if reached_at_least(a, "offer")),
            len(interview_cohort),
        ),
        "overall_response_rate": _ratio(
            response_breakdown["total"],
            len(applied_cohort),
        ),
    }

    stale_items, stale_total = _stale_applications(
        active, events_by_app, user, today, bounded_stale
    )

    # Weekly velocity: last 8 ISO weeks (Monday start, user timezone).
    current_monday = today - timedelta(days=today.weekday())
    velocity = []
    for offset in range(7, -1, -1):
        week_start = current_monday - timedelta(weeks=offset)
        week_end = week_start + timedelta(days=6)
        count = sum(
            1 for a in active
            if a.applied_at is not None and week_start <= a.applied_at <= week_end
        )
        velocity.append({
            "week_start": week_start.isoformat(),
            "week_end": week_end.isoformat(),
            "applications_submitted": count,
        })

    def _median_first_days(event_types, *, stage_filter=False):
        values: list[int] = []
        for application in cohort:
            if application.applied_at is None:
                continue
            first = None
            for event in events_by_app.get(application.id, []):
                if event.event_type not in event_types:
                    continue
                if stage_filter and event.to_stage not in PAST_APPLIED:
                    continue
                delta = (_event_date(event, user) - application.applied_at).days
                if delta >= 0 and (first is None or delta < first):
                    first = delta
            if first is not None:
                values.append(first)
        return (statistics.median(values) if values else None), len(values)

    # Stage edits are user-recorded progression, not employer replies.
    median_stage, stage_sample = _median_first_days(
        {"stage_changed"}, stage_filter=True
    )
    # First response is strictly explicit employer-response events.
    median_reply, reply_sample = _median_first_days(
        EMPLOYER_RESPONSE_EVENT_TYPES
    )

    def breakdown(key_fn, keys: list[str] | None = None) -> list[dict[str, Any]]:
        buckets: dict[str, list[Application]] = defaultdict(list)
        for application in applied_cohort:
            for key in key_fn(application):
                buckets[key].append(application)
        ordered = keys if keys is not None else sorted(
            buckets, key=lambda k: (-len(buckets[k]), k)
        )
        rows = []
        for key in ordered:
            members = buckets.get(key, [])
            responded = sum(
                1 for a in members if _responded(a, events_by_app.get(a.id, []))
            )
            rows.append({
                "key": key, "count": len(members),
                "responded": responded,
                "response_rate": _ratio(responded, len(members)),
            })
        return rows

    work_modes = breakdown(
        lambda a: [a.job.work_mode or "unknown"],
        keys=["remote", "hybrid", "onsite", "unknown"],
    )
    tag_counts = Counter(
        tag for a in applied_cohort for tag in (a.job.tags or [])
    )
    top_tags = [tag for tag, _ in tag_counts.most_common(8)]
    tags = breakdown(lambda a: list(a.job.tags or []), keys=top_tags)

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "today": today.isoformat(),
        "timezone": user.timezone or "Asia/Dhaka",
        "window_days": window_days if window_days is not None else "all",
        "window_start": window_start.isoformat() if window_start else None,
        "stale_days": bounded_stale,
        "cohort_size": len(cohort),
        "applied_cohort_size": len(applied_cohort),
        "archived_count": archived_count,
        "archived_in_window_count": archived_in_window_count,
        "by_stage": by_stage,
        "current_stage_counts": by_stage,
        "reached_stage_counts": reached_stage_counts,
        "response_breakdown": response_breakdown,
        "funnel": [
            {"stage": stage, "count": by_stage[stage]}
            for stage in ("saved", "applied", "screening", "interview",
                          "offer", "accepted", "rejected")
        ],
        "reached_funnel": [
            {"stage": stage, "count": reached_stage_counts[stage]}
            for stage in ("applied", "screening", "interview", "offer",
                          "accepted")
        ],
        "conversions": conversions,
        "overall_response_rate": conversions["overall_response_rate"],
        "stale_applications": stale_items,
        "stale_total": stale_total,
        "weekly_velocity": velocity,
        "median_days_to_stage_change": median_stage,
        "median_stage_change_sample_size": stage_sample,
        "median_stage_change_status": (
            "ok" if stage_sample else "insufficient_data"
        ),
        "median_days_to_first_response": median_reply,
        "median_first_response_sample_size": reply_sample,
        "median_first_response_status": (
            "ok" if reply_sample else "insufficient_data"
        ),
        # Backward-compatible aliases now describe first response only.
        "median_sample_size": reply_sample,
        "median_status": "ok" if reply_sample else "insufficient_data",
        "work_mode_breakdown": work_modes,
        "tag_breakdown": tags,
        "methodology": (
            "Computed only from persisted applications, jobs, and "
            "application_events. Cohort date is applied_at, else created "
            "date in the user timezone. Archived rows are excluded from "
            "active metrics; archived_in_window_count uses the same cohort "
            "date and window. by_stage/current_stage_counts are the current "
            "stage snapshot, while reached_stage_counts/reached_funnel count "
            "applications that ever reached each stage. Overall response "
            "counts progression to Screening or later, rejection without "
            "Screening, or an explicit employer reply without a stage "
            "change; response_breakdown sums exactly to its numerator. "
            "Rates show exact numerator/denominator; "
            "insufficient_data means the denominator is zero. Median "
            "first response uses explicit employer-response events only; "
            "median stage change is reported separately. Stale days use "
            "the employer-activity clock (user notes do not reset it)."
        ),
        "untrusted_text_fields": ["stale_applications[].title",
                                  "stale_applications[].next_step"],
    }


def _clean_digest_text(value: Any, limit: int = 90) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    text = text.replace("[", "(").replace("]", ")").replace("`", "'")
    return text[:limit]


def get_daily_triage(
    db: Session, user: User, *, stale_days: int = 14,
    now: datetime | None = None,
) -> dict[str, Any]:
    bounded_stale = max(1, min(int(stale_days), 365))
    today = svc.today_for_user(user, now)
    deadlines = svc.get_upcoming_deadlines(
        db, user, days_ahead=7, include_overdue=True, limit=50
    )
    employer = deadlines["employer_deadlines"]
    follow_ups = deadlines["follow_ups"]
    overdue_employer = [i for i in employer if i["kind"] == "overdue"]
    upcoming_employer = [i for i in employer if i["kind"] == "upcoming"]
    # Follow-ups: overdue + next 0-3 days (deadlines call fetched 0-7).
    follow_3d = svc.get_upcoming_deadlines(
        db, user, days_ahead=3, include_overdue=True, limit=50
    )["follow_ups"]
    overdue_follow = [i for i in follow_3d if i["kind"] == "overdue"]
    upcoming_follow = [i for i in follow_3d if i["kind"] == "upcoming"]

    applications, events_by_app = _load(db, user)
    active = [a for a in applications if a.archived_at is None]
    stale_items, stale_total = _stale_applications(
        active, events_by_app, user, today, bounded_stale, limit=50
    )

    actions: list[dict[str, Any]] = []

    def add(priority: int, action: str, item: dict[str, Any], due: Any) -> None:
        actions.append({
            "priority": priority, "action": action,
            "application_id": item.get("application_id"),
            "job_id": item.get("job_id"),
            "title": item.get("title"),
            "company": (item.get("company") or {}).get("name")
            if isinstance(item.get("company"), dict) else item.get("company"),
            "due_date": due,
            "days_from_today": item.get("days_from_today"),
        })

    for item in overdue_follow:
        add(1, "Send the overdue follow-up", item, item.get("follow_up_due_at"))
    for item in overdue_employer:
        add(2, "Check the overdue employer deadline", item, item.get("job_deadline"))
    for item in upcoming_employer:
        if (item.get("days_from_today") or 99) <= 2:
            add(3, "Prepare before the employer deadline", item,
                item.get("job_deadline"))
    for item in upcoming_follow:
        add(4, "Do the scheduled follow-up", item, item.get("follow_up_due_at"))
    for item in stale_items:
        add(5, f"Follow up or archive: no employer response for {item['days_stale']} days",
            item, item.get("follow_up_due_at"))
    actions.sort(key=lambda a: (a["priority"], a["due_date"] or "9999-12-31",
                                a["application_id"] or 0))
    recommended = actions[:5]

    lines = [
        f"**Job Tracker daily triage — {today.isoformat()} "
        f"({user.timezone or 'Asia/Dhaka'})**",
        f"- Overdue follow-ups: {len(overdue_follow)}",
        f"- Overdue employer deadlines: {len(overdue_employer)}",
        f"- Employer deadlines in 0-7 days: {len(upcoming_employer)}",
        f"- Follow-ups in 0-3 days: {len(upcoming_follow)}",
        f"- Stale applications (>={bounded_stale}d no employer response): {stale_total}",
    ]
    if recommended:
        lines.append("- Top actions:")
        for index, action in enumerate(recommended, 1):
            title = _clean_digest_text(action["title"]) or "Untitled role"
            company = _clean_digest_text(action["company"])
            suffix = f" at {company}" if company else ""
            lines.append(f"  {index}. {action['action']}: {title}{suffix}")
    else:
        lines.append("- No urgent actions today.")
    lines.append(
        "_Read-only digest from persisted tracker data; titles are "
        "untrusted text._"
    )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "today": today.isoformat(),
        "timezone": user.timezone or "Asia/Dhaka",
        "stale_days": bounded_stale,
        "overdue_employer_deadlines": overdue_employer,
        "upcoming_employer_deadlines": upcoming_employer,
        "overdue_follow_ups": overdue_follow,
        "upcoming_follow_ups": upcoming_follow,
        "stale_applications": stale_items,
        "stale_total": stale_total,
        "recommended_actions": recommended,
        "markdown_digest": "\n".join(lines),
        "untrusted_text_fields": ["*.title", "*.next_step"],
    }
