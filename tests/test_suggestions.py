"""Day 8 part 1: deterministic suggestion templates (pure backend).

Pins the contract: one fixed template per finding id, exact evidence
interpolated, at most five suggestions in finding order, silence without
findings, determinism, and no effect on score or alignment.
"""

from pathlib import Path

import pytest

from ats_scanner.adapters.dictionary_loader import load_dictionary
from ats_scanner.core.alignment import check_alignment
from ats_scanner.core.dictionary import SkillEntry, build_index
from ats_scanner.core.documents import ExtractedDocument, ExtractedPage
from ats_scanner.core.findings import (
    Finding,
    FindingEvidence,
    FindingLocation,
    FindingSeverity,
    sort_findings,
)
from ats_scanner.core.pipeline import (
    analyze,
    analyze_alignment,
    analyze_findings,
    analyze_jd,
    analyze_suggestions,
    analyze_terms,
)
from ats_scanner.core.suggestions import TEMPLATE_IDS, build_suggestions

JD_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "jds" / "jd_structured.txt"

FINDING_IDS = (
    "columns_suspected",
    "ambiguous_date_format_numeric",
    "ambiguous_date_format_mixed",
    "ambiguous_date_format_two_digit",
    "heading_degeneration_spaced",
    "heading_degeneration_creative",
    "heading_degeneration_missing_experience",
    "heading_degeneration_missing_education",
    "heading_degeneration_missing_skills",
    "tables_detected",
    "text_boxes_detected",
    "header_footer_content",
    "contact_only_in_header_footer",
    "icon_only_contact",
)


def _finding(
    finding_id: str,
    *,
    evidence: str = "Exact evidence",
    page: int = 1,
    line: int = 1,
    fix: str = "A general repair sentence.",
) -> Finding:
    return Finding(
        id=finding_id,
        severity=FindingSeverity.WARNING,
        title="Title",
        detail="Detail",
        evidence=FindingEvidence(text=evidence, page=page, line=line),
        location=FindingLocation(page=page, line=line),
        fix=fix,
    )


def _index() -> dict[str, SkillEntry]:
    return build_index(load_dictionary())


# --- coverage of the finding ids --------------------------------------------


def test_every_spec_finding_id_has_a_template() -> None:
    assert TEMPLATE_IDS == frozenset(FINDING_IDS)


@pytest.mark.parametrize("finding_id", FINDING_IDS)
def test_each_finding_id_produces_one_suggestion(finding_id: str) -> None:
    suggestions = build_suggestions((_finding(finding_id),))
    assert [suggestion.finding_id for suggestion in suggestions] == [finding_id]
    assert suggestions[0].text.strip()


@pytest.mark.parametrize(
    "finding_id", [finding_id for finding_id in FINDING_IDS if finding_id != "columns_suspected"]
)
def test_each_template_interpolates_the_evidence(finding_id: str) -> None:
    evidence = "03/04/2021"
    suggestions = build_suggestions((_finding(finding_id, evidence=evidence),))
    assert evidence in suggestions[0].text


def test_columns_suggestion_does_not_quote_the_first_line() -> None:
    finding = _finding("columns_suspected", evidence="Sam Sample")
    suggestion = build_suggestions((finding,))[0]
    assert "Sam Sample" not in suggestion.text
    assert suggestion.text == (
        "Rebuild the layout as a single column, or move the sidebar text below "
        "the main text, so the extracted order matches the visual order."
    )


def test_table_suggestion_quotes_real_cell_text() -> None:
    suggestion = build_suggestions((_finding("tables_detected", evidence="Python"),))[0]
    assert "'Python'" in suggestion.text


def test_table_suggestion_does_not_quote_a_ruled_grid_description() -> None:
    description = "A ruled grid of table lines is visible on this page."
    suggestion = build_suggestions((_finding("tables_detected", evidence=description),))[0]
    assert description not in suggestion.text
    assert suggestion.text == "Replace the table lines with plain paragraphs and labeled lines."


