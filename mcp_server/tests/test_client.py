import asyncio
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from client import JobTrackerClient, TrackerError  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def test_search_bounds_pagination_and_no_user_id_param():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": 1,
                        "status": "applied",
                        "applied_at": "2026-12-23",
                        "next_step": "Wait",
                        "job": {
                            "id": 2,
                            "title": "Backend Developer",
                            "deadline": "2027-01-04",
                            "company": {"id": 3, "name": "Example Co"},
                        },
                    }
                ],
                "total": 60,
            },
        )

    client = JobTrackerClient(
        "https://api.example.test",
        "jt_pat_test",
        transport=httpx.MockTransport(handler),
    )
    result = run(client.search_applications(limit=500, offset=-2))
    assert result["limit"] == 50
    assert result["offset"] == 0
    assert result["has_more"] is True
    assert "limit=50" in seen["url"]
    assert "user_id" not in seen["url"]
    assert seen["auth"] == "Bearer jt_pat_test"


def test_retry_only_safe_gateway_and_never_401():
    calls = {"count": 0}

    def flaky(request):
        calls["count"] += 1
        if calls["count"] < 3:
            return httpx.Response(503, json={"detail": "cold start"})
        return httpx.Response(200, json={"id": 1, "email": "a@example.com"})

    client = JobTrackerClient(
        "https://api.example.test",
        "jt_pat_test",
        transport=httpx.MockTransport(flaky),
    )
    assert run(client.get_tracker_identity())["user_id"] == 1
    assert calls["count"] == 3

    calls["count"] = 0

    def unauthorized(request):
        calls["count"] += 1
        return httpx.Response(401, json={"detail": "Invalid or expired token"})

    client = JobTrackerClient(
        "https://api.example.test",
        "jt_pat_bad",
        transport=httpx.MockTransport(unauthorized),
    )
    with pytest.raises(TrackerError) as exc:
        run(client.get_tracker_identity())
    assert exc.value.status_code == 401
    assert calls["count"] == 1
    assert "jt_pat_bad" not in str(exc.value)


def test_timeout_reports_unavailable():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    client = JobTrackerClient(
        "https://api.example.test",
        "jt_pat_test",
        transport=httpx.MockTransport(timeout),
    )
    with pytest.raises(TrackerError, match="timed out"):
        run(client.get_pipeline_summary())


def test_phase2_search_filters_and_persisted_fields():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": 7,
                        "status": "applied",
                        "applied_at": "2026-12-25",
                        "follow_up_due_at": "2026-12-29",
                        "next_step": "Wait",
                        "job": {
                            "id": 8,
                            "title": "Backend Engineer",
                            "work_mode": "remote",
                            "tags": ["python", "fastapi"],
                            "currency": "BDT",
                            "deadline": "2027-01-04",
                            "company": {"id": 3, "name": "Example Co"},
                        },
                    }
                ],
                "total": 1,
            },
        )

    client = JobTrackerClient(
        "https://api.example.test",
        "jt_pat_test",
        transport=httpx.MockTransport(handler),
    )
    result = run(
        client.search_applications(work_mode="remote", tag="python")
    )
    assert "work_mode=remote" in seen["url"]
    assert "tag=python" in seen["url"]
    item = result["items"][0]
    assert item["work_mode"] == "remote"
    assert item["tags"] == ["python", "fastapi"]
    assert item["currency"] == "BDT"
    assert item["job_deadline"] == "2027-01-04"
    assert item["follow_up_due_at"] == "2026-12-29"


def test_phase2_deadlines_are_separate_sections():
    def handler(request):
        path = request.url.path
        params = dict(request.url.params)
        if path == "/deadlines":
            # Older backend: client must fall back to legacy multi-call.
            return httpx.Response(404, json={"detail": "Not Found"})
        if path == "/auth/me":
            return httpx.Response(
                200,
                json={
                    "id": 1,
                    "email": "a@example.com",
                    "timezone": "Asia/Dhaka",
                    "scopes": ["tracker:read"],
                },
            )
        if path == "/jobs" and "deadline_from" in params:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 2,
                            "title": "Role",
                            "deadline": "2999-01-01",
                            "work_mode": "hybrid",
                            "tags": ["go"],
                            "currency": "USD",
                            "company": {"id": 3, "name": "Example Co"},
                        }
                    ],
                    "total": 1,
                },
            )
        if path == "/applications" and "follow_up_from" in params:
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 9,
                            "status": "applied",
                            "follow_up_due_at": "2999-01-02",
                            "next_step": "Follow up",
                            "job": {
                                "id": 2,
                                "title": "Role",
                                "deadline": "2999-01-01",
                                "company": {"id": 3, "name": "Example Co"},
                            },
                        }
                    ],
                    "total": 1,
                },
            )
        return httpx.Response(200, json={"items": [], "total": 0})

    client = JobTrackerClient(
        "https://api.example.test",
        "jt_pat_test",
        transport=httpx.MockTransport(handler),
    )
    result = run(client.get_upcoming_deadlines(days_ahead=7, limit=20))
    assert result["timezone"] == "Asia/Dhaka"
    assert result["follow_up_due_at_persisted"] is True
    assert result["employer_deadlines"][0]["type"] == "employer_deadline"
    assert result["employer_deadlines"][0]["job_deadline"] == "2999-01-01"
    assert result["follow_ups"][0]["type"] == "follow_up"
    assert result["follow_ups"][0]["follow_up_due_at"] == "2999-01-02"


