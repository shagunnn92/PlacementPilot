"""Per-account demand trends computed from saved job analyses."""

from collections import defaultdict

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_session
from app.models import JobAnalysis, Requirement, User
from app.rate_limit import limiter

router = APIRouter(prefix="/analytics", tags=["analytics"])


class SkillDemand(BaseModel):
    skill: str
    job_count: int
    must_have_job_count: int


class SkillDemandResponse(BaseModel):
    analyzed_job_count: int
    skills: list[SkillDemand]


@router.get("/skills", response_model=SkillDemandResponse)
@limiter.limit("60/minute")
def skill_demand(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> SkillDemandResponse:
    """Count unique extracted skills across this user's saved job analyses."""
    rows = (
        session.query(JobAnalysis.id, Requirement.text, Requirement.priority)
        .join(Requirement, Requirement.analysis_id == JobAnalysis.id)
        .filter(JobAnalysis.user_id == user.id, Requirement.category == "skill")
        .all()
    )
    analyzed_job_count = session.query(JobAnalysis.id).filter(JobAnalysis.user_id == user.id).count()
    # Deduplicate repeated mentions within one job before counting job demand.
    jobs_by_skill: dict[str, dict[int, tuple[str, bool]]] = defaultdict(dict)
    for analysis_id, text, priority in rows:
        # Ignore trailing sentence punctuation so equivalent extracted skills group together.
        key = " ".join(text.casefold().split()).rstrip(".,;:!?")
        existing = jobs_by_skill[key].get(analysis_id)
        must_have = priority == "must-have" or (existing is not None and existing[1])
        jobs_by_skill[key][analysis_id] = (text, must_have)

    skills = [
        SkillDemand(
            skill=next(iter(job_values.values()))[0],
            job_count=len(job_values),
            must_have_job_count=sum(1 for _, is_must_have in job_values.values() if is_must_have),
        )
        for job_values in jobs_by_skill.values()
    ]
    skills.sort(key=lambda item: (-item.job_count, -item.must_have_job_count, item.skill.casefold()))
    return SkillDemandResponse(analyzed_job_count=analyzed_job_count, skills=skills[:20])
