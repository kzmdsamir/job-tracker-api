"""Shared Job Tracker business logic (Phase 4).

REST route handlers and the remote ``/mcp`` tools are thin wrappers around
these exact transactional functions. The local stdio MCP keeps calling the
REST API, so all three surfaces share one implementation and one set of
ownership/scope/audit rules. No function here reads a global/current user:
the authenticated principal is always passed in explicitly per request.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models import (
    APPLICATION_STATUSES,
    Application,
    ApplicationEvent,
    AuditLog,
    Company,
    IdempotencyKey,
    Job,
    Note,
    User,
)
from app.schemas import (
    ApplicationIn, ApplicationPatch, ApplicationStatus, CompanyIn,
    CompanyPatch, JobIn, JobPatch, QuickAddIn,
)


class ServiceError(Exception):
    """Domain error carrying an HTTP-style status for thin wrappers."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass
class Actor:
    """Authenticated principal for one request. Never stored globally."""

    user: User
    actor_type: str = "web_jwt"  # web_jwt | mcp_pat | mcp_oauth
    scopes: list[str] = field(default_factory=lambda: ["tracker:read", "tracker:write"])
    token_id: int | None = None
    token_label: str | None = None
    oauth_client_id: str | None = None
    oauth_token_id: int | None = None

    @classmethod
    def from_auth_context(cls, context: Any) -> "Actor":
        auth_type = getattr(context, "auth_type", "jwt")
        actor_type = {
            "jwt": "web_jwt",
            "pat": "mcp_pat",
            "oauth": "mcp_oauth",
        }.get(auth_type, "web_jwt")
        return cls(
            user=context.user,
            actor_type=actor_type,
            scopes=list(getattr(context, "scopes", []) or []),
            token_id=getattr(context, "token_id", None),
            token_label=getattr(context, "token_label", None),
            oauth_client_id=getattr(context, "oauth_client_id", None),
            oauth_token_id=getattr(context, "oauth_token_id", None),
        )


def _require_write(actor: Actor) -> None:
    if "tracker:write" not in actor.scopes:
        raise ServiceError(403, "Missing required scope: tracker:write")


def user_zone(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "Asia/Dhaka")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Asia/Dhaka")


def today_for_user(user: User, now: datetime | None = None) -> date:
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(user_zone(user)).date()


def _normalize(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").strip().lower()).strip()


def _tag_filter(db: Session, tag: str):
    normalized = tag.strip().lower()
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        return Job.tags.contains([normalized])
    return cast(Job.tags, String).ilike(f'%"{normalized}"%')


def record_event(db, user, application_id, event_type, summary, from_stage=None, to_stage=None):
    event = ApplicationEvent(
        user_id=user.id, application_id=application_id, event_type=event_type,
        from_stage=from_stage, to_stage=to_stage, summary=summary[:1000],
    )
    db.add(event)
    return event


def record_audit(db, actor: Actor, action, resource_type, resource_id=None, outcome="success"):
    audit = AuditLog(
        user_id=actor.user.id,
        actor_type=actor.actor_type,
        token_id=actor.token_id if actor.actor_type == "mcp_pat" else None,
        token_label=actor.token_label,
        oauth_client_id=actor.oauth_client_id if actor.actor_type == "mcp_oauth" else None,
        oauth_token_id=actor.oauth_token_id if actor.actor_type == "mcp_oauth" else None,
        action=action, resource_type=resource_type,
        resource_id=None if resource_id is None else str(resource_id),
        outcome=outcome,
    )
    db.add(audit)
    return audit


def record_rejected_write(db: Session, actor: Actor, action: str) -> None:
    """Audit a scope-rejected write attempt (committed on its own)."""
    record_audit(db, actor, action, "application", None, outcome="rejected")
    db.commit()


_ERROR_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden",
    404: "not_found", 409: "conflict", 413: "payload_too_large",
    422: "validation_error", 429: "rate_limited", 503: "unavailable",
}


def error_envelope(status_code: int, detail: str) -> dict[str, Any]:
    """One structured error shape for local stdio and remote /mcp."""
    return {"error": {
        "code": _ERROR_CODES.get(status_code, "error"),
        "message": detail,
        "status": status_code,
    }}


def error_text(status_code: int, detail: str) -> str:
    return json.dumps(error_envelope(status_code, detail), ensure_ascii=False)


# ------------------------------------------------------------------ lookups
def get_company(db: Session, company_id: int, user: User) -> Company:
    company = db.scalar(
        select(Company).where(Company.id == company_id, Company.user_id == user.id)
    )
    if company is None:
        raise ServiceError(404, "Company not found")
    return company


