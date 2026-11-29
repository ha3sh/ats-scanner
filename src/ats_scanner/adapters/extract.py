"""Extractor implementations (pdfplumber, python-docx) and the dispatcher.

All implementations work only on in-memory bytes (SPEC §6): BytesIO, no
temp files, no disk writes, and error messages never carry document text —
they name the failure category and what to do next.

Validation always runs cheapest check first. The shared size cap and the
signature check happen in the dispatcher before anything is parsed; each
extractor still re-checks defensively so it stays correct standalone.

DOCX anti-bomb guard order (SPEC §5): the entry count and the sum of the
declared uncompressed sizes are read from the ZIP central directory (no
decompression), then `word/document.xml` is verified with a bounded
streaming read that stops above the cap, because declared sizes can lie.
"""

import io
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from typing import IO

import docx
import pdfplumber
from docx.document import Document as DocxDocument
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import PdfminerException

from ats_scanner.config import (
    MAX_DOCX_ENTRIES,
    MAX_DOCX_UNCOMPRESSED_BYTES,
    MAX_FILE_BYTES,
    MAX_PAGES,
)
from ats_scanner.core.documents import (
    ExtractedDocument,
    ExtractedPage,
    ExtractionWarning,
    StructuralFact,
    StructureKind,
    WarningCode,
)
from ats_scanner.core.errors import AppError
from ats_scanner.core.layout import WordBox, column_order
from ats_scanner.core.ports import Extractor

_PDF_SIGNATURE = b"%PDF-"
_DOCX_SIGNATURE = b"PK\x03\x04"

_CHUNK_SIZE = 64 * 1024
_MAX_APP_XML_BYTES = 1024 * 1024

_MESSAGES = {
    "too_large": (
        "The file is larger than the 5 MB limit. "
        "Upload a PDF or DOCX file under 5 MB and try again."
    ),
    "unsupported_type": (
        "That file type is not supported. Upload a PDF or DOCX file and try again."
    ),
    "encrypted_pdf": (
        "The PDF is password-protected. Remove the password or save an unprotected "
        "copy, then try again."
    ),
    "bad_pdf": (
        "The PDF is corrupt or incomplete and could not be read. Re-export the PDF and try again."
    ),
    "bad_docx": (
        "The DOCX file is corrupt, incomplete, or leads to an uncompressed size "
        "beyond the cap. Re-export the file and try again."
    ),
    "too_many_pages": (
        f"The document has more than {MAX_PAGES} pages. Shorten it to {MAX_PAGES} "
        "pages or fewer and try again."
    ),
    "no_extractable_text": (
        "No readable text was found. Export the document with selectable text and try again."
    ),
}

_ATS_SEES_METHOD = "pdfplumber"


def _code_error(code: str) -> AppError:
    return AppError(code, _MESSAGES[code])


def read_bounded(stream: IO[bytes], cap: int) -> bytes:
    """Read a stream but stop as soon as the total goes above `cap` bytes."""
    chunks: list[bytes] = []
    remaining = cap
    while True:
        chunk = stream.read(_CHUNK_SIZE)
        if not chunk:
            break
        remaining -= len(chunk)
        if remaining < 0:
            raise _code_error("bad_docx")
        chunks.append(chunk)
    return b"".join(chunks)


