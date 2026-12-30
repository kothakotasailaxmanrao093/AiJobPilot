"""Sync every enabled job board once, then exit.

    python -m app.cli.sync_jobs

Use it by hand, or from any scheduler (cron, a scheduled CI job, Render cron
on a paid plan) to keep jobs fresh. Exit code 1 if any board failed.
"""

import asyncio
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.indexes import create_indexes
from app.db.mongo import create_mongo_client
from app.integrations.job_boards.base import create_http_client
from app.modules.jobs.sync_service import build_job_sync_service


async def run() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    mongo_client = create_mongo_client(settings)
    http_client = create_http_client(settings)
    try:
        database = mongo_client[settings.mongodb_db_name]
        await create_indexes(database)
        service = build_job_sync_service(settings, database, http_client)
        outcomes = await service.sync_all_enabled()
    finally:
        await http_client.aclose()
        await mongo_client.close()

    if not outcomes:
        print("No enabled job boards. Add one in Admin → Job sources.")
    for outcome in outcomes:
        label = f"{outcome.source.company_name} ({outcome.source.provider.value.lower()}:"
        label += f"{outcome.source.board_token})"
        if outcome.succeeded:
            counts = f"{outcome.seen} listed, {outcome.added} new, {outcome.closed} closed"
            print(f"[OK]     {label}: {counts}")
        else:
            print(f"[FAILED] {label}: {outcome.error}")
    return 1 if any(not outcome.succeeded for outcome in outcomes) else 0


def main() -> None:
    sys.exit(asyncio.run(run()))


if __name__ == "__main__":
    main()
