from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app


def test_instructor_can_publish_course_and_add_lessons(monkeypatch, tmp_path):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough-32-bytes")
    monkeypatch.setenv("MEDIA_STORAGE_DIR", str(tmp_path))
    from app.core.config import get_settings
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            created = client.post("/api/v1/auth/register", json={
                "email": "teacher@example.com", "password": "strong-test-password"
            })
            token_response = client.post("/api/v1/auth/login", json={
                "email": "teacher@example.com", "password": "strong-test-password"
            })
            headers = {"Authorization": f"Bearer {token_response.json()['access_token']}"}

            applied = client.post("/api/v1/instructors/apply", headers=headers, json={
                "display_name": "Teacher", "bio": "Math educator"
            })
            assert applied.status_code == 201
            assert applied.json()["role"] == "instructor"
            assert applied.json()["instructor_status"] == "active"

            course = client.post("/api/v1/courses", headers=headers, json={
                "title": "Algebra Basics", "subject": "Math", "grade_level": "Secondary", "price": 120
            })
            assert course.status_code == 201
            course_id = course.json()["id"]
            assert course.json()["status"] == "published"

            lesson = client.post(f"/api/v1/courses/{course_id}/lessons", headers=headers, json={
                "title": "Introduction", "position": 1, "duration_seconds": 600
            })
            assert lesson.status_code == 201
            ticket = client.post(
                f"/api/v1/lessons/{lesson.json()['id']}/playback-ticket",
                headers=headers,
            )
            assert ticket.status_code == 404
            assert ticket.json()["detail"] == "Video is not available for this lesson"

            from app.api import video_upload_routes
            monkeypatch.setattr(video_upload_routes, "_encryption_key", lambda: b"k" * 32)
            video_bytes = b"\x00\x00\x00\x18ftypmp42" + b"test-video-payload"
            uploaded = client.post(
                f"/api/v1/lessons/{lesson.json()['id']}/video",
                headers=headers,
                files={"file": ("lesson.mp4", video_bytes, "video/mp4")},
            )
            assert uploaded.status_code == 201, uploaded.text
            asset_key = uploaded.json()["asset_key"]
            encrypted_file = tmp_path / f"{asset_key}.enc"
            assert encrypted_file.exists()
            assert video_bytes not in encrypted_file.read_bytes()

            public_list = client.get("/api/v1/courses")
            assert public_list.status_code == 200
            assert any(item["id"] == course_id for item in public_list.json())

            public_lessons = client.get(f"/api/v1/courses/{course_id}/lessons")
            assert public_lessons.status_code == 200
            assert "video_asset_key" not in public_lessons.json()[0]

            paid_attempt = client.post(f"/api/v1/courses/{course_id}/enroll", headers=headers)
            assert paid_attempt.status_code == 403

            free_course = client.post("/api/v1/courses", headers=headers, json={
                "title": "Free Starter", "subject": "Math", "grade_level": "Secondary", "price": 0
            })
            assert free_course.status_code == 201
            student_register = client.post("/api/v1/auth/register", json={
                "email": "student@example.com", "password": "another-strong-password"
            })
            assert student_register.status_code == 201
            student_login = client.post("/api/v1/auth/login", json={
                "email": "student@example.com", "password": "another-strong-password"
            })
            student_headers = {"Authorization": f"Bearer {student_login.json()['access_token']}"}
            unauthorized_upload = client.post(
                f"/api/v1/lessons/{lesson.json()['id']}/video",
                headers=student_headers,
                files={"file": ("lesson.mp4", video_bytes, "video/mp4")},
            )
            assert unauthorized_upload.status_code == 403
            paid_student_attempt = client.post(f"/api/v1/courses/{course_id}/enroll", headers=student_headers)
            assert paid_student_attempt.status_code == 402
            enrolled = client.post(f"/api/v1/courses/{free_course.json()['id']}/enroll", headers=student_headers)
            assert enrolled.status_code == 201
            assert enrolled.json()["enrolled"] is True
            duplicate = client.post(f"/api/v1/courses/{free_course.json()['id']}/enroll", headers=student_headers)
            assert duplicate.status_code == 201
            assert duplicate.json()["already_enrolled"] is True
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
        get_settings.cache_clear()