def own_job(db: Session, job_id: int, user: User) -> Job:
    job = db.scalar(
        select(Job).options(joinedload(Job.company))
        .where(Job.id == job_id, Job.user_id == user.id)
    )
    if job is None:
        raise ServiceError(404, "Job not found")
    return job


def own_application(db: Session, application_id: int, user: User) -> Application:
    application = db.scalar(
        select(Application)
        .options(joinedload(Application.job).joinedload(Job.company))
        .join(Job, Application.job_id == Job.id)
        .where(Application.id == application_id, Job.user_id == user.id)
    )
    if application is None:
        raise ServiceError(404, "Application not found")
    return application


# -------------------------------------------------------------- serializers
def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def company_dict(company: Company | None) -> dict[str, Any] | None:
    if company is None:
        return None
    return {
        "id": company.id, "name": company.name,
        "location": company.location, "website": company.website,
    }


def job_dict(job: Job, *, include_description: bool = False) -> dict[str, Any]:
    data = {
        "id": job.id, "title": job.title, "company": company_dict(job.company),
        "location": job.location, "work_mode": job.work_mode,
        "tags": list(job.tags or []), "industry": job.industry,
        "job_function": job.job_function, "salary_min": job.salary_min,
        "salary_max": job.salary_max, "currency": job.currency,
        "source_url": job.source_url, "job_deadline": _iso(job.deadline),
    }
    if include_description:
        data["description"] = job.description
    return data


def application_dict(application: Application, *, include_description: bool = False) -> dict[str, Any]:
    job = job_dict(application.job, include_description=include_description)
    return {
        "application_id": application.id, "stage": application.status,
        "applied_date": _iso(application.applied_at),
        "follow_up_due_at": _iso(application.follow_up_due_at),
        "next_step": application.next_step,
        "archived_at": _iso(application.archived_at),
        "archive_reason": application.archive_reason,
        "work_mode": job["work_mode"], "industry": job["industry"],
        "job_function": job["job_function"],
        "tags": job["tags"], "currency": job["currency"],
        "job_deadline": job["job_deadline"], "job": job,
        "created_at": _iso(application.created_at),
        "updated_at": _iso(application.updated_at),
    }


# ------------------------------------------------------------------- reads
def get_tracker_identity(db: Session, user: User, actor: Actor | None = None) -> dict[str, Any]:
    return {
        "user_id": user.id, "email": user.email, "full_name": user.full_name,
        "auth_type": actor.actor_type if actor else "web_jwt",
        "scopes": list(actor.scopes) if actor else ["tracker:read", "tracker:write"],
        "timezone": user.timezone or "Asia/Dhaka",
    }


def get_pipeline_summary(db: Session, user: User) -> dict[str, Any]:
    total_jobs = db.scalar(select(func.count()).select_from(Job).where(Job.user_id == user.id))
    total_companies = db.scalar(
        select(func.count()).select_from(Company).where(Company.user_id == user.id)
    )
    rows = db.execute(
        select(Application.status, func.count())
        .join(Job, Application.job_id == Job.id)
        .where(Job.user_id == user.id, Application.archived_at.is_(None))
        .group_by(Application.status)
    ).all()
    archived_count = db.scalar(
        select(func.count()).select_from(Application)
        .join(Job, Application.job_id == Job.id)
        .where(Job.user_id == user.id, Application.archived_at.is_not(None))
    )
    by_status = {s: 0 for s in APPLICATION_STATUSES}
    for status_name, count in rows:
        by_status[status_name] = count
    today = today_for_user(user)
    def _deadline_count(where):
        return db.scalar(
            select(func.count()).select_from(Job)
            .outerjoin(Application, Application.job_id == Job.id)
            .where(
                Job.user_id == user.id, where,
                (Application.id.is_(None)) | (Application.archived_at.is_(None)),
            )
        )

    upcoming = _deadline_count(
        (Job.deadline >= today) & (Job.deadline <= today + timedelta(days=7))
    )
    overdue = _deadline_count(Job.deadline < today)
    follow_soon = db.scalar(
        select(func.count()).select_from(Application)
        .join(Job, Application.job_id == Job.id)
        .where(
            Job.user_id == user.id,
            Application.archived_at.is_(None),
            Application.status.not_in(["rejected", "accepted"]),
            Application.follow_up_due_at >= today,
            Application.follow_up_due_at <= today + timedelta(days=7),
        )
    )
    follow_overdue = db.scalar(
        select(func.count()).select_from(Application)
        .join(Job, Application.job_id == Job.id)
        .where(
            Job.user_id == user.id,
            Application.archived_at.is_(None),
            Application.status.not_in(["rejected", "accepted"]),
            Application.follow_up_due_at < today,
        )
    )
    closed = by_status["rejected"] + by_status["accepted"]
    total_applications = sum(by_status.values())
    return {
        "total_jobs": total_jobs, "total_companies": total_companies,
        "total_applications": total_applications, "by_status": by_status,
        "by_stage": by_status,
        "upcoming_deadlines_7d": upcoming, "overdue_deadlines": overdue,
        "employer_deadlines_due_soon": upcoming,
        "employer_deadlines_overdue": overdue,
        "follow_ups_due_soon": follow_soon, "follow_ups_overdue": follow_overdue,
        "timezone": user.timezone or "Asia/Dhaka",
        "active_applications": total_applications - closed,
        "closed_applications": closed,
        "archived_count": archived_count,
        "total_applications_including_archived": total_applications + archived_count,
    }


