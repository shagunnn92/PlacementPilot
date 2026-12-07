"""FastAPI application and database readiness endpoint."""

import os

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_session
from app.rate_limit import limiter
from app.routes.auth import router as auth_router
from app.routes.analysis import router as analysis_router
from app.routes.analytics import router as analytics_router
from app.routes.evidence import router as evidence_router
from app.routes.requirements import router as requirements_router

app = FastAPI(title="PlacementPilot API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.include_router(auth_router)
app.include_router(analysis_router)
app.include_router(analytics_router)
app.include_router(evidence_router)
app.include_router(requirements_router)


@app.get("/health")
@limiter.limit("120/minute")
def health(request: Request, session: Session = Depends(get_session)) -> dict[str, str]:
    """Return ready only when the API can also reach PostgreSQL."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "ok"}
