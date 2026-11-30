"""WCAG AA contrast for the paper-and-ink tokens (ROADMAP Day 9).

The tokens in `web/src/index.css` are the only colour source. This test parses
them and checks the text and UI pairs the components actually use, so a token
change that breaks contrast fails before it ships. No browser dependency.
"""

import re
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "web" / "src" / "index.css"
_TOKEN = re.compile(r"--color-([a-z-]+):\s*(#[0-9a-fA-F]{6});")

TEXT_MIN = 4.5
UI_MIN = 3.0


def _tokens() -> dict[str, str]:
    tokens = dict(_TOKEN.findall(CSS.read_text(encoding="utf-8")))
    expected = {
        "paper",
        "paper-dim",
        "ink",
        "muted",
        "rule",
        "vermilion",
        "teal",
    }
    missing = sorted(expected - tokens.keys())
    assert not missing, f"index.css is missing colour tokens: {missing}"
    return tokens


def _channels(hex_colour: str) -> tuple[float, float, float]:
    return (
        int(hex_colour[1:3], 16) / 255,
        int(hex_colour[3:5], 16) / 255,
        int(hex_colour[5:7], 16) / 255,
    )


def _luminance(hex_colour: str) -> float:
    def linearise(channel: float) -> float:
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = map(linearise, _channels(hex_colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(foreground: str, background: str) -> float:
    first, second = _luminance(foreground), _luminance(background)
    return (max(first, second) + 0.05) / (min(first, second) + 0.05)


def test_text_pairs_meet_wcag_aa() -> None:
    tokens = _tokens()
    pairs = [
        (
            foreground,
            background,
        )
        for foreground in ("ink", "muted", "teal", "vermilion")
        for background in ("paper", "paper-dim")
    ]
    pairs.append(("paper", "ink"))  # the primary button
    for foreground, background in pairs:
        ratio = _contrast(tokens[foreground], tokens[background])
        assert ratio >= TEXT_MIN, (
            f"{foreground} on {background} is {ratio:.2f}:1, below {TEXT_MIN}:1"
        )


def test_ui_borders_and_focus_rings_meet_wcag_aa() -> None:
    tokens = _tokens()
    pairs = [
        ("rule", "paper"),
        ("rule", "paper-dim"),
        ("ink", "paper"),
        ("ink", "paper-dim"),
        ("teal", "paper"),
        ("vermilion", "paper-dim"),
    ]
    for foreground, background in pairs:
        ratio = _contrast(tokens[foreground], tokens[background])
        assert ratio >= UI_MIN, (
            f"{foreground} border on {background} is {ratio:.2f}:1, below {UI_MIN}:1"
        )
