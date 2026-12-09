# YouDemall Offline: the window's page

The React page the desktop app shows (React, Vite, Tailwind CSS v4, Phosphor icons, Geist). The plan is in
[`../docs/GUI_PLAN.md`](../docs/GUI_PLAN.md), the design in [`../docs/gui/`](../docs/gui/), and the contract with
Python in [`../docs/gui/bridge.md`](../docs/gui/bridge.md).

- Its text comes from [`../docs/gui/copy.md`](../docs/gui/copy.md) and
  [`../docs/gui/errors.md`](../docs/gui/errors.md), read at build time (`virtual:copy` in `vite.config.ts`), so
  the screens use keys (`t("course.download")`), never their own strings.
- Its colours, radii and type come from [`../docs/gui/tokens.css`](../docs/gui/tokens.css), mapped to Tailwind
  names in `src/styles.css` (`bg-surface`, `text-muted`, `rounded-control`...).

## Working on it

Needs Node.js 22 or newer. None of this is needed to use the command line downloader.

```bash
npm install
npm run dev          # the page in a browser, with the mock bridge (src/bridge/mock.ts)
npm test             # the tests, against the mock bridge
npm run build        # type-check, then build into dist/, which the app opens
npm run format       # Prettier
npm run screenshots  # every step in light and dark into screenshots/ (needs a build and Playwright)
```

In a browser, `?scenario=signed-out` (and the other situations listed at the top of `src/bridge/mock.ts`) shows
the error states, `?speed=10` makes the mock faster, and `?step=course`, `download` or `done` opens it further in.

To see it in the real window with the real bridge, build it and run `python -m udemy_downloader.gui` from the
repository root, or keep `npm run dev` running and use `python -m udemy_downloader.gui --dev http://localhost:5173`.

## Layout

| Path | What it is |
| ---- | ---------- |
| `src/bridge/` | The contract's types, `connect()`, and the mock bridge. |
| `src/copy/` | Reads the copy document; `t()`, `errorText()` and `reasonText()`. |
| `src/state/` | The app's state and the reducer that also applies Python's events. |
| `src/components/` | The step indicator, the offline banner and the shared controls. |
| `src/screens/` | Sign in, Course, Download, Done, Settings and About. |
| `src/test/` | Vitest tests, including the whole flow against the mock. |
