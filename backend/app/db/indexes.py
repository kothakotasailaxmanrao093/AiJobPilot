"""Index definitions, applied at startup.

`create_indexes` is idempotent: creating an index that already exists with the
same definition is a no-op. Changing an existing index's options requires a
documented migration (see docs/DATABASE_DESIGN.md, "Schema evolution").
"""

import logging

from pymongo import ASCENDING, DESCENDING, IndexModel

from app.db import collections
from app.db.mongo import Database

logger = logging.getLogger(__name__)

INDEXES: dict[str, list[IndexModel]] = {
    collections.USERS: [
        IndexModel([("email", ASCENDING)], name="uniq_email", unique=True),
        IndexModel([("role", ASCENDING), ("status", ASCENDING)], name="role_status"),
        IndexModel([("created_at", DESCENDING)], name="created_at_desc"),
    ],
    collections.REFRESH_SESSIONS: [
        IndexModel([("token_hash", ASCENDING)], name="uniq_token_hash", unique=True),
        IndexModel([("user_id", ASCENDING)], name="user_id"),
        IndexModel([("family_id", ASCENDING)], name="family_id"),
        # TTL: MongoDB deletes the document once `expires_at` has passed.
        IndexModel([("expires_at", ASCENDING)], name="ttl_expires_at", expireAfterSeconds=0),
    ],
    collections.PASSWORD_RESET_TOKENS: [
        IndexModel([("token_hash", ASCENDING)], name="uniq_token_hash", unique=True),
        IndexModel([("user_id", ASCENDING)], name="user_id"),
        IndexModel([("expires_at", ASCENDING)], name="ttl_expires_at", expireAfterSeconds=0),
    ],
    collections.AUDIT_LOGS: [
        IndexModel([("created_at", DESCENDING)], name="created_at_desc"),
        IndexModel([("actor_id", ASCENDING), ("created_at", DESCENDING)], name="actor_created"),
        IndexModel([("target_id", ASCENDING), ("created_at", DESCENDING)], name="target_created"),
        IndexModel([("action", ASCENDING), ("created_at", DESCENDING)], name="action_created"),
    ],
    collections.PROFILES: [
        IndexModel([("user_id", ASCENDING)], name="uniq_user_id", unique=True),
    ],
    collections.EXPERIENCES: [
        IndexModel([("user_id", ASCENDING), ("start_month", DESCENDING)], name="user_start"),
    ],
    collections.RESUMES: [
        IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="user_created"),
        IndexModel([("file_id", ASCENDING)], name="uniq_file_id", unique=True),
    ],
    collections.APPLICATION_PREFERENCES: [
        IndexModel([("user_id", ASCENDING)], name="uniq_user_id", unique=True),
    ],
    collections.JOB_SOURCES: [
        IndexModel(
            [("provider", ASCENDING), ("board_token", ASCENDING)],
            name="uniq_provider_board",
            unique=True,
        ),
    ],
    collections.JOBS: [
        IndexModel(
            [("source_id", ASCENDING), ("external_id", ASCENDING)],
            name="uniq_source_external_id",
            unique=True,
        ),
        IndexModel(
            [("is_active", ASCENDING), ("duplicate_of", ASCENDING), ("posted_at", DESCENDING)],
            name="listing",
        ),
        IndexModel([("dedupe_fingerprint", ASCENDING)], name="dedupe_fingerprint"),
        IndexModel([("source_id", ASCENDING), ("is_active", ASCENDING)], name="source_active"),
        IndexModel([("closed_at", ASCENDING)], name="closed_at"),
        # Jobs users added by link: listed and counted per owner.
        IndexModel([("owner_user_id", ASCENDING), ("apply_url", ASCENDING)], name="owner_url"),
    ],
    collections.JOB_MATCHES: [
        IndexModel(
            [("user_id", ASCENDING), ("job_id", ASCENDING)], name="uniq_user_job", unique=True
        ),
        IndexModel(
            [
                ("user_id", ASCENDING),
                ("eligible", ASCENDING),
                ("score", DESCENDING),
                ("posted_at", DESCENDING),
            ],
            name="user_ranking",
        ),
        IndexModel([("user_id", ASCENDING), ("computed_at", ASCENDING)], name="user_computed_at"),
    ],
    collections.MATCH_RUNS: [
        IndexModel([("user_id", ASCENDING)], name="uniq_user_id", unique=True),
    ],
    collections.APPLICATIONS: [
        # One application per user and job, whoever (user or automation) prepares it.
        IndexModel(
            [("user_id", ASCENDING), ("job_id", ASCENDING)], name="uniq_user_job", unique=True
        ),
        IndexModel(
            [("user_id", ASCENDING), ("status", ASCENDING), ("updated_at", DESCENDING)],
            name="user_status_updated",
        ),
        IndexModel([("user_id", ASCENDING), ("submitted_at", DESCENDING)], name="user_submitted"),
        IndexModel(
            [("status", ASCENDING), ("status_changed_at", ASCENDING)], name="status_changed"
        ),
    ],
    collections.APPLICATION_EVENTS: [
        IndexModel(
            [("user_id", ASCENDING), ("application_id", ASCENDING), ("created_at", ASCENDING)],
            name="user_application_created",
        ),
    ],
    collections.NOTIFICATIONS: [
        IndexModel(
            [("user_id", ASCENDING), ("read_at", ASCENDING), ("created_at", DESCENDING)],
            name="user_read_created",
        ),
        IndexModel([("dedupe_key", ASCENDING)], name="uniq_dedupe_key", unique=True, sparse=True),
    ],
    collections.AUTOMATION_SETTINGS: [
        IndexModel([("user_id", ASCENDING)], name="uniq_user_id", unique=True),
    ],
    collections.AUTOMATION_RUNS: [
        # Stops the same daily task running twice for a user on the same local date.
        IndexModel(
            [("user_id", ASCENDING), ("run_type", ASCENDING), ("local_date", ASCENDING)],
            name="uniq_user_type_date",
            unique=True,
        ),
        IndexModel([("started_at", DESCENDING)], name="started_at_desc"),
    ],
    collections.INVITATIONS: [
        IndexModel([("token_hash", ASCENDING)], name="uniq_token_hash", unique=True),
        IndexModel([("email", ASCENDING), ("created_at", DESCENDING)], name="email_created"),
        IndexModel([("created_at", DESCENDING)], name="created_at_desc"),
    ],
    # GridFS creates its own indexes; this one makes owner-scoped lookups fast.
    f"{collections.RESUME_FILES_BUCKET}.files": [
        IndexModel([("metadata.owner_user_id", ASCENDING)], name="owner_user_id"),
    ],
}


async def create_indexes(database: Database) -> None:
    for collection_name, index_models in INDEXES.items():
        await database[collection_name].create_indexes(index_models)
    logger.info("database indexes ensured", extra={"collections": len(INDEXES)})
