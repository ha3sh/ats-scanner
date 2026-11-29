"""Day 7 part 2: structure-based findings (pure detectors).

The extractor exposes only minimal structural facts; these tests pin each
detector's stable id, exact evidence/location, silence without clear evidence,
deterministic order and the rule that findings never touch score or alignment.
"""

from pathlib import Path

import pytest

from ats_scanner.adapters.dictionary_loader import load_dictionary
from ats_scanner.core.alignment import check_alignment
from ats_scanner.core.contact import find_contact
from ats_scanner.core.dictionary import SkillEntry, build_index
from ats_scanner.core.documents import (
    ExtractedDocument,
    ExtractedPage,
    StructuralFact,
    StructureKind,
)
from ats_scanner.core.findings import Finding
from ats_scanner.core.pipeline import analyze, analyze_findings, analyze_jd, analyze_terms
from ats_scanner.core.report import ContactInfo
from ats_scanner.core.structure import find_structure_findings

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "resumes"
JD_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "jds" / "jd_structured.txt"
NO_CONTACT = find_contact(["Sam Sample"])


def _index() -> dict[str, SkillEntry]:
    return build_index(load_dictionary())


def _fact(
    kind: StructureKind,
    *,
    text: str | None = None,
    description: str | None = None,
    line: int = 1,
    page: int = 1,
) -> StructuralFact:
    return StructuralFact(kind=kind, page=page, line=line, text=text, description=description)


def _findings(
    facts: tuple[StructuralFact, ...] = (),
    chosen: tuple[str, ...] = ("Sam Sample",),
    contact: ContactInfo = NO_CONTACT,
) -> tuple[Finding, ...]:
    return find_structure_findings(facts, chosen, contact)


def _one(findings: tuple[Finding, ...], finding_id: str) -> Finding:
    matches = [finding for finding in findings if finding.id == finding_id]
    assert len(matches) == 1, f"expected one {finding_id}, got {[f.id for f in findings]}"
    return matches[0]


# --- tables and text boxes ---------------------------------------------------


def test_table_fact_uses_cell_text_and_line() -> None:
    finding = _one(
        _findings((_fact(StructureKind.TABLE, text="Python", line=4),)), "tables_detected"
    )
    assert finding.evidence.text == "Python"
    assert (finding.location.page, finding.location.line) == (1, 4)
    assert "table" in finding.fix.lower()


def test_table_detector_is_silent_without_a_fact() -> None:
    assert all(finding.id != "tables_detected" for finding in _findings())


def test_table_fact_with_no_text_uses_description() -> None:
    finding = _one(
        _findings(
            (
                _fact(
                    StructureKind.TABLE,
                    description="A ruled grid of table lines is visible on this page.",
                ),
            )
        ),
        "tables_detected",
    )
    assert finding.evidence.text == "A ruled grid of table lines is visible on this page."
    assert (finding.location.page, finding.location.line) == (1, 1)


def test_text_box_fact_uses_drawing_text() -> None:
    finding = _one(
        _findings((_fact(StructureKind.TEXT_BOX, text="Text box evidence"),)),
        "text_boxes_detected",
    )
    assert finding.evidence.text == "Text box evidence"
    assert (finding.location.page, finding.location.line) == (1, 1)
    assert "text box" in finding.title.lower() or "drawing" in finding.title.lower()


def test_text_box_detector_is_silent_without_a_fact() -> None:
    assert all(finding.id != "text_boxes_detected" for finding in _findings())


# --- headers and footers -----------------------------------------------------


def test_header_fact_has_exact_evidence() -> None:
    finding = _one(
        _findings((_fact(StructureKind.HEADER, text="Confidential draft"),)),
        "header_footer_content",
    )
    assert finding.evidence.text == "Confidential draft"
    assert (finding.location.page, finding.location.line) == (1, 1)


def test_footer_fact_has_exact_evidence() -> None:
    finding = _one(
        _findings((_fact(StructureKind.FOOTER, text="Page 1", line=1),)),
        "header_footer_content",
    )
    assert finding.evidence.text == "Page 1"


def test_header_footer_detector_is_silent_without_a_fact() -> None:
    assert all(finding.id != "header_footer_content" for finding in _findings())


def test_contact_only_in_header_footer_when_body_has_no_contact() -> None:
    header = "sam@example.com | (555) 555-0142"
    finding = _one(
        _findings((_fact(StructureKind.HEADER, text=header),)),
        "contact_only_in_header_footer",
    )
    assert finding.evidence.text == header
    assert (finding.location.page, finding.location.line) == (1, 1)
    assert "main" in finding.fix.lower()


