from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth_routes import router as auth_router
from app.api.course_routes import router as course_router
from app.api.media_routes import router as media_router
from app.api.video_upload_routes import router as video_upload_router
from app.api.media_stream_routes import router as media_stream_router
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)
app.include_router(auth_router)
app.include_router(course_router)
app.include_router(media_router)
app.include_router(video_upload_router)
app.include_router(media_stream_router)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    """Small service index so opening the API domain does not return a 404."""
    return {
        "service": "ELDAHEHA API",
        "status": "ok",
        "health": "/health",
        "openapi": "/openapi.json",
    }


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "eldaheha-api"}
