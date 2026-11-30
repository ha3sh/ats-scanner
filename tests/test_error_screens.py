"""Every backend error code has a designed frontend screen (ROADMAP Day 9).

The codes are the backend's closed set in `core/errors.py`; the screens live in
`web/src/errors.ts`. A new code cannot ship without its own copy.
"""

import re
from pathlib import Path

from ats_scanner.core.errors import ErrorCode

ERRORS_TS = Path(__file__).resolve().parent.parent / "web" / "src" / "errors.ts"

_KEYS = re.compile(r"^\s{2}([a-z_]+):", re.MULTILINE)


def test_every_error_code_has_a_designed_screen() -> None:
    text = ERRORS_TS.read_text(encoding="utf-8")
    keys = set(_KEYS.findall(text))
    missing = sorted(code.value for code in ErrorCode if code.value not in keys)
    assert not missing, f"web/src/errors.ts has no screen for: {missing}"


def test_network_and_unknown_fallbacks_exist() -> None:
    keys = set(_KEYS.findall(ERRORS_TS.read_text(encoding="utf-8")))
    assert {"network", "unknown"} <= keys
