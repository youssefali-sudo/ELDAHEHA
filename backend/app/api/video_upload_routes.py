"""Private, authenticated video uploads encrypted at rest with AES-256-GCM."""
import os
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.core.config import get_settings
from app.db import get_db
from app.models import AuditLog, Course, Lesson, User
from app.core.security import _encryption_key

router = APIRouter(prefix="/api/v1", tags=["media"])

MAX_VIDEO_BYTES = 500 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
ALLOWED_TYPES = {"video/mp4", "video/webm"}


def _valid_video_header(header: bytes) -> bool:
    return (len(header) >= 12 and header[4:8] == b"ftyp") or header.startswith(bytes.fromhex("1a45dfa3"))


@router.post("/lessons/{lesson_id}/video", status_code=201)
async def upload_lesson_video(
    lesson_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    course = db.get(Course, lesson.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if user.role != "admin" and course.instructor_id != user.id:
        raise HTTPException(status_code=403, detail="Only the course owner can upload lesson videos")
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Only MP4 and WebM videos are accepted")

    settings = get_settings()
    storage_dir = Path(settings.media_storage_dir)
    storage_dir.mkdir(parents=True, exist_ok=True)
    asset_key = uuid.uuid4().hex
    target = storage_dir / f"{asset_key}.enc"
    temporary = storage_dir / f".{asset_key}.upload"
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(_encryption_key()), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(f"ELDAHEHA-MEDIA-ASSET-v1:{asset_key}".encode())
    total = 0
    first = b""

    try:
        with temporary.open("xb") as output:
            output.write(b"EDH1" + nonce)
            while True:
                chunk = await file.read(CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail="Video exceeds the 500 MB limit")
                if len(first) < 16:
                    first += chunk[:16 - len(first)]
                encrypted = encryptor.update(chunk)
                if encrypted:
                    output.write(encrypted)
            if total == 0 or not _valid_video_header(first):
                raise HTTPException(status_code=415, detail="File content is not a supported video")
            output.write(encryptor.finalize())
            output.write(encryptor.tag)
            output.flush()
            os.fsync(output.fileno())

        os.replace(temporary, target)
        lesson.video_asset_key = asset_key
        db.add(AuditLog(
            actor_id=user.id,
            action="lesson.video_uploaded",
            entity_type="lesson",
            entity_id=str(lesson.id),
        ))
        db.commit()
    except Exception:
        temporary.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        db.rollback()
        raise
    finally:
        await file.close()

    return {"lesson_id": lesson.id, "asset_key": asset_key, "size_bytes": total, "encrypted_at_rest": True}
