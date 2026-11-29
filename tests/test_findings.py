"""Day 7 part 1: the finding contract and text-based, evidence-backed detectors.

Every detector is conservative: no clear text cue means no finding. Findings are
informational and never feed the score or alignment. Tests pin the stable ids,
exact evidence/location, deterministic order, clean-fixture silence and the
score-isolation guarantee.
"""

from pathlib import Path

import pytest

from ats_scanner.adapters.dictionary_loader import load_dictionary
from ats_scanner.adapters.extract import SignatureRoutedExtractor
from ats_scanner.core.dictionary import SkillEntry, build_index
from ats_scanner.core.documents import (
    ExtractedDocument,
    ExtractedPage,
    ExtractionWarning,
    WarningCode,
)
from ats_scanner.core.findings import (
    Finding,
    FindingEvidence,
    FindingLocation,
    FindingSeverity,
    sort_findings,
)
from ats_scanner.core.layout import find_layout_findings
from ats_scanner.core.pipeline import (
    analyze,
    analyze_alignment,
    analyze_findings,
    analyze_jd,
    analyze_terms,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "resumes"
JD_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "jds" / "jd_structured.txt"


def _index() -> dict[str, SkillEntry]:
    return build_index(load_dictionary())


def _findings(*pages: str, warnings: tuple[ExtractionWarning, ...] = ()) -> tuple[Finding, ...]:
    document = ExtractedDocument(
        pages=tuple(
            ExtractedPage(page_number=number, row_text=text)
            for number, text in enumerate(pages, start=1)
        ),
        method="test",
        warnings=warnings,
    )
    pipeline = analyze(document, _index())
    return find_layout_findings(
        document.warnings, pipeline.chosen, pipeline.sections, pipeline.matches
    )


def _fixture_document(name: str) -> ExtractedDocument:
    data = (FIXTURES / name).read_bytes()
    return SignatureRoutedExtractor().extract(data, name, "application/octet-stream")


def _ids(findings: tuple[Finding, ...]) -> tuple[str, ...]:
    return tuple(finding.id for finding in findings)


def _one(findings: tuple[Finding, ...], finding_id: str) -> Finding:
    matches = [finding for finding in findings if finding.id == finding_id]
    assert len(matches) == 1, f"expected one {finding_id}, got {_ids(findings)}"
    return matches[0]


# --- columns_suspected -------------------------------------------------------


def test_columns_finding_comes_from_the_existing_warning() -> None:
    warnings = (
        ExtractionWarning(
            code=WarningCode.COLUMNS_SUSPECTED,
            message="Columns suspected on page 1.",
            page=1,
        ),
    )
    finding = _one(_findings("Sam Sample\nPython\nSQL", warnings=warnings), "columns_suspected")
    assert finding.severity is FindingSeverity.WARNING
    assert finding.evidence.text == "Sam Sample"
    assert (finding.location.page, finding.location.line) == (1, 1)
    assert "column order" in finding.detail.lower()
    assert finding.fix.endswith(".")


def test_columns_detector_is_silent_without_a_warning() -> None:
    assert _ids(_findings("Sam Sample\nPython\nSQL")) == ()


def test_columns_finding_is_silent_without_exact_text_to_show() -> None:
    warnings = (
        ExtractionWarning(
            code=WarningCode.COLUMNS_SUSPECTED,
            message="Columns suspected on page 1.",
            page=1,
        ),
    )
    assert _findings("   \n", warnings=warnings) == ()


# --- ambiguous_date_format ---------------------------------------------------


def test_ambiguous_numeric_date_has_exact_evidence() -> None:
    finding = _one(
        _findings("Sam Sample\nWorked from 03/04/2021 to 2022."),
        "ambiguous_date_format_numeric",
    )
    assert finding.severity is FindingSeverity.WARNING
    assert finding.evidence.text == "03/04/2021"
    assert (finding.location.page, finding.location.line) == (1, 2)
    assert "day and month" in finding.detail.lower()
    assert "month name" in finding.fix.lower()


def test_unambiguous_numeric_date_is_silent() -> None:
    assert "ambiguous_date_format_numeric" not in _ids(
        _findings("Sam Sample\nWorked from 03/14/2021 to 2022.")
    )


def test_mixed_date_formats_report_the_first_numeric_example() -> None:
    finding = _one(
        _findings("Started Jan 2020.\nUpdated 01/2020."),
        "ambiguous_date_format_mixed",
    )
    assert finding.evidence.text == "01/2020"
    assert (finding.location.page, finding.location.line) == (1, 2)
    assert "mixed" in finding.detail.lower()
    assert "one date style" in finding.fix.lower()


def test_one_date_style_is_silent() -> None:
    assert "ambiguous_date_format_mixed" not in _ids(_findings("Jan 2020\nFeb 2021"))


def test_two_digit_year_has_exact_evidence() -> None:
    finding = _one(
        _findings("Role ended Jan '22.\nContract ended 03/04/20."),
        "ambiguous_date_format_two_digit",
    )
    assert finding.evidence.text == "Jan '22"
    assert (finding.location.page, finding.location.line) == (1, 1)
    assert "four-digit year" in finding.fix.lower()


def test_four_digit_years_are_silent() -> None:
    assert "ambiguous_date_format_two_digit" not in _ids(_findings("Jan 2020\nMarch 2021"))


# --- heading_degeneration ----------------------------------------------------


def test_spaced_letters_heading_is_flagged_with_the_line() -> None:
    finding = _one(
        _findings("Sam Sample\nE X P E R I E N C E\nData Engineer, Acme\nApril 2020 - Present"),
        "heading_degeneration_spaced",
    )
    assert finding.evidence.text == "E X P E R I E N C E"
    assert (finding.location.page, finding.location.line) == (1, 2)
    assert "Experience" in finding.fix


def test_standard_headings_are_silent() -> None:
    findings = _findings(
        "Sam Sample\nSkills\nPython\nEducation\nB.Sc. Computer Science\n"
        "Experience\nData Engineer, Acme\nApril 2020 - Present"
    )
    assert not [finding for finding in findings if finding.id.startswith("heading_degeneration")]


def test_creative_heading_is_flagged_with_the_line() -> None:
    finding = _one(
        _findings("Sam Sample\nWhere I've been\nData Engineer, Acme\nApril 2020 - Present"),
        "heading_degeneration_creative",
    )
    assert finding.evidence.text == "Where I've been"
    assert (finding.location.page, finding.location.line) == (1, 2)
    assert "Experience" in finding.fix


def test_missing_skills_heading_is_flagged_from_clear_content() -> None:
    finding = _one(
        _findings(
            "Sam Sample\nExperience\nData Engineer, Acme\nApril 2020 - Present\n"
            "Languages: Python, SQL"
        ),
        "heading_degeneration_missing_skills",
    )
    assert finding.evidence.text == "Languages: Python, SQL"
    assert (finding.location.page, finding.location.line) == (1, 5)


def test_standard_skills_heading_suppresses_the_cue() -> None:
    assert "heading_degeneration_missing_skills" not in _ids(
        _findings("Sam Sample\nSkills\nLanguages: Python, SQL")
    )


def test_spoken_languages_do_not_trigger_missing_skills() -> None:
    assert "heading_degeneration_missing_skills" not in _ids(
        _findings("Sam Sample\nLanguages: English, Hindi")
    )


def test_dictionary_skill_terms_trigger_missing_skills() -> None:
    assert "heading_degeneration_missing_skills" in _ids(
        _findings("Sam Sample\nLanguages: Python, SQL")
    )


def test_missing_education_and_experience_headings_use_clear_content() -> None:
    education = _one(
        _findings("Sam Sample\nB.Sc. Computer Science, Example University\n2014 - 2018"),
        "heading_degeneration_missing_education",
    )
    experience = _one(
        _findings("Sam Sample\nData Engineer, Acme\nApril 2020 - Present"),
        "heading_degeneration_missing_experience",
    )
    assert education.evidence.text == "B.Sc. Computer Science, Example University"
    assert experience.evidence.text == "Data Engineer, Acme"


def test_bare_ms_and_master_do_not_trigger_missing_education() -> None:
    assert "heading_degeneration_missing_education" not in _ids(
        _findings("Sam Sample\nMS Excel / Scrum Master")
    )


def test_degree_or_school_cue_triggers_missing_education() -> None:
    assert "heading_degeneration_missing_education" in _ids(
        _findings("Sam Sample\nB.Tech Computer Science, Example University")
    )


# --- fixtures, ordering and isolation ----------------------------------------


@pytest.mark.parametrize("name", ["resume_simple.pdf", "resume_simple.docx"])
def test_clean_fixtures_have_no_findings(name: str) -> None:
    document = _fixture_document(name)
    pipeline = analyze(document, _index())
    assert analyze_findings(document, pipeline) == ()


@pytest.mark.parametrize("name", ["resume_two_column.pdf", "resume_sidebar.pdf"])
def test_column_fixtures_yield_the_columns_finding(name: str) -> None:
    document = _fixture_document(name)
    pipeline = analyze(document, _index())
    assert _ids(analyze_findings(document, pipeline)) == ("columns_suspected",)


def test_finding_order_is_severity_then_page_line_id() -> None:
    def make(finding_id: str, severity: FindingSeverity, page: int, line: int) -> Finding:
        return Finding(
            id=finding_id,
            severity=severity,
            title="Title",
            detail="Detail",
            evidence=FindingEvidence(text="Evidence", page=page, line=line),
            location=FindingLocation(page=page, line=line),
            fix="Fix.",
        )

    items = (
        make("z_info", FindingSeverity.INFO, 1, 1),
        make("b_warn", FindingSeverity.WARNING, 2, 5),
        make("a_warn", FindingSeverity.WARNING, 2, 5),
        make("early_warn", FindingSeverity.WARNING, 1, 9),
    )
    assert [finding.id for finding in sort_findings(items)] == [
        "early_warn",
        "a_warn",
        "b_warn",
        "z_info",
    ]


def test_detectors_are_deterministic() -> None:
    warnings = (
        ExtractionWarning(code=WarningCode.COLUMNS_SUSPECTED, message="Columns suspected", page=1),
    )
    text = "Sam Sample\nJan '22\n01/2020\nWhere I've been"
    assert _findings(text, warnings=warnings) == _findings(text, warnings=warnings)


def test_findings_never_change_score_or_alignment() -> None:
    document = _fixture_document("resume_sidebar.pdf")
    index = _index()
    pipeline = analyze(document, index)
    jd = analyze_jd(JD_FIXTURE.read_text(encoding="utf-8"), index)

    terms, score_without = analyze_terms(jd.terms, pipeline, index)
    alignment_without = analyze_alignment(jd, pipeline)
    findings = analyze_findings(document, pipeline)
    assert findings

    terms_with, score_with = analyze_terms(jd.terms, pipeline, index)
    alignment_with = analyze_alignment(jd, pipeline)
    assert terms_with == terms
    assert score_with == score_without
    assert alignment_with == alignment_without
