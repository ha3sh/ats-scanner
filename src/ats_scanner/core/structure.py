"""Structure-based findings (pure; SPEC §4–§5).

The adapters expose only minimal structural facts — a table, a drawing shape,
a header/footer part, or a ruled PDF grid — so this module never imports a
document parser. Every detector stays silent without clear evidence, carries
exact text (or a short description when no text exists) and one repair
sentence. Findings are informational: they never feed score or alignment.
"""

import re
import unicodedata
from collections.abc import Sequence

from ats_scanner.core.contact import find_contact
from ats_scanner.core.documents import StructuralFact, StructureKind
from ats_scanner.core.findings import (
    Finding,
    FindingEvidence,
    FindingLocation,
    FindingSeverity,
    sort_findings,
)
from ats_scanner.core.report import ContactInfo

_CONTACT_LABEL = re.compile(
    r"\b(?:e-?mail|phone|tel(?:ephone)?|mobile|cell|call|text|linkedin)\b",
    re.IGNORECASE,
)
_GLYPH_CATEGORIES = frozenset({"So", "Co"})


def find_structure_findings(
    facts: Sequence[StructuralFact],
    chosen: Sequence[str],
    contact: ContactInfo,
) -> tuple[Finding, ...]:
    """Detectors over structural facts plus the chosen reading order."""
    findings: list[Finding] = []
    table = _first(facts, StructureKind.TABLE)
    if table is not None:
        findings.append(
            _from_fact(
                "tables_detected",
                "Table in the resume",
                "Table cells may be read in a different order than they appear visually.",
                "Replace the table with plain paragraphs and labeled lines.",
                table,
            )
        )

    text_box = _first(facts, StructureKind.TEXT_BOX)
    if text_box is not None:
        findings.append(
            _from_fact(
                "text_boxes_detected",
                "Drawing shape with text",
                "Text inside a drawing shape may be missing from the plain extracted text.",
                "Put the text in an ordinary paragraph instead of a text box.",
                text_box,
            )
        )

    for kind in (StructureKind.HEADER, StructureKind.FOOTER):
        part = _first(facts, kind)
        if part is not None:
            findings.append(
                _from_fact(
                    "header_footer_content",
                    f"Content in a {kind.value}",
                    f"Content appears in a {kind.value} part, outside the main document text.",
                    "Move important information into the main document body so plain-text extraction keeps it.",
                    part,
                )
            )

    if not _has_contact(contact):
        for fact in facts:
            if fact.kind not in (StructureKind.HEADER, StructureKind.FOOTER) or not fact.text:
                continue
            if not _has_contact(find_contact([fact.text])):
                continue
            findings.append(
                _from_fact(
                    "contact_only_in_header_footer",
                    "Contact only outside the body",
                    "A contact value appears in a header or footer, but none was found in the main text.",
                    "Move the email address and phone number into the main resume body.",
                    fact,
                    text=fact.text,
                )
            )
            break

    icon = _icon_only_contact(chosen)
    if icon is not None:
        findings.append(icon)
    return sort_findings(findings)


def _first(facts: Sequence[StructuralFact], kind: StructureKind) -> StructuralFact | None:
    return next((fact for fact in facts if fact.kind is kind), None)


def _has_contact(contact: ContactInfo) -> bool:
    return contact.email.found or contact.phone.found or contact.linkedin.found


def _from_fact(
    finding_id: str,
    title: str,
    detail: str,
    fix: str,
    fact: StructuralFact,
    *,
    text: str | None = None,
) -> Finding:
    evidence_text = text or fact.text or fact.description or "A structural element is present."
    line = fact.line or 1
    return Finding(
        id=finding_id,
        severity=FindingSeverity.WARNING,
        title=title,
        detail=detail,
        evidence=FindingEvidence(text=evidence_text, page=fact.page, line=line),
        location=FindingLocation(page=fact.page, line=line),
        fix=fix,
    )


def _icon_only_contact(chosen: Sequence[str]) -> Finding | None:
    for page_number, page_text in enumerate(chosen, start=1):
        for line_number, raw in enumerate(page_text.splitlines(), start=1):
            line = raw.strip()
            if not line or _CONTACT_LABEL.search(line):
                continue
            found = find_contact([line])
            positions = [
                (line.find(item.value), item.value)
                for item in (found.email, found.phone, found.linkedin)
                if item.found and item.value and line.find(item.value) >= 0
            ]
            if not positions:
                continue
            first = min(positions, key=lambda pair: pair[0])
            if not any(
                unicodedata.category(character) in _GLYPH_CATEGORIES
                for character in line[: first[0]]
            ):
                continue
            return Finding(
                id="icon_only_contact",
                severity=FindingSeverity.WARNING,
                title="Contact shown only as a glyph",
                detail=(
                    "A symbol precedes the contact value, with no visible text label on the line."
                ),
                evidence=FindingEvidence(text=line, page=page_number, line=line_number),
                location=FindingLocation(page=page_number, line=line_number),
                fix="Add a visible 'Email:' or 'Phone:' label next to the contact value.",
            )
    return None
