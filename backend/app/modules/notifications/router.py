"""The signed-in user's notifications: /api/v1/notifications."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from app.api.dependencies import CurrentUser, get_notification_service
from app.common.schemas import Page, PageQuery
from app.modules.notifications.service import Notification, NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])

Notifications = Annotated[NotificationService, Depends(get_notification_service)]


class NotificationResponse(BaseModel):
    id: str
    kind: str
    title: str
    body: str
    link: str | None
    created_at: str
    read_at: str | None

    @classmethod
    def from_notification(cls, item: Notification) -> "NotificationResponse":
        return cls(
            id=item.id,
            kind=item.kind.value,
            title=item.title,
            body=item.body,
            link=item.link,
            created_at=item.created_at.isoformat(),
            read_at=item.read_at.isoformat() if item.read_at else None,
        )


class UnreadCountResponse(BaseModel):
    unread: int


@router.get("", response_model=Page[NotificationResponse])
async def list_notifications(
    current_user: CurrentUser,
    notifications: Notifications,
    paging: Annotated[PageQuery, Depends()],
    unread_only: bool = False,
) -> Page[NotificationResponse]:
    items, total = await notifications.list_for_user(
        current_user.id, unread_only=unread_only, skip=paging.skip, limit=paging.page_size
    )
    return Page(
        items=[NotificationResponse.from_notification(item) for item in items],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/unread-count", response_model=UnreadCountResponse)
async def unread_count(
    current_user: CurrentUser, notifications: Notifications
) -> UnreadCountResponse:
    return UnreadCountResponse(unread=await notifications.unread_count(current_user.id))


@router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(
    notification_id: str, current_user: CurrentUser, notifications: Notifications
) -> None:
    await notifications.mark_read(current_user.id, notification_id)


@router.post("/read-all", response_model=UnreadCountResponse)
async def mark_all_read(
    current_user: CurrentUser, notifications: Notifications
) -> UnreadCountResponse:
    await notifications.mark_all_read(current_user.id)
    return UnreadCountResponse(unread=0)
