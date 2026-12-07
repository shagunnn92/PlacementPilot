"""Measure evidence-judgment quality on the labeled synthetic evaluation set."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

# Running a script by path puts its `scripts` folder on sys.path, not `backend`.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.evidence_judging import EvidenceJudgmentError, judge_retrieved_evidence
from app.evidence_matching import RetrievedEvidence
from app.requirements_extraction import ProviderConfigurationError, provide_requirement_client

DEFAULT_DATASET = BACKEND_ROOT / "evaluation" / "evidence_cases.jsonl"
ALLOWED_CATEGORIES = {"skill", "eligibility", "responsibility"}
ALLOWED_PRIORITIES = {"must-have", "preferred"}
ALLOWED_STATUS = {"supported", "no_evidence"}


def load_cases(path: Path) -> list[dict[str, Any]]:
    """Load and validate the small JSONL file before making any provider calls."""
    cases: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            case = json.loads(line)
            if (
                not isinstance(case.get("case_id"), str)
                or not isinstance(case.get("requirement"), str)
                or case.get("category") not in ALLOWED_CATEGORIES
                or case.get("priority") not in ALLOWED_PRIORITIES
                or case.get("expected_status") not in ALLOWED_STATUS
                or not isinstance(case.get("evidence"), list)
            ):
                raise ValueError("missing or invalid required fields")
            for item in case["evidence"]:
                if (
                    not isinstance(item.get("chunk_id"), int)
                    or not isinstance(item.get("filename"), str)
                    or not isinstance(item.get("content"), str)
                    or not isinstance(item.get("similarity"), (int, float))
                ):
                    raise ValueError("invalid evidence item")
            cases.append(case)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("Invalid evaluation case on line {0}: {1}".format(line_number, exc)) from exc
    if not cases:
        raise ValueError("The evaluation dataset is empty")
    if len({case["case_id"] for case in cases}) != len(cases):
        raise ValueError("Evaluation case_id values must be unique")
    return cases


def main() -> int:
    load_dotenv()
    try:
        cases = load_cases(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_DATASET)
        client = provide_requirement_client()
    except (OSError, ValueError, ProviderConfigurationError) as exc:
        print("Evaluation setup error: {0}".format(exc), file=sys.stderr)
        return 2

    inputs = [
        (
            case["requirement"],
            case["category"],
            case["priority"],
            [
                RetrievedEvidence(
                    chunk_id=item["chunk_id"],
                    filename=item["filename"],
                    content=item["content"],
                    similarity=float(item["similarity"]),
                )
                for item in case["evidence"]
            ],
        )
        for case in cases
    ]
    try:
        assessments = judge_retrieved_evidence(inputs, client)
    except EvidenceJudgmentError:
        print("Evaluation stopped: the configured provider did not return valid judgments.", file=sys.stderr)
        return 2

    true_positive = false_positive = false_negative = true_negative = 0
    verified_supported = 0
    for case, assessment in zip(cases, assessments):
        expected_supported = case["expected_status"] == "supported"
        predicted_supported = assessment.finding.status == "supported"
        if expected_supported and predicted_supported:
            true_positive += 1
        elif not expected_supported and predicted_supported:
            false_positive += 1
        elif expected_supported and not predicted_supported:
            false_negative += 1
        else:
            true_negative += 1
        if predicted_supported and assessment.finding.quote:
            if any(
                assessment.finding.quote in item["content"]
                and assessment.finding.filename == item["filename"]
                for item in case["evidence"]
            ):
                verified_supported += 1

    total = len(cases)
    correct = true_positive + true_negative
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    print("Labeled synthetic evidence evaluation")
    print("Cases: {0} | correct: {1}/{0} | accuracy: {2:.1%}".format(total, correct, correct / total))
    print("Supported precision: {0:.1%} | recall: {1:.1%} | F1: {2:.1%}".format(precision, recall, f1))
    print("Confusion counts (supported positive): TP={0} FP={1} FN={2} TN={3}".format(
        true_positive, false_positive, false_negative, true_negative
    ))
    print("Verified supported results: {0}/{1}".format(verified_supported, true_positive + false_positive))
    print("Note: this small synthetic set is a directional check, not a production-quality benchmark.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
