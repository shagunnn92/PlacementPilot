"""Protected text-file ingestion endpoints for resumes and project READMEs."""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_session
from app.embeddings import EmbeddingError, EmbeddingClient, provide_embedding_client
from app.ingestion import ingest_document
from app.models import User
from app.rate_limit import limiter

router = APIRouter(prefix="/evidence", tags=["evidence"])
MAX_UPLOAD_BYTES = 1_000_000
ALLOWED_SUFFIXES = {".txt", ".md"}


class EvidenceUploadResponse(BaseModel):
    document_id: int
    filename: str
    chunk_count: int
    character_count: int


@router.post("", response_model=EvidenceUploadResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
def upload_evidence(
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    embedder: EmbeddingClient = Depends(provide_embedding_client),
) -> EvidenceUploadResponse:
    filename = Path(file.filename or "").name
    if not filename or Path(filename).suffix.lower() not in ALLOWED_SUFFIXES:
        raise HTTPException(status_code=415, detail="Upload a .txt or .md text file")

    raw_content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw_content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds the 1 MB upload limit")
    try:
        content = raw_content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="File must contain UTF-8 text") from exc
    if not content.strip():
        raise HTTPException(status_code=422, detail="File cannot be empty")

    try:
        document, chunk_count = ingest_document(
            session,
            user_id=user.id,
            filename=filename,
            content=content,
            embedder=embedder,
        )
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return EvidenceUploadResponse(
        document_id=document.id,
        filename=filename,
        chunk_count=chunk_count,
        character_count=len(content),
    )
