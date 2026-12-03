import pytest
from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.chunking import chunk_text
from app.database import get_session
from app.embeddings import EMBEDDING_DIMENSION, EmbeddingError, provide_embedding_client
from app.ingestion import ingest_document
from app.main import app
from app.models import EvidenceChunk, EvidenceDocument, User
from app.rate_limit import limiter


class FakeEmbedder:
    def embed(self, texts):
        return [[0.25] * EMBEDDING_DIMENSION for _ in texts]


class FakeSession:
    def __init__(self):
        self.documents = []
        self.chunks = []
        self.committed = False

    def add(self, row):
        if isinstance(row, EvidenceDocument):
            self.documents.append(row)
        elif isinstance(row, EvidenceChunk):
            self.chunks.append(row)

    def flush(self):
        self.documents[-1].id = len(self.documents)

    def commit(self):
        self.committed = True

    def rollback(self):
        self.committed = False


@pytest.fixture
def evidence_client():
    session = FakeSession()
    current_user = User(id=42, email="owner@example.com", password_hash="test-only")
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: current_user
    app.dependency_overrides[provide_embedding_client] = lambda: FakeEmbedder()
    limiter.reset()
    yield TestClient(app), session
    app.dependency_overrides.clear()
    limiter.reset()


def test_chunk_text_overlaps_and_preserves_exact_source_text():
    source = " ".join("word{}".format(index) for index in range(250))
    chunks = chunk_text(source)

    assert len(chunks) == 3
    assert all(chunk in source for chunk in chunks)
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]
    assert chunks[1].split()[-20:] == chunks[2].split()[:20]


def test_chunk_text_handles_empty_text_and_rejects_bad_sizes():
    assert chunk_text("  \n\t") == []
    with pytest.raises(ValueError):
        chunk_text("text", max_words=0)
    with pytest.raises(ValueError):
        chunk_text("text", max_words=4, overlap_words=4)


def test_ingestion_rejects_wrong_vector_dimensions_before_writing():
    class WrongSizeEmbedder:
        def embed(self, texts):
            return [[0.1] * (EMBEDDING_DIMENSION - 1) for _ in texts]

    session = FakeSession()
    with pytest.raises(EmbeddingError, match="wrong size"):
        ingest_document(
            session,
            user_id=42,
            filename="resume.txt",
            content="Some evidence text.",
            embedder=WrongSizeEmbedder(),
        )

    assert session.documents == []
    assert session.committed is False


def test_upload_embeds_and_stores_document_under_authenticated_user(evidence_client):
    client, session = evidence_client
    response = client.post(
        "/evidence",
        files={"file": ("resume.txt", b"I built a Python API and tested it with pytest.", "text/plain")},
    )

    assert response.status_code == 201
    assert response.json() == {
        "document_id": 1,
        "filename": "resume.txt",
        "chunk_count": 1,
        "character_count": 47,
    }
    assert session.committed is True
    assert session.documents[0].user_id == 42
    assert session.chunks[0].document_id == session.documents[0].id
    assert len(session.chunks[0].embedding) == EMBEDDING_DIMENSION


def test_upload_rejects_unsupported_file_type(evidence_client):
    client, _ = evidence_client
    response = client.post("/evidence", files={"file": ("resume.pdf", b"not supported", "application/pdf")})
    assert response.status_code == 415


def test_upload_requires_a_validated_user(evidence_client):
    client, _ = evidence_client
    app.dependency_overrides.pop(get_current_user)
    response = client.post("/evidence", files={"file": ("resume.txt", b"private evidence", "text/plain")})
    assert response.status_code == 401


def test_upload_rejects_invalid_utf8_and_oversized_files(evidence_client):
    client, _ = evidence_client
    invalid_text = client.post("/evidence", files={"file": ("resume.txt", b"\xff", "text/plain")})
    oversized = client.post("/evidence", files={"file": ("resume.txt", b"x" * 1_000_001, "text/plain")})

    assert invalid_text.status_code == 400
    assert oversized.status_code == 413

