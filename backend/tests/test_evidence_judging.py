import json

from fastapi.testclient import TestClient

from app.auth import get_current_user
from app.database import get_session
from app.embeddings import EMBEDDING_DIMENSION, provide_embedding_client
from app.evidence_judging import judge_retrieved_evidence
from app.evidence_matching import RetrievedEvidence
from app.main import app
from app.models import User
from app.rate_limit import limiter
from app.routes.requirements import get_requirement_client


JOB = "We are hiring an engineer. Python experience is required for this role."
class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.prompts = []

    def complete(self, prompt):
        self.prompts.append(prompt)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class EmptyQuery:
    def join(self, *_args):
        return self

    def filter(self, *_args):
        return self

    def order_by(self, *_args):
        return self

    def limit(self, *_args):
        return self

    def all(self):
        return []


class EmptySession:
    def query(self, *_args):
        return EmptyQuery()


class FakeEmbedder:
    def embed(self, texts):
        return [[0.1] * EMBEDDING_DIMENSION for _ in texts]


def test_match_endpoint_returns_no_evidence_without_calling_judge():
    client = FakeClient([json.dumps({"requirements": [{
        "text": "Python experience",
        "category": "skill",
        "priority": "must-have",
    }]})])
    app.dependency_overrides[get_session] = EmptySession
    app.dependency_overrides[get_current_user] = lambda: User(id=42, email="owner@example.com", password_hash="test")
    app.dependency_overrides[get_requirement_client] = lambda: client
    app.dependency_overrides[provide_embedding_client] = FakeEmbedder
    limiter.reset()
    try:
        response = TestClient(app).post("/analysis/match", json={"job_description": JOB})
    finally:
        app.dependency_overrides.clear()
        limiter.reset()
    assert response.status_code == 200
    assert response.json() == {
        "score": 0,
        "supported_count": 0,
        "total_count": 1,
        "requirements": [{
            "requirement": "Python experience",
            "category": "skill",
            "priority": "must-have",
            "status": "no_evidence",
            "quote": None,
            "source_filename": None,
            "similarity": None,
        }],
    }
    assert len(client.prompts) == 1  # extraction only; no resume evidence went to the judge


def test_judge_quote_is_verified_against_its_exact_chunk():
    evidence = RetrievedEvidence(12, "resume.txt", "Built a Python API using FastAPI.", 0.82)
    client = FakeClient(
        [json.dumps({"judgments": [{
            "requirement_index": 0,
            "supported": True,
            "evidence_chunk_id": 12,
            "quote": "Python API using FastAPI",
        }]})]
    )
    results = judge_retrieved_evidence(
        [("Python API development", "skill", "must-have", [evidence])],
        client,
        retry_sleep=lambda _delay: None,
    )
    assert results[0].finding.status == "supported"
    assert results[0].finding.quote == "Python API using FastAPI"
    assert results[0].similarity == 0.82
    assert "Built a Python API" in client.prompts[0]


def test_judge_forged_quote_is_downgraded_and_empty_retrieval_skips_model():
    evidence = RetrievedEvidence(5, "resume.txt", "Used Python in a project.", 0.7)
    client = FakeClient(
        [json.dumps({"judgments": [{
            "requirement_index": 0,
            "supported": True,
            "evidence_chunk_id": 5,
            "quote": "Managed a team of 20 people",
        }]})]
    )
    results = judge_retrieved_evidence(
        [
            ("Team leadership", "skill", "preferred", [evidence]),
            ("Cloud deployment", "skill", "must-have", []),
        ],
        client,
        retry_sleep=lambda _delay: None,
    )
    assert [item.finding.status for item in results] == ["no_evidence", "no_evidence"]
    assert len(client.prompts) == 1


def test_judgment_parser_retries_bad_response_and_preserves_all_requirements():
    client = FakeClient([
        "not json",
        json.dumps({"judgments": [{"requirement_index": 0, "supported": False}]}),
    ])
    delays = []
    results = judge_retrieved_evidence(
        [("Python", "skill", "must-have", [RetrievedEvidence(1, "r.txt", "Python project", 0.5)])],
        client,
        retry_sleep=delays.append,
    )
    assert results[0].finding.status == "no_evidence"
    assert len(client.prompts) == 2
    assert delays == [1.0]