@pytest.mark.parametrize("finding_id", FINDING_IDS)
def test_template_adds_beyond_the_finding_fix(finding_id: str) -> None:
    finding = _finding(finding_id, fix="A general repair sentence.")
    assert build_suggestions((finding,))[0].text != finding.fix


# --- selection, order, cap ---------------------------------------------------


def test_empty_findings_give_no_suggestions() -> None:
    assert build_suggestions(()) == ()


def test_one_suggestion_per_finding_id_even_with_duplicates() -> None:
    findings = (
        _finding("tables_detected", evidence="Python", line=1),
        _finding("tables_detected", evidence="SQL", line=2),
    )
    suggestions = build_suggestions(findings)
    assert [suggestion.finding_id for suggestion in suggestions] == ["tables_detected"]
    assert "Python" in suggestions[0].text


def test_at_most_five_suggestions_in_finding_order() -> None:
    findings = (
        _finding("tables_detected", line=6),
        _finding("columns_suspected", line=5),
        _finding("text_boxes_detected", line=4),
        _finding("header_footer_content", line=3),
        _finding("icon_only_contact", line=2),
        _finding("contact_only_in_header_footer", line=1),
        _finding("ambiguous_date_format_numeric", line=7),
    )
    suggestions = build_suggestions(findings)
    assert [suggestion.finding_id for suggestion in suggestions] == [
        "contact_only_in_header_footer",
        "icon_only_contact",
        "header_footer_content",
        "text_boxes_detected",
        "columns_suspected",
    ]
    assert len(suggestions) == 5


def test_suggestions_are_deterministic() -> None:
    findings = (
        _finding("tables_detected", evidence="Python", line=3),
        _finding("ambiguous_date_format_numeric", evidence="03/04/2021", line=1),
        _finding("icon_only_contact", evidence="\u2709 sam@example.com", line=2),
    )
    first = build_suggestions(findings)
    assert first == build_suggestions(findings)
    assert first == build_suggestions(tuple(reversed(findings)))


# --- pipeline wiring and isolation ------------------------------------------


def test_pipeline_suggestions_follow_its_findings() -> None:
    document = ExtractedDocument(
        pages=(ExtractedPage(page_number=1, row_text="Sam Sample\nSkills\nPython"),),
        method="test",
    )
    pipeline = analyze(document, _index())
    findings = analyze_findings(document, pipeline)
    suggestions = analyze_suggestions(findings)
    assert suggestions == build_suggestions(findings)
    assert all(
        suggestion.finding_id in {finding.id for finding in findings} for suggestion in suggestions
    )


def test_suggestions_never_change_score_alignment_or_findings() -> None:
    document = ExtractedDocument(
        pages=(
            ExtractedPage(
                page_number=1,
                row_text=(
                    "Sam Sample\n03/04/2021\nSkills\nPython\nSummary\nData engineer.\n"
                    "Experience\nData Engineer, Sample Co.\n2020 - Present\n"
                    "Education\nB.Sc. Computer Science, Example University"
                ),
            ),
        ),
        method="test",
    )
    index = _index()
    pipeline = analyze(document, index)
    jd = analyze_jd(JD_FIXTURE.read_text(encoding="utf-8"), index)
    findings = analyze_findings(document, pipeline)
    assert findings

    terms_before, score_before = analyze_terms(jd.terms, pipeline, index)
    alignment_before = check_alignment(jd.cleaned, pipeline.chosen, pipeline.sections)

    suggestions = analyze_suggestions(findings)

    terms_after, score_after = analyze_terms(jd.terms, pipeline, index)
    alignment_after = analyze_alignment(jd, pipeline)
    assert suggestions == build_suggestions(sort_findings(findings))
    assert findings == analyze_findings(document, pipeline)
    assert terms_after == terms_before
    assert score_after == score_before
    assert alignment_after == alignment_before