def search_applications(
    db: Session, user: User, *,
    query: str | None = None, stage: str | None = None,
    company: str | None = None, work_mode: str | None = None,
    tag: str | None = None, follow_up_from: date | None = None,
    follow_up_to: date | None = None, sort: str | None = None,
    limit: int = 20, offset: int = 0, include_archived: bool = False,
) -> dict[str, Any]:
    """Return {'items': [Application ORM], 'total', 'limit', 'offset'}.

    REST serializes the ORM rows with its response model; MCP uses
    :func:`search_applications_dict`. One query implementation either way.
    """
    if stage is not None and stage not in APPLICATION_STATUSES:
        raise ServiceError(422, f"Invalid stage: {stage}")
    if work_mode is not None and work_mode not in {"remote", "hybrid", "onsite"}:
        raise ServiceError(422, f"Invalid work_mode: {work_mode}")
    bounded_limit = max(1, min(int(limit), 100))
    bounded_offset = max(0, int(offset))
    stmt = (
        select(Application)
        .options(joinedload(Application.job).joinedload(Job.company))
        .join(Job, Application.job_id == Job.id)
        .where(Job.user_id == user.id)
    )
    if not include_archived:
        stmt = stmt.where(Application.archived_at.is_(None))
    if stage is not None:
        stmt = stmt.where(Application.status == stage)
    if query or company:
        stmt = stmt.outerjoin(Company, Job.company_id == Company.id)
    if query:
        like = f"%{query}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Company.name.ilike(like)))
    if company:
        stmt = stmt.where(Company.name.ilike(f"%{company}%"))
    if work_mode is not None:
        stmt = stmt.where(Job.work_mode == work_mode)
    if tag:
        stmt = stmt.where(_tag_filter(db, tag))
    if follow_up_from is not None:
        stmt = stmt.where(Application.follow_up_due_at >= follow_up_from)
    if follow_up_to is not None:
        stmt = stmt.where(Application.follow_up_due_at <= follow_up_to)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    if sort == "follow_up":
        order = (Application.follow_up_due_at.asc(), Application.id.asc())
    elif sort == "deadline":
        order = (Job.deadline.asc(), Application.id.asc())
    else:
        order = (Application.id.desc(),)
    items = db.scalars(stmt.order_by(*order).offset(bounded_offset).limit(bounded_limit)).unique().all()
    return {"items": items, "total": total, "limit": bounded_limit, "offset": bounded_offset}


def search_applications_dict(db: Session, user: User, **filters: Any) -> dict[str, Any]:
    filters["limit"] = max(1, min(int(filters.get("limit", 20)), 50))
    result = search_applications(db, user, **filters)
    items = [application_dict(item) for item in result["items"]]
    return {
        "items": items, "total": result["total"], "limit": result["limit"],
        "offset": result["offset"],
        "has_more": result["offset"] + len(items) < result["total"],
    }


