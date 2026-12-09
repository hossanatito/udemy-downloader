# YouDemall Offline: design (Phase 1B)

The design work for the desktop app planned in [`../GUI_PLAN.md`](../GUI_PLAN.md). The frontend in [`../../gui/`](../../gui/)
(Phase 2B) is built from these files: it reads its text from `copy.md` and `errors.md` and its colours from `tokens.css`.

| File | What it is |
| ---- | ---------- |
| [`copy.md`](copy.md) | Every string the app shows, with the key the frontend uses for it. |
| [`errors.md`](errors.md) | The error catalogue: what happened, what to do next, and which exception or event it comes from. |
| [`tokens.css`](tokens.css) | Design tokens as CSS variables: colours for light and dark, radius, type, spacing, focus ring, motion. The frontend imports this file. |
| [`tokens.md`](tokens.md) | The same tokens as a table for people, with hex values. |
| [`contrast.py`](contrast.py), [`contrast.md`](contrast.md) | The WCAG AA check of every colour pair, read from `tokens.css`, and its results. |
| [`wireframes/`](wireframes/) | The four steps, plus their error, loading, empty, offline and dialog states, in light and dark ([pictures](wireframes/png/)). |
| [`icon/`](icon/) | The app icon (`icon.svg`) and the `icon.ico` built from it for Windows. |
| [`bridge.md`](bridge.md) | The contract between the page and Python (Phase 2A): the methods the page calls, what they return, and the events Python sends. |

Two tests keep these from drifting: `tests/test_gui_copy.py` checks the copy rules (no dashes, button labels of 1
to 3 words, no jargon, wireframes only use strings that exist) and `tests/test_gui_design.py` runs the contrast
check.

## Rebuilding

The wireframes and icon are built with Node.js and Playwright. Neither is needed to use the downloader.

```bash
npm install --prefix /tmp/gui-design geist @phosphor-icons/core playwright
cd docs/gui/wireframes && node build.cjs /tmp/gui-design/node_modules/@phosphor-icons/core/assets/regular
cd docs/gui/icon && NODE_PATH=/tmp/gui-design/node_modules node build.cjs
```

The wireframes' `build.cjs` also needs `NODE_PATH` set the same way if Playwright isn't installed globally. It
fills `source.html`'s placeholders from `copy.md` and `errors.md` (and stops on a key that doesn't exist), writes
`index.html`, then screenshots each frame in both themes into `png/`. The fonts in `wireframes/fonts/` are Geist
and Geist Mono (SIL Open Font License, `OFL.txt`).
