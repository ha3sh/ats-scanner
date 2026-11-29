"""The finding contract (pure; SPEC §4–§5).

A finding is informational: it explains a concrete, evidence-backed piece of
resume text and gives one repair sentence. Findings never feed the score or
alignment. The order helper is the single source of truth for the report's
stable sequence: severity, page, line, id.
"""

from collections.abc import Iterable
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class FindingSeverity(StrEnum):
    """v1 text-based findings are warnings; info is reserved for softer notes."""

    INFO = "info"
    WARNING = "warning"


class FindingEvidence(BaseModel):
    """The exact line a finding came from, with its 1-based location."""

    model_config = ConfigDict(frozen=True)

    text: str = Field(min_length=1)
    page: int = Field(ge=1)
    line: int = Field(ge=1)


class FindingLocation(BaseModel):
    """Where the evidence sits in the chosen reading order."""

    model_config = ConfigDict(frozen=True)

    page: int = Field(ge=1)
    line: int = Field(ge=1)


class Finding(BaseModel):
    """One explanatory finding; never a verdict (SPEC §4)."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    severity: FindingSeverity
    title: str = Field(min_length=1)
    detail: str = Field(min_length=1)
    evidence: FindingEvidence
    location: FindingLocation
    fix: str = Field(min_length=1)


_SEVERITY_RANK = {FindingSeverity.WARNING: 0, FindingSeverity.INFO: 1}


def sort_findings(findings: Iterable[Finding]) -> tuple[Finding, ...]:
    """Deterministic order: severity, then page, line and stable id."""
    return tuple(
        sorted(
            findings,
            key=lambda finding: (
                _SEVERITY_RANK[finding.severity],
                finding.location.page,
                finding.location.line,
                finding.id,
            ),
        )
    )
