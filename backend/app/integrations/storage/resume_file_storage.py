"""Private storage for resume files, kept in MongoDB with GridFS.

GridFS splits each file into 255 KB chunks stored in two collections:
`resume_files.files` (one record per file) and `resume_files.chunks` (the bytes).
Files are not kept on the API server's disk (the web framework may spool a large
upload to a temporary file while the request is in flight).

Ownership is part of the storage contract: every read and delete takes the
owner's user id and matches on it, so a file id alone (for example one guessed
or leaked) is never enough to reach another user's resume.

Services depend on the `ResumeFileStorage` protocol, so a different backend
(for example S3) can replace GridFS later without changing business code.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from bson import ObjectId
from gridfs.asynchronous.grid_file import AsyncGridFSBucket

from app.db import collections
from app.db.mongo import Database


@dataclass(frozen=True, slots=True)
class StoredFile:
    file_id: str
    filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class ResumeFileStorage(Protocol):
    async def save(
        self, *, owner_user_id: str, filename: str, content_type: str, content: bytes
    ) -> StoredFile: ...

    async def read(self, *, owner_user_id: str, file_id: str) -> bytes | None:
        """The file's bytes, or None if it does not exist or belongs to someone else."""
        ...

    async def delete(self, *, owner_user_id: str, file_id: str) -> bool:
        """True if a file owned by `owner_user_id` was deleted."""
        ...


class GridFsResumeFileStorage:
    def __init__(self, database: Database) -> None:
        self._bucket = AsyncGridFSBucket(database, bucket_name=collections.RESUME_FILES_BUCKET)
        self._files = database[f"{collections.RESUME_FILES_BUCKET}.files"]

    async def save(
        self, *, owner_user_id: str, filename: str, content_type: str, content: bytes
    ) -> StoredFile:
        file_id = await self._bucket.upload_from_stream(
            filename,
            content,
            metadata={"owner_user_id": owner_user_id, "content_type": content_type},
        )
        record = await self._files.find_one({"_id": file_id})
        if record is None:  # pragma: no cover - GridFS writes the record before returning.
            raise RuntimeError("GridFS did not store the file record")
        return _to_stored_file(record)

    async def read(self, *, owner_user_id: str, file_id: str) -> bytes | None:
        record = await self._find_owned(owner_user_id, file_id)
        if record is None:
            return None
        stream = await self._bucket.open_download_stream(record["_id"])
        content: bytes = await stream.read()
        return content

    async def delete(self, *, owner_user_id: str, file_id: str) -> bool:
        record = await self._find_owned(owner_user_id, file_id)
        if record is None:
            return False
        # Removes the file record and all of its chunks.
        await self._bucket.delete(record["_id"])
        return True

    async def delete_all_for_owner(self, owner_user_id: str) -> int:
        """Delete every file the user owns, including any no resume record points to."""
        deleted = 0
        async for record in self._files.find({"metadata.owner_user_id": owner_user_id}, {"_id": 1}):
            await self._bucket.delete(record["_id"])
            deleted += 1
        return deleted

    async def _find_owned(self, owner_user_id: str, file_id: str) -> dict[str, Any] | None:
        if not ObjectId.is_valid(file_id):
            return None
        return await self._files.find_one(
            {"_id": ObjectId(file_id), "metadata.owner_user_id": owner_user_id}
        )


def _to_stored_file(record: dict[str, Any]) -> StoredFile:
    return StoredFile(
        file_id=str(record["_id"]),
        filename=record["filename"],
        content_type=record["metadata"]["content_type"],
        size_bytes=record["length"],
        uploaded_at=record["uploadDate"],
    )