def test_phase3_quick_add_sends_idempotency_key_and_retries_same_key():
    keys = []
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        keys.append(request.headers["idempotency-key"])
        if calls["count"] == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(201, json={"company_id": 1, "job_id": 2, "application_id": 3,
                                         "stage": "saved", "possible_duplicates": []})

    client = JobTrackerClient("https://api.example.test", "jt_pat_test",
                              transport=httpx.MockTransport(handler))
    result = run(client.quick_add_application("Backend Engineer", "Example Co",
                                              idempotency_key="fixed-key"))
    assert result["status"] == "created"
    assert result["idempotency_key"] == "fixed-key"
    assert keys == ["fixed-key", "fixed-key"]


def test_phase3_write_timeout_without_key_is_uncertain_no_retry():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        raise httpx.ReadTimeout("slow", request=request)

    client = JobTrackerClient("https://api.example.test", "jt_pat_test",
                              transport=httpx.MockTransport(handler))
    result = run(client.move_application_stage(5, "screening"))
    assert result["status"] == "uncertain"
    assert "Do not claim success" in result["message"]
    assert calls["count"] == 1


def test_phase3_details_include_events():
    def handler(request):
        if request.url.path.endswith("/events"):
            return httpx.Response(200, json={"items": [{"id": 1, "event_type": "created",
                                        "from_stage": None, "to_stage": "saved",
                                        "summary": "Application created", "occurred_at": "2026-12-26T00:00:00Z"}], "total": 1})
        if request.url.path.endswith("/notes"):
            return httpx.Response(200, json={"items": [], "total": 0})
        return httpx.Response(200, json={"id": 5, "status": "saved", "job": {"id": 6, "title": "Role"}})

    client = JobTrackerClient("https://api.example.test", "jt_pat_test",
                              transport=httpx.MockTransport(handler))
    result = run(client.get_application_details(5))
    assert result["events"][0]["event_type"] == "created"
    assert result["events_total"] == 1


def test_phase5_analytics_triage_archive_and_search_archived():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        path = request.url.path
        if path == "/analytics/overview":
            return httpx.Response(200, json={"cohort_size": 3})
        if path == "/analytics/daily-triage":
            return httpx.Response(200, json={"markdown_digest": "digest"})
        if path.endswith("/archive"):
            return httpx.Response(200, json={
                "id": 9, "status": "applied",
                "archived_at": "2026-12-26T00:00:00Z",
                "archive_reason": "ghosted",
                "job": {"id": 2, "title": "Role"},
            })
        return httpx.Response(200, json={"items": [], "total": 0})

    client = JobTrackerClient("https://api.example.test", "jt_pat_test",
                              transport=httpx.MockTransport(handler))
    assert run(client.get_pipeline_analytics(90, 14))["cohort_size"] == 3
    assert "window_days=90" in seen[-1]
    assert run(client.get_daily_triage())["markdown_digest"] == "digest"
    archived = run(client.archive_application(9, "ghosted"))
    assert archived["archived_at"] is not None
    assert archived["archive_reason"] == "ghosted"
    run(client.search_applications(include_archived=True))
    assert "include_archived=true" in seen[-1]


def test_phase5_stdio_tools_resources_prompts_registered():
    import server as stdio_server

    async def collect():
        tools = [t.name for t in await stdio_server.mcp.list_tools()]
        resources = [str(r.uri) for r in await stdio_server.mcp.list_resources()]
        prompts = [p.name for p in await stdio_server.mcp.list_prompts()]
        return tools, resources, prompts

    tools, resources, prompts = run(collect())
    assert len(tools) == 12
    assert "get_pipeline_analytics" in tools
    assert "archive_application" in tools
    assert not any("delete" in name for name in tools)
    assert set(resources) == {
        "jobtracker://pipeline/summary",
        "jobtracker://deadlines/upcoming",
        "jobtracker://analytics/overview",
    }
    assert set(prompts) == {"daily_triage", "prep_followup", "interview_prep"}
