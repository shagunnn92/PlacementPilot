"""Validate vectors and store a user's source document and evidence chunks."""

from math import isfinite

from sqlalchemy.orm import Session

from app.chunking import chunk_text
from app.embeddings import EMBEDDING_DIMENSION, EmbeddingClient, EmbeddingError
from app.models import EvidenceChunk, EvidenceDocument


def ingest_document(
    session: Session,
    *,
    user_id: int,
    filename: str,
    content: str,
    embedder: EmbeddingClient,
) -> tuple[EvidenceDocument, int]:
    """Embed first, then save the original text and its chunks in one transaction."""
    if not content.strip():
        raise ValueError("Document text cannot be empty")

    passages = chunk_text(content)
    vectors = embedder.embed(passages)
    if len(vectors) != len(passages):
        raise EmbeddingError("Embedding model returned the wrong number of vectors")
    for vector in vectors:
        if len(vector) != EMBEDDING_DIMENSION:
            raise EmbeddingError("Embedding model returned a vector with the wrong size")
        try:
            if not all(isfinite(float(value)) for value in vector):
                raise EmbeddingError("Embedding model returned a non-finite value")
        except (TypeError, ValueError) as exc:
            raise EmbeddingError("Embedding model returned a non-numeric value") from exc

    document = EvidenceDocument(user_id=user_id, filename=filename, content=content)
    try:
        session.add(document)
        session.flush()  # PostgreSQL assigns the document ID before its chunks are inserted.
        for passage, vector in zip(passages, vectors):
            session.add(EvidenceChunk(document_id=document.id, content=passage, embedding=vector))
        session.commit()
    except Exception:
        session.rollback()
        raise
    return document, len(passages)
