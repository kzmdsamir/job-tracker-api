import hashlib
import json
import re
from difflib import SequenceMatcher
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import cast, func, or_, select, String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.deps import AuthContext, get_auth_context, get_current_user, get_jwt_user
from app.models import APPLICATION_STATUSES, ApiToken, Application, ApplicationEvent, AuditLog, Company, IdempotencyKey, Job, Note, User
from app.schemas import (
    ApplicationIn,
    ApplicationOut,
    ApplicationPatch,
    ApiTokenCreate,
    ApiTokenCreated,
    ApiTokenOut,
    ApplicationStatus,
    ArchiveIn,
    CompanyIn,
    CompanyOut,
    CompanyPatch,
    JobIn,
    JobOut,
    JobPatch,
    LoginIn,
    NoteIn,
    NoteOut,
    NotePatch,
    ApplicationEventIn,
    ApplicationEventOut,
    Page,
    QuickAddIn,
    QuickAddOut,
    RegisterIn,
    StatsOut,
    TokenOut,
    UserOut,
    UserPatch,
    WorkMode,
)
from app.services import analytics_service, tracker_service as svc
from app.security import (
    create_access_token,
    create_personal_access_token,
    hash_password,
    hash_personal_access_token,
    verify_password,
)

auth_router = APIRouter(prefix="/auth", tags=["auth"])
companies_router = APIRouter(prefix="/companies", tags=["companies"])
jobs_router = APIRouter(prefix="/jobs", tags=["jobs"])
applications_router = APIRouter(prefix="/applications", tags=["applications"])
notes_router = APIRouter(prefix="/notes", tags=["notes"])
stats_router = APIRouter(tags=["stats"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])


def _page(items, total, skip, limit):
    return {"items": items, "total": total, "skip": skip, "limit": limit}


def _user_zone(user: User):
    return svc.user_zone(user)


def today_for_user(user: User, now: datetime | None = None) -> date:
    return svc.today_for_user(user, now)


def _tag_filter(db: Session, tag: str):
    normalized = tag.strip().lower()
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        return Job.tags.contains([normalized])
    # SQLite JSON has no portable array-contains; tags are normalized
    # lowercase strings, so match the quoted JSON element exactly.
    return cast(Job.tags, String).ilike(f'%"{normalized}"%')


def _record_event(db, user, application_id, event_type, summary, from_stage=None, to_stage=None):
    return svc.record_event(db, user, application_id, event_type, summary, from_stage, to_stage)


def _record_audit(db, context, action, resource_type, resource_id=None, outcome="success"):
    return svc.record_audit(db, svc.Actor.from_auth_context(context), action, resource_type, resource_id, outcome)


def _actor(context: AuthContext):
    return svc.Actor.from_auth_context(context)


def _service_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except svc.ServiceError as exc:
        raise HTTPException(exc.status_code, exc.detail)


def _normalize(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").strip().lower()).strip()


# ---------------------------------------------------------------- auth
@auth_router.post("/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.email == data.email)):
        raise HTTPException(409, "Email already registered")
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        timezone=data.timezone,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {
        "access_token": create_access_token(user.id, user.email),
        "user": user,
    }


def _authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@auth_router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = _authenticate(db, data.email, data.password)
    return {
        "access_token": create_access_token(user.id, user.email),
        "user": user,
    }


@auth_router.post("/token", response_model=TokenOut)
def login_form(
    form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)
):
    """OAuth2 form login so Swagger UI Authorize works (username = email)."""
    user = _authenticate(db, form.username, form.password)
    return {
        "access_token": create_access_token(user.id, user.email),
        "user": user,
    }


@auth_router.get("/me", response_model=UserOut)
def me(context: AuthContext = Depends(get_auth_context)):
    user = context.user
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "timezone": user.timezone or "Asia/Dhaka",
        "created_at": user.created_at,
        "auth_type": context.auth_type,
        "scopes": context.scopes,
    }


@auth_router.patch("/me", response_model=UserOut)
def patch_me(
    data: UserPatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    updates = data.model_dump(exclude_unset=True)
    if updates.get("timezone") is None:
        updates.pop("timezone", None)
    for key, value in updates.items():
        setattr(user, key, value)
    db.commit()
    db.refresh(user)
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "timezone": user.timezone or "Asia/Dhaka",
        "created_at": user.created_at,
        "auth_type": "jwt",
        "scopes": ["tracker:read", "tracker:write"],
    }


