"""POST /api/analyze: resume file + job_description, the JD view, privacy.

Covers the response shape, DI of the Extractor and dictionary index, JD
validation (too short, too long, missing), the cleaned/terms view against
the fixture expected files, privacy (no disk writes for uploads up to
MAX_FILE_BYTES or a 100 KB JD), oversize rejection, and log hygiene.
"""

import builtins
import importlib
import io
import json
import logging
import random
import re
import shutil
import socket
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from ats_scanner.adapters.dictionary_loader import load_dictionary
from ats_scanner.adapters.extract import SignatureRoutedExtractor
from ats_scanner.api import create_app
from ats_scanner.config import (
    DICTIONARY_VERSION,
    ENGINE_VERSION,
    MAX_FILE_BYTES,
    MAX_JD_CHARS,
    MIN_JD_CHARS,
)
from ats_scanner.core.dictionary import Dictionary, SkillCategory, SkillEntry, build_index
from ats_scanner.core.documents import ExtractedDocument, ExtractedPage
from ats_scanner.core.errors import AppError
from ats_scanner.core.ports import Extractor
from ats_scanner.core.report import SCHEMA_VERSION

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "resumes"
ALL_FIXTURES = sorted(path for path in FIXTURE_DIR.iterdir() if path.suffix in {".pdf", ".docx"})
PDF_FIXTURE = FIXTURE_DIR / "resume_simple.pdf"
DOCX_FIXTURE = FIXTURE_DIR / "resume_simple.docx"
JD_DIR = Path(__file__).resolve().parent / "fixtures" / "jds"
_VALID_JD = (JD_DIR / "jd_boilerplate.txt").read_text(encoding="utf-8")

_PDF_DOCUMENT_TEXT = "Alex Example"  # never allowed in logs

# The body cap is the file limit plus the JD allowance (4 bytes/char) plus
# multipart framing: one byte above it must be rejected as too_large.
_OVER_CAP = MAX_FILE_BYTES + MAX_JD_CHARS * 4 + 65_536 + 1

SMALL_INDEX = build_index(
    Dictionary(
        version=1,
        source="test",
        entries=(
            SkillEntry(canonical="Python", category=SkillCategory.LANGUAGE),
            SkillEntry(canonical="SQL", category=SkillCategory.LANGUAGE),
        ),
    )
)


def real_index() -> dict[str, SkillEntry]:
    return build_index(load_dictionary())


def client_for(extractor: Extractor | None = None) -> TestClient:
    return TestClient(create_app(extractor, SMALL_INDEX))


def post_resume(
    client: TestClient,
    data: bytes,
    filename: str,
    content_type: str,
    jd: str = _VALID_JD,
) -> Response:
    return client.post(
        "/api/analyze",
        files={"resume": (filename, data, content_type)},
        data={"job_description": jd},
    )


class SpyExtractor:
    """Counts calls so tests can prove a request never reached extraction."""

    def __init__(self) -> None:
        self.calls = 0

    def extract(self, data: bytes, filename: str, content_type: str) -> ExtractedDocument:
        self.calls += 1
        return ExtractedDocument(
            pages=(ExtractedPage(page_number=1, row_text=_PDF_DOCUMENT_TEXT),),
            method="fake",
        )


def test_analyze_returns_report_for_the_pdf_fixture() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf")
    assert response.status_code == 200
    report: dict[str, Any] = response.json()
    assert report["schema_version"] == SCHEMA_VERSION
    assert report["engine_version"] == ENGINE_VERSION
    assert report["dictionary_version"] == DICTIONARY_VERSION
    meta = report["meta"]
    assert meta["filename"] == "resume_simple.pdf"
    assert meta["size_bytes"] == PDF_FIXTURE.stat().st_size
    assert meta["page_count"] == 1
    assert meta["method"] == "pdfplumber"
    assert meta["duration_ms"] >= 0
    extracted = report["extracted_text"]
    assert extracted["method"] == "pdfplumber"
    assert extracted["char_count"] == len(extracted["pages"][0]["row_text"])
    assert extracted["pages"][0]["page_number"] == 1
    assert extracted["pages"][0]["column_text"] is None


