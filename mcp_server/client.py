"""HTTP client for the Job Tracker API.

The MCP process has no database access. It calls the deployed FastAPI REST
API with a scoped personal access token supplied through the environment.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

MAX_LIMIT = 50
DEFAULT_LIMIT = 20
_RETRY_STATUSES = {502, 503, 504}


_ERROR_CODES = {
    400: "bad_request", 401: "unauthorized", 403: "forbidden",
    404: "not_found", 409: "conflict", 413: "payload_too_large",
    422: "validation_error", 429: "rate_limited", 503: "unavailable",
}


def error_envelope(status_code: int | None, message: str) -> dict[str, Any]:
    """Same structured error shape as remote /mcp."""
    status = int(status_code or 503)
    return {"error": {
        "code": _ERROR_CODES.get(status, "error"),
        "message": message,
        "status": status,
    }}


class TrackerError(RuntimeError):
    """Safe, user-facing API error. Never includes the PAT."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.envelope = error_envelope(status_code, message)


def _clamp_limit(limit: int) -> int:
    return max(1, min(int(limit), MAX_LIMIT))


def _clean_text(value: Any, max_length: int = 1000) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text[:max_length] if text else None


def _company(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    return {
        "id": value.get("id"),
        "name": _clean_text(value.get("name"), 255),
        "location": _clean_text(value.get("location"), 255),
        "website": _clean_text(value.get("website"), 1000),
    }


def _tags(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        tag
        for tag in (_clean_text(item, 64) for item in value[:20])
        if tag
    ]


def _job(value: Any, *, include_description: bool = False) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    job = {
        "id": value.get("id"),
        "title": _clean_text(value.get("title"), 255),
        "company": _company(value.get("company")),
        "location": _clean_text(value.get("location"), 255),
        "work_mode": value.get("work_mode"),
        "tags": _tags(value.get("tags")),
        "salary_min": value.get("salary_min"),
        "salary_max": value.get("salary_max"),
        "currency": _clean_text(value.get("currency"), 3),
        "source_url": _clean_text(value.get("source_url"), 1000),
        "job_deadline": value.get("deadline"),
    }
    if include_description:
        job["description"] = _clean_text(value.get("description"), 10000)
    return job


def _application(
    value: Any, *, include_description: bool = False
) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    job = _job(value.get("job"), include_description=include_description)
    return {
        "application_id": value.get("id"),
        "stage": value.get("status"),
        "applied_date": value.get("applied_at"),
        "follow_up_due_at": value.get("follow_up_due_at"),
        "next_step": _clean_text(value.get("next_step")),
        "archived_at": value.get("archived_at"),
        "archive_reason": _clean_text(value.get("archive_reason"), 500),
        "work_mode": job["work_mode"],
        "tags": job["tags"],
        "currency": job["currency"],
        "job_deadline": job["job_deadline"],
        "job": job,
        "created_at": value.get("created_at"),
        "updated_at": value.get("updated_at"),
    }


def _response_error(response: httpx.Response) -> TrackerError:
    detail = "Job Tracker API request failed"
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict) and error.get("message"):
                detail = str(error["message"])[:300]
            elif payload.get("detail"):
                detail = str(payload["detail"])[:300]
    except ValueError:
        pass
    return TrackerError(detail, response.status_code)


