"""Profile (with provenance), work experience and job preferences."""

from tests.conftest import ApiTestContext, bearer, register_user


async def _headers(context: ApiTestContext) -> dict[str, str]:
    user = await register_user(context)
    return bearer(str(user["access_token"]))


FULL_PROFILE = {
    "headline": "Backend engineer",
    "phone": "+91 98765 43210",
    "location": "Hyderabad, India",
    "linkedin_url": "https://linkedin.com/in/ada",
    "github_url": None,
    "portfolio_url": "",
    "summary": "Builds APIs.",
    "skills": ["Python", " python ", "FastAPI", ""],
    "years_of_experience": 5,
    "work_authorization": "Indian citizen",
}


async def test_new_profile_is_empty(context: ApiTestContext) -> None:
    response = await context.client.get("/api/v1/profile", headers=await _headers(context))

    assert response.status_code == 200
    body = response.json()
    assert body["headline"] is None
    assert body["skills"] == []
    assert body["field_sources"] == {}


async def test_saving_profile_normalizes_values_and_records_user_provenance(
    context: ApiTestContext,
) -> None:
    headers = await _headers(context)

    response = await context.client.put("/api/v1/profile", json=FULL_PROFILE, headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["skills"] == ["Python", "FastAPI"]
    assert body["portfolio_url"] is None
    assert body["field_sources"]["headline"]["source"] == "USER"
    assert body["field_sources"]["headline"]["verified_at"]
    assert "portfolio_url" not in body["field_sources"]


async def test_unchanged_fields_keep_provenance_and_cleared_fields_lose_it(
    context: ApiTestContext,
) -> None:
    headers = await _headers(context)
    first = (await context.client.put("/api/v1/profile", json=FULL_PROFILE, headers=headers)).json()

    second = await context.client.put(
        "/api/v1/profile",
        json={**FULL_PROFILE, "headline": "Staff engineer", "phone": None},
        headers=headers,
    )

    sources = second.json()["field_sources"]
    assert sources["location"] == first["field_sources"]["location"]
    assert sources["headline"]["verified_at"] != first["field_sources"]["headline"]["verified_at"]
    assert "phone" not in sources


async def test_profile_rejects_invalid_values_and_unknown_fields(context: ApiTestContext) -> None:
    headers = await _headers(context)

    for body in (
        {"linkedin_url": "javascript:alert(1)"},
        {"phone": "call me maybe"},
        {"years_of_experience": -1},
        {"skills": ["x" * 61]},
        {"field_sources": {"headline": {"source": "USER"}}},
        {"user_id": "someone-else"},
    ):
        response = await context.client.put("/api/v1/profile", json=body, headers=headers)
        assert response.status_code == 422, body


async def test_experience_crud_and_ordering(context: ApiTestContext) -> None:
    headers = await _headers(context)
    base = "/api/v1/profile/experiences"
    older = await context.client.post(
        base,
        json={
            "title": "Engineer",
            "company": "Acme",
            "start_month": "2018-01",
            "end_month": "2020-06",
        },
        headers=headers,
    )
    current = await context.client.post(
        base,
        json={"title": "Lead", "company": "Globex", "start_month": "2020-07"},
        headers=headers,
    )
    assert older.status_code == current.status_code == 201
    assert current.json()["end_month"] is None
    assert current.json()["source"] == "USER"

    listed = (await context.client.get(base, headers=headers)).json()
    assert [item["company"] for item in listed] == ["Globex", "Acme"]

    updated = await context.client.put(
        f"{base}/{older.json()['id']}",
        json={
            "title": "Senior Engineer",
            "company": "Acme",
            "start_month": "2018-01",
            "end_month": "2020-06",
        },
        headers=headers,
    )
    assert updated.json()["title"] == "Senior Engineer"

    deleted = await context.client.delete(f"{base}/{older.json()['id']}", headers=headers)
    assert deleted.status_code == 204
    assert len((await context.client.get(base, headers=headers)).json()) == 1


async def test_experience_dates_are_validated(context: ApiTestContext) -> None:
    headers = await _headers(context)

    for body in (
        {"title": "T", "company": "C", "start_month": "2020-05", "end_month": "2019-01"},
        {"title": "T", "company": "C", "start_month": "2020-13"},
        {"title": "T", "company": "C", "start_month": "May 2020"},
        {"title": "", "company": "C", "start_month": "2020-01"},
    ):
        response = await context.client.post(
            "/api/v1/profile/experiences", json=body, headers=headers
        )
        assert response.status_code == 422, body


async def test_preferences_have_defaults_and_can_be_saved(context: ApiTestContext) -> None:
    headers = await _headers(context)

    defaults = (await context.client.get("/api/v1/preferences", headers=headers)).json()
    saved = await context.client.put(
        "/api/v1/preferences",
        json={
            "desired_titles": ["Backend Engineer", "backend engineer", "Platform Engineer"],
            "locations": ["Hyderabad", "Bengaluru"],
            "workplace": "HYBRID_OR_REMOTE",
            "employment_types": ["FULL_TIME", "CONTRACT", "FULL_TIME"],
            "minimum_salary": 2500000,
            "salary_currency": "INR",
            "excluded_companies": ["Initech"],
        },
        headers=headers,
    )

    assert defaults["workplace"] == "ANY"
    assert defaults["employment_types"] == ["FULL_TIME"]
    assert defaults["updated_at"] is None
    assert saved.status_code == 200
    body = saved.json()
    assert body["desired_titles"] == ["Backend Engineer", "Platform Engineer"]
    assert body["employment_types"] == ["FULL_TIME", "CONTRACT"]
    assert (await context.client.get("/api/v1/preferences", headers=headers)).json() == body


async def test_preferences_validation(context: ApiTestContext) -> None:
    headers = await _headers(context)

    for body in (
        {"minimum_salary": 100},  # currency missing
        {"salary_currency": "rupees"},
        {"employment_types": []},
        {"workplace": "MARS"},
        {"automation_enabled": True},  # not settable in this phase
    ):
        response = await context.client.put("/api/v1/preferences", json=body, headers=headers)
        assert response.status_code == 422, body


async def test_onboarding_status_reflects_real_data(context: ApiTestContext) -> None:
    headers = await _headers(context)
    url = "/api/v1/profile/onboarding-status"

    before = (await context.client.get(url, headers=headers)).json()
    await context.client.put("/api/v1/profile", json=FULL_PROFILE, headers=headers)
    await context.client.put("/api/v1/preferences", json={}, headers=headers)
    await context.client.post(
        "/api/v1/profile/experiences",
        json={"title": "T", "company": "C", "start_month": "2020-01"},
        headers=headers,
    )
    after = (await context.client.get(url, headers=headers)).json()

    assert before == {
        "has_profile_basics": False,
        "experience_count": 0,
        "resume_count": 0,
        "has_preferences": False,
    }
    assert after == {
        "has_profile_basics": True,
        "experience_count": 1,
        "resume_count": 0,
        "has_preferences": True,
    }