def test_analyze_returns_report_for_the_docx_fixture() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(
        client, DOCX_FIXTURE.read_bytes(), "resume_simple.docx", "application/octet-stream"
    )
    assert response.status_code == 200
    extracted = response.json()["extracted_text"]
    assert extracted["method"] == "python-docx"
    assert "Alex Example" in extracted["pages"][0]["row_text"]


def test_signature_decides_not_filename_or_content_type() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(client, PDF_FIXTURE.read_bytes(), "resume.txt", "text/plain")
    assert response.status_code == 200
    assert response.json()["extracted_text"]["method"] == "pdfplumber"


def test_analyze_with_a_job_description_returns_the_jd_view() -> None:
    expected = json.loads((JD_DIR / "jd_boilerplate.txt.expected.json").read_text(encoding="utf-8"))
    client = TestClient(create_app(SignatureRoutedExtractor(), real_index()))
    response = post_resume(client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf")
    assert response.status_code == 200
    jd = response.json()["jd"]
    kept = [
        {"start_line": block["start_line"], "kind": block["kind"]}
        for block in jd["cleaned"]["kept"]
    ]
    removed = [
        {"start_line": block["start_line"], "reason": block["reason"]}
        for block in jd["cleaned"]["removed"]
    ]
    terms = [{"canonical": term["canonical"], "weight": term["weight"]} for term in jd["terms"]]
    assert kept == expected["kept"]
    assert removed == expected["removed"]
    assert terms == expected["terms"]
    assert set(jd["cleaned"]["kept"][0]) == {"text", "start_line", "kind"}
    assert set(jd["cleaned"]["removed"][0]) == {"text", "start_line", "reason"}
    assert set(jd["terms"][0]) == {
        "canonical",
        "category",
        "weight",
        "required",
        "occurrences",
        "surface",
        "line",
        "context",
    }


@pytest.mark.parametrize("jd", ["", "   \n\t  ", "x" * (MIN_JD_CHARS - 1)])
def test_job_description_too_short_is_rejected(jd: str) -> None:
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(
        client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf", jd=jd
    )
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"code", "message"}
    assert body["code"] == "jd_too_short"
    assert isinstance(body["message"], str) and body["message"]


def test_job_description_at_the_minimum_passes() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(
        client,
        PDF_FIXTURE.read_bytes(),
        "resume_simple.pdf",
        "application/pdf",
        jd="v" * MIN_JD_CHARS,
    )
    assert response.status_code == 200
    assert response.json()["jd"]["cleaned"]["kept"][0]["text"] == "v" * MIN_JD_CHARS


def test_job_description_too_long_is_rejected() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(
        client,
        PDF_FIXTURE.read_bytes(),
        "resume_simple.pdf",
        "application/pdf",
        jd="x" * (MAX_JD_CHARS + 1),
    )
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"code", "message"}
    assert body["code"] == "jd_too_long"
    assert isinstance(body["message"], str) and body["message"]


