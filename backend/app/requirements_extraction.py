"""Validated job requirement extraction with bounded retries."""

import json
import os
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

MAX_ATTEMPTS = 3
MAX_JOB_DESCRIPTION_CHARS = 20_000


class Requirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=3, max_length=300)
    category: Literal["skill", "eligibility", "responsibility"]
    priority: Literal["must-have", "preferred"]

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("requirement text is too short")
        return value


class ExtractedRequirements(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirements: list[Requirement] = Field(min_length=1, max_length=100)


class RequirementLLMClient(Protocol):
    def complete(self, prompt: str) -> str:
        """Return model output as text; callers must validate it."""


class RequirementExtractionError(RuntimeError):
    """The model could not produce valid requirements within the retry limit."""


class ProviderConfigurationError(RuntimeError):
    """The selected provider is missing configuration or is unsupported."""


class HTTPRequirementClient:
    """Small HTTPX adapter for Gemini and OpenAI-compatible chat APIs."""

    def __init__(self, provider: str, model: str, api_key: str, timeout: float = 30.0) -> None:
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, prompt: str) -> str:
        if self.provider == "gemini":
            url = "https://generativelanguage.googleapis.com/v1beta/models/{0}:generateContent".format(self.model)
            payload = {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
            }
            headers = {"x-goog-api-key": self.api_key}
            response = httpx.post(url, headers=headers, json=payload, timeout=self.timeout)
            response.raise_for_status()
            return response.json()["candidates"][0]["content"]["parts"][0]["text"]

        base_urls = {
            "openai": "https://api.openai.com/v1/chat/completions",
            "groq": "https://api.groq.com/openai/v1/chat/completions",
        }
        url = base_urls[self.provider]
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "Extract job requirements. Return only a JSON object."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0,
            "response_format": {"type": "json_object"},
        }
        response = httpx.post(
            url,
            headers={"Authorization": "Bearer " + self.api_key},
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]


def provide_requirement_client() -> RequirementLLMClient:
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "").strip()
    if provider not in {"gemini", "openai", "groq"}:
        raise ProviderConfigurationError("Configure LLM_PROVIDER as gemini, openai, or groq")
    if not api_key or not model:
        raise ProviderConfigurationError("Configure LLM_API_KEY and LLM_MODEL")
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
    except ValueError as exc:
        raise ProviderConfigurationError("LLM_TIMEOUT_SECONDS must be a number") from exc
    return HTTPRequirementClient(provider, model, api_key, timeout)


def _prompt(job_description: str, previous_error: str = "") -> str:
    correction = " Previous response failed validation: {0}. Return corrected JSON only.".format(previous_error) if previous_error else ""
    return (
        "Extract explicit job requirements from the job description below. Do not invent criteria. "
        "Return one JSON object shaped as {\"requirements\":[{\"text\":\"...\","
        "\"category\":\"skill|eligibility|responsibility\","
        "\"priority\":\"must-have|preferred\"}]}. "
        "Use must-have only for clearly required items and preferred for explicitly preferred items."
        + correction
        + "\n\nJOB DESCRIPTION:\n"
        + job_description
    )


def extract_requirements(job_description: str, client: RequirementLLMClient) -> ExtractedRequirements:
    """Call the provider at most three times and validate every JSON response."""
    previous_error = ""
    for _ in range(MAX_ATTEMPTS):
        try:
            raw = client.complete(_prompt(job_description, previous_error))
            result = ExtractedRequirements.model_validate(json.loads(raw))
            return result
        except (Exception,) as exc:
            # Validation/provider failures share the same bounded retry path.
            previous_error = type(exc).__name__
    raise RequirementExtractionError("Could not extract valid requirements after 3 attempts")
