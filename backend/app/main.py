from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import admin, ai, annotation, auth, cases, expert_assignments, expert_sessions, files, lookups, metrics, users
from app.core.config import settings

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.1.0",
    description="Backend for the Human-AI Collaborative Brain Tumor MRI Diagnosis Platform.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth", tags=["Auth"])
app.include_router(users.router, prefix="/users", tags=["Users"])
app.include_router(lookups.router, prefix="/lookups", tags=["Lookups"])
app.include_router(cases.router, prefix="/cases", tags=["Cases"])
app.include_router(expert_assignments.router, prefix="/expert/assignments", tags=["Expert assignments"])
app.include_router(annotation.router, prefix="/expert/assignments", tags=["Annotation"])
app.include_router(expert_sessions.router, prefix="/expert", tags=["Expert sessions"])
app.include_router(ai.expert_router, prefix="/expert", tags=["AI-assisted expert"])
app.include_router(ai.router, prefix="/ai", tags=["AI"])
app.include_router(files.router, prefix="/files", tags=["Files"])
app.include_router(metrics.router, prefix="/metrics", tags=["Metrics"])
app.include_router(admin.router, prefix="/admin", tags=["Admin"])


@app.get("/")
def root() -> dict[str, str]:
    return {"service": settings.PROJECT_NAME, "docs": "/docs", "health": "/health"}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}