class PdfplumberExtractor:
    """PDF extraction with pdfplumber; implements the Extractor protocol."""

    def extract(self, data: bytes, filename: str, content_type: str) -> ExtractedDocument:
        """Extract text from an in-memory PDF, or raise AppError."""
        del filename, content_type  # the signature decides the type, not metadata

        if len(data) == 0 or len(data) > MAX_FILE_BYTES:
            raise _code_error("too_large")
        if not data.startswith(_PDF_SIGNATURE):
            raise _code_error("unsupported_type")

        try:
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                if pdf.doc.encryption is not None:
                    raise _code_error("encrypted_pdf")
                if len(pdf.pages) > MAX_PAGES:
                    raise _code_error("too_many_pages")
                row_texts: list[str] = []
                column_texts: list[str | None] = []
                warnings: list[ExtractionWarning] = []
                structure: list[StructuralFact] = []
                edge_counts: dict[tuple[str, str], int] = {}
                edge_facts: dict[tuple[str, str], StructuralFact] = {}
                for number, page in enumerate(pdf.pages, start=1):
                    row_texts.append(page.extract_text() or "")
                    boxes = [
                        WordBox(
                            text=word["text"],
                            x0=word["x0"],
                            x1=word["x1"],
                            top=word["top"],
                            bottom=word["bottom"],
                        )
                        for word in page.extract_words()
                    ]
                    column_text = None if not boxes else column_order(boxes, page.width)
                    column_texts.append(column_text)
                    if column_text is not None:
                        warnings.append(
                            ExtractionWarning(
                                code=WarningCode.COLUMNS_SUSPECTED,
                                message=(
                                    f"Columns suspected on page {number}: the page may be "
                                    "laid out in two columns. Column order is a best-effort "
                                    "re-reading, row order is the extracted stream."
                                ),
                                page=number,
                            )
                        )
                    structure.extend(_pdf_ruled_grid_facts(page, number))
                    for edge, text in _pdf_edge_lines(boxes, page.height):
                        key = (edge, " ".join(text.lower().split()))
                        edge_counts[key] = edge_counts.get(key, 0) + 1
                        edge_facts.setdefault(
                            key,
                            StructuralFact(
                                kind=(
                                    StructureKind.HEADER
                                    if edge == "header"
                                    else StructureKind.FOOTER
                                ),
                                page=number,
                                text=text,
                                line=1,
                            ),
                        )
                for key in sorted(edge_counts):
                    if edge_counts[key] >= 2:
                        structure.append(edge_facts[key])
        except PDFPasswordIncorrect:
            raise _code_error("encrypted_pdf") from None
        except PdfminerException:
            raise _code_error("bad_pdf") from None

        if any(text.strip() for text in row_texts):
            return ExtractedDocument(
                pages=tuple(
                    ExtractedPage(
                        page_number=number + 1,
                        row_text=row_text,
                        column_text=column_text,
                    )
                    for number, (row_text, column_text) in enumerate(zip(row_texts, column_texts))
                ),
                method=_ATS_SEES_METHOD,
                warnings=tuple(warnings),
                structure=tuple(structure),
            )
        raise _code_error("no_extractable_text")


def _pdf_ruled_grid_facts(page: object, number: int) -> tuple[StructuralFact, ...]:
    """One fact when a page has a ruled grid: horizontal and vertical lines."""
    lines = getattr(page, "lines", None) or []
    horizontal = {
        (round(line["top"], 1), round(line["bottom"], 1))
        for line in lines
        if abs(line["top"] - line["bottom"]) < 1 and abs(line["x1"] - line["x0"]) > 10
    }
    vertical = {
        (round(line["x0"], 1), round(line["x1"], 1))
        for line in lines
        if abs(line["x0"] - line["x1"]) < 1 and abs(line["bottom"] - line["top"]) > 10
    }
    if len(horizontal) < 2 or len(vertical) < 2:
        return ()
    return (
        StructuralFact(
            kind=StructureKind.TABLE,
            page=number,
            description="A ruled grid of table lines is visible on this page.",
            line=1,
        ),
    )


def _pdf_edge_lines(boxes: list[WordBox], height: float) -> list[tuple[str, str]]:
    """Short lines at the top or bottom edge, grouped by position and row."""
    groups: dict[tuple[str, int], list[WordBox]] = {}
    for box in boxes:
        if box.top < height * 0.08:
            edge = "header"
        elif box.bottom > height * 0.92:
            edge = "footer"
        else:
            continue
        groups.setdefault((edge, round(box.top / 3)), []).append(box)
    result: list[tuple[str, str]] = []
    for (edge, _), group in sorted(groups.items()):
        text = " ".join(box.text for box in sorted(group, key=lambda box: box.x0)).strip()
        if text:
            result.append((edge, text))
    return result


class DocxExtractor:
    """DOCX extraction with python-docx; implements the Extractor protocol."""

    def extract(self, data: bytes, filename: str, content_type: str) -> ExtractedDocument:
        """Extract text from an in-memory DOCX, or raise AppError."""
        del filename, content_type

        if len(data) == 0 or len(data) > MAX_FILE_BYTES:
            raise _code_error("too_large")

        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                infos = archive.infolist()
                if len(infos) > MAX_DOCX_ENTRIES:
                    raise _code_error("bad_docx")
                if sum(info.file_size for info in infos) > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise _code_error("bad_docx")
                names = {info.filename for info in infos}
                if "word/document.xml" not in names:
                    raise _code_error("unsupported_type")
                # Declared sizes can lie: re-read the document part with a
                # bounded streaming read that stops above the cap.
                with archive.open("word/document.xml") as part:
                    document_xml = read_bounded(part, MAX_DOCX_UNCOMPRESSED_BYTES)
                header_footer: list[StructuralFact] = []
                for name in sorted(names):
                    if name.startswith("word/header") and name.endswith(".xml"):
                        kind = StructureKind.HEADER
                    elif name.startswith("word/footer") and name.endswith(".xml"):
                        kind = StructureKind.FOOTER
                    else:
                        continue
                    with archive.open(name) as part:
                        text = _docx_part_text(read_bounded(part, MAX_DOCX_UNCOMPRESSED_BYTES))
                    if text:
                        header_footer.append(StructuralFact(kind=kind, page=1, text=text, line=1))
                if "docProps/app.xml" in names:
                    with archive.open("docProps/app.xml") as part:
                        app_xml = read_bounded(part, _MAX_APP_XML_BYTES)
                    pages = _declared_pages(app_xml)
                    if pages is not None and pages > MAX_PAGES:
                        raise _code_error("too_many_pages")
        except (zipfile.BadZipFile, zlib.error, EOFError):
            raise _code_error("bad_docx") from None

        try:
            document = docx.Document(io.BytesIO(data))
            lines, structure = _document_lines_and_facts(document)
        except Exception:  # noqa: BLE001 - any parse failure is a bad DOCX
            raise _code_error("bad_docx") from None
        structure.extend(_docx_drawing_facts(document_xml))
        structure.extend(header_footer)

        if any(line.strip() for line in lines):
            return ExtractedDocument(
                pages=(ExtractedPage(page_number=1, row_text="\n".join(lines)),),
                method="python-docx",
                structure=tuple(structure),
            )
        raise _code_error("no_extractable_text")


