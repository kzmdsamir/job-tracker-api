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