def get_application_details(db: Session, user: User, application_id: int) -> dict[str, Any]:
    application = own_application(db, application_id, user)
    notes = db.scalars(
        select(Note).where(Note.application_id == application_id)
        .order_by(Note.id.desc()).limit(50)
    ).all()
    notes_total = db.scalar(
        select(func.count()).select_from(Note).where(Note.application_id == application_id)
    )
    events = db.scalars(
        select(ApplicationEvent)
        .where(ApplicationEvent.application_id == application_id,
               ApplicationEvent.user_id == user.id)
        .order_by(ApplicationEvent.occurred_at.desc(), ApplicationEvent.id.desc())
        .limit(10)
    ).all()
    events_total = db.scalar(
        select(func.count()).select_from(ApplicationEvent).where(
            ApplicationEvent.application_id == application_id,
            ApplicationEvent.user_id == user.id,
        )
    )
    return {
        **application_dict(application, include_description=True),
        "events": [
            {"id": e.id, "event_type": e.event_type, "from_stage": e.from_stage,
             "to_stage": e.to_stage, "summary": e.summary,
             "occurred_at": _iso(e.occurred_at)}
            for e in events
        ],
        "events_total": events_total,
        "notes": [
            {"id": n.id, "body": (n.body or "")[:2000],
             "created_at": _iso(n.created_at), "untrusted_text": True}
            for n in notes
        ],
        "notes_total": notes_total,
        "notes_truncated": notes_total > len(notes),
        "untrusted_text_fields": ["next_step", "job.description", "notes[].body"],
    }


def get_upcoming_deadlines(
    db: Session, user: User, *, days_ahead: int = 7,
    include_overdue: bool = True, limit: int = 20,
) -> dict[str, Any]:
    bounded_days = max(0, min(int(days_ahead), 90))
    bounded_limit = max(1, min(int(limit), 50))
    today = today_for_user(user)
    end = today + timedelta(days=bounded_days)

    def employer_rows(where):
        stmt = (
            select(Job).options(joinedload(Job.company), joinedload(Job.application))
            .outerjoin(Application, Application.job_id == Job.id)
            .where(
                Job.user_id == user.id, where,
                (Application.id.is_(None)) | (Application.archived_at.is_(None)),
            )
            .order_by(Job.deadline.asc(), Job.id.asc())
        )
        total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
        return db.scalars(stmt.limit(bounded_limit)).unique().all(), total

    def follow_rows(where):
        stmt = (
            select(Application)
            .options(joinedload(Application.job).joinedload(Job.company))
            .join(Job, Application.job_id == Job.id)
            .where(
                Job.user_id == user.id,
                Application.archived_at.is_(None),
                Application.status.not_in(["rejected", "accepted"]),
                where,
            )
            .order_by(Application.follow_up_due_at.asc(), Application.id.asc())
        )
        total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
        return db.scalars(stmt.limit(bounded_limit)).unique().all(), total

    emp_up, emp_up_total = employer_rows(
        (Job.deadline >= today) & (Job.deadline <= end)
    )
    fol_up, fol_up_total = follow_rows(
        (Application.follow_up_due_at >= today) & (Application.follow_up_due_at <= end)
    )
    emp_over, emp_over_total = ([], 0)
    fol_over, fol_over_total = ([], 0)
    if include_overdue:
        emp_over, emp_over_total = employer_rows(Job.deadline < today)
        fol_over, fol_over_total = follow_rows(Application.follow_up_due_at < today)

    def employer_item(job: Job, kind: str) -> dict[str, Any]:
        clean = job_dict(job)
        return {
            "type": "employer_deadline", "kind": kind, "job_id": clean["id"],
            "application_id": job.application.id if job.application else None,
            "title": clean["title"], "company": clean["company"],
            "work_mode": clean["work_mode"], "tags": clean["tags"],
            "currency": clean["currency"], "job_deadline": clean["job_deadline"],
            "days_from_today": (job.deadline - today).days if job.deadline else None,
        }

    def follow_item(app: Application, kind: str) -> dict[str, Any]:
        clean = application_dict(app)
        return {
            "type": "follow_up", "kind": kind,
            "application_id": clean["application_id"], "stage": clean["stage"],
            "title": clean["job"]["title"], "company": clean["job"]["company"],
            "work_mode": clean["work_mode"], "tags": clean["tags"],
            "currency": clean["currency"], "job_deadline": clean["job_deadline"],
            "follow_up_due_at": clean["follow_up_due_at"],
            "next_step": clean["next_step"],
            "days_from_today": (app.follow_up_due_at - today).days if app.follow_up_due_at else None,
        }

    employer_items = [employer_item(j, "overdue") for j in emp_over] + [
        employer_item(j, "upcoming") for j in emp_up
    ]
    follow_items = [follow_item(a, "overdue") for a in fol_over] + [
        follow_item(a, "upcoming") for a in fol_up
    ]
    employer_items = employer_items[:bounded_limit]
    follow_items = follow_items[:bounded_limit]
    employer_total = emp_over_total + emp_up_total
    follow_total = fol_over_total + fol_up_total
    return {
        "today": today.isoformat(), "timezone": user.timezone or "Asia/Dhaka",
        "days_ahead": bounded_days,
        "employer_deadlines": employer_items, "follow_ups": follow_items,
        "employer_deadlines_total": employer_total,
        "follow_ups_total": follow_total,
        "overdue_total": emp_over_total + fol_over_total,
        "upcoming_total": emp_up_total + fol_up_total,
        "limit": bounded_limit,
        "has_more": employer_total > len(employer_items) or follow_total > len(follow_items),
        "follow_up_due_at_persisted": True,
        "note": (
            "Employer deadlines (jobs.deadline) and personal follow-ups "
            "(applications.follow_up_due_at) are separate sections, computed "
            "in the user's stored timezone."
        ),
    }


