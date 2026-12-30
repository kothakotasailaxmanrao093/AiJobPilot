"""GridFS resume storage: round trip, ownership isolation and clean deletion."""

from app.db import collections
from app.integrations.storage.resume_file_storage import GridFsResumeFileStorage
from tests.conftest import ApiTestContext

ALICE = "64b000000000000000000a11"
BOB = "64b000000000000000000b0b"
# Larger than one 255 KB GridFS chunk, to prove multi-chunk files survive intact.
PDF_BYTES = b"%PDF-1.7\n" + bytes(range(256)) * 2000


async def test_saved_file_reads_back_byte_for_byte(context: ApiTestContext) -> None:
    storage = GridFsResumeFileStorage(context.database)

    stored = await storage.save(
        owner_user_id=ALICE, filename="alice.pdf", content_type="application/pdf", content=PDF_BYTES
    )

    assert stored.size_bytes == len(PDF_BYTES)
    assert stored.filename == "alice.pdf"
    assert stored.content_type == "application/pdf"
    assert await storage.read(owner_user_id=ALICE, file_id=stored.file_id) == PDF_BYTES


async def test_another_user_cannot_read_the_file(context: ApiTestContext) -> None:
    storage = GridFsResumeFileStorage(context.database)
    stored = await storage.save(
        owner_user_id=ALICE, filename="alice.pdf", content_type="application/pdf", content=PDF_BYTES
    )

    assert await storage.read(owner_user_id=BOB, file_id=stored.file_id) is None


async def test_another_user_cannot_delete_the_file(context: ApiTestContext) -> None:
    storage = GridFsResumeFileStorage(context.database)
    stored = await storage.save(
        owner_user_id=ALICE, filename="alice.pdf", content_type="application/pdf", content=PDF_BYTES
    )

    assert await storage.delete(owner_user_id=BOB, file_id=stored.file_id) is False
    assert await storage.read(owner_user_id=ALICE, file_id=stored.file_id) == PDF_BYTES


async def test_delete_removes_the_record_and_every_chunk(context: ApiTestContext) -> None:
    storage = GridFsResumeFileStorage(context.database)
    stored = await storage.save(
        owner_user_id=ALICE, filename="alice.pdf", content_type="application/pdf", content=PDF_BYTES
    )

    assert await storage.delete(owner_user_id=ALICE, file_id=stored.file_id) is True

    bucket = collections.RESUME_FILES_BUCKET
    assert await context.database[f"{bucket}.files"].count_documents({}) == 0
    assert await context.database[f"{bucket}.chunks"].count_documents({}) == 0
    assert await storage.read(owner_user_id=ALICE, file_id=stored.file_id) is None


async def test_malformed_or_unknown_ids_are_treated_as_missing(context: ApiTestContext) -> None:
    storage = GridFsResumeFileStorage(context.database)

    assert await storage.read(owner_user_id=ALICE, file_id="not-an-id") is None
    assert await storage.read(owner_user_id=ALICE, file_id="000000000000000000000000") is None
    assert await storage.delete(owner_user_id=ALICE, file_id="not-an-id") is False


async def test_owner_lookup_index_exists(context: ApiTestContext) -> None:
    index_names = [
        index["name"]
        async for index in await context.database[
            f"{collections.RESUME_FILES_BUCKET}.files"
        ].list_indexes()
    ]

    assert "owner_user_id" in index_names
