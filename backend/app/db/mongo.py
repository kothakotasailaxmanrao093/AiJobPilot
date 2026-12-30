"""MongoDB client lifecycle.

One AsyncMongoClient per process, created at startup and closed at shutdown.
The client keeps its own connection pool; never create clients per request.
"""

from typing import Any

from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings

type MongoDocument = dict[str, Any]
type Database = AsyncDatabase[MongoDocument]


def create_mongo_client(settings: Settings) -> AsyncMongoClient[MongoDocument]:
    return AsyncMongoClient(
        settings.mongodb_uri,
        # Return timezone-aware datetimes so UTC is never silently dropped.
        tz_aware=True,
        serverSelectionTimeoutMS=settings.mongodb_server_selection_timeout_ms,
        appname="jobpilot-api",
    )


async def ping_database(database: Database) -> bool:
    """True when the database answers; used by the readiness probe."""
    try:
        await database.command("ping")
    except Exception:
        return False
    return True
