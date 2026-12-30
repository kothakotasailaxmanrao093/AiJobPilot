"""Resume upload, storage, download, default selection and suggestions."""

import httpx

from app.db import collections
from tests.conftest import ApiTestContext, bearer, register_user
from tests.resume_fixtures import build_docx, build_pdf

PDF_TYPE = "application/pdf"


async def _headers(context: ApiTestContext) -> dict[str, str]:
    user = await register_user(context)
    return bearer(str(user["access_token"]))


async def upload(
    context: ApiTestContext,
    headers: dict[str, str],
    content: bytes | None = None,
    filename: str = "Ada CV.pdf",
    content_type: str = PDF_TYPE,
) -> httpx.Response:
    return await context.client.post(
        "/api/v1/resumes",
        files={"file": (filename, build_pdf() if content is None else content, content_type)},
        headers=headers,
    )


async def test_upload_parses_text_and_suggests_profile_fields(context: ApiTestContext) -> None:
    headers = await _headers(context)

    response = await upload(context, headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "PARSED"
    assert body["kind"] == "PDF"
    assert body["is_default"] is True
    assert body["filename"] == "Ada CV.pdf"
    assert "Senior Software Engineer" in body["text_preview"]
    assert body["suggestions"]["phone"] == "+91 98765 43210"
    assert body["suggestions"]["github_url"] == "https://github.com/ada"
    assert {"Python", "FastAPI", "MongoDB"} <= set(body["suggestions"]["skills"])
    # Suggestions are not applied: the profile stays empty until the user accepts.
    profile = (await context.client.get("/api/v1/profile", headers=headers)).json()
    assert profile["skills"] == []


async def test_docx_upload_and_download_round_trip(context: ApiTestContext) -> None:
    headers = await _headers(context)
    content = build_docx()

    created = await upload(context, headers, content, "cv.docx", "application/octet-stream")
    downloaded = await context.client.get(
        f"/api/v1/resumes/{created.json()['id']}/file", headers=headers
    )

    assert created.status_code == 201
    assert created.json()["kind"] == "DOCX"
    assert downloaded.status_code == 200
    assert downloaded.content == content
    assert downloaded.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument"
    )
    assert downloaded.headers["content-disposition"].startswith("attachment;")
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert downloaded.headers["x-content-type-options"] == "nosniff"


async def test_spoofed_and_unreadable_files(context: ApiTestContext) -> None:
    headers = await _headers(context)

    spoofed = await upload(context, headers, b"<script>alert(1)</script>", "cv.pdf")
    scanned = await upload(context, headers, build_pdf(lines=[]), "scan.pdf")

    assert spoofed.status_code == 422
    assert spoofed.json()["error"]["details"][0]["field"] == "file"
    assert scanned.status_code == 201
    assert scanned.json()["status"] == "PARSE_FAILED"
    assert "scanned image" in scanned.json()["parse_error"]
    assert scanned.json()["suggestions"]["skills"] == []
    assert await context.database[collections.RESUMES].count_documents({}) == 1


async def test_oversized_upload_is_rejected(context: ApiTestContext) -> None:
    headers = await _headers(context)
    too_big = b"%PDF-1.4\n" + b"0" * context.settings.resume_max_file_bytes

    response = await upload(context, headers, too_big)

    assert response.status_code in (413, 422)
    assert (
        await context.database[f"{collections.RESUME_FILES_BUCKET}.files"].count_documents({}) == 0
    )


async def test_per_user_resume_limit(context: ApiTestContext) -> None:
    headers = await _headers(context)
    for _ in range(context.settings.resume_max_per_user):
        assert (await upload(context, headers)).status_code == 201

    response = await upload(context, headers)

    assert response.status_code == 409
    assert "at most" in response.json()["error"]["message"]


async def test_default_switching_and_delete_promotes_newest(context: ApiTestContext) -> None:
    headers = await _headers(context)
    first = (await upload(context, headers, filename="first.pdf")).json()
    second = (await upload(context, headers, filename="second.pdf")).json()
    third = (await upload(context, headers, filename="third.pdf")).json()
    assert [first["is_default"], second["is_default"], third["is_default"]] == [
        True, False, False
    ]  # fmt: skip

    await context.client.post(f"/api/v1/resumes/{second['id']}/default", headers=headers)
    listed = (await context.client.get("/api/v1/resumes", headers=headers)).json()
    assert [item["filename"] for item in listed if item["is_default"]] == ["second.pdf"]
    assert "text" not in listed[0]

    deleted = await context.client.delete(f"/api/v1/resumes/{second['id']}", headers=headers)
    assert deleted.status_code == 204
    listed = (await context.client.get("/api/v1/resumes", headers=headers)).json()
    assert [item["filename"] for item in listed if item["is_default"]] == ["third.pdf"]
    files = context.database[f"{collections.RESUME_FILES_BUCKET}.files"]
    assert await files.count_documents({}) == 2  # the deleted file's bytes are gone
    actions = await context.database[collections.AUDIT_LOGS].distinct("action")
    assert {"RESUME_UPLOADED", "RESUME_DELETED"} <= set(actions)


async def test_accepting_suggestions_fills_profile_with_resume_provenance(
    context: ApiTestContext,
) -> None:
    headers = await _headers(context)
    await context.client.put(
        "/api/v1/profile", json={"skills": ["Leadership", "python"]}, headers=headers
    )
    resume = (await upload(context, headers)).json()

    response = await context.client.post(
        f"/api/v1/resumes/{resume['id']}/suggestions/apply",
        json={"fields": ["phone", "skills"]},
        headers=headers,
    )

    assert response.status_code == 200
    profile = response.json()
    assert profile["phone"] == "+91 98765 43210"
    assert profile["skills"][:2] == ["Leadership", "python"]  # merged, not replaced
    assert "Python" not in profile["skills"]  # case-insensitive duplicate skipped
    assert "FastAPI" in profile["skills"]
    assert profile["field_sources"]["phone"]["source"] == "RESUME_EXTRACTION"
    assert profile["field_sources"]["phone"]["resume_id"] == resume["id"]
    assert profile["linkedin_url"] is None  # not accepted, not applied


async def test_suggestions_cannot_be_forged_or_applied_when_absent(
    context: ApiTestContext,
) -> None:
    headers = await _headers(context)
    scanned = (await upload(context, headers, build_pdf(lines=[]), "scan.pdf")).json()
    url = f"/api/v1/resumes/{scanned['id']}/suggestions/apply"

    nothing = await context.client.post(url, json={"fields": ["phone"]}, headers=headers)
    forged = await context.client.post(
        url, json={"fields": ["phone"], "phone": "+1 555 000 0000"}, headers=headers
    )
    unknown_field = await context.client.post(url, json={"fields": ["headline"]}, headers=headers)

    assert nothing.status_code == 422
    assert forged.status_code == 422
    assert unknown_field.status_code == 422
