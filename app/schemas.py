from datetime import date, datetime, timezone
from enum import Enum

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ApplicationStatus(str, Enum):
    saved = "saved"
    applied = "applied"
    screening = "screening"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"
    accepted = "accepted"


def _clean_email(value: str) -> str:
    value = value.strip().lower()
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        raise ValueError("invalid email")
    return value


class RegisterIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)

    _email = field_validator("email")(_clean_email)


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(min_length=1, max_length=128)

    _email = field_validator("email")(_clean_email)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str | None
    created_at: datetime
    auth_type: str | None = None
    scopes: list[str] | None = None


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

    @model_validator(mode="after")
    def _salary_order(self):
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max must be >= salary_min")
        return self


class JobPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    company_id: int | None = None
    location: str | None = Field(default=None, max_length=255)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    source_url: str | None = None
    deadline: date | None = None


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
    created_at: datetime
    company: CompanyOut | None = None


class ApplicationIn(BaseModel):
    job_id: int
    status: ApplicationStatus = ApplicationStatus.applied
    applied_at: date | None = None
    next_step: str | None = None


class ApplicationPatch(BaseModel):
    status: ApplicationStatus | None = None
    applied_at: date | None = None
    next_step: str | None = None


class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    status: ApplicationStatus
    applied_at: date | None
    next_step: str | None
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
    upcoming_deadlines_7d: int
    overdue_deadlines: int = 0
    active_applications: int = 0
    closed_applications: int = 0
