"""FastAPI application and database readiness endpoint."""

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_session

app = FastAPI(title="PlacementPilot API", version="0.1.0")


@app.get("/health")
def health(session: Session = Depends(get_session)) -> dict[str, str]:
    """Return ready only when the API can also reach PostgreSQL."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok", "database": "ok"}
