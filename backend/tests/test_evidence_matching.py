import pytest

from app.embeddings import EMBEDDING_DIMENSION
from app.evidence_matching import (
    RetrievedEvidence,
    calculate_match_score,
    retrieve_evidence,
    verify_finding,
)
from app.models import EvidenceChunk


class FakeEmbedder:
    def embed(self, texts):
        assert len(texts) == 1
        return [[0.1] * EMBEDDING_DIMENSION]


class FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters = []
        self.requested_limit = None

    def join(self, *_args):
        return self

    def filter(self, expression):
        self.filters.append(expression)
        return self

    def order_by(self, *_args):
        return self

    def limit(self, value):
        self.requested_limit = value
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.query_object = FakeQuery(rows)

    def query(self, *_entities):
        return self.query_object


def test_retrieval_limits_chunks_to_the_owning_user_and_sorts_by_similarity():
    chunk = EvidenceChunk(id=7, document_id=3, content="Built a Python API.")
    session = FakeSession([(chunk, "resume.txt", 0.2)])
    found = retrieve_evidence(
        session,
        user_id=42,
        requirement="Python API experience",
        embedder=FakeEmbedder(),
        limit=4,
    )
    assert found == [RetrievedEvidence(7, "resume.txt", "Built a Python API.", 0.8)]
    assert any(
        "user_id" in str(clause) and getattr(clause.right, "value", None) == 42
        for clause in session.query_object.filters
    )
    assert session.query_object.requested_limit == 4


def test_retrieval_rejects_unsafe_limit():
    with pytest.raises(ValueError):
        retrieve_evidence(FakeSession([]), user_id=1, requirement="Python", embedder=FakeEmbedder(), limit=21)


def test_quote_verification_requires_an_exact_retrieved_substring():
    evidence = [RetrievedEvidence(1, "resume.txt", "Built a Python API with FastAPI.", 0.9)]
    good = verify_finding(
        model_says_supported=True,
        quote="Python API with FastAPI",
        evidence=evidence,
    )
    forged = verify_finding(
        model_says_supported=True,
        quote="Led a team of 20 engineers",
        evidence=evidence,
    )
    assert good.status == "supported"
    assert good.filename == "resume.txt"
    assert forged.status == "no_evidence"
    assert forged.quote is None


def test_scoring_is_deterministic_and_weights_required_items_twice():
    assert calculate_match_score(
        ["must-have", "preferred"], ["supported", "no_evidence"]
    ) == 67
    assert calculate_match_score(
        ["must-have", "preferred"], ["no_evidence", "supported"]
    ) == 33
    assert calculate_match_score([], []) == 0
