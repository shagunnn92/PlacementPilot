"""User-scoped vector retrieval and deterministic evidence handling."""

from dataclasses import dataclass
from math import isfinite
from typing import Literal, Optional, Sequence

from sqlalchemy.orm import Session

from app.embeddings import EMBEDDING_DIMENSION, EmbeddingClient, EmbeddingError
from app.models import EvidenceChunk, EvidenceDocument


@dataclass(frozen=True)
class RetrievedEvidence:
    chunk_id: int
    filename: str
    content: str
    similarity: float


@dataclass(frozen=True)
class VerifiedFinding:
    status: Literal["supported", "no_evidence"]
    quote: Optional[str] = None
    filename: Optional[str] = None


def retrieve_evidence(
    session: Session,
    *,
    user_id: int,
    requirement: str,
    embedder: EmbeddingClient,
    limit: int = 5,
) -> list[RetrievedEvidence]:
    """Return the nearest chunks owned by this user, with local query embedding."""
    if limit < 1 or limit > 20:
        raise ValueError("limit must be between 1 and 20")
    vectors = embedder.embed([requirement])
    if len(vectors) != 1 or len(vectors[0]) != EMBEDDING_DIMENSION:
        raise EmbeddingError("Embedding model returned a vector with the wrong size")
    try:
        if not all(isfinite(float(value)) for value in vectors[0]):
            raise EmbeddingError("Embedding model returned a non-finite value")
    except (TypeError, ValueError) as exc:
        raise EmbeddingError("Embedding model returned a non-numeric value") from exc

    distance = EvidenceChunk.embedding.cosine_distance(vectors[0])
    rows = (
        session.query(EvidenceChunk, EvidenceDocument.filename, distance)
        .join(EvidenceDocument, EvidenceChunk.document_id == EvidenceDocument.id)
        .filter(EvidenceDocument.user_id == user_id)
        .filter(EvidenceChunk.embedding.is_not(None))
        .order_by(distance.asc())
        .limit(limit)
        .all()
    )
    return [
        RetrievedEvidence(
            chunk_id=chunk.id,
            filename=filename,
            content=chunk.content,
            similarity=max(-1.0, min(1.0, 1.0 - float(distance_value))),
        )
        for chunk, filename, distance_value in rows
    ]


def verify_finding(
    *,
    model_says_supported: bool,
    quote: Optional[str],
    evidence: Sequence[RetrievedEvidence],
) -> VerifiedFinding:
    """Keep only an exact source substring; downgrade every unverifiable claim."""
    if not model_says_supported or not quote:
        return VerifiedFinding(status="no_evidence")
    for item in evidence:
        if quote in item.content:
            return VerifiedFinding(status="supported", quote=quote, filename=item.filename)
    return VerifiedFinding(status="no_evidence")


def calculate_match_score(priorities: Sequence[str], statuses: Sequence[str]) -> int:
    """Score supported requirements deterministically, weighting must-haves twice."""
    if len(priorities) != len(statuses):
        raise ValueError("priorities and statuses must have equal lengths")
    weights = {"must-have": 2, "preferred": 1}
    total = sum(weights.get(priority, 0) for priority in priorities)
    if total == 0:
        return 0
    earned = sum(
        weights.get(priority, 0)
        for priority, status in zip(priorities, statuses)
        if status == "supported"
    )
    return round(100 * earned / total)
