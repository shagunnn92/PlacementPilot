"""Authenticated endpoint for evidence-grounded job matching."""

from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_session
from app.embeddings import EmbeddingClient, EmbeddingError, provide_embedding_client
from app.evidence_judging import EvidenceJudgmentError, judge_retrieved_evidence
from app.evidence_matching import calculate_match_score, retrieve_evidence
from app.models import JobAnalysis, Requirement as RequirementRecord, User
from app.rate_limit import limiter
from app.requirements_extraction import (
    MAX_JOB_DESCRIPTION_CHARS,
    RequirementExtractionError,
    RequirementLLMClient,
    extract_requirements,
)
from app.routes.requirements import get_requirement_client

router = APIRouter(prefix="/analysis", tags=["analysis"])


class MatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_description: str = Field(min_length=50, max_length=MAX_JOB_DESCRIPTION_CHARS)


class RequirementMatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    requirement: str = Field(validation_alias=AliasChoices("text", "requirement"))
    category: Literal["skill", "eligibility", "responsibility"]
    priority: Literal["must-have", "preferred"]
    status: Literal["supported", "no_evidence"]
    quote: Optional[str] = None
    source_filename: Optional[str] = None
    similarity: Optional[float] = None


class MatchResponse(BaseModel):
    analysis_id: int
    score: int
    supported_count: int
    total_count: int
    requirements: list[RequirementMatchResponse]


class SavedAnalysisResponse(MatchResponse):
    model_config = ConfigDict(from_attributes=True)

    analysis_id: int = Field(validation_alias=AliasChoices("id", "analysis_id"))
    created_at: datetime
    job_description: str


@router.post("/match", response_model=MatchResponse)
@limiter.limit("3/minute")
def match_job_description(
    request: Request,
    body: MatchRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
    llm: RequirementLLMClient = Depends(get_requirement_client),
    embedder: EmbeddingClient = Depends(provide_embedding_client),
) -> MatchResponse:
    try:
        extracted = extract_requirements(body.job_description, llm)
    except RequirementExtractionError as exc:
        raise HTTPException(status_code=502, detail="Could not extract valid job requirements") from exc

    requirements_with_evidence = []
    try:
        for requirement in extracted.requirements:
            matches = retrieve_evidence(
                session,
                user_id=user.id,
                requirement=requirement.text,
                embedder=embedder,
                limit=3,
            )
            requirements_with_evidence.append(
                (requirement.text, requirement.category, requirement.priority, matches)
            )
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail="Could not retrieve resume evidence") from exc

    try:
        assessments = judge_retrieved_evidence(requirements_with_evidence, llm)
    except EvidenceJudgmentError as exc:
        raise HTTPException(status_code=502, detail="Could not judge retrieved evidence") from exc

    statuses = [assessment.finding.status for assessment in assessments]
    priorities = [assessment.priority for assessment in assessments]
    score = calculate_match_score(priorities, statuses)
    analysis = JobAnalysis(
        user_id=user.id,
        job_description=body.job_description,
        score=score,
        supported_count=sum(status == "supported" for status in statuses),
        total_count=len(statuses),
        requirements=[
            RequirementRecord(
                text=assessment.requirement,
                category=assessment.category,
                priority=assessment.priority,
                status=assessment.finding.status,
                quote=assessment.finding.quote,
                source_filename=assessment.finding.filename,
                similarity=assessment.similarity,
            )
            for assessment in assessments
        ],
    )
    session.add(analysis)
    session.commit()
    session.refresh(analysis)
    return MatchResponse(
        analysis_id=analysis.id,
        score=score,
        supported_count=sum(status == "supported" for status in statuses),
        total_count=len(statuses),
        requirements=[
            RequirementMatchResponse(
                requirement=assessment.requirement,
                category=assessment.category,
                priority=assessment.priority,
                status=assessment.finding.status,
                quote=assessment.finding.quote,
                source_filename=assessment.finding.filename,
                similarity=assessment.similarity,
            )
            for assessment in assessments
        ],
    )


@router.get("/history", response_model=list[SavedAnalysisResponse])
@limiter.limit("60/minute")
def list_saved_analyses(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[SavedAnalysisResponse]:
    """Return only saved reports owned by the signed-in user."""
    analyses = (
        session.query(JobAnalysis)
        .filter(JobAnalysis.user_id == user.id)
        .order_by(desc(JobAnalysis.created_at), desc(JobAnalysis.id))
        .limit(limit)
        .all()
    )
    return [SavedAnalysisResponse.model_validate(analysis, from_attributes=True) for analysis in analyses]
