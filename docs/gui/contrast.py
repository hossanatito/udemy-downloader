"""
Check every colour pair YouDemall Offline uses against WCAG 2.2 AA, in both themes.

Reads the tokens from tokens.css, so the check and the design can't disagree. Run it after changing a colour:

    python docs/gui/contrast.py            # prints the table, exits 1 if a pair fails
    python docs/gui/contrast.py --markdown # the table for contrast.md

The test suite runs it too (tests/test_gui_design.py).
"""

import math
import re
import sys
from pathlib import Path

TOKENS = Path(__file__).with_name("tokens.css")

# 4.5:1 for text (everything is under 18pt, or 14pt bold), 3:1 for the parts of controls and focus rings that
# show what they are or what state they're in (WCAG 1.4.3 and 1.4.11)
TEXT, UI = 4.5, 3.0

# (foreground role, background role, minimum, where it's used)
PAIRS = [
    ("text", "bg", TEXT, "Body text"),
    ("text", "surface", TEXT, "Text in dialogs and lists"),
    ("text-muted", "bg", TEXT, "Helper text, sizes"),
    ("text-muted", "surface", TEXT, "Helper text in dialogs and lists"),
    ("on-accent", "accent", TEXT, "Primary button label"),
    ("accent-text", "bg", TEXT, "Success text, links"),
    ("accent-text", "surface", TEXT, "Success text in lists"),
    ("accent-text", "accent-soft", TEXT, "Success message"),
    ("text", "accent-soft", TEXT, "Text in a success message"),
    ("danger", "bg", TEXT, "Error text below a field"),
    ("danger", "surface", TEXT, "Failed lecture reason in lists"),
    ("danger", "danger-soft", TEXT, "Error message box"),
    ("text", "danger-soft", TEXT, "Text in an error message box"),
    ("warning", "bg", TEXT, "Warning text"),
    ("warning", "warning-soft", TEXT, "Warning message box, offline banner"),
    ("text", "warning-soft", TEXT, "Text in a warning message box"),
    ("accent", "bg", UI, "Focus ring, checked box, progress fill"),
    ("accent", "surface", UI, "Progress fill and checked box in lists"),
    ("accent", "track", UI, "Progress fill against its track"),
    ("border-strong", "bg", UI, "Field, checkbox and secondary button outlines"),
    ("border-strong", "surface", UI, "Outlines in dialogs and lists"),
    ("danger", "bg", UI, "Border of a field in error"),
]

_VAR = re.compile(r"--([\w-]+):\s*([^;]+);")


def _block(css: str, selector: str) -> str:
    start = css.index(selector)
    return css[css.index("{", start) + 1 : css.index("}", start)]


def load_themes(css: str) -> dict[str, dict[str, tuple[float, float, float]]]:
    """{"light": {role: oklch}, "dark": {...}} with every role resolved to its palette colour."""
    palette = {}
    for name, value in _VAR.findall(_block(css, ":root {")):
        match = re.fullmatch(r"oklch\(([\d.]+)% ([\d.]+) ([\d.]+)\)", value.strip())
        if match:
            lightness, chroma, hue = (float(part) for part in match.groups())
            palette[name] = (lightness / 100, chroma, hue)
    themes = {}
    for theme, selector in (("light", ':root[data-theme="light"]'), ("dark", ':root[data-theme="dark"]')):
        roles = {}
        for name, value in _VAR.findall(_block(css, selector)):
            reference = re.fullmatch(r"var\(--([\w-]+)\)", value.split("/*")[0].strip())
            if reference:
                roles[name] = palette[reference.group(1)]
        themes[theme] = roles
    return themes


def oklch_to_linear_srgb(color: tuple[float, float, float]) -> tuple[float, float, float]:
    """OKLCH to linear sRGB (Björn Ottosson's matrices), clipped to the sRGB gamut as a browser shows it."""
    lightness, chroma, hue = color
    a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
    l_ = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_,
    )
    return tuple(min(1.0, max(0.0, channel)) for channel in rgb)


def to_hex(color) -> str:
    def encode(channel):
        value = 12.92 * channel if channel <= 0.0031308 else 1.055 * channel ** (1 / 2.4) - 0.055
        return round(value * 255)

    return "#" + "".join(f"{encode(channel):02x}" for channel in oklch_to_linear_srgb(color))


def luminance(color) -> float:
    red, green, blue = oklch_to_linear_srgb(color)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def ratio(foreground, background) -> float:
    lighter, darker = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def check(css: str | None = None) -> list[dict]:
    """One row per pair and theme."""
    themes = load_themes(css if css is not None else TOKENS.read_text(encoding="utf-8"))
    rows = []
    for theme, roles in themes.items():
        for foreground, background, minimum, use in PAIRS:
            value = ratio(roles[foreground], roles[background])
            rows.append(
                {
                    "theme": theme,
                    "pair": f"{foreground} on {background}",
                    "colours": f"{to_hex(roles[foreground])} on {to_hex(roles[background])}",
                    "ratio": value,
                    "minimum": minimum,
                    "passes": value >= minimum,
                    "use": use,
                }
            )
    return rows


def main(argv: list[str]) -> int:
    rows = check()
    if "--markdown" in argv:
        print("| Theme | Pair | Colours | Ratio | Needs | Result | Used for |")
        print("| ----- | ---- | ------- | ----- | ----- | ------ | -------- |")
        for row in rows:
            result = "Pass" if row["passes"] else "**Fail**"
            print(
                f"| {row['theme']} | `{row['pair']}` | {row['colours']} | {row['ratio']:.2f}:1 | "
                f"{row['minimum']}:1 | {result} | {row['use']} |"
            )
    else:
        for row in rows:
            mark = "ok  " if row["passes"] else "FAIL"
            print(
                f"{mark} {row['theme']:5} {row['ratio']:5.2f}:1 (needs {row['minimum']}) {row['pair']}: {row['use']}"
            )
    return 0 if all(row["passes"] for row in rows) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
