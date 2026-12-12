# YouDemall Offline: token sheet

The values live in [`tokens.css`](tokens.css), which the frontend imports. This page explains them. Every colour
pair is checked in [`contrast.md`](contrast.md).

## Colour

Zinc greys and one accent, emerald. Red only for errors, amber only for warnings. No pure black or white, no
gradients, no glow. The palette shades have the values of Tailwind CSS v4.3.5, so Tailwind classes and the tokens
agree.

The app always sets `data-theme="light"` or `"dark"` on the page: it follows Windows unless the user picks a theme
in Settings. The whole window uses one theme.

| Role | Light | Dark | Used for |
| ---- | ----- | ---- | -------- |
| `--bg` | zinc-50 `#fafafa` | zinc-950 `#09090b` | The window |
| `--surface` | zinc-100 `#f4f4f5` | zinc-900 `#18181b` | Dialogs, the active download, the chapter list |
| `--text` | zinc-900 `#18181b` | zinc-100 `#f4f4f5` | Body text |
| `--text-muted` | zinc-600 `#52525c` | zinc-400 `#9f9fa9` | Helper text, sizes, secondary lines |
| `--text-disabled` | zinc-400 `#9f9fa9` | zinc-600 `#52525c` | Disabled controls (exempt from contrast rules) |
| `--divider` | zinc-950 at 7% | zinc-50 at 7% | Hairlines between groups (decorative) |
| `--border` | zinc-950 at 12% | zinc-50 at 11% | Soft outlines of fields, secondary buttons and cards |
| `--border-hover` | zinc-950 at 22% | zinc-50 at 20% | The same outlines on hover |
| `--border-strong` | zinc-500 `#71717b` | zinc-500 `#71717b` | Checkboxes and radios, which need 3:1 to be seen |
| `--track` | zinc-200 `#e4e4e7` | zinc-800 `#27272a` | Progress bar background |
| `--accent` | emerald-700 `#007a55` | emerald-400 `#00d492` | Primary button, progress fill, checked boxes, focus ring |
| `--on-accent` | zinc-50 `#fafafa` | zinc-950 `#09090b` | Text on the primary button |
| `--accent-text` | emerald-700 `#007a55` | emerald-400 `#00d492` | Success text and links |
| `--accent-soft` | emerald-50 `#ecfdf5` | emerald-950 `#002c22` | Success message background |
| `--danger` | red-700 `#c10007` | red-400 `#ff6467` | Error text, border of a field in error |
| `--danger-soft` | red-50 `#fef2f2` | red-950 `#460809` | Error message background |
| `--warning` | amber-800 `#973c00` | amber-300 `#ffd230` | Warning text, offline banner text |
| `--warning-soft` | amber-50 `#fffbeb` | amber-950 `#461901` | Warning message background |

The accent is emerald-700 in the light theme, not emerald-600 as first planned: emerald-600 is too light for the
primary button's label (see [`contrast.md`](contrast.md)).

## Shape

One radius rule, used everywhere:

| Token | Value | Used for |
| ----- | ----- | -------- |
| `--radius-control` | 8px | Buttons, fields, checkboxes |
| `--radius-panel` | 12px | Dialogs, the active download, the chapter list |
| `--radius-round` | fully round | Progress bars and badges |

## Type

Geist Sans for all text and Geist Mono only for file sizes and speeds, both shipped inside the app. Hierarchy comes
from weight and colour, not from large headings.

| Token | Size | Weight | Used for |
| ----- | ---- | ------ | -------- |
| `--text-title` | 22px | 600 | One title per step |
| `--text-heading` | 17px | 600 | Group headings inside a step ("What to save") |
| `--text-body` | 15px | 400, labels and buttons 500 | All running text; nothing smaller |
| `--text-caption` | 14px | 400 | Helper text, sizes, badges |

Line height 1.5 for text, 1.25 for titles.

## Spacing

A 4px grid using only these steps: 4, 8, 12, 16, 24 and 32px (`--space-1` to `--space-8`). Buttons and fields are
40px high, which is also the smallest click target. Inside a step: 24px between groups, 8px between a label and its
field, 16px between rows of a list.

## Focus ring

Every focusable element shows a 2px emerald ring with a 2px gap in the background colour (`--focus-ring`), only for
keyboard focus (`:focus-visible`). The ring passes 3:1 against both backgrounds in both themes.

## Motion

200ms transitions on `transform` and `opacity` only, for feedback and state changes: a step changing, a lecture
finishing, a disclosure opening. `--duration` drops to 0 when Windows asks for reduced motion.

## Icons

Phosphor icons, regular weight, 20px next to text and 16px inside badges, in the colour of the text beside them.
Icon-only buttons have a tooltip and an accessible name from [`copy.md`](copy.md).
