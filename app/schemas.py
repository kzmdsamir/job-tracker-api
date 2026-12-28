from datetime import date, datetime, timezone
from enum import Enum
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class WorkMode(str, Enum):
    remote = "remote"
    hybrid = "hybrid"
    onsite = "onsite"


class ApplicationStatus(str, Enum):
    saved = "saved"
    applied = "applied"
    screening = "screening"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"
    accepted = "accepted"


def _clean_timezone(value: str) -> str:
    value = value.strip()
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("timezone must be a valid IANA timezone name")
    return value


def _clean_tags(value: list[str] | None) -> list[str]:
    if value is None:
        return []
    cleaned: list[str] = []
    for item in value:
        tag = str(item).strip().lower()
        if not tag:
            continue
        if len(tag) > 64:
            raise ValueError("each tag must be at most 64 characters")
        if tag not in cleaned:
            cleaned.append(tag)
    if len(cleaned) > 20:
        raise ValueError("at most 20 tags are allowed")
    return cleaned


def _clean_currency(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().upper()
    if not value:
        return None
    if len(value) != 3 or not value.isalpha():
        raise ValueError("currency must be a 3-letter ISO code")
    return value


def _clean_description(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def _clean_optional_label(value: str | None) -> str | None:
    """Trim a user-supplied classification; blank means not specified (NULL)."""
    if value is None:
        return None
    return value.strip() or None


def _clean_email(value: str) -> str:
    value = value.strip().lower()
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        raise ValueError("invalid email")
    return value


class RegisterIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)
    timezone: str = Field(default="Asia/Dhaka", max_length=64)

    _email = field_validator("email")(_clean_email)
    _timezone = field_validator("timezone")(_clean_timezone)


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)

    _email = field_validator("email")(_clean_email)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str | None
    timezone: str = "Asia/Dhaka"
    created_at: datetime
    auth_type: str | None = None
    scopes: list[str] | None = None


class UserPatch(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("timezone")
    @classmethod
    def _timezone(cls, value: str | None) -> str | None:
        return None if value is None else _clean_timezone(value)


class ApiTokenCreate(BaseModel):
    label: str = Field(min_length=1, max_length=255)
    scopes: list[str] = Field(default_factory=lambda: ["tracker:read"])
    expires_at: datetime | None = None

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("label must not be blank")
        return value

    @field_validator("scopes")
    @classmethod
    def _scopes(cls, value: list[str]) -> list[str]:
        allowed = {"tracker:read", "tracker:write"}
        cleaned = list(dict.fromkeys(value))
        if not cleaned or not set(cleaned).issubset(allowed):
            raise ValueError("scopes must contain tracker:read and/or tracker:write")
        return cleaned

    @field_validator("expires_at")
    @classmethod
    def _expires(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value <= datetime.now(timezone.utc):
            raise ValueError("expires_at must be in the future")
        return value


class ApiTokenOut(BaseModel):
    id: int
    label: str
    token_prefix: str
    scopes: list[str]
    created_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    last_used_at: datetime | None


class ApiTokenCreated(ApiTokenOut):
    token: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CompanyIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    website: str | None = None
    location: str | None = Field(default=None, max_length=255)


class CompanyPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    website: str | None = None
    location: str | None = Field(default=None, max_length=255)


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    website: str | None
    location: str | None
    created_at: datetime


class JobIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    company_id: int | None = None
    location: str | None = Field(default=None, max_length=255)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    source_url: str | None = None
    deadline: date | None = None
    work_mode: WorkMode | None = None
    tags: list[str] = Field(default_factory=list)
    currency: str | None = Field(default=None, max_length=3)
    industry: str | None = Field(default=None, max_length=120)
    job_function: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=10000)

    _tags = field_validator("tags")(_clean_tags)
    _currency = field_validator("currency")(_clean_currency)
    _description = field_validator("description")(_clean_description)
    _industry = field_validator("industry")(_clean_optional_label)
    _job_function = field_validator("job_function")(_clean_optional_label)

    @model_validator(mode="after")
    def _salary_order(self):
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max must be >= salary_min")
        if self.currency is None and (
            self.salary_min is not None or self.salary_max is not None
        ):
            self.currency = "BDT"
        return self


class JobPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    company_id: int | None = None
    location: str | None = Field(default=None, max_length=255)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    source_url: str | None = None
    deadline: date | None = None
    work_mode: WorkMode | None = None
    tags: list[str] | None = None
    currency: str | None = Field(default=None, max_length=3)
    industry: str | None = Field(default=None, max_length=120)
    job_function: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=10000)

    @field_validator("tags")
    @classmethod
    def _tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _clean_tags(value)

    _currency = field_validator("currency")(_clean_currency)
    _description = field_validator("description")(_clean_description)
    _industry = field_validator("industry")(_clean_optional_label)
    _job_function = field_validator("job_function")(_clean_optional_label)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    company_id: int | None
    title: str
    location: str | None
    salary_min: int | None
    salary_max: int | None
    source_url: str | None
    deadline: date | None
    work_mode: WorkMode | None = None
    tags: list[str] = Field(default_factory=list)
    currency: str | None = None
    industry: str | None = None
    job_function: str | None = None
    description: str | None = None
    created_at: datetime
    company: CompanyOut | None = None