# ------------------------------------------------------------------ writes
def quick_add_application(
    db: Session, user: User, payload: QuickAddIn | dict[str, Any],
    idempotency_key: str | None, actor: Actor,
) -> dict[str, Any]:
    """Atomically create company/job/application/note/event/audit.

    Returns the response body plus ``_status_code`` for the REST wrapper.
    Possible duplicates are warnings only, never a hard block.
    """
    _require_write(actor)
    data = payload if isinstance(payload, QuickAddIn) else QuickAddIn(**payload)
    key = (idempotency_key or "").strip() or None
    if actor.actor_type in {"mcp_pat", "mcp_oauth"} and not key:
        raise ServiceError(400, "Idempotency-Key header is required for agent writes")
    canonical = json.dumps(data.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    payload_hash = hashlib.sha256(canonical.encode()).hexdigest()
    operation = "quick_add_application"

    def replay(existing: IdempotencyKey) -> dict[str, Any]:
        if existing.payload_hash != payload_hash:
            raise ServiceError(409, "idempotency_key_reused_with_different_payload")
        body = dict(existing.response_body)
        body["idempotent_replay"] = True
        body["_status_code"] = existing.status_code
        return body

    if key:
        existing = db.scalar(select(IdempotencyKey).where(
            IdempotencyKey.user_id == user.id,
            IdempotencyKey.operation == operation,
            IdempotencyKey.key == key,
        ))
        if existing is not None:
            return replay(existing)
    try:
        candidates = db.scalars(
            select(Job).options(joinedload(Job.company), joinedload(Job.application))
            .where(Job.user_id == user.id).order_by(Job.id.desc()).limit(200)
        ).unique().all()
        duplicates = []
        wanted_company = _normalize(data.company_name)
        wanted_title = _normalize(data.role_title)
        for candidate in candidates:
            same_url = bool(
                data.job_url and candidate.source_url
                and data.job_url.strip() == candidate.source_url.strip()
            )
            same_company = bool(
                candidate.company and _normalize(candidate.company.name) == wanted_company
            )
            title = _normalize(candidate.title)
            similar_title = title == wanted_title or (
                bool(title and wanted_title)
                and SequenceMatcher(None, title, wanted_title).ratio() >= 0.82
            )
            if same_url or (same_company and similar_title):
                duplicates.append({
                    "job_id": candidate.id,
                    "application_id": candidate.application.id if candidate.application else None,
                    "title": candidate.title,
                    "company_name": candidate.company.name if candidate.company else None,
                    "source_url": candidate.source_url,
                    "stage": candidate.application.status if candidate.application else None,
                    "match_reason": "same_url" if same_url else "same_company_similar_title",
                })
            if len(duplicates) >= 10:
                break

        companies = db.scalars(
            select(Company).where(Company.user_id == user.id).order_by(Company.id.asc())
        ).all()
        company = next(
            (c for c in companies
             if _normalize(c.name) == wanted_company
             and (not data.location or _normalize(c.location) == _normalize(data.location))),
            None,
        )
        if company is None:
            company = next(
                (c for c in companies if _normalize(c.name) == wanted_company), None
            )
        if company is None:
            company = Company(user_id=user.id, name=data.company_name, location=data.location)
            db.add(company)
            db.flush()
        job = Job(
            user_id=user.id, company_id=company.id, title=data.role_title,
            location=data.location, salary_min=data.salary_min,
            salary_max=data.salary_max, source_url=data.job_url,
            deadline=data.job_deadline,
            work_mode=data.work_mode.value if data.work_mode else None,
            tags=data.tags, currency=data.currency, industry=data.industry,
            job_function=data.job_function, description=data.description,
        )
        db.add(job)
        db.flush()
        applied_date = data.applied_date
        if applied_date is None and data.stage.value in {
            "applied", "screening", "interview", "offer", "accepted"
        }:
            applied_date = today_for_user(user)
        application = Application(
            job_id=job.id, status=data.stage.value, applied_at=applied_date,
            follow_up_due_at=data.follow_up_due_at, next_step=data.next_step,
        )
        db.add(application)
        db.flush()
        note = None
        if data.initial_note:
            note = Note(application_id=application.id, body=data.initial_note)
            db.add(note)
            db.flush()
        record_event(
            db, user, application.id, "created",
            f"Application created at stage {data.stage.value}",
            to_stage=data.stage.value,
        )
        if note is not None:
            record_event(
                db, user, application.id, "note_added", "Note added",
                from_stage=data.stage.value, to_stage=data.stage.value,
            )
        record_audit(db, actor, operation, "application", application.id)
        body = {
            "company_id": company.id, "company_name": company.name,
            "job_id": job.id, "application_id": application.id,
            "note_id": note.id if note else None, "stage": data.stage.value,
            "applied_date": applied_date.isoformat() if applied_date else None,
            "possible_duplicates": duplicates, "idempotent_replay": False,
        }
        if key:
            db.add(IdempotencyKey(
                user_id=user.id, key=key, operation=operation,
                payload_hash=payload_hash, status_code=201, response_body=body,
            ))
        db.commit()
        return {**body, "_status_code": 201}
    except ServiceError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        if key:
            existing = db.scalar(select(IdempotencyKey).where(
                IdempotencyKey.user_id == user.id,
                IdempotencyKey.operation == operation,
                IdempotencyKey.key == key,
            ))
            if existing is not None:
                return replay(existing)
        raise ServiceError(409, "Quick-add conflicted with an existing record")
    except Exception:
        db.rollback()
        raise


def _patch_application(
    db: Session, user: User, application_id: int,
    updates: dict[str, Any], actor: Actor, reason: str | None = None,
) -> Application:
    _require_write(actor)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.scalar(
            select(Application.id).where(Application.id == application_id).with_for_update()
        )
    application = own_application(db, application_id, user)
    from_stage = application.status
    old_follow_up = application.follow_up_due_at
    old_next_step = application.next_step
    entering_applied = updates.get("status") in {ApplicationStatus.applied, "applied"}
    if "status" in updates and isinstance(updates["status"], ApplicationStatus):
        updates["status"] = updates["status"].value
    for key, value in updates.items():
        setattr(application, key, value)
    if entering_applied and application.applied_at is None:
        application.applied_at = today_for_user(user)
    stage_changed = application.status != from_stage
    follow_up_changed = (
        application.follow_up_due_at != old_follow_up
        or application.next_step != old_next_step
    )
    if stage_changed:
        summary = f"Stage changed from {from_stage} to {application.status}"
        if reason:
            summary += f": {reason}"
        record_event(db, user, application.id, "stage_changed", summary,
                     from_stage=from_stage, to_stage=application.status)
    if follow_up_changed:
        record_event(db, user, application.id, "follow_up_set", "Follow-up updated",
                     from_stage=from_stage, to_stage=application.status)
    if not stage_changed and not follow_up_changed and updates:
        record_event(db, user, application.id, "application_updated",
                     "Application updated",
                     from_stage=from_stage, to_stage=application.status)
    action = (
        "move_application_stage" if stage_changed
        else "set_follow_up" if follow_up_changed
        else "update_application"
    )
    record_audit(db, actor, action, "application", application.id)
    db.commit()
    return own_application(db, application_id, user)


def move_application_stage(
    db: Session, user: User, application_id: int, new_stage: str,
    actor: Actor, *, applied_date: date | None = None,
    next_step: str | None = None, reason: str | None = None,
) -> Application:
    if new_stage not in APPLICATION_STATUSES:
        raise ServiceError(422, f"Invalid stage: {new_stage}")
    updates: dict[str, Any] = {"status": new_stage}
    if applied_date is not None:
        updates["applied_at"] = applied_date
    if next_step is not None:
        updates["next_step"] = next_step
    return _patch_application(db, user, application_id, updates, actor, reason=reason)


def patch_application_rest(
    db: Session, user: User, application_id: int,
    data: ApplicationPatch, actor: Actor,
) -> Application:
    """REST PATCH /applications/{id}: same transaction as move/follow-up."""
    updates = data.model_dump(exclude_unset=True)
    reason = updates.pop("reason", None)
    return _patch_application(db, user, application_id, updates, actor, reason=reason)


def set_follow_up(
    db: Session, user: User, application_id: int, next_step: str,
    follow_up_due_at: date | None, actor: Actor,
) -> Application:
    updates: dict[str, Any] = {"next_step": next_step}
    if follow_up_due_at is not None:
        updates["follow_up_due_at"] = follow_up_due_at
    return _patch_application(db, user, application_id, updates, actor)


def update_job_details(
    db: Session, user: User, job_id: int,
    payload: JobPatch | dict[str, Any], actor: Actor,
) -> Job:
    _require_write(actor)
    data = payload if isinstance(payload, JobPatch) else JobPatch(**payload)
    job = own_job(db, job_id, user)
    updates = data.model_dump(exclude_unset=True)
    if updates.get("company_id") is not None:
        get_company(db, updates["company_id"], user)
    if updates.get("work_mode") is not None:
        updates["work_mode"] = updates["work_mode"].value
    if updates.get("tags") is None and "tags" in updates:
        updates["tags"] = []
    for key, value in updates.items():
        setattr(job, key, value)
    if job.currency is None and (job.salary_min is not None or job.salary_max is not None):
        job.currency = "BDT"
    if (
        job.salary_min is not None and job.salary_max is not None
        and job.salary_max < job.salary_min
    ):
        db.rollback()
        raise ServiceError(422, "salary_max must be >= salary_min")
    record_audit(db, actor, "update_job_details", "job", job.id)
    application = db.scalar(
        select(Application).where(Application.job_id == job.id)
    )
    if application is not None and updates:
        record_event(
            db, user, application.id, "application_updated",
            "Job details updated",
            from_stage=application.status, to_stage=application.status,
        )
    db.commit()
    return own_job(db, job_id, user)


def add_application_note(
    db: Session, user: User, application_id: int, content: str, actor: Actor
) -> Note:
    _require_write(actor)
    body = (content or "").strip()
    if not body:
        raise ServiceError(422, "body must not be blank")
    application = own_application(db, application_id, user)
    note = Note(application_id=application_id, body=body)
    db.add(note)
    db.flush()
    record_event(db, user, application_id, "note_added", "Note added",
                 from_stage=application.status, to_stage=application.status)
    record_audit(db, actor, "add_application_note", "note", note.id)
    db.commit()
    db.refresh(note)
    return note


def archive_application(
    db: Session, user: User, application_id: int,
    actor: Actor, reason: str | None = None,
) -> Application:
    """Soft-archive only. Never hard-deletes; reversible via unarchive."""
    _require_write(actor)
    application = own_application(db, application_id, user)
    clean_reason = (reason or "").strip()[:500] or None
    if application.archived_at is None:
        application.archived_at = datetime.now(timezone.utc)
        application.archive_reason = clean_reason
        record_event(
            db, user, application.id, "archived",
            "Application archived" + (f": {clean_reason}" if clean_reason else ""),
            from_stage=application.status, to_stage=application.status,
        )
        record_audit(db, actor, "archive_application", "application", application.id)
        db.commit()
    return own_application(db, application_id, user)


def unarchive_application(
    db: Session, user: User, application_id: int, actor: Actor,
) -> Application:
    _require_write(actor)
    application = own_application(db, application_id, user)
    if application.archived_at is not None:
        application.archived_at = None
        application.archive_reason = None
        record_event(
            db, user, application.id, "unarchived", "Application unarchived",
            from_stage=application.status, to_stage=application.status,
        )
        record_audit(db, actor, "unarchive_application", "application", application.id)
        db.commit()
    return own_application(db, application_id, user)


# ------------------------------------------------- web CRUD (shared layer)
def create_company(db: Session, user: User, data: CompanyIn, actor: Actor) -> Company:
    _require_write(actor)
    company = Company(user_id=user.id, **data.model_dump())
    db.add(company)
    try:
        db.flush()
        record_audit(db, actor, "create_company", "company", company.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ServiceError(409, "Company with same name+location exists")
    db.refresh(company)
    return company


def patch_company(
    db: Session, user: User, company_id: int, data: CompanyPatch, actor: Actor
) -> Company:
    _require_write(actor)
    company = get_company(db, company_id, user)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(company, key, value)
    try:
        record_audit(db, actor, "update_company", "company", company.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ServiceError(409, "Company with same name+location exists")
    db.refresh(company)
    return company


def create_job(db: Session, user: User, data: JobIn, actor: Actor) -> Job:
    _require_write(actor)
    if data.company_id is not None:
        get_company(db, data.company_id, user)
    values = data.model_dump()
    if values.get("work_mode") is not None:
        values["work_mode"] = values["work_mode"].value
    job = Job(user_id=user.id, **values)
    db.add(job)
    db.flush()
    record_audit(db, actor, "create_job", "job", job.id)
    db.commit()
    return own_job(db, job.id, user)


def create_application(
    db: Session, user: User, data: ApplicationIn, actor: Actor
) -> Application:
    _require_write(actor)
    own_job(db, data.job_id, user)
    applied_at = data.applied_at
    if data.status == ApplicationStatus.applied and applied_at is None:
        applied_at = today_for_user(user)
    application = Application(
        job_id=data.job_id, status=data.status.value, applied_at=applied_at,
        follow_up_due_at=data.follow_up_due_at, next_step=data.next_step,
    )
    db.add(application)
    try:
        db.flush()
        record_event(
            db, user, application.id, "created",
            f"Application created at stage {data.status.value}",
            to_stage=data.status.value,
        )
        if data.follow_up_due_at is not None or data.next_step:
            record_event(
                db, user, application.id, "follow_up_set", "Follow-up set",
                from_stage=data.status.value, to_stage=data.status.value,
            )
        record_audit(db, actor, "create_application", "application", application.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ServiceError(409, "Application already exists for this job")
    return own_application(db, application.id, user)


def record_application_event(
    db: Session, user: User, application_id: int, event_type: str,
    actor: Actor, summary: str | None = None,
) -> ApplicationEvent:
    """Record an explicit timeline signal (incl. employer responses)."""
    _require_write(actor)
    from app.models import APPLICATION_EVENT_TYPES

    if event_type not in APPLICATION_EVENT_TYPES:
        raise ServiceError(422, f"Invalid event_type: {event_type}")
    application = own_application(db, application_id, user)
    default_summary = event_type.replace("_", " ").capitalize()
    event = record_event(
        db, user, application.id, event_type, summary or default_summary,
        from_stage=application.status, to_stage=application.status,
    )
    record_audit(db, actor, f"record_event:{event_type}", "application", application.id)
    db.commit()
    db.refresh(event)
    return event


def own_note(db: Session, note_id: int, user: User) -> Note:
    note = db.scalar(
        select(Note)
        .join(Application, Note.application_id == Application.id)
        .join(Job, Application.job_id == Job.id)
        .where(Note.id == note_id, Job.user_id == user.id)
    )
    if note is None:
        raise ServiceError(404, "Note not found")
    return note


def patch_note(
    db: Session, user: User, note_id: int, body: str, actor: Actor
) -> Note:
    _require_write(actor)
    note = own_note(db, note_id, user)
    note.body = body
    application = own_application(db, note.application_id, user)
    record_event(
        db, user, application.id, "note_updated", "Note updated",
        from_stage=application.status, to_stage=application.status,
    )
    record_audit(db, actor, "update_note", "note", note.id)
    db.commit()
    db.refresh(note)
    return note


def _require_jwt_delete(actor: Actor) -> None:
    if actor.actor_type != "web_jwt":
        raise ServiceError(
            403,
            "Personal access tokens cannot hard-delete records; "
            "use a login session or soft-archive instead",
        )


def delete_company(db: Session, user: User, company_id: int, actor: Actor) -> None:
    _require_jwt_delete(actor)
    company = get_company(db, company_id, user)
    record_audit(db, actor, "delete_company", "company", company.id)
    db.delete(company)
    db.commit()


def delete_job(db: Session, user: User, job_id: int, actor: Actor) -> None:
    _require_jwt_delete(actor)
    job = own_job(db, job_id, user)
    record_audit(db, actor, "delete_job", "job", job.id)
    db.delete(job)
    db.commit()


def delete_application(
    db: Session, user: User, application_id: int, actor: Actor
) -> None:
    _require_jwt_delete(actor)
    application = own_application(db, application_id, user)
    # Audit survives; application_events cascade with the application.
    record_audit(db, actor, "delete_application", "application", application.id)
    db.delete(application)
    db.commit()


def delete_note(db: Session, user: User, note_id: int, actor: Actor) -> None:
    _require_jwt_delete(actor)
    note = own_note(db, note_id, user)
    record_audit(db, actor, "delete_note", "note", note.id)
    db.delete(note)
    db.commit()
