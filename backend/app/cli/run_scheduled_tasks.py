"""Run the daily tasks once, then exit.

    python -m app.cli.run_scheduled_tasks

Syncs job boards, refreshes matches, prepares applications for users who turned
automation on, and sends follow-up reminders. Each task runs at most once a
day, so calling this more often is harmless. The same work is available at
POST /api/v1/internal/cron for a hosted scheduler. Exit code 1 if a task failed.
"""

import asyncio
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.indexes import create_indexes
from app.db.mongo import create_mongo_client
from app.integrations.job_boards.base import create_http_client
from app.modules.automation.factory import build_scheduled_tasks


async def run() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    mongo_client = create_mongo_client(settings)
    http_client = create_http_client(settings)
    try:
        database = mongo_client[settings.mongodb_db_name]
        await create_indexes(database)
        reports = await build_scheduled_tasks(settings, database, http_client).run_all()
    finally:
        await http_client.aclose()
        await mongo_client.close()

    for report in reports:
        who = f" user {report.user_id}" if report.user_id else ""
        line = f"[{report.outcome.upper():7}] {report.task.value}{who}"
        print(f"{line}: {report.detail}" if report.detail else line)
    return 1 if any(report.outcome == "failed" for report in reports) else 0


def main() -> None:
    sys.exit(asyncio.run(run()))


if __name__ == "__main__":
    main()
