"""Dashboard aggregates and notifications."""

from bson import ObjectId

from app.modules.notifications.service import NotificationKind, NotificationService
from tests.conftest import ApiTestContext, bearer, register_user
from tests.integration.test_applications import _job_id, _post, _prepare
from tests.integration.test_matches import _board, _candidate, _matches
from tests.job_board_fakes import FakeJobBoards, greenhouse_job


async def test_dashboard_counts_are_real(context: ApiTestContext, boards: FakeJobBoards) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    empty = (await context.client.get("/api/v1/dashboard/summary", headers=user)).json()
    assert empty["applied_total"] == 0
    assert empty["response_rate"] is None  # nothing applied yet: no made-up rate
    assert len(empty["submitted_per_week"]) == 8
    assert empty["listed_jobs"] == 3

    first = (await _prepare(context, user, await _job_id(context, "1"))).json()["application"]["id"]
    second = (await _prepare(context, user, await _job_id(context, "3"))).json()["application"][
        "id"
    ]
    for app_id in (first, second):
        await _post(context, user, f"{app_id}/approve")
        await _post(context, user, f"{app_id}/submitted")
    await _post(context, user, f"{first}/outcome", {"status": "INTERVIEWING"})
    await _prepare(context, user, await _job_id(context, "2"))

    summary = (await context.client.get("/api/v1/dashboard/summary", headers=user)).json()

    assert summary["applications_by_status"]["SUBMITTED"] == 1
    assert summary["applications_by_status"]["INTERVIEWING"] == 1
    assert summary["applications_to_do"] == 1
    assert summary["applied_total"] == 2
    assert summary["applied_last_30_days"] == 2
    assert summary["response_rate"] == 0.5
    assert summary["submitted_per_week"][-1]["submitted"] == 2  # this week
    assert sum(week["submitted"] for week in summary["submitted_per_week"]) == 2
    assert summary["eligible_matches"] >= 1
    assert summary["best_match_score"] >= 80

    other = bearer(str((await register_user(context))["access_token"]))
    assert (await context.client.get("/api/v1/dashboard/summary", headers=other)).json()[
        "applied_total"
    ] == 0


async def test_new_strong_matches_are_announced_once(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin, source_id = await _board(context, boards)
    user = await _candidate(context)
    await _matches(context, user)  # first calculation: nothing announced
    assert (
        await context.client.get("/api/v1/notifications/unread-count", headers=user)
    ).json() == {"unread": 0}

    boards.greenhouse["acme"]["jobs"].append(
        greenhouse_job(9, "Backend Engineer", "Bengaluru, India")
    )
    await context.client.post(f"/api/v1/admin/job-sources/{source_id}/sync", headers=admin)
    await _matches(context, user)
    await _matches(context, user)  # nothing changed: no second notice

    listing = (await context.client.get("/api/v1/notifications", headers=user)).json()
    assert listing["total"] == 1
    notice = listing["items"][0]
    assert notice["title"] == "1 new strong match"
    assert notice["link"] == "/app/matches?min=75"
    assert notice["read_at"] is None

    other = bearer(str((await register_user(context))["access_token"]))
    stolen = await context.client.post(f"/api/v1/notifications/{notice['id']}/read", headers=other)
    assert stolen.status_code == 404
    read = await context.client.post(f"/api/v1/notifications/{notice['id']}/read", headers=user)
    assert read.status_code == 204
    assert (
        await context.client.get("/api/v1/notifications/unread-count", headers=user)
    ).json() == {"unread": 0}
    missing = await context.client.post(f"/api/v1/notifications/{ObjectId()}/read", headers=user)
    assert missing.status_code == 404


async def test_notifications_dedupe_and_mark_all(context: ApiTestContext) -> None:
    user_body = await register_user(context)
    headers = bearer(str(user_body["access_token"]))
    user_id = str(user_body["user"]["id"])  # type: ignore[index]
    service = NotificationService(context.database)

    assert await service.notify(
        user_id, NotificationKind.FOLLOW_UP, title="a", body="b", dedupe_key="k1"
    )
    assert not await service.notify(
        user_id, NotificationKind.FOLLOW_UP, title="a", body="b", dedupe_key="k1"
    )
    await service.notify(user_id, NotificationKind.AUTOMATION, title="c", body="d")

    assert (
        await context.client.get("/api/v1/notifications/unread-count", headers=headers)
    ).json() == {"unread": 2}
    unread = (
        await context.client.get(
            "/api/v1/notifications", params={"unread_only": "true"}, headers=headers
        )
    ).json()
    assert unread["total"] == 2
    cleared = await context.client.post("/api/v1/notifications/read-all", headers=headers)
    assert cleared.json() == {"unread": 0}
    assert (
        await context.client.get(
            "/api/v1/notifications", params={"unread_only": "true"}, headers=headers
        )
    ).json()["total"] == 0