class JobTrackerClient:
    def __init__(
        self,
        api_url: str,
        pat: str,
        *,
        timeout: float = 35.0,
        transport: httpx.AsyncBaseTransport | None = None,
        timezone_name: str = "Asia/Dhaka",
    ):
        if not api_url.strip():
            raise TrackerError("JOB_TRACKER_API_URL is not configured")
        if not pat.strip():
            raise TrackerError("JOB_TRACKER_PAT is not configured")
        self.api_url = api_url.rstrip("/")
        self._pat = pat.strip()
        self.timeout = timeout
        self.transport = transport
        try:
            self.timezone = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError:
            self.timezone = ZoneInfo("Asia/Dhaka")

    @classmethod
    def from_env(cls) -> "JobTrackerClient":
        return cls(
            os.getenv("JOB_TRACKER_API_URL", "https://job-tracker-api-n9h5.onrender.com"),
            os.getenv("JOB_TRACKER_PAT", ""),
            timezone_name="Asia/Dhaka",
        )

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        clean_params = {
            key: value for key, value in (params or {}).items() if value is not None
        }
        last_error: Exception | None = None
        # Bounded retry for safe reads only. 401/403 are never retried.
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(
                    base_url=self.api_url,
                    timeout=self.timeout,
                    transport=self.transport,
                    headers={"Authorization": f"Bearer {self._pat}"},
                ) as client:
                    response = await client.get(path, params=clean_params)
            except httpx.TimeoutException as exc:
                last_error = exc
                if attempt == 2:
                    raise TrackerError(
                        "Job Tracker API timed out; read result is unavailable"
                    ) from exc
            except httpx.HTTPError as exc:
                raise TrackerError("Could not reach Job Tracker API") from exc
            else:
                if response.status_code in _RETRY_STATUSES and attempt < 2:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                if response.status_code >= 400:
                    raise _response_error(response)
                try:
                    return response.json()
                except ValueError as exc:
                    raise TrackerError("Job Tracker API returned invalid JSON") from exc
            await asyncio.sleep(0.5 * (2**attempt))
        raise TrackerError("Job Tracker API is unavailable") from last_error


    async def _write(self, method: str, path: str, payload: dict[str, Any],
                     *, idempotency_key: str | None = None) -> dict[str, Any]:
        """One write attempt; retry only with the exact same idempotency key.

        Timeout/gateway uncertainty returns status=uncertain instead of
        claiming success or blindly re-creating a record.
        """
        headers = {"Authorization": f"Bearer {self._pat}"}
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        attempts = 2 if idempotency_key else 1
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(base_url=self.api_url, timeout=self.timeout,
                                             transport=self.transport, headers=headers) as client:
                    response = await client.request(method, path, json=payload)
            except (httpx.TimeoutException, httpx.HTTPError):
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.5)
                    continue
                return {"status": "uncertain", "idempotency_key": idempotency_key,
                        "message": "Write timed out without confirmation. Do not claim success or blindly re-create; verify current state first, and retry only with the exact same Idempotency-Key."}
            if response.status_code in _RETRY_STATUSES:
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.5)
                    continue
                return {"status": "uncertain", "idempotency_key": idempotency_key,
                        "message": "Write outcome is uncertain (gateway error). Do not claim success or blindly re-create; verify current state first, and retry only with the exact same Idempotency-Key."}
            if response.status_code >= 400:
                raise _response_error(response)
            try:
                data = response.json()
            except ValueError as exc:
                raise TrackerError("Job Tracker API returned invalid JSON") from exc
            return data if isinstance(data, dict) else {"result": data}
        return {"status": "uncertain", "idempotency_key": idempotency_key,
                "message": "Write outcome is uncertain; verify before retrying."}

    async def quick_add_application(self, role_title: str, company_name: str, stage: str = "saved",
                                    location: str | None = None, work_mode: str | None = None,
                                    tags: list[str] | None = None, salary_min: int | None = None,
                                    salary_max: int | None = None, currency: str | None = None,
                                    job_url: str | None = None, job_deadline: str | None = None,
                                    applied_date: str | None = None, next_step: str | None = None,
                                    follow_up_due_at: str | None = None, description: str | None = None,
                                    initial_note: str | None = None,
                                    idempotency_key: str | None = None) -> dict[str, Any]:
        key = (idempotency_key or "").strip() or str(uuid.uuid4())
        payload = {k: v for k, v in {
            "role_title": role_title, "company_name": company_name, "stage": stage,
            "location": location, "work_mode": work_mode, "tags": tags or [],
            "salary_min": salary_min, "salary_max": salary_max, "currency": currency,
            "job_url": job_url, "job_deadline": job_deadline, "applied_date": applied_date,
            "next_step": next_step, "follow_up_due_at": follow_up_due_at,
            "description": description, "initial_note": initial_note,
        }.items() if v is not None}
        result = await self._write("POST", "/jobs/quick-add", payload, idempotency_key=key)
        result.setdefault("idempotency_key", key)
        if result.get("status") != "uncertain":
            result["status"] = "created"
        return result

    async def move_application_stage(self, application_id: int, new_stage: str,
                                     applied_date: str | None = None, next_step: str | None = None,
                                     reason: str | None = None) -> dict[str, Any]:
        payload = {k: v for k, v in {"status": new_stage, "applied_at": applied_date,
                   "next_step": next_step, "reason": reason}.items() if v is not None}
        result = await self._write("PATCH", f"/applications/{int(application_id)}", payload)
        return result if result.get("status") == "uncertain" else _application(result)

    async def update_job_details(self, job_id: int, title: str | None = None,
                                 location: str | None = None, work_mode: str | None = None,
                                 tags: list[str] | None = None, salary_min: int | None = None,
                                 salary_max: int | None = None, currency: str | None = None,
                                 job_url: str | None = None, job_deadline: str | None = None,
                                 description: str | None = None) -> dict[str, Any]:
        payload = {k: v for k, v in {"title": title, "location": location, "work_mode": work_mode,
                   "tags": tags, "salary_min": salary_min, "salary_max": salary_max,
                   "currency": currency, "source_url": job_url, "deadline": job_deadline,
                   "description": description}.items() if v is not None}
        result = await self._write("PATCH", f"/jobs/{int(job_id)}", payload)
        return result if result.get("status") == "uncertain" else _job(result, include_description=True)

    async def set_follow_up(self, application_id: int, next_step: str,
                            follow_up_due_at: str | None = None) -> dict[str, Any]:
        payload = {"next_step": next_step}
        if follow_up_due_at is not None:
            payload["follow_up_due_at"] = follow_up_due_at
        result = await self._write("PATCH", f"/applications/{int(application_id)}", payload)
        return result if result.get("status") == "uncertain" else _application(result)

    async def add_application_note(self, application_id: int, content: str) -> dict[str, Any]:
        result = await self._write("POST", f"/applications/{int(application_id)}/notes", {"body": content})
        if result.get("status") == "uncertain":
            return result
        return {"id": result.get("id"), "application_id": result.get("application_id"),
                "body": _clean_text(result.get("body"), 2000), "created_at": result.get("created_at")}

    async def get_tracker_identity(self) -> dict[str, Any]:
        data = await self._get("/auth/me")
        return {
            "user_id": data.get("id"),
            "email": data.get("email"),
            "full_name": data.get("full_name"),
            "auth_type": data.get("auth_type"),
            "scopes": data.get("scopes") or [],
            "timezone": data.get("timezone") or "Asia/Dhaka",
        }

    async def _user_timezone(self) -> ZoneInfo:
        identity = await self.get_tracker_identity()
        try:
            return ZoneInfo(str(identity.get("timezone") or "Asia/Dhaka"))
        except (ZoneInfoNotFoundError, ValueError):
            return ZoneInfo("Asia/Dhaka")

    async def get_pipeline_summary(self) -> dict[str, Any]:
        """Exact remote get_pipeline_summary shape, plus legacy aliases."""
        data = await self._get("/stats")
        by_stage = data.get("by_stage") or data.get("by_status") or {}
        summary = {
            "total_jobs": data.get("total_jobs", 0),
            "total_companies": data.get("total_companies", 0),
            "total_applications": data.get("total_applications", 0),
            "by_status": by_stage,
            "by_stage": by_stage,
            "upcoming_deadlines_7d": data.get("upcoming_deadlines_7d", 0),
            "overdue_deadlines": data.get("overdue_deadlines", 0),
            "employer_deadlines_due_soon": data.get(
                "employer_deadlines_due_soon",
                data.get("upcoming_deadlines_7d", 0),
            ),
            "employer_deadlines_overdue": data.get(
                "employer_deadlines_overdue", data.get("overdue_deadlines", 0)
            ),
            "follow_ups_due_soon": data.get("follow_ups_due_soon", 0),
            "follow_ups_overdue": data.get("follow_ups_overdue", 0),
            "timezone": data.get("timezone") or "Asia/Dhaka",
            "active_applications": data.get("active_applications", 0),
            "closed_applications": data.get("closed_applications", 0),
            "archived_count": data.get("archived_count", 0),
            "total_applications_including_archived": data.get(
                "total_applications_including_archived",
                data.get("total_applications", 0) + data.get("archived_count", 0),
            ),
        }
        # Backward-compatible local aliases.
        summary["upcoming_job_deadlines_0_7_days"] = summary["upcoming_deadlines_7d"]
        summary["overdue_job_deadlines"] = summary["overdue_deadlines"]
        summary["follow_up_due_at_persisted"] = True
        summary["note"] = (
            "Counts only. Employer deadlines and personal follow-ups "
            "are reported separately; response-rate analytics require "
            "application event history."
        )
        return summary

    async def search_applications(
        self,
        query: str | None = None,
        stage: str | None = None,
        company: str | None = None,
        work_mode: str | None = None,
        tag: str | None = None,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
        include_archived: bool = False,
    ) -> dict[str, Any]:
        bounded_limit = _clamp_limit(limit)
        bounded_offset = max(0, int(offset))
        data = await self._get(
            "/applications",
            {
                "q": query,
                "status": stage,
                "company": company,
                "work_mode": work_mode,
                "tag": tag,
                "skip": bounded_offset,
                "limit": bounded_limit,
                "include_archived": "true" if include_archived else None,
            },
        )
        items = [_application(item) for item in data.get("items", [])]
        total = int(data.get("total", len(items)))
        return {
            "items": items,
            "total": total,
            "limit": bounded_limit,
            "offset": bounded_offset,
            "has_more": bounded_offset + len(items) < total,
        }

    async def get_application_details(
        self, application_id: int
    ) -> dict[str, Any]:
        if int(application_id) <= 0:
            raise TrackerError("application_id must be positive")
        application = await self._get(f"/applications/{int(application_id)}")
        notes_page = await self._get(
            f"/applications/{int(application_id)}/notes",
            {"skip": 0, "limit": MAX_LIMIT},
        )
        notes = [
            {
                "id": note.get("id"),
                "body": _clean_text(note.get("body"), 2000),
                "created_at": note.get("created_at"),
                "untrusted_text": True,
            }
            for note in notes_page.get("items", [])
            if isinstance(note, dict)
        ]
        try:
            events_page = await self._get(
                f"/applications/{int(application_id)}/events", {"skip": 0, "limit": 10}
            )
            events = [
                {"id": e.get("id"), "event_type": e.get("event_type"),
                 "from_stage": e.get("from_stage"), "to_stage": e.get("to_stage"),
                 "summary": _clean_text(e.get("summary")), "occurred_at": e.get("occurred_at")}
                for e in events_page.get("items", []) if isinstance(e, dict)
            ]
            events_total = events_page.get("total", len(events))
        except TrackerError as exc:
            if exc.status_code != 404:
                raise
            events, events_total = [], 0
        return {
            **_application(application, include_description=True),
            "events": events,
            "events_total": events_total,
            "notes": notes,
            "notes_total": notes_page.get("total", len(notes)),
            "notes_truncated": int(notes_page.get("total", len(notes))) > len(notes),
            "untrusted_text_fields": [
                "next_step",
                "job.description",
                "notes[].body",
            ],
        }

    async def get_upcoming_deadlines(
        self,
        days_ahead: int = 7,
        include_overdue: bool = True,
        limit: int = DEFAULT_LIMIT,
    ) -> dict[str, Any]:
        """Exact remote shape via GET /deadlines (shared service)."""
        bounded_days = max(0, min(int(days_ahead), 90))
        bounded_limit = _clamp_limit(limit)
        try:
            data = await self._get("/deadlines", {
                "days_ahead": bounded_days,
                "include_overdue": "true" if include_overdue else "false",
                "limit": bounded_limit,
            })
        except TrackerError as exc:
            if exc.status_code != 404:
                raise
            # Older backend without /deadlines: legacy multi-call shape.
            return await self._get_upcoming_deadlines_legacy(
                days_ahead=bounded_days,
                include_overdue=include_overdue,
                limit=bounded_limit,
            )
        return data if isinstance(data, dict) else {"result": data}

    async def _get_upcoming_deadlines_legacy(
        self,
        days_ahead: int = 7,
        include_overdue: bool = True,
        limit: int = DEFAULT_LIMIT,
    ) -> dict[str, Any]:
        bounded_days = max(0, min(int(days_ahead), 90))
        bounded_limit = _clamp_limit(limit)
        user_zone = await self._user_timezone()
        today = datetime.now(user_zone).date()
        end = today + timedelta(days=bounded_days)
        yesterday = today - timedelta(days=1)

        employer_upcoming = await self._get(
            "/jobs",
            {
                "deadline_from": today.isoformat(),
                "deadline_to": end.isoformat(),
                "sort": "deadline",
                "skip": 0,
                "limit": bounded_limit,
            },
        )
        follow_upcoming = await self._get(
            "/applications",
            {
                "follow_up_from": today.isoformat(),
                "follow_up_to": end.isoformat(),
                "sort": "follow_up",
                "skip": 0,
                "limit": bounded_limit,
            },
        )
        employer_overdue: dict[str, Any] = {"items": [], "total": 0}
        follow_overdue: dict[str, Any] = {"items": [], "total": 0}
        if include_overdue:
            employer_overdue = await self._get(
                "/jobs",
                {
                    "deadline_to": yesterday.isoformat(),
                    "sort": "deadline",
                    "skip": 0,
                    "limit": bounded_limit,
                },
            )
            follow_overdue = await self._get(
                "/applications",
                {
                    "follow_up_to": yesterday.isoformat(),
                    "sort": "follow_up",
                    "skip": 0,
                    "limit": bounded_limit,
                },
            )

        def days_from(raw: Any) -> int | None:
            try:
                return (date.fromisoformat(str(raw)) - today).days
            except ValueError:
                return None

        def employer_item(job: dict[str, Any], kind: str) -> dict[str, Any]:
            clean = _job(job)
            return {
                "type": "employer_deadline",
                "kind": kind,
                "job_id": clean["id"],
                "title": clean["title"],
                "company": clean["company"],
                "work_mode": clean["work_mode"],
                "tags": clean["tags"],
                "currency": clean["currency"],
                "job_deadline": clean["job_deadline"],
                "days_from_today": days_from(clean["job_deadline"]),
            }

        def follow_item(app: dict[str, Any], kind: str) -> dict[str, Any]:
            clean = _application(app)
            return {
                "type": "follow_up",
                "kind": kind,
                "application_id": clean["application_id"],
                "stage": clean["stage"],
                "title": clean["job"]["title"],
                "company": clean["job"]["company"],
                "work_mode": clean["work_mode"],
                "tags": clean["tags"],
                "currency": clean["currency"],
                "job_deadline": clean["job_deadline"],
                "follow_up_due_at": clean["follow_up_due_at"],
                "next_step": clean["next_step"],
                "days_from_today": days_from(clean["follow_up_due_at"]),
            }

        employer_items = [
            employer_item(job, "overdue")
            for job in employer_overdue.get("items", [])
            if isinstance(job, dict)
        ] + [
            employer_item(job, "upcoming")
            for job in employer_upcoming.get("items", [])
            if isinstance(job, dict)
        ]
        follow_items = [
            follow_item(app, "overdue")
            for app in follow_overdue.get("items", [])
            if isinstance(app, dict)
            and app.get("status") not in {"rejected", "accepted"}
        ] + [
            follow_item(app, "upcoming")
            for app in follow_upcoming.get("items", [])
            if isinstance(app, dict)
            and app.get("status") not in {"rejected", "accepted"}
        ]
        employer_items = employer_items[:bounded_limit]
        follow_items = follow_items[:bounded_limit]
        employer_total = int(employer_overdue.get("total", 0)) + int(
            employer_upcoming.get("total", 0)
        )
        follow_total = int(follow_overdue.get("total", 0)) + int(
            follow_upcoming.get("total", 0)
        )
        return {
            "today": today.isoformat(),
            "timezone": str(user_zone),
            "days_ahead": bounded_days,
            "employer_deadlines": employer_items,
            "follow_ups": follow_items,
            "employer_deadlines_total": employer_total,
            "follow_ups_total": follow_total,
            "overdue_total": int(employer_overdue.get("total", 0))
            + int(follow_overdue.get("total", 0)),
            "upcoming_total": int(employer_upcoming.get("total", 0))
            + int(follow_upcoming.get("total", 0)),
            "limit": bounded_limit,
            "has_more": employer_total > len(employer_items)
            or follow_total > len(follow_items),
            "follow_up_due_at_persisted": True,
            "note": (
                "Employer deadlines (jobs.deadline) and personal follow-ups "
                "(applications.follow_up_due_at) are separate sections, "
                "computed in the user's stored timezone."
            ),
        }


    # ---------------------------------------------------------- Phase 5
    async def get_pipeline_analytics(
        self, window_days: int = 30, stale_days: int = 14
    ) -> dict[str, Any]:
        """Event-backed analytics from GET /analytics/overview."""
        data = await self._get("/analytics/overview", {
            "window_days": int(window_days), "stale_days": int(stale_days),
        })
        return data if isinstance(data, dict) else {"result": data}

    async def get_daily_triage(self, stale_days: int = 14) -> dict[str, Any]:
        data = await self._get("/analytics/daily-triage", {
            "stale_days": int(stale_days),
        })
        return data if isinstance(data, dict) else {"result": data}

    async def archive_application(
        self, application_id: int, reason: str | None = None
    ) -> dict[str, Any]:
        """Soft-archive via REST; reversible, never a hard delete."""
        result = await self._write(
            "POST", f"/applications/{int(application_id)}/archive",
            {"reason": reason} if reason else {},
        )
        return result if result.get("status") == "uncertain" else _application(result)
