"""Release zip: clean source bundle for running with uv (no git, no node)."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import zipfile
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "make_release.py"


def load_release_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("make_release", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_release_zip_contains_runtime_files_and_excludes_dev_junk(tmp_path: Path) -> None:
    output = tmp_path / "ats-scanner-release.zip"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert output.exists()

    with zipfile.ZipFile(output) as archive:
        names = set(archive.namelist())

    expected = {
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "docs/SPEC.md",
        "docs/DEMO.md",
        "src/ats_scanner/__main__.py",
        "src/ats_scanner/static/index.html",
        "tests/fixtures/README.md",
    }
    expected.update(
        path.relative_to(ROOT).as_posix() for path in (ROOT / "tests/fixtures/jds").glob("*.txt")
    )
    expected.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "tests/fixtures/resumes").glob("*.pdf")
    )
    expected.update(
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "tests/fixtures/resumes").glob("*.docx")
    )
    assert expected.issubset(names)
    assert "README.md" in names

    if (ROOT / "LICENSE").exists():
        assert "LICENSE" in names

    forbidden_prefixes = (
        ".git/",
        ".venv/",
        "node_modules/",
        "web/",
        ".mypy_cache/",
        ".pytest_cache/",
        ".ruff_cache/",
        "dist/",
    )
    forbidden_names = {"__pycache__", ".DS_Store"}
    allowed_test_files = {name for name in expected if name.startswith("tests/")}
    for name in names:
        assert not any(name.startswith(prefix) for prefix in forbidden_prefixes), name
        assert not any(part in forbidden_names for part in Path(name).parts), name
        assert not name.endswith((".pyc", ".pyo")), name
        if name.startswith("tests/"):
            assert name in allowed_test_files, name
            assert not name.endswith(".expected.json"), name
            assert name not in {
                "tests/fixtures/report.sample.json",
                "tests/fixtures/report.schema.json",
            }, name

    with zipfile.ZipFile(output) as archive:
        for info in archive.infolist():
            assert info.file_size < 5 * 1024 * 1024, info.filename
    assert output.stat().st_size < 20 * 1024 * 1024


def test_release_fails_clearly_when_static_assets_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = cast(Any, load_release_module())
    missing = tmp_path / "missing-index.html"
    monkeypatch.setattr(module, "STATIC_INDEX", missing)
    with pytest.raises(SystemExit, match="Missing built frontend"):
        module.iter_release_files()