def test_missing_job_description_field_is_invalid_request() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = client.post(
        "/api/analyze",
        files={"resume": ("resume_simple.pdf", PDF_FIXTURE.read_bytes(), "application/pdf")},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_analyze_errors_come_back_in_one_envelope() -> None:
    client = client_for(SignatureRoutedExtractor())
    cases = [
        (b"plain text bytes", "file.pdf", "text/plain", 415, "unsupported_type"),
        (b"%PDF-1.7\nnot a pdf", "file.pdf", "application/pdf", 422, "bad_pdf"),
        (b"PK\x03\x04" + b"\x00" * 100, "file.docx", "application/octet-stream", 422, "bad_docx"),
    ]
    for data, filename, content_type, status, code in cases:
        response = post_resume(client, data, filename, content_type)
        assert response.status_code == status, code
        body: dict[str, str] = response.json()
        assert set(body) == {"code", "message"}, code
        assert body["code"] == code, code


def test_missing_resume_field_is_invalid_request() -> None:
    client = client_for(SignatureRoutedExtractor())
    response = client.post("/api/analyze", data={"job_description": _VALID_JD})
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_cache_control_no_store_on_analyze() -> None:
    client = client_for(SpyExtractor())
    response = post_resume(client, b"anything", "f.pdf", "application/pdf")
    assert response.headers["cache-control"] == "no-store"


def test_injected_fake_extractor_is_the_one_used() -> None:
    spy = SpyExtractor()
    client = client_for(spy)
    response = post_resume(client, b"anything", "f.pdf", "application/pdf")
    assert response.status_code == 200
    assert spy.calls == 1
    assert response.json()["extracted_text"]["method"] == "fake"
    assert response.json()["meta"]["method"] == "fake"


def test_oversize_content_length_is_rejected_before_parsing() -> None:
    spy = SpyExtractor()
    client = client_for(spy)
    big = random.Random(1).randbytes(_OVER_CAP)
    response = post_resume(client, big, "big.bin", "application/octet-stream")
    assert response.status_code == 413
    assert response.json()["code"] == "too_large"
    assert spy.calls == 0


def _multipart_body(
    payload: bytes, jd: str = _VALID_JD, boundary: str = "atsboundary123456"
) -> bytes:
    return (
        f"--{boundary}\r\n".encode("ascii")
        + b'Content-Disposition: form-data; name="resume"; filename="x.bin"\r\n'
        + b"Content-Type: application/octet-stream\r\n\r\n"
        + payload
        + f"\r\n--{boundary}\r\n".encode("ascii")
        + b'Content-Disposition: form-data; name="job_description"\r\n\r\n'
        + jd.encode("utf-8")
        + f"\r\n--{boundary}--\r\n".encode("ascii")
    )


def test_oversize_body_without_content_length_is_capped_while_reading() -> None:
    spy = SpyExtractor()
    client = client_for(spy)
    big = random.Random(2).randbytes(_OVER_CAP)
    body = _multipart_body(big)
    response = client.post(
        "/api/analyze",
        content=iter([body]),  # no Content-Length: chunked transfer encoding
        headers={"Content-Type": "multipart/form-data; boundary=atsboundary123456"},
    )
    assert response.status_code == 413
    assert response.json()["code"] == "too_large"
    assert spy.calls == 0


def make_docx_with_padding() -> bytes:
    """The DOCX fixture plus one ~2 MB incompressible extra entry."""
    entries: dict[str, bytes] = {}
    with zipfile.ZipFile(io.BytesIO(DOCX_FIXTURE.read_bytes())) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    entries["py.bin"] = random.Random(7).randbytes(2 * 1024 * 1024)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_upload_up_to_max_stays_in_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """~2 MB upload succeeds with tempfile creation and open-for-write banned."""
    data = make_docx_with_padding()
    assert len(data) < MAX_FILE_BYTES

    def refuse(*args: object, **kwargs: object) -> object:
        raise AssertionError("uploads must never touch the filesystem")

    def refuse_writes(path: object, mode: str = "r", *args: object, **kwargs: object) -> object:
        if any(flag in mode for flag in ("w", "a", "x", "+")):
            raise AssertionError(f"write-mode open forbidden: {mode}")
        raise AssertionError("no file opens expected during an upload")

    monkeypatch.setattr(tempfile, "TemporaryFile", refuse, raising=False)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", refuse, raising=False)
    monkeypatch.setattr(tempfile, "mkstemp", refuse, raising=False)
    monkeypatch.setattr(tempfile, "mkdtemp", refuse, raising=False)
    monkeypatch.setattr(builtins, "open", refuse_writes, raising=False)

    client = client_for(SignatureRoutedExtractor())
    response = post_resume(client, data, "padded.docx", "application/octet-stream")
    assert response.status_code == 200
    assert response.json()["extracted_text"]["char_count"] > 0


def test_a_long_job_description_never_touches_the_filesystem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A 100 KB JD reaches the endpoint (not too_large) and is never written."""

    def refuse(*args: object, **kwargs: object) -> object:
        raise AssertionError("the job description must never touch the filesystem")

    def refuse_writes(path: object, mode: str = "r", *args: object, **kwargs: object) -> object:
        if any(flag in mode for flag in ("w", "a", "x", "+")):
            raise AssertionError(f"write-mode open forbidden: {mode}")
        raise AssertionError("no file opens expected during an upload")

    monkeypatch.setattr(tempfile, "TemporaryFile", refuse, raising=False)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", refuse, raising=False)
    monkeypatch.setattr(tempfile, "mkstemp", refuse, raising=False)
    monkeypatch.setattr(tempfile, "mkdtemp", refuse, raising=False)
    monkeypatch.setattr(builtins, "open", refuse_writes, raising=False)

    long_jd = "j" * (100 * 1024)
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(
        client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf", jd=long_jd
    )
    # Over MAX_JD_CHARS, but past the body cap: the JD validation rejects it.
    assert response.status_code == 422
    assert response.json()["code"] == "jd_too_long"


def test_logs_carry_metadata_only(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="ats_scanner.api")
    client = client_for(SignatureRoutedExtractor())

    success = post_resume(client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf")
    assert success.status_code == 200
    failure = post_resume(client, b"some plain text", "x.pdf", "text/plain")
    assert failure.status_code == 415

    messages = [record.getMessage() for record in caplog.records]
    assert any("result=ok" in message for message in messages)
    assert any("result=unsupported_type" in message for message in messages)
    joined = "\n".join(messages)
    assert _PDF_DOCUMENT_TEXT not in joined
    for message in messages:
        assert "result=" in message
        assert "duration_ms=" in message
        assert "size_bytes=" in message
        assert "filename=" in message


def test_job_description_text_never_reaches_the_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    sentinel = "SENTINELJD"
    jd = " ".join([sentinel] * 30)
    assert len(jd.replace(" ", "")) >= MIN_JD_CHARS
    caplog.set_level(logging.INFO, logger="ats_scanner.api")
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(
        client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf", jd=jd
    )
    assert response.status_code == 200
    joined = "\n".join(record.getMessage() for record in caplog.records)
    assert sentinel not in joined


def test_contact_values_never_reach_the_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="ats_scanner.api")
    client = client_for(SignatureRoutedExtractor())
    response = post_resume(client, PDF_FIXTURE.read_bytes(), "resume_simple.pdf", "application/pdf")
    assert response.status_code == 200
    contact = response.json()["contact"]
    email = contact["email"]["value"]
    phone = contact["phone"]["value"]
    assert email and phone
    joined = "\n".join(record.getMessage() for record in caplog.records)
    assert email not in joined
    assert phone not in joined


def test_log_error_lines_carry_the_code_not_the_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class TextEchoExtractor:
        def extract(self, data: bytes, filename: str, content_type: str) -> ExtractedDocument:
            del filename, content_type
            raise AppError("no_extractable_text", "The document has no text.")

    caplog.set_level(logging.INFO, logger="ats_scanner.api")
    client = client_for(TextEchoExtractor())
    response = post_resume(client, b"PADDED PAYLOAD TEXT", "x.pdf", "text/plain")
    assert response.status_code == 422
    joined = "\n".join(r.getMessage() for r in caplog.records)
    assert "PADDED PAYLOAD TEXT" not in joined
    assert "result=no_extractable_text" in joined


def test_no_network_during_import_startup_or_full_analyze(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A fresh import, app build, lifespan and request may not open a socket."""

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("the app must never open a network connection")

    pdf_bytes = PDF_FIXTURE.read_bytes()
    # The portal is test-harness plumbing; start it before patching so its
    # loopback socketpair is not mistaken for an app network call.
    with anyio.from_thread.start_blocking_portal() as portal:
        monkeypatch.setattr(socket.socket, "connect", refuse)
        monkeypatch.setattr(socket, "create_connection", refuse)
        for module_name in ("ats_scanner.main", "ats_scanner.__main__"):
            sys.modules.pop(module_name, None)

        main = importlib.import_module("ats_scanner.main")
        importlib.import_module("ats_scanner.__main__")
        app = main.build_app()

        async def run_startup() -> None:
            async with app.router.lifespan_context(app):
                pass

        portal.call(run_startup)
        client = TestClient(app)
        client.portal = portal
        response = post_resume(client, pdf_bytes, "resume_simple.pdf", "application/pdf")
    assert response.status_code == 200


_VOLATILE_DIRS = frozenset({".git", ".venv", "node_modules", ".pytest_cache", "__pycache__"})


def _snapshot(base: Path) -> dict[str, tuple[int, int]]:
    """Path -> (size, mtime) for source-tree files; caches are not user content."""
    if not base.exists():
        return {}
    return {
        str(path.relative_to(base)): (path.stat().st_size, path.stat().st_mtime_ns)
        for path in base.rglob("*")
        if path.is_file()
        and not any(part in _VOLATILE_DIRS for part in path.relative_to(base).parts)
    }


def test_analyze_never_writes_user_content_files_for_any_fixture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every fixture request leaves the project, cwd and temp tree untouched."""
    payloads = {path.name: path.read_bytes() for path in ALL_FIXTURES}
    client = TestClient(create_app(SignatureRoutedExtractor(), real_index()))
    scratch = Path(tempfile.mkdtemp(prefix="ats-privacy-"))
    try:
        roots = {
            "project": PROJECT_ROOT,
            "cwd": Path.cwd(),
            "temp": scratch,
        }
        before = {label: _snapshot(base) for label, base in roots.items()}

        def refuse_writes(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
            if any(flag in mode for flag in "wax+"):
                raise AssertionError(f"write-mode open forbidden: {mode}")
            return builtins.open(file, mode, *args, **kwargs)

        def refuse_temp(*args: Any, **kwargs: Any) -> Any:
            raise AssertionError("uploads must never create a temp file or directory")

        with monkeypatch.context() as patch:
            patch.setattr(builtins, "open", refuse_writes)
            patch.setattr(io, "open", refuse_writes)
            for name in (
                "TemporaryFile",
                "NamedTemporaryFile",
                "mkstemp",
                "mkdtemp",
                "TemporaryDirectory",
            ):
                patch.setattr(tempfile, name, refuse_temp, raising=False)
            for name, data in payloads.items():
                response = post_resume(client, data, name, "application/octet-stream")
                assert response.status_code in {200, 415, 422}
            after = {label: _snapshot(base) for label, base in roots.items()}

        changed = {
            label: sorted(
                key
                for key in set(before[label]) | set(after[label])
                if before[label].get(key) != after[label].get(key)
            )
            for label in roots
        }
        assert not any(changed.values()), f"unexpected file changes: {changed}"
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def test_logs_stay_metadata_only_for_every_fixture(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """One metadata line per request; no document, JD or contact text leaks."""
    jd_sentinel = "PRIVACYJD" * 30
    assert len(jd_sentinel) >= MIN_JD_CHARS
    caplog.set_level(logging.INFO, logger="ats_scanner.api")
    client = TestClient(create_app(SignatureRoutedExtractor(), real_index()))
    forbidden: set[str] = set()

    for path in ALL_FIXTURES:
        response = post_resume(
            client, path.read_bytes(), path.name, "application/octet-stream", jd=jd_sentinel
        )
        assert response.status_code in {200, 415, 422}
        if response.status_code != 200:
            continue
        body: dict[str, Any] = response.json()
        for kind in ("email", "phone", "linkedin"):
            value = body["contact"][kind].get("value")
            if isinstance(value, str) and value:
                forbidden.add(value)
        extracted = body.get("extracted_text") or {}
        for page in extracted.get("pages", []):
            for key in ("row_text", "column_text"):
                text = page.get(key)
                if not isinstance(text, str):
                    continue
                forbidden.update(
                    line.strip() for line in text.splitlines() if len(line.strip()) >= 8
                )

    messages = [
        record.getMessage() for record in caplog.records if record.name == "ats_scanner.api"
    ]
    assert len(messages) == len(ALL_FIXTURES)
    joined = "\n".join(messages)
    assert jd_sentinel not in joined
    assert str(PROJECT_ROOT) not in joined
    assert not forbidden & {message for message in messages}
    for value in forbidden:
        assert value not in joined

    fixture_names = {path.name for path in ALL_FIXTURES}
    allowed_results = {
        "ok",
        "unsupported_type",
        "bad_pdf",
        "bad_docx",
        "encrypted_pdf",
        "no_extractable_text",
        "too_many_pages",
    }
    line = re.compile(r"result=(\S+) filename=(\S+) size_bytes=(\d+) duration_ms=(\d+)")
    for message in messages:
        match = line.fullmatch(message)
        assert match is not None, message
        assert match.group(1) in allowed_results
        assert match.group(2) in fixture_names
        assert "/" not in match.group(2) and "\\" not in match.group(2)
