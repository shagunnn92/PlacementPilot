"""Rate-limited endpoint for extracting structured requirements from a job post."""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.rate_limit import limiter
from app.requirements_extraction import (
    MAX_JOB_DESCRIPTION_CHARS,
    ExtractedRequirements,
    ProviderConfigurationError,
    RequirementExtractionError,
    RequirementLLMClient,
    extract_requirements,
    provide_requirement_client,
)

router = APIRouter(prefix="/requirements", tags=["requirements"])


def get_requirement_client() -> RequirementLLMClient:
    try:
        return provide_requirement_client()
    except ProviderConfigurationError as exc:
        raise HTTPException(status_code=503, detail="Requirement extraction is not configured") from exc


class JobDescriptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=50, max_length=MAX_JOB_DESCRIPTION_CHARS)


@router.post("/extract", response_model=ExtractedRequirements)
@limiter.limit("10/minute")
def extract_job_requirements(
    request: Request,
    body: JobDescriptionRequest,
    client: RequirementLLMClient = Depends(get_requirement_client),
) -> ExtractedRequirements:
    try:
        return extract_requirements(body.text, client)
    except RequirementExtractionError as exc:
        raise HTTPException(status_code=502, detail="Could not extract valid job requirements") from exc
