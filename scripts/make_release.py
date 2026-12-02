"""Build a clean source release zip for ats-scanner.

The zip contains exactly what a friend needs to run the app from source with uv:
src/ (including built static assets), pyproject.toml, uv.lock, README.md,
docs/SPEC.md, docs/DEMO.md, LICENSE if present, and the synthetic fixtures
referenced by the README/demo. It excludes git metadata, virtualenvs,
node_modules, web sources, other tests, caches, and any local files.

Usage:
    uv run python scripts/make_release.py
    uv run python scripts/make_release.py --output dist/my-release.zip
"""

from __future__ import annotations

import argparse
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC_INDEX = ROOT / "src" / "ats_scanner" / "static" / "index.html"
DIST_DIR = ROOT / "dist"

# Root paths included in the release. src/ is walked so built static assets are
# included; cache files inside src/ are excluded below.
INCLUDE_ROOT_FILES = ("pyproject.toml", "uv.lock", "README.md", "LICENSE")
INCLUDE_ROOT_DIRS = ("src",)
INCLUDE_DOCS = ("docs/SPEC.md", "docs/DEMO.md")
INCLUDE_FIXTURE_FILES = ("tests/fixtures/README.md",)
INCLUDE_FIXTURE_GLOBS = (
    "tests/fixtures/jds/*.txt",
    "tests/fixtures/resumes/*.pdf",
    "tests/fixtures/resumes/*.docx",
)

# Never ship caches or compiled bytecode, even if they appear under src/.
EXCLUDED_NAMES = {
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".DS_Store",
}
EXCLUDED_SUFFIXES = (".pyc", ".pyo")


def project_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as handle:
        data = tomllib.load(handle)
    project = data.get("project")
    if not isinstance(project, dict):
        raise SystemExit("pyproject.toml missing [project]")
    version = project.get("version")
    if not isinstance(version, str) or not version:
        raise SystemExit("pyproject.toml missing project.version")
    return version


def default_output() -> Path:
    return DIST_DIR / f"ats-scanner-{project_version()}-release.zip"


def is_excluded(path: Path) -> bool:
    return any(part in EXCLUDED_NAMES for part in path.parts) or path.name.endswith(
        EXCLUDED_SUFFIXES
    )


def iter_release_files() -> list[Path]:
    if not STATIC_INDEX.exists():
        raise SystemExit(
            f"Missing built frontend: {STATIC_INDEX}\n"
            "Run `uv run ats-build` before creating a release zip."
        )

    selected: list[Path] = []
    for name in INCLUDE_ROOT_FILES:
        path = ROOT / name
        if path.exists():
            selected.append(path)
    for rel in INCLUDE_DOCS:
        path = ROOT / rel
        if not path.exists():
            raise SystemExit(f"Missing required release file: {path}")
        selected.append(path)
    for rel in INCLUDE_FIXTURE_FILES:
        path = ROOT / rel
        if not path.exists():
            raise SystemExit(f"Missing required release file: {path}")
        selected.append(path)
    for pattern in INCLUDE_FIXTURE_GLOBS:
        matches = sorted(ROOT.glob(pattern))
        if not matches:
            raise SystemExit(f"Missing required release fixtures: {pattern}")
        for path in matches:
            if path.is_file() and not is_excluded(path.relative_to(ROOT)):
                selected.append(path)
    for dirname in INCLUDE_ROOT_DIRS:
        base = ROOT / dirname
        if not base.exists():
            raise SystemExit(f"Missing required release directory: {base}")
        for path in sorted(base.rglob("*")):
            if path.is_file() and not is_excluded(path.relative_to(ROOT)):
                selected.append(path)

    # Stable order, unique paths.
    unique = sorted({path.resolve() for path in selected})
    return unique


def build_release(output: Path) -> Path:
    files = iter_release_files()
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            arcname = path.relative_to(ROOT).as_posix()
            archive.write(path, arcname)
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Output zip path")
    args = parser.parse_args()
    output = args.output if args.output is not None else default_output()
    if not output.is_absolute():
        output = (ROOT / output).resolve()
    built = build_release(output)
    print(f"wrote {built}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
