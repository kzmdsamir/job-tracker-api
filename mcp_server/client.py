"""Read-only HTTP client for the Job Tracker API.

The MCP process has no database access. It calls the deployed FastAPI REST
API with a scoped personal access token supplied through the environment.
"""

from __future__ import annotations

import asyncio
import os
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

MAX_LIMIT = 50
DEFAULT_LIMIT = 20
_RETRY_STATUSES = {502, 503, 504}


class TrackerError(RuntimeError):
    """Safe, user-facing API error. Never includes the PAT."""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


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


def _job(value: Any) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    return {
        "id": value.get("id"),
        "title": _clean_text(value.get("title"), 255),
        "company": _company(value.get("company")),
        "location": _clean_text(value.get("location"), 255),
        "salary_min": value.get("salary_min"),
        "salary_max": value.get("salary_max"),
        "source_url": _clean_text(value.get("source_url"), 1000),
        "job_deadline": value.get("deadline"),
    }


def _application(value: Any) -> dict[str, Any]:
    value = value if isinstance(value, dict) else {}
    return {
        "application_id": value.get("id"),
        "stage": value.get("status"),
        "applied_date": value.get("applied_at"),
        "next_step": _clean_text(value.get("next_step")),
        "job": _job(value.get("job")),
        "created_at": value.get("created_at"),
        "updated_at": value.get("updated_at"),
    }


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
            timezone_name=os.getenv("JOB_TRACKER_TIMEZONE", "Asia/Dhaka"),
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
                    detail = "Job Tracker API request failed"
                    try:
                        payload = response.json()
                        if isinstance(payload, dict) and payload.get("detail"):
                            detail = str(payload["detail"])[:300]
                    except ValueError:
                        pass
                    raise TrackerError(detail, response.status_code)
                try:
                    return response.json()
                except ValueError as exc:
                    raise TrackerError("Job Tracker API returned invalid JSON") from exc
            await asyncio.sleep(0.5 * (2**attempt))
        raise TrackerError("Job Tracker API is unavailable") from last_error

    async def get_tracker_identity(self) -> dict[str, Any]:
        data = await self._get("/auth/me")
        return {
            "user_id": data.get("id"),
            "email": data.get("email"),
            "full_name": data.get("full_name"),
            "auth_type": data.get("auth_type"),
            "scopes": data.get("scopes") or [],
        }

    async def get_pipeline_summary(self) -> dict[str, Any]:
        data = await self._get("/stats")
        return {
            "total_jobs": data.get("total_jobs", 0),
            "total_companies": data.get("total_companies", 0),
            "total_applications": data.get("total_applications", 0),
            "active_applications": data.get("active_applications", 0),
            "closed_applications": data.get("closed_applications", 0),
            "by_stage": data.get("by_status") or {},
            "upcoming_job_deadlines_0_7_days": data.get(
                "upcoming_deadlines_7d", 0
            ),
            "overdue_job_deadlines": data.get("overdue_deadlines", 0),
            "follow_up_due_at_persisted": False,
            "note": (
                "Counts only. Response-rate analytics require application "
                "event history; follow_up_due_at is not persisted server-side yet."
            ),
        }

    async def search_applications(
        self,
        query: str | None = None,
        stage: str | None = None,
        company: str | None = None,
        limit: int = DEFAULT_LIMIT,
        offset: int = 0,
    ) -> dict[str, Any]:
        bounded_limit = _clamp_limit(limit)
        bounded_offset = max(0, int(offset))
        data = await self._get(
            "/applications",
            {
                "q": query,
                "status": stage,
                "company": company,
                "skip": bounded_offset,
                "limit": bounded_limit,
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
        return {
            **_application(application),
            "notes": notes,
            "notes_total": notes_page.get("total", len(notes)),
            "notes_truncated": int(notes_page.get("total", len(notes))) > len(notes),
            "untrusted_text_fields": ["next_step", "notes[].body"],
        }

    async def get_upcoming_deadlines(
        self,
        days_ahead: int = 7,
        include_overdue: bool = True,
        limit: int = DEFAULT_LIMIT,
    ) -> dict[str, Any]:
        bounded_days = max(0, min(int(days_ahead), 90))
        bounded_limit = _clamp_limit(limit)
        today = datetime.now(self.timezone).date()
        upcoming_page = await self._get(
            "/jobs",
            {
                "deadline_from": today.isoformat(),
                "deadline_to": (today + timedelta(days=bounded_days)).isoformat(),
                "sort": "deadline",
                "skip": 0,
                "limit": bounded_limit,
            },
        )
        overdue_page: dict[str, Any] = {"items": [], "total": 0}
        if include_overdue:
            overdue_page = await self._get(
                "/jobs",
                {
                    "deadline_to": (today - timedelta(days=1)).isoformat(),
                    "sort": "deadline",
                    "skip": 0,
                    "limit": bounded_limit,
                },
            )

        def deadline_item(job: dict[str, Any], kind: str) -> dict[str, Any]:
            raw_deadline = job.get("deadline")
            try:
                deadline = date.fromisoformat(str(raw_deadline))
                days = (deadline - today).days
            except ValueError:
                days = None
            clean_job = _job(job)
            return {
                "kind": kind,
                "job_id": clean_job["id"],
                "title": clean_job["title"],
                "company": clean_job["company"],
                "job_deadline": raw_deadline,
                "days_from_today": days,
            }

        overdue_items = [
            deadline_item(job, "overdue")
            for job in overdue_page.get("items", [])
            if isinstance(job, dict)
        ]
        upcoming_items = [
            deadline_item(job, "upcoming")
            for job in upcoming_page.get("items", [])
            if isinstance(job, dict)
        ]
        items = (overdue_items + upcoming_items)[:bounded_limit]
        return {
            "today": today.isoformat(),
            "timezone": str(self.timezone),
            "days_ahead": bounded_days,
            "items": items,
            "overdue_total": int(overdue_page.get("total", len(overdue_items))),
            "upcoming_total": int(
                upcoming_page.get("total", len(upcoming_items))
            ),
            "limit": bounded_limit,
            "has_more": (
                int(overdue_page.get("total", 0))
                + int(upcoming_page.get("total", 0))
                > len(items)
            ),
            "follow_up_due_at_persisted": False,
            "note": "Employer job_deadline only; follow_up_due_at is not persisted server-side yet.",
        }
