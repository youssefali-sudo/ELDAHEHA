"""Instructor onboarding and public course catalogue endpoints."""
from datetime import datetime, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.db import get_db
from app.models import AuditLog, Course, Enrollment, InstructorProfile, Lesson, User

router = APIRouter(prefix="/api/v1", tags=["courses"])


class InstructorApply(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    bio: str | None = Field(default=None, max_length=2000)


class CourseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=12000)
    subject: str | None = Field(default=None, max_length=100)
    grade_level: str | None = Field(default=None, max_length=80)
    price: float = Field(ge=0, le=1000000)


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    instructor_id: int
    title: str
    description: str | None
    subject: str | None
    grade_level: str | None
    price: float
    currency: str
    status: str
    created_at: datetime


class LessonCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    position: int = Field(ge=1, le=1000)
    duration_seconds: int | None = Field(default=None, ge=1, le=86400)
    is_preview: bool = False


class LessonOut(BaseModel):
    id: int
    course_id: int
    title: str
    description: str | None
    position: int
    duration_seconds: int | None
    is_preview: bool
    created_at: datetime


def _audit(db: Session, actor_id: int, action: str, entity_type: str, entity_id: int):
    db.add(AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id),
        created_at=datetime.now(timezone.utc),
    ))


@router.post("/instructors/apply", status_code=status.HTTP_201_CREATED)
def apply_as_instructor(
    payload: InstructorApply,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=409, detail="Account is already assigned a different role")
    existing = db.query(InstructorProfile).filter_by(user_id=user.id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Instructor profile already exists")
    profile = InstructorProfile(
        user_id=user.id,
        display_name=payload.display_name.strip(),
        bio=payload.bio,
        status="active",
    )
    user.role = "instructor"
    db.add(profile)
    _audit(db, user.id, "instructor.profile_created", "instructor_profile", user.id)
    db.commit()
    return {"role": user.role, "instructor_status": profile.status}


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role not in {"instructor", "admin"}:
        raise HTTPException(status_code=403, detail="Instructor access required")
    course = Course(
        instructor_id=user.id,
        title=payload.title.strip(),
        description=payload.description,
        subject=payload.subject,
        grade_level=payload.grade_level,
        price=payload.price,
        status="published",
    )
    db.add(course)
    db.flush()
    _audit(db, user.id, "course.published", "course", course.id)
    db.commit()
    db.refresh(course)
    return course


@router.get("/courses", response_model=list[CourseOut])
def list_courses(
    q: str | None = Query(default=None, max_length=100),
    subject: str | None = Query(default=None, max_length=100),
    grade_level: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=24, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Course).filter(Course.status == "published")
    if q:
        query = query.filter(Course.title.ilike(f"%{q}%"))
    if subject:
        query = query.filter(Course.subject == subject)
    if grade_level:
        query = query.filter(Course.grade_level == grade_level)
    return query.order_by(Course.created_at.desc()).offset(offset).limit(limit).all()



@router.post("/courses/{course_id}/enroll", status_code=status.HTTP_201_CREATED)
def enroll_in_free_course(
    course_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Student account required")
    course = db.get(Course, course_id)
    if course is None or course.status != "published":
        raise HTTPException(status_code=404, detail="Course not found")
    if float(course.price) != 0:
        raise HTTPException(status_code=402, detail="Paid checkout is not enabled until a payment provider is configured")
    existing = db.query(Enrollment).filter_by(student_id=user.id, course_id=course.id).first()
    if existing:
        return {"enrolled": True, "already_enrolled": True, "course_id": course.id}
    enrollment = Enrollment(student_id=user.id, course_id=course.id)
    db.add(enrollment)
    _audit(db, user.id, "course.free_enrolled", "course", course.id)
    db.commit()
    return {"enrolled": True, "already_enrolled": False, "course_id": course.id}


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if course is None or course.status != "published":
        raise HTTPException(status_code=404, detail="Course not found")
    return course


@router.post("/courses/{course_id}/lessons", response_model=LessonOut, status_code=status.HTTP_201_CREATED)
def add_lesson(
    course_id: int,
    payload: LessonCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    course = db.get(Course, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Course not found")
    if course.instructor_id != user.id and user.role != "admin":
        raise HTTPException(status_code=403, detail="You cannot edit this course")
    lesson = Lesson(
        course_id=course.id,
        title=payload.title.strip(),
        description=payload.description,
        position=payload.position,
        duration_seconds=payload.duration_seconds,
        is_preview=payload.is_preview,
    )
    db.add(lesson)
    _audit(db, user.id, "lesson.created", "lesson", course.id)
    db.commit()
    db.refresh(lesson)
    return lesson


@router.get("/courses/{course_id}/lessons", response_model=list[LessonOut])
def list_lessons(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if course is None or course.status != "published":
        raise HTTPException(status_code=404, detail="Course not found")
    # Asset keys and private video locations are deliberately never returned here.
    return db.query(Lesson).filter_by(course_id=course_id).order_by(Lesson.position).all()