def _document_lines_and_facts(
    document: DocxDocument,
) -> tuple[list[str], list[StructuralFact]]:
    """Body paragraphs and table cell text, interleaved in document order.

    Headers, footers and text boxes stay out of the body stream; they become
    minimal structural facts for the detectors instead.
    """
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    lines: list[str] = []
    facts: list[StructuralFact] = []
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            lines.append(item.text)
        elif isinstance(item, Table):
            first: tuple[int, str] | None = None
            for row in item.rows:
                for cell in row.cells:
                    for text in cell.text.splitlines() or [""]:
                        lines.append(text)
                        if first is None and text.strip():
                            first = (len(lines), text.strip())
            if first is not None:
                facts.append(
                    StructuralFact(kind=StructureKind.TABLE, page=1, text=first[1], line=first[0])
                )
    return lines, facts


def _xml_text_nodes(element: ET.Element) -> str:
    return "".join(node.text or "" for node in element.iter() if node.tag.endswith("}t"))


def _docx_part_text(xml: bytes) -> str:
    """Paragraph text from a header/footer part, without changing row order."""
    root = ET.fromstring(xml)
    lines = [
        text
        for paragraph in root.iter()
        if paragraph.tag.endswith("}p")
        if (text := _xml_text_nodes(paragraph).strip())
    ]
    return "\n".join(lines)


def _docx_drawing_facts(xml: bytes) -> list[StructuralFact]:
    """One fact per text-box drawing; pictures and empty shapes stay silent."""

    def has_text_box_body(element: ET.Element) -> bool:
        return any(
            node.tag.endswith("}txbx") or node.tag.endswith("}txbxContent")
            for node in element.iter()
        )

    root = ET.fromstring(xml)
    facts: list[StructuralFact] = []
    for element in root.iter():
        if not (element.tag.endswith("}drawing") or element.tag.endswith("}pict")):
            continue
        if not has_text_box_body(element):
            continue
        text = _xml_text_nodes(element).strip()
        if not text:
            continue
        facts.append(
            StructuralFact(
                kind=StructureKind.TEXT_BOX,
                page=1,
                text=text,
                line=1,
            )
        )
    return facts


def _declared_pages(app_xml: bytes) -> int | None:
    """The `<Pages>` hint from docProps/app.xml, or None when absent."""
    match = re.search(rb"<Pages>(\d+)</Pages>", app_xml)
    if match:
        return int(match.group(1))
    return None


class SignatureRoutedExtractor:
    """The one Extractor implementation behind the API: routes by signature.

    `%PDF-` goes to the PDF extractor, `PK\\x03\\x04` to the DOCX extractor,
    anything else is `unsupported_type`. Filename and content type are
    ignored (SPEC §5: the signature decides the type).
    """

    def extract(self, data: bytes, filename: str, content_type: str) -> ExtractedDocument:
        """Route the bytes to the right extractor by file signature."""
        del filename, content_type

        if len(data) == 0 or len(data) > MAX_FILE_BYTES:
            raise _code_error("too_large")
        if data.startswith(_PDF_SIGNATURE):
            return PdfplumberExtractor().extract(data, "skip", "skip")
        if data.startswith(_DOCX_SIGNATURE):
            return DocxExtractor().extract(data, "skip", "skip")
        raise _code_error("unsupported_type")


# Structural check at import time: the dispatcher satisfies the core protocol.
satisfies_extractor_protocol: Extractor = SignatureRoutedExtractor()
