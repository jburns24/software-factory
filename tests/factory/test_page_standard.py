"""The colors of the page standard stay readable, in light and in dark, without a browser."""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).parents[2] / "factory/skills/page-design/page.css").read_text()
COLORS = {
    name: (light, dark or light)
    for name, light, dark in re.findall(
        r"--([\w-]+): (?:light-dark\()?(#[0-9a-f]{6})(?:, (#[0-9a-f]{6})\))?;", CSS
    )
}
TEXT = [
    *[(text, on) for text in ("text", "muted", "accent") for on in ("page", "card")],
    *[(text, "quiet") for text in ("text", "bad")],
    *[(state, f"{state}-soft") for state in ("good", "warn", "bad")],
    *[(f"on-{fill}", fill) for fill in ("accent", "danger")],
]
EDGES = [(edge, on) for edge in ("control", "accent") for on in ("page", "card")]


def luminance(color: str) -> float:
    parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one: str, other: str) -> float:
    low, high = sorted((luminance(one), luminance(other)))
    return (high + 0.05) / (low + 0.05)


def test_contrast_is_measured_as_wcag_does():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
@pytest.mark.parametrize("front, back, least", [*[(*p, 4.5) for p in TEXT], *[(*p, 3) for p in EDGES]])
def test_pairs_of_colors_are_readable(scheme, front, back, least):
    assert contrast(COLORS[front][scheme], COLORS[back][scheme]) >= least


def test_the_stylesheet_loads_nothing_from_elsewhere():
    assert not re.search(r"@import|url\(", CSS)
