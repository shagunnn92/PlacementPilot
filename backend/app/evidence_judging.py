"""Ask the configured LLM to judge retrieved evidence, then verify it locally."""

import json
import logging
import time
from dataclasses import dataclass
from typing import Callable, Literal, Optional, Sequence

import httpx
from pydantic import BaseModel, ConfigDict, Field

from app.evidence_matching import RetrievedEvidence, VerifiedFinding, verify_finding
from app.requirements_extraction import MAX_ATTEMPTS, RequirementLLMClient

logger = logging.getLogger(__name__)


class ProposedJudgment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    requirement_index: int = Field(ge=0)
    supported: bool
    evidence_chunk_id: Optional[int] = None
    quote: Optional[str] = Field(default=None, max_length=1000)


class JudgmentSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    judgments: list[ProposedJudgment] = Field(max_length=100)


class EvidenceJudgmentError(RuntimeError):
    """The model could not return a valid evidence judgment."""


@dataclass(frozen=True)
class RequirementAssessment:
    requirement: str
    category: Literal["skill", "eligibility", "responsibility"]
    priority: Literal["must-have", "preferred"]
    finding: VerifiedFinding
    similarity: Optional[float]


def _build_prompt(
    requirements: Sequence[tuple[str, Sequence[RetrievedEvidence]]],
    correction: str = "",
) -> str:
    payload = []
    for index, (requirement, evidence) in enumerate(requirements):
        payload.append(
            {
                "requirement_index": index,
                "requirement": requirement,
                "evidence": [
                    {"chunk_id": item.chunk_id, "text": item.content}
                    for item in evidence
                ],
            }
        )
    return (
        "Judge whether the supplied resume/project evidence directly supports each job requirement. "
        "Do not use outside knowledge or infer experience. For each supported requirement, return one exact "
        "verbatim quote from one supplied evidence chunk and its chunk_id. Otherwise set supported false and "
        "quote and evidence_chunk_id to null. Return only JSON shaped as "
        "{\"judgments\":[{\"requirement_index\":0,\"supported\":true,"
        "\"evidence_chunk_id\":1,\"quote\":\"exact source text\"}]}. "
        + correction
        + "\n\nINPUT:\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def _get_judgments(
    requirements: Sequence[tuple[str, Sequence[RetrievedEvidence]]],
    client: RequirementLLMClient,
    retry_sleep: Callable[[float], None],
) -> JudgmentSet:
    correction = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return JudgmentSet.model_validate_json(client.complete(_build_prompt(requirements, correction)))
        except Exception as exc:
            reason = "HTTP {0}".format(exc.response.status_code) if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
            logger.warning("Evidence judgment attempt %d failed: %s", attempt, reason)
            correction = " Previous output failed validation ({0}); return corrected JSON only.".format(reason)
            if attempt < MAX_ATTEMPTS:
                retry_sleep(float(min(2 ** (attempt - 1), 4)))
    raise EvidenceJudgmentError("Could not produce valid evidence judgments after 3 attempts")


def judge_retrieved_evidence(
    requirements: Sequence[tuple[str, str, str, Sequence[RetrievedEvidence]]],
    client: RequirementLLMClient,
    retry_sleep: Callable[[float], None] = time.sleep,
) -> list[RequirementAssessment]:
    """Judge retrieved chunks and downgrade every quote not verified as exact text."""
    if not requirements:
        return []
    with_evidence = [(text, evidence) for text, _category, _priority, evidence in requirements if evidence]
    proposed_by_index = {}
    if with_evidence:
        judgments = _get_judgments(with_evidence, client, retry_sleep).judgments
        proposed_by_index = {item.requirement_index: item for item in judgments}

    # The prompt indexes only requirements with retrieved text, so map those indexes back.
    evidence_indexes = [index for index, item in enumerate(requirements) if item[3]]
    result = []
    for index, (text, category, priority, evidence) in enumerate(requirements):
        finding = VerifiedFinding(status="no_evidence")
        similarity = evidence[0].similarity if evidence else None
        if evidence:
            judge_index = evidence_indexes.index(index)
            proposed = proposed_by_index.get(judge_index)
            if proposed is not None:
                allowed = [item for item in evidence if item.chunk_id == proposed.evidence_chunk_id]
                finding = verify_finding(
                    model_says_supported=proposed.supported,
                    quote=proposed.quote,
                    evidence=allowed,
                )
                if finding.status == "supported":
                    similarity = next(
                        item.similarity
                        for item in allowed
                        if item.chunk_id == proposed.evidence_chunk_id and proposed.quote in item.content
                    )
        result.append(RequirementAssessment(text, category, priority, finding, similarity))
    return result