def _token_out(record: ApiToken) -> dict:
    return {
        "id": record.id,
        "label": record.label,
        "token_prefix": record.token_prefix,
        "scopes": json.loads(record.scopes or "[]"),
        "created_at": record.created_at,
        "expires_at": record.expires_at,
        "revoked_at": record.revoked_at,
        "last_used_at": record.last_used_at,
    }


@auth_router.post("/tokens", response_model=ApiTokenCreated, status_code=201)
def create_api_token(
    data: ApiTokenCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    raw_token = create_personal_access_token()
    record = ApiToken(
        user_id=user.id,
        label=data.label,
        token_prefix=raw_token[:12],
        token_hash=hash_personal_access_token(raw_token),
        scopes=json.dumps(data.scopes),
        expires_at=data.expires_at,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return {**_token_out(record), "token": raw_token}


@auth_router.get("/tokens", response_model=list[ApiTokenOut])
def list_api_tokens(
    db: Session = Depends(get_db), user: User = Depends(get_jwt_user)
):
    records = db.scalars(
        select(ApiToken)
        .where(ApiToken.user_id == user.id)
        .order_by(ApiToken.id.desc())
    ).all()
    return [_token_out(record) for record in records]


@auth_router.delete("/tokens/{token_id}", status_code=204)
def revoke_api_token(
    token_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_jwt_user),
):
    record = db.scalar(
        select(ApiToken).where(
            ApiToken.id == token_id, ApiToken.user_id == user.id
        )
    )
    if record is None:
        raise HTTPException(404, "Token not found")
    if record.revoked_at is None:
        record.revoked_at = datetime.now(timezone.utc)
        db.commit()


# ---------------------------------------------------------------- companies
@companies_router.post("", response_model=CompanyOut, status_code=201)
def create_company(
    data: CompanyIn,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    return _service_call(svc.create_company, db, context.user, data, _actor(context))


@companies_router.get("", response_model=Page[CompanyOut])
def list_companies(
    q: str | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Company).where(Company.user_id == user.id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(Company.name.ilike(like), Company.location.ilike(like))
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(
        stmt.order_by(Company.id.desc()).offset(skip).limit(limit)
    ).all()
    return _page(items, total, skip, limit)


def _get_company(db: Session, company_id: int, user: User) -> Company:
    return _service_call(svc.get_company, db, company_id, user)


@companies_router.get("/{company_id}", response_model=CompanyOut)
def get_company(
    company_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _get_company(db, company_id, user)


@companies_router.patch("/{company_id}", response_model=CompanyOut)
def patch_company(
    company_id: int,
    data: CompanyPatch,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    return _service_call(
        svc.patch_company, db, context.user, company_id, data, _actor(context)
    )


@companies_router.delete("/{company_id}", status_code=204)
def delete_company(
    company_id: int,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    _service_call(svc.delete_company, db, context.user, company_id, _actor(context))


# ---------------------------------------------------------------- jobs
def _own_job(db: Session, job_id: int, user: User) -> Job:
    return _service_call(svc.own_job, db, job_id, user)


@jobs_router.post("", response_model=JobOut, status_code=201)
def create_job(
    data: JobIn,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    return _service_call(svc.create_job, db, context.user, data, _actor(context))



@jobs_router.post("/quick-add", response_model=QuickAddOut, status_code=201)
def quick_add_application(
    data: QuickAddIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=255),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    """Thin wrapper: shared service does the atomic transaction."""
    actor = svc.Actor.from_auth_context(context)
    result = _service_call(svc.quick_add_application, db, context.user, data, idempotency_key, actor)
    status_code = result.pop("_status_code", 201)
    return JSONResponse(status_code=status_code, content=result)

@jobs_router.get("", response_model=Page[JobOut])
def list_jobs(
    q: str | None = None,
    company_id: int | None = None,
    status_filter: ApplicationStatus | None = Query(None, alias="status"),
    deadline_from: date | None = None,
    deadline_to: date | None = None,
    work_mode: WorkMode | None = None,
    industry: str | None = None,
    job_function: str | None = None,
    tag: str | None = None,
    sort: str | None = Query(None, pattern="^(deadline|newest)$"),
    include_archived: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Job)
        .options(joinedload(Job.company))
        .outerjoin(Application, Application.job_id == Job.id)
        .where(Job.user_id == user.id)
    )
    if not include_archived:
        stmt = stmt.where(
            (Application.id.is_(None)) | (Application.archived_at.is_(None))
        )
    if q:
        like = f"%{q}%"
        stmt = stmt.outerjoin(Company, Job.company_id == Company.id).where(
            or_(
                Job.title.ilike(like),
                Job.location.ilike(like),
                Company.name.ilike(like),
            )
        )
    if company_id is not None:
        stmt = stmt.where(Job.company_id == company_id)
    if status_filter is not None:
        stmt = stmt.where(Application.status == status_filter.value)
    if deadline_from is not None:
        stmt = stmt.where(Job.deadline >= deadline_from)
    if deadline_to is not None:
        stmt = stmt.where(Job.deadline <= deadline_to)
    if work_mode is not None:
        stmt = stmt.where(Job.work_mode == work_mode.value)
    # "__none__" selects rows honestly left unclassified (NULL).
    if industry == "__none__":
        stmt = stmt.where(Job.industry.is_(None))
    elif industry:
        stmt = stmt.where(Job.industry == industry)
    if job_function == "__none__":
        stmt = stmt.where(Job.job_function.is_(None))
    elif job_function:
        stmt = stmt.where(Job.job_function == job_function)
    if tag:
        stmt = stmt.where(_tag_filter(db, tag))
    total = db.scalar(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    )
    order = (
        (Job.deadline.asc(), Job.id.asc())
        if sort == "deadline"
        else (Job.id.desc(),)
    )
    items = db.scalars(
        stmt.order_by(*order).offset(skip).limit(limit)
    ).unique().all()
    return _page(items, total, skip, limit)


@jobs_router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _own_job(db, job_id, user)


@jobs_router.patch("/{job_id}", response_model=JobOut)
def patch_job(
    job_id: int,
    data: JobPatch,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    actor = svc.Actor.from_auth_context(context)
    return _service_call(svc.update_job_details, db, context.user, job_id, data, actor)


@jobs_router.delete("/{job_id}", status_code=204)
def delete_job(
    job_id: int,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    _service_call(svc.delete_job, db, context.user, job_id, _actor(context))


# ---------------------------------------------------------------- applications
def _own_application(db: Session, application_id: int, user: User) -> Application:
    return _service_call(svc.own_application, db, application_id, user)


@applications_router.post("", response_model=ApplicationOut, status_code=201)
def create_application(
    data: ApplicationIn,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    return _service_call(
        svc.create_application, db, context.user, data, _actor(context)
    )


@applications_router.get("", response_model=Page[ApplicationOut])
def list_applications(
    q: str | None = None,
    company: str | None = None,
    status_filter: ApplicationStatus | None = Query(None, alias="status"),
    work_mode: WorkMode | None = None,
    tag: str | None = None,
    follow_up_from: date | None = None,
    follow_up_to: date | None = None,
    sort: str | None = Query(None, pattern="^(follow_up|deadline|newest)$"),
    include_archived: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    result = _service_call(
        svc.search_applications, db, user, query=q, company=company,
        stage=status_filter.value if status_filter else None,
        work_mode=work_mode.value if work_mode else None, tag=tag,
        follow_up_from=follow_up_from, follow_up_to=follow_up_to,
        sort=sort, limit=limit, offset=skip, include_archived=include_archived,
    )
    return _page(result["items"], result["total"], skip, limit)


@applications_router.get("/{application_id}", response_model=ApplicationOut)
def get_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return _own_application(db, application_id, user)


@applications_router.get("/{application_id}/events", response_model=Page[ApplicationEventOut])
def list_application_events(
    application_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _own_application(db, application_id, user)
    stmt = select(ApplicationEvent).where(
        ApplicationEvent.application_id == application_id,
        ApplicationEvent.user_id == user.id,
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(ApplicationEvent.occurred_at.desc(), ApplicationEvent.id.desc()).offset(skip).limit(limit)).all()
    return _page(items, total, skip, limit)


@applications_router.post(
    "/{application_id}/events", response_model=ApplicationEventOut, status_code=201
)
def create_application_event(
    application_id: int,
    data: ApplicationEventIn,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    """Record an explicit signal, e.g. recruiter_replied / follow_up_sent."""
    return _service_call(
        svc.record_application_event, db, context.user, application_id,
        data.event_type.value, _actor(context), summary=data.summary,
    )


@applications_router.patch("/{application_id}", response_model=ApplicationOut)
def patch_application(
    application_id: int,
    data: ApplicationPatch,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    actor = svc.Actor.from_auth_context(context)
    return _service_call(svc.patch_application_rest, db, context.user, application_id, data, actor)


@applications_router.post("/{application_id}/archive", response_model=ApplicationOut)
def archive_application(
    application_id: int,
    data: ArchiveIn | None = None,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    """Soft-archive (reversible). Requires tracker:write for PATs."""
    actor = svc.Actor.from_auth_context(context)
    return _service_call(
        svc.archive_application, db, context.user, application_id, actor,
        reason=data.reason if data else None,
    )


@applications_router.post("/{application_id}/unarchive", response_model=ApplicationOut)
def unarchive_application(
    application_id: int,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    actor = svc.Actor.from_auth_context(context)
    return _service_call(
        svc.unarchive_application, db, context.user, application_id, actor
    )


@applications_router.delete("/{application_id}", status_code=204)
def delete_application(
    application_id: int,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    _service_call(
        svc.delete_application, db, context.user, application_id, _actor(context)
    )


# ---------------------------------------------------------------- notes
@applications_router.post(
    "/{application_id}/notes", response_model=NoteOut, status_code=201
)
def create_note(
    application_id: int,
    data: NoteIn,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    actor = svc.Actor.from_auth_context(context)
    return _service_call(svc.add_application_note, db, context.user, application_id, data.body, actor)


@applications_router.get("/{application_id}/notes", response_model=Page[NoteOut])
def list_notes(
    application_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _own_application(db, application_id, user)
    stmt = select(Note).where(Note.application_id == application_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(
        stmt.order_by(Note.id.desc()).offset(skip).limit(limit)
    ).all()
    return _page(items, total, skip, limit)


def _own_note(db: Session, note_id: int, user: User) -> Note:
    return _service_call(svc.own_note, db, note_id, user)


@notes_router.patch("/{note_id}", response_model=NoteOut)
def patch_note(
    note_id: int,
    data: NotePatch,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    return _service_call(
        svc.patch_note, db, context.user, note_id, data.body, _actor(context)
    )


@notes_router.delete("/{note_id}", status_code=204)
def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    _service_call(svc.delete_note, db, context.user, note_id, _actor(context))


# ---------------------------------------------------------------- stats
@stats_router.get("/stats", response_model=StatsOut)
def stats(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return svc.get_pipeline_summary(db, user)


@stats_router.get("/deadlines")
def deadlines(
    days_ahead: int = Query(7, ge=0, le=90),
    include_overdue: bool = True,
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Same shape as MCP get_upcoming_deadlines (stdio/remote parity)."""
    return svc.get_upcoming_deadlines(
        db, user, days_ahead=days_ahead,
        include_overdue=include_overdue, limit=limit,
    )


# ---------------------------------------------------------------- analytics
def _parse_window_days(raw: str) -> int | None:
    value = str(raw).strip().lower()
    if value == "all":
        return None
    if value in {"7", "30", "90"}:
        return int(value)
    raise HTTPException(422, "window_days must be 7, 30, 90, or all")


@analytics_router.get("/overview")
def analytics_overview(
    window_days: str = Query("30"),
    stale_days: int = Query(14, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Event-backed analytics. tracker:read PAT or JWT."""
    return _service_call(
        analytics_service.get_pipeline_analytics, db, user,
        window_days=_parse_window_days(window_days), stale_days=stale_days,
    )


@analytics_router.get("/daily-triage")
def analytics_daily_triage(
    stale_days: int = Query(14, ge=1, le=365),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Read-only daily triage for external schedulers (tracker:read PAT)."""
    return analytics_service.get_daily_triage(db, user, stale_days=stale_days)