class ApplicationIn(BaseModel):
    job_id: int
    status: ApplicationStatus = ApplicationStatus.applied
    applied_at: date | None = None
    follow_up_due_at: date | None = None
    next_step: str | None = None


class ApplicationPatch(BaseModel):
    status: ApplicationStatus | None = None
    applied_at: date | None = None
    follow_up_due_at: date | None = None
    next_step: str | None = None
    reason: str | None = Field(default=None, max_length=500)


class ApplicationEventType(str, Enum):
    created = "created"
    stage_changed = "stage_changed"
    follow_up_set = "follow_up_set"
    follow_up_sent = "follow_up_sent"
    note_added = "note_added"
    recruiter_replied = "recruiter_replied"
    interview_invitation_received = "interview_invitation_received"
    offer_received = "offer_received"
    rejection_received = "rejection_received"


class ApplicationEventIn(BaseModel):
    """Explicit timeline signal (e.g. a real recruiter reply).

    Employer-response types must only be recorded when the employer
    actually responded; analytics treats them as first-response evidence.
    """

    event_type: ApplicationEventType
    summary: str | None = Field(default=None, max_length=1000)

    @field_validator("summary")
    @classmethod
    def _summary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class ArchiveIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("reason")
    @classmethod
    def _reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    status: ApplicationStatus
    applied_at: date | None
    follow_up_due_at: date | None = None
    next_step: str | None
    archived_at: datetime | None = None
    archive_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    job: JobOut | None = None


class NoteIn(BaseModel):
    body: str = Field(min_length=1)

    @field_validator("body")
    @classmethod
    def _non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("body must not be blank")
        return value.strip()


class NotePatch(BaseModel):
    body: str = Field(min_length=1)

    _body = field_validator("body")(NoteIn._non_blank.__func__)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    body: str
    created_at: datetime


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    skip: int
    limit: int


class StatsOut(BaseModel):
    total_jobs: int
    total_companies: int
    total_applications: int
    by_status: dict[str, int]
    by_stage: dict[str, int] = Field(default_factory=dict)
    upcoming_deadlines_7d: int
    overdue_deadlines: int = 0
    employer_deadlines_due_soon: int = 0
    employer_deadlines_overdue: int = 0
    follow_ups_due_soon: int = 0
    follow_ups_overdue: int = 0
    timezone: str = "Asia/Dhaka"
    active_applications: int = 0
    closed_applications: int = 0
    archived_count: int = 0
    total_applications_including_archived: int = 0


class QuickAddIn(BaseModel):
    role_title: str = Field(min_length=1, max_length=255)
    company_name: str = Field(min_length=1, max_length=255)
    stage: ApplicationStatus = ApplicationStatus.saved
    location: str | None = Field(default=None, max_length=255)
    work_mode: WorkMode | None = None
    tags: list[str] = Field(default_factory=list)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=3)
    industry: str | None = Field(default=None, max_length=120)
    job_function: str | None = Field(default=None, max_length=120)
    job_url: str | None = None
    job_deadline: date | None = None
    applied_date: date | None = None
    next_step: str | None = None
    follow_up_due_at: date | None = None
    description: str | None = Field(default=None, max_length=10000)
    initial_note: str | None = None

    _tags = field_validator("tags")(_clean_tags)
    _currency = field_validator("currency")(_clean_currency)
    _description = field_validator("description")(_clean_description)
    _industry = field_validator("industry")(_clean_optional_label)
    _job_function = field_validator("job_function")(_clean_optional_label)

    @field_validator("role_title", "company_name")
    @classmethod
    def _required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value

    @field_validator("initial_note", "next_step", "job_url", "location")
    @classmethod
    def _optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @model_validator(mode="after")
    def _salary_order(self):
        if self.salary_min is not None and self.salary_max is not None and self.salary_max < self.salary_min:
            raise ValueError("salary_max must be >= salary_min")
        if self.currency is None and (self.salary_min is not None or self.salary_max is not None):
            self.currency = "BDT"
        return self


class PossibleDuplicateOut(BaseModel):
    job_id: int
    application_id: int | None = None
    title: str
    company_name: str | None = None
    source_url: str | None = None
    stage: str | None = None
    match_reason: str


class QuickAddOut(BaseModel):
    company_id: int
    company_name: str
    job_id: int
    application_id: int
    note_id: int | None = None
    stage: ApplicationStatus
    applied_date: date | None = None
    possible_duplicates: list[PossibleDuplicateOut] = Field(default_factory=list)
    idempotent_replay: bool = False


class ApplicationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    application_id: int
    event_type: str
    from_stage: str | None
    to_stage: str | None
    summary: str
    occurred_at: datetime
