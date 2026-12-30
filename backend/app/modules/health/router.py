"""Health probes.

* /health/live  - the process is up (no dependencies checked). Use for restarts.
* /health/ready - the API can serve traffic (database reachable). Use for routing.
"""

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.api.dependencies import get_database
from app.db.mongo import Database, ping_database

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def readiness(database: Database = Depends(get_database)) -> JSONResponse:
    database_ok = await ping_database(database)
    return JSONResponse(
        status_code=status.HTTP_200_OK if database_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ok" if database_ok else "unavailable",
            "checks": {"database": "ok" if database_ok else "unreachable"},
        },
    )
