"""Authorized, short-lived playback ticket endpoint."""
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.core.config import get_settings
from app.db import get_db
from app.models import Course, Enrollment, Lesson, User

router = APIRouter(prefix="/api/v1", tags=["media"])


class PlaybackTicketOut(BaseModel):
    token: str
    expires_at: int
    token_type: str = "Bearer"


@router.post("/lessons/{lesson_id}/playback-ticket", response_model=PlaybackTicketOut)
async def create_playback_ticket(
    lesson_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    course = db.get(Course, lesson.course_id)
    if course is None or course.status != "published":
        raise HTTPException(status_code=404, detail="Course not found")

    allowed = user.role == "admin" or course.instructor_id == user.id or lesson.is_preview
    if not allowed and user.role == "student":
        enrollment = db.query(Enrollment).filter_by(
            student_id=user.id, course_id=course.id
        ).first()
        allowed = enrollment is not None
    if not allowed:
        raise HTTPException(status_code=403, detail="An active course enrollment is required")

    if not lesson.video_asset_key:
        raise HTTPException(status_code=404, detail="Video is not available for this lesson")

    settings = get_settings()
    internal_key = settings.media_internal_key
    if not internal_key or len(internal_key.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Playback service is not configured")

    payload = {
        "user_id": user.id,
        "course_id": course.id,
        "asset_key": lesson.video_asset_key,
        "ttl_seconds": 180,
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0)) as client:
            response = await client.post(
                f"{settings.media_service_url.rstrip('/')}/internal/v1/tickets",
                json=payload,
                headers={"X-Internal-Key": internal_key},
            )
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=503, detail="Playback service is temporarily unavailable")

    return PlaybackTicketOut(token=data["token"], expires_at=data["expires_at"])