def test_body_contact_suppresses_contact_only_in_header_footer() -> None:
    finding_ids = [
        finding.id
        for finding in _findings(
            (_fact(StructureKind.HEADER, text="sam@example.com | (555) 555-0142"),),
            contact=find_contact(["Sam Sample", "sam@example.com | (555) 555-0142"]),
        )
    ]
    assert "contact_only_in_header_footer" not in finding_ids


def test_header_without_contact_does_not_fire_contact_only() -> None:
    finding_ids = [
        finding.id for finding in _findings((_fact(StructureKind.HEADER, text="Draft"),))
    ]
    assert "contact_only_in_header_footer" not in finding_ids


# --- icon-only contact -------------------------------------------------------


def test_icon_only_contact_has_exact_line_evidence() -> None:
    line = "\u2709 sam@example.com"
    chosen = ("Sam Sample\n" + line,)
    finding = _one(_findings(chosen=chosen, contact=find_contact(chosen)), "icon_only_contact")
    assert finding.evidence.text == line
    assert (finding.location.page, finding.location.line) == (1, 2)
    assert "label" in finding.fix.lower()


def test_labeled_contact_does_not_fire_icon_only() -> None:
    chosen = ("Sam Sample\nEmail: sam@example.com",)
    assert all(
        finding.id != "icon_only_contact"
        for finding in _findings(chosen=chosen, contact=find_contact(chosen))
    )


def test_plain_contact_line_does_not_fire_icon_only() -> None:
    chosen = ("Sam Sample\nsam@example.com",)
    assert all(
        finding.id != "icon_only_contact"
        for finding in _findings(chosen=chosen, contact=find_contact(chosen))
    )


def test_private_use_glyph_on_contact_line_fires_icon_only() -> None:
    line = "\ue000 (555) 555-0142"
    chosen = ("Sam Sample\n" + line,)
    finding = _one(_findings(chosen=chosen, contact=find_contact(chosen)), "icon_only_contact")
    assert finding.evidence.text == line


# --- order, fixtures and isolation ------------------------------------------


def test_structure_findings_are_deterministic() -> None:
    facts = (
        _fact(StructureKind.TABLE, text="Python", line=3),
        _fact(StructureKind.TEXT_BOX, text="Text box evidence", line=2),
        _fact(StructureKind.HEADER, text="sam@example.com", line=1),
    )
    chosen = ("Sam Sample\nFiller\nFiller\n\ue000 sam@example.com",)
    first = _findings(facts, chosen)
    assert first == _findings(facts, chosen)
    assert [finding.id for finding in first] == [
        "contact_only_in_header_footer",
        "header_footer_content",
        "text_boxes_detected",
        "tables_detected",
        "icon_only_contact",
    ]


@pytest.mark.parametrize(
    ("name", "expected_ids"),
    [
        ("resume_table.docx", {"tables_detected"}),
        ("resume_text_box.docx", {"text_boxes_detected"}),
        (
            "resume_header_contact.docx",
            {"header_footer_content", "contact_only_in_header_footer"},
        ),
        ("resume_icon_contact.docx", {"icon_only_contact"}),
    ],
)
def test_structural_fixtures_have_the_expected_findings(name: str, expected_ids: set[str]) -> None:
    document = _fixture_document(name)
    pipeline = analyze(document, _index())
    ids = {finding.id for finding in analyze_findings(document, pipeline)}
    assert expected_ids <= ids


def _fixture_document(name: str) -> ExtractedDocument:
    from ats_scanner.adapters.extract import SignatureRoutedExtractor

    data = (FIXTURES / name).read_bytes()
    return SignatureRoutedExtractor().extract(data, name, "application/octet-stream")


def test_structure_findings_never_change_score_or_alignment() -> None:
    document = ExtractedDocument(
        pages=(
            ExtractedPage(
                page_number=1,
                row_text="Sam Sample\n\u2709 sam@example.com\nSkills\nPython\nSummary\nData engineer.",
            ),
        ),
        method="test",
        structure=(_fact(StructureKind.TABLE, text="Python", line=4),),
    )
    index = _index()
    pipeline = analyze(document, index)
    jd = analyze_jd(JD_FIXTURE.read_text(encoding="utf-8"), index)

    terms, score_without = analyze_terms(jd.terms, pipeline, index)
    alignment_without = check_alignment(jd.cleaned, pipeline.chosen, pipeline.sections)
    findings = analyze_findings(document, pipeline)
    assert findings

    terms_with, score_with = analyze_terms(jd.terms, pipeline, index)
    alignment_with = check_alignment(jd.cleaned, pipeline.chosen, pipeline.sections)
    assert terms_with == terms
    assert score_with == score_without
    assert alignment_with == alignment_without
