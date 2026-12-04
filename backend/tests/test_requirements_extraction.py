import json

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.requirements_extraction import (
    MAX_ATTEMPTS,
    RequirementExtractionError,
    extract_requirements,
)
from app.routes.requirements import get_requirement_client

JOB = "We need a Python developer with PostgreSQL experience. Docker experience is preferred."
GOOD = json.dumps(
    {
        "requirements": [
            {"text": "Python development", "category": "skill", "priority": "must-have"},
            {"text": "Docker experience", "category": "skill", "priority": "preferred"},
        ]
    }
)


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


def test_extracts_and_validates_requirements():
    client = FakeClient([GOOD])
    result = extract_requirements(JOB, client)
    assert len(result.requirements) == 2
    assert result.requirements[0].text == "Python development"
    assert JOB in client.prompts[0]


def test_retries_invalid_json_then_succeeds():
    client = FakeClient(["not json", GOOD])
    delays = []
    result = extract_requirements(JOB, client, retry_sleep=delays.append)
    assert len(result.requirements) == 2
    assert len(client.prompts) == 2
    assert "JSONDecodeError" in client.prompts[1]
    assert delays == [1.0]


def test_retries_schema_invalid_response_then_succeeds():
    bad = '{"requirements":[{"text":"Python","category":"unsupported","priority":"must-have"}]}'
    client = FakeClient([bad, GOOD])
    assert extract_requirements(JOB, client, retry_sleep=lambda _delay: None).requirements[0].category == "skill"
    assert len(client.prompts) == 2


def test_stops_after_three_failed_attempts():
    client = FakeClient(["bad", "also bad", "still bad"])
    with pytest.raises(RequirementExtractionError):
        extract_requirements(JOB, client, retry_sleep=lambda _delay: None)
    assert len(client.prompts) == MAX_ATTEMPTS


def test_provider_error_is_retried_with_a_bound():
    client = FakeClient([RuntimeError("network"), GOOD])
    assert extract_requirements(JOB, client, retry_sleep=lambda _delay: None).requirements
    assert len(client.prompts) == 2


def test_requirement_text_is_trimmed_and_empty_text_rejected():
    client = FakeClient(['{"requirements":[{"text":"  Python  ","category":"skill","priority":"must-have"}]}'])
    assert extract_requirements(JOB, client).requirements[0].text == "Python"
    invalid = FakeClient(['{"requirements":[{"text":"  ","category":"skill","priority":"must-have"}]}'] * 3)
    with pytest.raises(RequirementExtractionError):
        extract_requirements(JOB, invalid, retry_sleep=lambda _delay: None)


def test_endpoint_returns_checked_result_and_rejects_bad_input():
    app.dependency_overrides[get_requirement_client] = lambda: FakeClient([GOOD])
    try:
        response = TestClient(app).post("/requirements/extract", json={"text": JOB})
        too_short = TestClient(app).post("/requirements/extract", json={"text": "short"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert len(response.json()["requirements"]) == 2
    assert too_short.status_code == 422
