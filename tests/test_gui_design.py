"""Every colour pair in the desktop app's design tokens (docs/gui/tokens.css) passes WCAG AA, in both themes."""

import importlib.util
from pathlib import Path

CONTRAST = Path(__file__).resolve().parent.parent / "docs" / "gui" / "contrast.py"


def _contrast():
    spec = importlib.util.spec_from_file_location("gui_contrast", CONTRAST)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_pair_passes_in_both_themes():
    rows = _contrast().check()
    assert {row["theme"] for row in rows} == {"light", "dark"}
    failures = [f"{row['theme']} {row['pair']}: {row['ratio']:.2f}" for row in rows if not row["passes"]]
    assert not failures


def test_ratio_matches_known_values():
    contrast = _contrast()
    white, black = (1.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    assert round(contrast.ratio(white, black), 1) == 21.0
    assert contrast.to_hex(white) == "#ffffff"


def test_a_failing_pair_is_reported():
    contrast = _contrast()
    css = contrast.TOKENS.read_text(encoding="utf-8").replace(
        "--accent: var(--emerald-700)", "--accent: var(--zinc-200)"
    )
    assert any(not row["passes"] for row in contrast.check(css))
