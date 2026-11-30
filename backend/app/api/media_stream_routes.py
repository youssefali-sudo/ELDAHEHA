"""Short-lived-ticket protected media streaming."""
import os
import tempfile
from pathlib import Path
from typing import Iterator

import httpx
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import _encryption_key
from app.db import get_db
from app.models import Course, Enrollment, Lesson, User

router = APIRouter(prefix="/api/v1/media", tags=["media"])
CHUNK = 1024 * 1024
MAX_PLAINTEXT = 500 * 1024 * 1024


def _decrypt_to_temp(asset_key: str, source_dir: Path) -> tuple[str, int]:
    if not asset_key.isalnum() or len(asset_key) != 32:
        raise HTTPException(status_code=404, detail="Media not found")
    source = source_dir / f"{asset_key}.enc"
    if not source.is_file():
        raise HTTPException(status_code=404, detail="Media not found")
    size = source.stat().st_size
    if size < 32 or size > MAX_PLAINTEXT + 32:
        raise HTTPException(status_code=422, detail="Invalid media asset")
    handle = tempfile.NamedTemporaryFile(prefix="eldaheha-", suffix=".media", delete=False)
    temp_path = handle.name
    try:
        with source.open("rb") as encrypted, handle:
            header = encrypted.read(16)
            if len(header) != 16 or header[:4] != b"EDH1":
                raise ValueError("invalid encrypted asset header")
            nonce = header[4:]
            encrypted.seek(-16, os.SEEK_END)
            tag = encrypted.read(16)
            encrypted.seek(16)
            remaining = size - 32
            decryptor = Cipher(algorithms.AES(_encryption_key()), modes.GCM(nonce, tag)).decryptor()
            decryptor.authenticate_additional_data(f"ELDAHEHA-MEDIA-ASSET-v1:{asset_key}".encode())
            while remaining:
                chunk = encrypted.read(min(CHUNK, remaining))
                if not chunk:
                    raise ValueError("truncated encrypted asset")
                remaining -= len(chunk)
                plain = decryptor.update(chunk)
                if plain:
                    handle.write(plain)
            tail = decryptor.finalize()
            if tail:
                handle.write(tail)
            handle.flush()
            os.fsync(handle.fileno())
        return temp_path, Path(temp_path).stat().st_size
    except Exception:
        Path(temp_path).unlink(missing_ok=True)
        raise


def _range(value: str | None, size: int) -> tuple[int, int]:
    if not value:
        return 0, size - 1
    if not value.startswith("bytes=") or "," in value:
        raise HTTPException(status_code=416, detail="Invalid byte range", headers={"Content-Range": f"bytes */{size}"})
    try:
        start_text, end_text = value[6:].split("-", 1)
        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else size - 1
        else:
            suffix = int(end_text)
            start, end = max(0, size - suffix), size - 1
        if start < 0 or start >= size or end < start:
            raise ValueError
        return start, min(end, size - 1)
    except (ValueError, TypeError):
        raise HTTPException(status_code=416, detail="Invalid byte range", headers={"Content-Range": f"bytes */{size}"})


@router.get("/stream")
async def stream_media(
    request: Request,
    token: str = Query(..., min_length=20, max_length=4096),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    key = settings.media_internal_key
    if not key or len(key.encode()) < 32:
        raise HTTPException(status_code=503, detail="Media service is not configured")
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.post(
                f"{settings.media_service_url.rstrip('/')}/internal/v1/tickets/verify",
                json={"token": token},
                headers={"X-Internal-Key": key},
            )
            response.raise_for_status()
            claims = response.json()["claims"]
    except (httpx.HTTPError, ValueError, KeyError):
        raise HTTPException(status_code=401, detail="Playback ticket is invalid or expired")

    user = db.get(User, claims.get("sub"))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is inactive")
    lesson = db.query(Lesson).filter_by(video_asset_key=claims.get("asset_key")).first()
    if lesson is None or lesson.course_id != claims.get("course_id"):
        raise HTTPException(status_code=404, detail="Media not found")
    course = db.get(Course, lesson.course_id)
    if course is None or course.status != "published":
        raise HTTPException(status_code=404, detail="Media not found")
    if lesson.video_asset_key != claims.get("asset_key"):
        raise HTTPException(status_code=403, detail="Playback access denied")
    # Re-check entitlement at stream time, not only when the ticket was issued.
    user_id = claims.get("sub")
    if not isinstance(user_id, int):
        raise HTTPException(status_code=401, detail="Invalid playback ticket")
    allowed = user.role == "admin" or user_id == course.instructor_id or lesson.is_preview
    if not allowed and user.role == "student":
        allowed = db.query(Enrollment).filter_by(student_id=user_id, course_id=course.id).first() is not None
    if not allowed:
        raise HTTPException(status_code=403, detail="Course enrollment required")
    temp_path, size = _decrypt_to_temp(lesson.video_asset_key, Path(settings.media_storage_dir))
    try:
        start, end = _range(request.headers.get("range"), size)
    except Exception:
        Path(temp_path).unlink(missing_ok=True)
        raise
    length = end - start + 1

    def body() -> Iterator[bytes]:
        try:
            with open(temp_path, "rb") as source:
                source.seek(start)
                remaining = length
                while remaining:
                    chunk = source.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    yield chunk
        finally:
            Path(temp_path).unlink(missing_ok=True)

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Content-Range": f"bytes {start}-{end}/{size}" if request.headers.get("range") else "",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    headers = {k: v for k, v in headers.items() if v}
    return StreamingResponse(body(), status_code=206 if request.headers.get("range") else 200,
                              media_type="video/mp4", headers=headers)
