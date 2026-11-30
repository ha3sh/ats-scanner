"""Deterministic suggestion templates (pure; SPEC §4–§5).

Each finding id has one fixed template that turns the finding into a short,
concrete action on its own evidence. There is no model call and no
randomness: the same findings always produce the same suggestions. At most
five are reported, one per finding id, in the report's finding order.
Suggestions never feed the score, alignment or findings.
"""

from collections.abc import Callable, Iterable

from pydantic import BaseModel, ConfigDict, Field

from ats_scanner.core.findings import Finding, sort_findings

MAX_SUGGESTIONS = 5


class Suggestion(BaseModel):
    """One templated action tied to a finding id (SPEC §5)."""

    model_config = ConfigDict(frozen=True)

    finding_id: str = Field(min_length=1)
    text: str = Field(min_length=1)


def _quote(finding: Finding) -> str:
    """The finding's own evidence, whitespace-collapsed and quoted."""
    return f"'{' '.join(finding.evidence.text.split())}'"


def _spaced_heading_name(finding: Finding) -> str:
    """The spaced letters joined back into one heading word."""
    collapsed = "".join(finding.evidence.text.split()).rstrip(":")
    return collapsed.title()


def _table_suggestion(finding: Finding) -> str:
    """Quote real cell text; a ruled-grid description gets the fixed action."""
    if finding.evidence.text.startswith("A ruled grid"):
        return "Replace the table lines with plain paragraphs and labeled lines."
    return (
        f"Move {_quote(finding)} out of the table cell and place it on its own "
        "labeled line in the body."
    )


_TEMPLATES: dict[str, Callable[[Finding], str]] = {
    "columns_suspected": lambda finding: (
        "Rebuild the layout as a single column, or move the sidebar text below "
        "the main text, so the extracted order matches the visual order."
    ),
    "ambiguous_date_format_numeric": lambda finding: (
        f"Pick the intended day and month for {_quote(finding)}, then write the "
        "month as a word (for example 'March 4, 2021')."
    ),
    "ambiguous_date_format_mixed": lambda finding: (
        f"Rewrite {_quote(finding)} in the same month style used elsewhere in "
        "the resume, then apply that style to every date."
    ),
    "ambiguous_date_format_two_digit": lambda finding: (
        f"Replace the abbreviated year in {_quote(finding)} with all four digits "
        "so the century is explicit."
    ),
    "heading_degeneration_spaced": lambda finding: (
        f"Replace the spaced letters {_quote(finding)} with the single word "
        f"'{_spaced_heading_name(finding)}'."
    ),
    "heading_degeneration_creative": lambda finding: (
        f"Rename {_quote(finding)} to the standard section name and keep its "
        "entries directly underneath."
    ),
    "heading_degeneration_missing_experience": lambda finding: (
        f"Insert a plain 'Experience' heading immediately above {_quote(finding)} "
        "and leave the role line unchanged."
    ),
    "heading_degeneration_missing_education": lambda finding: (
        f"Insert a plain 'Education' heading immediately above {_quote(finding)} "
        "and leave the degree line unchanged."
    ),
    "heading_degeneration_missing_skills": lambda finding: (
        f"Insert a plain 'Skills' heading immediately above {_quote(finding)} "
        "and leave the skill line unchanged."
    ),
    "tables_detected": _table_suggestion,
    "text_boxes_detected": lambda finding: (
        f"Copy {_quote(finding)} into a body paragraph and remove the text box from the layout."
    ),
    "header_footer_content": lambda finding: (
        f"Copy {_quote(finding)} from the header or footer into the main body "
        "at the same point in the document."
    ),
    "contact_only_in_header_footer": lambda finding: (
        f"Copy {_quote(finding)} into the body directly below your name so it "
        "sits in the main text."
    ),
    "icon_only_contact": lambda finding: (
        f"Replace the symbol in {_quote(finding)} with the word 'Email:' or "
        "'Phone:' before the value."
    ),
}

TEMPLATE_IDS = frozenset(_TEMPLATES)
"""Every finding id that has a fixed suggestion template."""


def build_suggestions(findings: Iterable[Finding]) -> tuple[Suggestion, ...]:
    """At most five suggestions, one per finding id, in finding order."""
    suggestions: list[Suggestion] = []
    seen: set[str] = set()
    for finding in sort_findings(findings):
        if finding.id in seen:
            continue
        template = _TEMPLATES.get(finding.id)
        if template is None:
            raise ValueError(f"no suggestion template for finding id {finding.id}")
        seen.add(finding.id)
        suggestions.append(Suggestion(finding_id=finding.id, text=template(finding)))
        if len(suggestions) == MAX_SUGGESTIONS:
            break
    return tuple(suggestions)
