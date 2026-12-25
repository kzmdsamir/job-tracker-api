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


def _page(items, total, skip, limit):
    return {"items": items, "total": total, "skip": skip, "limit": limit}


def _user_zone(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "Asia/Dhaka")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Asia/Dhaka")


def today_for_user(user: User, now: datetime | None = None) -> date:
    """Calendar date in the user's stored timezone (UTC instant -> local date)."""
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=timezone.utc)
    return instant.astimezone(_user_zone(user)).date()


def _tag_filter(db: Session, tag: str):
    normalized = tag.strip().lower()
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        return Job.tags.contains([normalized])
    # SQLite JSON has no portable array-contains; tags are normalized
    # lowercase strings, so match the quoted JSON element exactly.
    return cast(Job.tags, String).ilike(f'%"{normalized}"%')


def _record_event(db, user, application_id, event_type, summary, from_stage=None, to_stage=None):
    event = ApplicationEvent(user_id=user.id, application_id=application_id, event_type=event_type,
                             from_stage=from_stage, to_stage=to_stage, summary=summary[:1000])
    db.add(event)
    return event


def _record_audit(db, context, action, resource_type, resource_id=None, outcome="success"):
    audit = AuditLog(
        user_id=context.user.id,
        actor_type="mcp_pat" if context.auth_type == "pat" else "web_jwt",
        token_id=context.token_id if context.auth_type == "pat" else None,
        token_label=context.token_label if context.auth_type == "pat" else None,
        action=action, resource_type=resource_type,
        resource_id=None if resource_id is None else str(resource_id), outcome=outcome,
    )
    db.add(audit)
    return audit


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
    user: User = Depends(get_current_user),
):
    company = Company(user_id=user.id, **data.model_dump())
    db.add(company)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Company with same name+location exists")
    db.refresh(company)
    return company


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
    company = db.scalar(select(Company).where(Company.id == company_id, Company.user_id == user.id))
    if company is None:
        raise HTTPException(404, "Company not found")
    return company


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
    user: User = Depends(get_current_user),
):
    company = _get_company(db, company_id, user)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(company, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Company with same name+location exists")
    db.refresh(company)
    return company


@companies_router.delete("/{company_id}", status_code=204)
def delete_company(
    company_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    db.delete(_get_company(db, company_id, user))
    db.commit()


# ---------------------------------------------------------------- jobs
def _own_job(db: Session, job_id: int, user: User) -> Job:
    job = db.scalar(
        select(Job)
        .options(joinedload(Job.company))
        .where(Job.id == job_id, Job.user_id == user.id)
    )
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


@jobs_router.post("", response_model=JobOut, status_code=201)
def create_job(
    data: JobIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if data.company_id is not None:
        _get_company(db, data.company_id, user)
    values = data.model_dump()
    if values.get("work_mode") is not None:
        values["work_mode"] = values["work_mode"].value
    job = Job(user_id=user.id, **values)
    db.add(job)
    db.commit()
    db.refresh(job)
    return _own_job(db, job.id, user)



@jobs_router.post("/quick-add", response_model=QuickAddOut, status_code=201)
def quick_add_application(
    data: QuickAddIn,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=255),
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    """Atomically create company/job/application/note/event/audit.

    PAT callers must send Idempotency-Key. A replay with the same key and
    payload returns the stored response; a different payload is a 409.
    Possible duplicates are warnings only, never a hard block.
    """
    user = context.user
    key = (idempotency_key or "").strip() or None
    if context.auth_type == "pat" and not key:
        raise HTTPException(400, "Idempotency-Key header is required for PAT writes")
    canonical = json.dumps(data.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    payload_hash = hashlib.sha256(canonical.encode()).hexdigest()
    operation = "quick_add_application"
    if key:
        existing = db.scalar(select(IdempotencyKey).where(
            IdempotencyKey.user_id == user.id,
            IdempotencyKey.operation == operation,
            IdempotencyKey.key == key,
        ))
        if existing is not None:
            if existing.payload_hash != payload_hash:
                raise HTTPException(409, "idempotency_key_reused_with_different_payload")
            body = dict(existing.response_body)
            body["idempotent_replay"] = True
            return JSONResponse(status_code=existing.status_code, content=body)
    try:
        # Possible-duplicate scan (warning only).
        candidates = db.scalars(
            select(Job).options(joinedload(Job.company), joinedload(Job.application))
            .where(Job.user_id == user.id).order_by(Job.id.desc()).limit(200)
        ).unique().all()
        duplicates = []
        wanted_company = _normalize(data.company_name)
        wanted_title = _normalize(data.role_title)
        for candidate in candidates:
            same_url = bool(data.job_url and candidate.source_url and data.job_url.strip() == candidate.source_url.strip())
            same_company = bool(candidate.company and _normalize(candidate.company.name) == wanted_company)
            title = _normalize(candidate.title)
            similar_title = title == wanted_title or (
                bool(title and wanted_title) and SequenceMatcher(None, title, wanted_title).ratio() >= 0.82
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

        companies = db.scalars(select(Company).where(Company.user_id == user.id).order_by(Company.id.asc())).all()
        company = next((c for c in companies if _normalize(c.name) == wanted_company and (not data.location or _normalize(c.location) == _normalize(data.location))), None)
        if company is None:
            company = next((c for c in companies if _normalize(c.name) == wanted_company), None)
        if company is None:
            company = Company(user_id=user.id, name=data.company_name, location=data.location)
            db.add(company)
            db.flush()
        job = Job(
            user_id=user.id, company_id=company.id, title=data.role_title,
            location=data.location, salary_min=data.salary_min, salary_max=data.salary_max,
            source_url=data.job_url, deadline=data.job_deadline,
            work_mode=data.work_mode.value if data.work_mode else None,
            tags=data.tags, currency=data.currency, description=data.description,
        )
        db.add(job)
        db.flush()
        applied_date = data.applied_date
        if applied_date is None and data.stage.value in {"applied", "screening", "interview", "offer", "accepted"}:
            applied_date = today_for_user(user)
        application = Application(job_id=job.id, status=data.stage.value, applied_at=applied_date,
                                  follow_up_due_at=data.follow_up_due_at, next_step=data.next_step)
        db.add(application)
        db.flush()
        note = None
        if data.initial_note:
            note = Note(application_id=application.id, body=data.initial_note)
            db.add(note)
            db.flush()
        _record_event(db, user, application.id, "created",
                      f"Application created at stage {data.stage.value}", to_stage=data.stage.value)
        _record_audit(db, context, operation, "application", application.id)
        body = {
            "company_id": company.id, "company_name": company.name, "job_id": job.id,
            "application_id": application.id, "note_id": note.id if note else None,
            "stage": data.stage.value,
            "applied_date": applied_date.isoformat() if applied_date else None,
            "possible_duplicates": duplicates, "idempotent_replay": False,
        }
        if key:
            db.add(IdempotencyKey(user_id=user.id, key=key, operation=operation,
                                  payload_hash=payload_hash, status_code=201, response_body=body))
        db.commit()
        return JSONResponse(status_code=201, content=body)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        if key:
            existing = db.scalar(select(IdempotencyKey).where(
                IdempotencyKey.user_id == user.id, IdempotencyKey.operation == operation,
                IdempotencyKey.key == key))
            if existing is not None:
                if existing.payload_hash != payload_hash:
                    raise HTTPException(409, "idempotency_key_reused_with_different_payload")
                body = dict(existing.response_body); body["idempotent_replay"] = True
                return JSONResponse(status_code=existing.status_code, content=body)
        raise HTTPException(409, "Quick-add conflicted with an existing record")
    except Exception:
        db.rollback()
        raise

@jobs_router.get("", response_model=Page[JobOut])
def list_jobs(
    q: str | None = None,
    company_id: int | None = None,
    status_filter: ApplicationStatus | None = Query(None, alias="status"),
    deadline_from: date | None = None,
    deadline_to: date | None = None,
    work_mode: WorkMode | None = None,
    tag: str | None = None,
    sort: str | None = Query(None, pattern="^(deadline|newest)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Job)
        .options(joinedload(Job.company))
        .where(Job.user_id == user.id)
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
        stmt = stmt.join(Application, Application.job_id == Job.id).where(
            Application.status == status_filter.value
        )
    if deadline_from is not None:
        stmt = stmt.where(Job.deadline >= deadline_from)
    if deadline_to is not None:
        stmt = stmt.where(Job.deadline <= deadline_to)
    if work_mode is not None:
        stmt = stmt.where(Job.work_mode == work_mode.value)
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
    user = context.user
    job = _own_job(db, job_id, user)
    updates = data.model_dump(exclude_unset=True)
    if updates.get("company_id") is not None:
        _get_company(db, updates["company_id"], user)
    if updates.get("work_mode") is not None:
        updates["work_mode"] = updates["work_mode"].value
    if updates.get("tags") is None and "tags" in updates:
        updates["tags"] = []
    for key, value in updates.items():
        setattr(job, key, value)
    if job.currency is None and (
        job.salary_min is not None or job.salary_max is not None
    ):
        job.currency = "BDT"
    if (
        job.salary_min is not None
        and job.salary_max is not None
        and job.salary_max < job.salary_min
    ):
        raise HTTPException(422, "salary_max must be >= salary_min")
    _record_audit(db, context, "update_job_details", "job", job.id)
    db.commit()
    return _own_job(db, job_id, user)


@jobs_router.delete("/{job_id}", status_code=204)
def delete_job(
    job_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    db.delete(_own_job(db, job_id, user))
    db.commit()


# ---------------------------------------------------------------- applications
def _own_application(db: Session, application_id: int, user: User) -> Application:
    application = db.scalar(
        select(Application)
        .options(joinedload(Application.job).joinedload(Job.company))
        .join(Job, Application.job_id == Job.id)
        .where(Application.id == application_id, Job.user_id == user.id)
    )
    if application is None:
        raise HTTPException(404, "Application not found")
    return application


@applications_router.post("", response_model=ApplicationOut, status_code=201)
def create_application(
    data: ApplicationIn,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _own_job(db, data.job_id, user)
    applied_at = data.applied_at
    if data.status == ApplicationStatus.applied and applied_at is None:
        applied_at = today_for_user(user)
    application = Application(
        job_id=data.job_id,
        status=data.status.value,
        applied_at=applied_at,
        follow_up_due_at=data.follow_up_due_at,
        next_step=data.next_step,
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Application already exists for this job")
    return _own_application(db, application.id, user)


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
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = (
        select(Application)
        .options(joinedload(Application.job).joinedload(Job.company))
        .join(Job, Application.job_id == Job.id)
        .where(Job.user_id == user.id)
    )
    if status_filter is not None:
        stmt = stmt.where(Application.status == status_filter.value)
    if q or company:
        stmt = stmt.outerjoin(Company, Job.company_id == Company.id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Company.name.ilike(like)))
    if company:
        stmt = stmt.where(Company.name.ilike(f"%{company}%"))
    if work_mode is not None:
        stmt = stmt.where(Job.work_mode == work_mode.value)
    if tag:
        stmt = stmt.where(_tag_filter(db, tag))
    if follow_up_from is not None:
        stmt = stmt.where(Application.follow_up_due_at >= follow_up_from)
    if follow_up_to is not None:
        stmt = stmt.where(Application.follow_up_due_at <= follow_up_to)
    total = db.scalar(
        select(func.count()).select_from(stmt.order_by(None).subquery())
    )
    if sort == "follow_up":
        order = (Application.follow_up_due_at.asc(), Application.id.asc())
    elif sort == "deadline":
        order = (Job.deadline.asc(), Application.id.asc())
    else:
        order = (Application.id.desc(),)
    items = db.scalars(
        stmt.order_by(*order).offset(skip).limit(limit)
    ).unique().all()
    return _page(items, total, skip, limit)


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


@applications_router.patch("/{application_id}", response_model=ApplicationOut)
def patch_application(
    application_id: int,
    data: ApplicationPatch,
    db: Session = Depends(get_db),
    context: AuthContext = Depends(get_auth_context),
):
    user = context.user
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        # Serialize concurrent stage changes on the application row.
        db.scalar(select(Application.id).where(Application.id == application_id).with_for_update())
    application = _own_application(db, application_id, user)
    from_stage = application.status
    old_follow_up = application.follow_up_due_at
    old_next_step = application.next_step
    updates = data.model_dump(exclude_unset=True)
    reason = updates.pop("reason", None)
    entering_applied = updates.get("status") == ApplicationStatus.applied
    if "status" in updates and updates["status"] is not None:
        updates["status"] = updates["status"].value
    for key, value in updates.items():
        setattr(application, key, value)
    if entering_applied and application.applied_at is None:
        application.applied_at = today_for_user(user)
    if application.status != from_stage:
        summary = f"Stage changed from {from_stage} to {application.status}"
        if reason:
            summary += f": {reason}"
        _record_event(db, user, application.id, "stage_changed", summary,
                      from_stage=from_stage, to_stage=application.status)
        action = "move_application_stage"
    elif application.follow_up_due_at != old_follow_up or application.next_step != old_next_step:
        _record_event(db, user, application.id, "follow_up_set",
                      "Follow-up updated", from_stage=from_stage, to_stage=application.status)
        action = "set_follow_up"
    else:
        action = "update_application"
    _record_audit(db, context, action, "application", application.id)
    db.commit()
    return _own_application(db, application_id, user)


@applications_router.delete("/{application_id}", status_code=204)
def delete_application(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    db.delete(_own_application(db, application_id, user))
    db.commit()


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
    user = context.user
    application = _own_application(db, application_id, user)
    note = Note(application_id=application_id, body=data.body)
    db.add(note)
    db.flush()
    _record_event(db, user, application_id, "note_added", "Note added",
                  from_stage=application.status, to_stage=application.status)
    _record_audit(db, context, "add_application_note", "note", note.id)
    db.commit()
    db.refresh(note)
    return note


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
    note = db.scalar(
        select(Note)
        .join(Application, Note.application_id == Application.id)
        .join(Job, Application.job_id == Job.id)
        .where(Note.id == note_id, Job.user_id == user.id)
    )
    if note is None:
        raise HTTPException(404, "Note not found")
    return note


@notes_router.patch("/{note_id}", response_model=NoteOut)
def patch_note(
    note_id: int,
    data: NotePatch,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    note = _own_note(db, note_id, user)
    note.body = data.body
    db.commit()
    db.refresh(note)
    return note


@notes_router.delete("/{note_id}", status_code=204)
def delete_note(
    note_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    db.delete(_own_note(db, note_id, user))
    db.commit()


# ---------------------------------------------------------------- stats
@stats_router.get("/stats", response_model=StatsOut)
def stats(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    total_jobs = db.scalar(
        select(func.count()).select_from(Job).where(Job.user_id == user.id)
    )
    total_companies = db.scalar(select(func.count()).select_from(Company).where(Company.user_id == user.id))
    rows = db.execute(
        select(Application.status, func.count())
        .join(Job, Application.job_id == Job.id)
        .where(Job.user_id == user.id)
        .group_by(Application.status)
    ).all()
    by_status = {s: 0 for s in APPLICATION_STATUSES}
    for status_name, count in rows:
        by_status[status_name] = count
    today = today_for_user(user)
    upcoming = db.scalar(
        select(func.count())
        .select_from(Job)
        .where(
            Job.user_id == user.id,
            Job.deadline >= today,
            Job.deadline <= today + timedelta(days=7),
        )
    )
    overdue = db.scalar(
        select(func.count())
        .select_from(Job)
        .where(Job.user_id == user.id, Job.deadline < today)
    )
    follow_soon = db.scalar(
        select(func.count())
        .select_from(Application)
        .join(Job, Application.job_id == Job.id)
        .where(
            Job.user_id == user.id,
            Application.status.not_in(["rejected", "accepted"]),
            Application.follow_up_due_at >= today,
            Application.follow_up_due_at <= today + timedelta(days=7),
        )
    )
    follow_overdue = db.scalar(
        select(func.count())
        .select_from(Application)
        .join(Job, Application.job_id == Job.id)
        .where(
            Job.user_id == user.id,
            Application.status.not_in(["rejected", "accepted"]),
            Application.follow_up_due_at < today,
        )
    )
    closed = by_status["rejected"] + by_status["accepted"]
    return {
        "total_jobs": total_jobs,
        "total_companies": total_companies,
        "total_applications": sum(by_status.values()),
        "by_status": by_status,
        "upcoming_deadlines_7d": upcoming,
        "overdue_deadlines": overdue,
        "employer_deadlines_due_soon": upcoming,
        "employer_deadlines_overdue": overdue,
        "follow_ups_due_soon": follow_soon,
        "follow_ups_overdue": follow_overdue,
        "timezone": user.timezone or "Asia/Dhaka",
        "active_applications": sum(by_status.values()) - closed,
        "closed_applications": closed,
    }
