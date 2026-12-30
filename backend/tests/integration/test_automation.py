"""Automation rules, the daily scheduled tasks and the admin status views."""

from datetime import timedelta

from bson import ObjectId

from app.core.clock import utc_now
from app.db import collections
from tests.conftest import ApiTestContext, bearer, register_user
from tests.integration.test_applications import _job_id, _post, _prepare
from tests.integration.test_matches import _board, _candidate
from tests.job_board_fakes import FakeJobBoards

CRON_SECRET = "a-test-cron-secret-that-is-long-enough"
RULES = {"enabled": True, "min_score": 50, "daily_limit": 1}


def _enable_cron(context: ApiTestContext) -> None:
    context.app.state.settings = context.settings.model_copy(update={"cron_secret": CRON_SECRET})


async def _cron(context: ApiTestContext) -> list[dict]:  # type: ignore[type-arg]
    response = await context.client.post(
        "/api/v1/internal/cron", headers={"X-Cron-Secret": CRON_SECRET}
    )
    assert response.status_code == 200, response.text
    return response.json()["tasks"]  # type: ignore[no-any-return]


def _task(tasks: list[dict], name: str) -> list[dict]:  # type: ignore[type-arg]
    return [task for task in tasks if task["task"] == name]


async def test_cron_endpoint_is_hidden_without_the_secret(context: ApiTestContext) -> None:
    # Not configured: the endpoint does not exist, whatever the header says.
    unconfigured = await context.client.post(
        "/api/v1/internal/cron", headers={"X-Cron-Secret": CRON_SECRET}
    )
    assert unconfigured.status_code == 404

    _enable_cron(context)
    assert (await context.client.post("/api/v1/internal/cron")).status_code == 404
    wrong = await context.client.post(
        "/api/v1/internal/cron", headers={"X-Cron-Secret": CRON_SECRET + "x"}
    )
    assert wrong.status_code == 404
    # A signed-in user's token is not a substitute for the secret.
    user = bearer(str((await register_user(context))["access_token"]))
    assert (await context.client.post("/api/v1/internal/cron", headers=user)).status_code == 404


async def test_automation_rules_are_validated_and_audited(context: ApiTestContext) -> None:
    user = bearer(str((await register_user(context))["access_token"]))
    defaults = (await context.client.get("/api/v1/automation/settings", headers=user)).json()
    assert defaults["enabled"] is False  # off until the user opts in
    assert defaults["daily_limit_cap"] == 50

    for bad in (
        {**RULES, "min_score": 10},
        {**RULES, "daily_limit": 0},
        {**RULES, "daily_limit": 51},
        {**RULES, "submit_for_me": True},
    ):
        response = await context.client.put("/api/v1/automation/settings", json=bad, headers=user)
        assert response.status_code == 422, bad

    saved = await context.client.put("/api/v1/automation/settings", json=RULES, headers=user)
    assert saved.status_code == 200
    assert saved.json()["enabled"] is True
    entry = await context.database[collections.AUDIT_LOGS].find_one(
        {"action": "AUTOMATION_SETTINGS_CHANGED"}
    )
    assert entry is not None


async def test_daily_tasks_prepare_within_the_rules_and_run_once_a_day(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    bystander = await _candidate(context)  # automation left off
    await context.client.put("/api/v1/automation/settings", json=RULES, headers=user)
    _enable_cron(context)

    tasks = await _cron(context)

    assert _task(tasks, "JOB_SYNC")[0]["outcome"] == "ran"
    prepared = _task(tasks, "AUTO_PREPARE")
    assert len(prepared) == 1  # only the user who opted in
    assert prepared[0]["count"] == 1  # the daily limit
    applications = (await context.client.get("/api/v1/applications", headers=user)).json()
    assert applications["total"] == 1
    draft = applications["items"][0]
    assert draft["origin"] == "AUTOMATION"
    assert draft["status"] == "PREPARED"  # prepared only: never approved or sent
    assert draft["job"]["title"] == "Senior Backend Engineer"  # the best match first
    notices = (await context.client.get("/api/v1/notifications", headers=user)).json()["items"]
    assert any(notice["title"] == "1 application prepared for you" for notice in notices)
    assert (await context.client.get("/api/v1/applications", headers=bystander)).json()[
        "total"
    ] == 0

    again = await _cron(context)
    assert {task["outcome"] for task in again} == {"skipped"}
    assert (await context.client.get("/api/v1/applications", headers=user)).json()["total"] == 1

    # The next day, a job that already has an application is not prepared twice.
    await context.database[collections.AUTOMATION_RUNS].delete_many({})
    next_day = _task(await _cron(context), "AUTO_PREPARE")[0]
    assert next_day["outcome"] == "ran"
    titles = {
        item["job"]["title"]
        for item in (await context.client.get("/api/v1/applications", headers=user)).json()["items"]
    }
    assert len(titles) == next_day["count"] + 1


async def test_follow_up_reminder_is_sent_once(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    await _board(context, boards)
    user = await _candidate(context)
    app_id = (await _prepare(context, user, await _job_id(context, "1"))).json()["application"][
        "id"
    ]
    await _post(context, user, f"{app_id}/approve")
    await _post(context, user, f"{app_id}/submitted")
    _enable_cron(context)

    assert _task(await _cron(context), "FOLLOW_UPS")[0]["count"] == 0  # applied today: too soon

    await context.database[collections.APPLICATIONS].update_one(
        {"_id": ObjectId(app_id)}, {"$set": {"status_changed_at": utc_now() - timedelta(days=20)}}
    )
    await context.database[collections.AUTOMATION_RUNS].delete_many({})
    assert _task(await _cron(context), "FOLLOW_UPS")[0]["count"] == 1
    notices = (await context.client.get("/api/v1/notifications", headers=user)).json()["items"]
    reminder = next(notice for notice in notices if notice["kind"] == "FOLLOW_UP")
    assert reminder["title"] == "Any news from Acme?"
    assert reminder["link"] == f"/app/applications/{app_id}"

    await context.database[collections.AUTOMATION_RUNS].delete_many({})
    assert _task(await _cron(context), "FOLLOW_UPS")[0]["count"] == 0  # one reminder only


async def test_admin_sees_system_status_and_runs(
    context: ApiTestContext, boards: FakeJobBoards
) -> None:
    admin, _ = await _board(context, boards)
    _enable_cron(context)
    await _cron(context)

    status = await context.client.get("/api/v1/admin/system/status", headers=admin)
    assert status.status_code == 200
    body = status.json()
    assert body["cron_configured"] is True
    assert body["job_sources_by_health"]["HEALTHY"] == 1
    assert body["listed_jobs"] == 3
    assert {run["run_type"] for run in body["latest_runs"]} >= {"JOB_SYNC", "FOLLOW_UPS"}
    assert body["failed_runs_last_7_days"] == 0

    runs = (await context.client.get("/api/v1/admin/automation-runs", headers=admin)).json()
    assert runs["total"] >= 3
    refresh = next(run for run in runs["items"] if run["run_type"] == "MATCH_REFRESH")
    assert refresh["user_email"] == "admin@example.com"  # the admin is a user too

    user = bearer(str((await register_user(context))["access_token"]))
    assert (
        await context.client.get("/api/v1/admin/system/status", headers=user)
    ).status_code == 403
    assert (
        await context.client.get("/api/v1/admin/automation-runs", headers=user)
    ).status_code == 403
