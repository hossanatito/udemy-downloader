# YouDemall Offline: Desktop App Plan (GUI for non-technical users)

A plan for a desktop app that lets someone who has never opened a terminal save a course they are enrolled in.
It uses the same phase and track format as [`FIX_PLAN.md`](FIX_PLAN.md): finish one phase before the next, and
work on the **tracks** (A, B, C…) inside a phase **in parallel**, because they touch different files.

> **Platform: Windows only, for now.** The app is planned for Windows 10 and 11 (64-bit) only. No macOS or
> Linux version is planned at this stage. The command-line tool keeps working on every platform as before.
> The technology chosen below can run on macOS and Linux later, so adding them would mean new packaging and
> testing work (see "Later: other platforms" at the end), not a rewrite.

**How to mark progress:** tick an item's box (`- [x]`) when it is merged and add the commit or PR link after it.
When every box in a track is ticked, set its status in the table below to ✅ Done.

## Status overview

| Phase | Track | Area | Files | Status |
| ----- | ----- | ---- | ----- | ------ |
| 0 | — | Decisions to sign off | this document | ✅ Done |
| 1 | A | Make the core embeddable | `udemy_downloader/*.py` | ✅ Done |
| 1 | B | Design: wireframes, copy and error catalogue | `docs/gui/` | ✅ Done |
| 1 | C | Packaging spike | `packaging/`, `.github/workflows/` | 🟨 In progress |
| 2 | A | Python bridge | `udemy_downloader/gui/bridge.py` | ✅ Done |
| 2 | B | Screens against a mocked bridge | `gui/` (frontend) | ✅ Done |
| 2 | C | Settings and sign-in | `udemy_downloader/gui/settings.py` | ✅ Done |
| 3 | — | Wire up, states, accessibility | frontend + bridge | 🟨 In progress |
| 4 | — | Installers and distribution | `packaging/`, CI | 🟨 In progress |
| 5 | — | Usability test, docs and release | `README.md`, `docs/` | 🟨 In progress |

Legend: ⬜ Not started · 🟨 In progress · ✅ Done

---

## Who it is for

Someone who has bought or subscribed to courses, wants to keep a copy to watch offline, and is comfortable
installing an app and choosing a folder. They do **not** know what a terminal, a token, ffmpeg, HLS or a
cookie is, and they should never have to.

**Success looks like:** a first-time user installs the app, saves a chapter and opens the folder in under
5 minutes, without help and without reading the README.

## Scope

**In scope**

- Lecture videos that aren't DRM-protected, captions, downloadable files, articles, quizzes, practice tests and
  role plays.
- **Windows 10 and 11 (64-bit) only**, with one installer.
- Signing in by reading the cookies of a browser the user is already logged into.

**Out of scope (deliberately)**

- **DRM-protected lectures.** The app shows them as "Protected, can't be saved" and skips them. There is no
  screen for keys or device files. Making DRM removal easy for the general public adds legal risk under
  anti-circumvention laws (for example the US DMCA) on top of breaking Udemy's terms, so the command line stays
  the only way to do that.
- **macOS and Linux versions of the app.** Not planned for now; they keep using the command line.
- Pasting bearer tokens. That stays a command-line option.
- Batch downloads of many courses at once (a possible later version).
- Udemy's name, logo or colours in the app's branding. The app gets its own name and icon so it can't be
  mistaken for an official Udemy product; the README can still say which site it works with.

---

## Design direction

The design guidance comes from the `design-taste-frontend` skill. That skill targets landing pages and treats
multi-step product UI as out of scope, so only its general rules are used here: the design read, the dials,
colour and shape locks, full UI states, accessibility, dark mode and the copy rules. Its landing-page rules
(heroes, bento grids, logo walls, scroll effects) don't apply to a desktop utility.

**Design read:** a small desktop utility for non-technical users, with a calm, trust-first language, leaning
toward a plain native-feeling layout built with Tailwind v4 utilities, one accent colour and no decoration.

### Dials

| Dial | Value | Why |
| ---- | ----- | --- |
| `DESIGN_VARIANCE` | 3 | Predictable layout. People need to find the same button in the same place every time. |
| `MOTION_INTENSITY` | 3 | Motion only for feedback and state changes (progress, a step finishing). Nothing decorative. |
| `VISUAL_DENSITY` | 4 | Room to breathe, but a lecture list must still fit a laptop screen. |

### Visual rules

- **Theme:** follows the system's light or dark mode, with a manual switch in Settings. One theme for the whole
  window. No pure black or pure white: zinc-950 and zinc-50 as the base.
- **Colour:** neutral zinc greys and **one** accent, emerald (emerald-700 in light mode, emerald-400 in dark
  mode; emerald-600 failed the contrast check under light button text, 3.5:1), used only for the primary
  button, progress fill, focus ring and success states. Red is reserved for errors and amber for warnings. No purple or blue glow, no gradients.
- **Shape:** one radius rule, used everywhere: buttons and inputs 8px, panels and dialogs 12px, progress bars
  fully round.
- **Type:** Geist Sans for text and Geist Mono only for file sizes and speeds, self-hosted inside the app (no
  network fonts). Body text at least 15px. Hierarchy comes from weight and colour, not huge headings.
- **Icons:** Phosphor icons, regular weight, one family only. Every icon-only button also has a text label or
  tooltip and an accessible name.
- **Cards:** only where elevation means something (a dialog, the active download). Everything else is grouped
  with spacing and single dividers.
- **Motion:** 150 to 250 ms transitions on `transform` and `opacity` only, and none at all when the system asks
  for reduced motion.

### Copy rules

- Plain words only. Say "protected" instead of DRM, "video quality" instead of HLS or resolution, "sign in"
  instead of cookies or tokens.
- Every error says **what happened** and **what to do next**, in one or two short sentences.
- Button labels are 1 to 3 words and fit on one line. One label per intent: the main action is always
  "Download", never also "Start" or "Save course".
- No em-dashes in the app's text; use full stops, commas or colons.
- Before release, read every visible string once more and rewrite anything vague or "clever".

---

## Screens and flow

The app is one window with four steps shown as a simple step indicator at the top: **Sign in**, **Course**,
**Download**, **Done**. Users can go back to any finished step.

### 1. Sign in

- "Which browser are you signed into Udemy with?" with a list of the browsers found on the computer, Firefox
  first and marked "Recommended". (Reading Chrome's cookies on Windows is unreliable because of Chrome's newer
  cookie encryption.)
- A **Check** button that makes one test request and shows either "Signed in as …" or a clear fix ("Open
  Firefox, sign in to Udemy, then press Check again").
- An option to use an exported `cookies.txt` file sits behind "Other options" on the Sign in step.
- The last choice is remembered, so later launches start on the Course step if the check still passes.

### 2. Course

- A single field labelled "Course link" with helper text "Copy it from your browser's address bar". The label
  is above the field; the example link is helper text, not a placeholder.
- After the link is pasted, the app checks it, then shows the course title, the number of chapters and
  lectures, and a chapter checklist (all chapters ticked by default, with "Select all" and "Select none").
- **What to save:** checkboxes for Videos (on), Captions with a language picker (on, defaulting to the
  system language), Course files (on), Quizzes and exercises (off).
- **Video quality:** "Best available", "1080p", "720p", "480p (smaller files)".
- **Save to:** a folder picker that defaults to the user's Videos or Downloads folder, plus the free space
  left on that drive.
- **More options** (collapsed): smaller files with H.265 (with a note that it takes longer), number of parallel
  downloads, number lectures across chapters.

### 3. Download

- One overall progress bar with lectures done, total size and a time estimate.
- A list grouped by chapter. Each lecture shows one status: waiting, downloading (with its own bar), done,
  already saved, protected (skipped) or failed (with a one-line reason).
- **Pause** and **Cancel** buttons. Cancel asks for confirmation and keeps everything already finished.
- The computer is kept awake while downloading, and closing the window during a download asks first.

### 4. Done

- A short summary: saved, already there, protected, failed.
- **Open folder** as the main button.
- **Retry failed** when anything failed, and **Save another course**.
- Failed items list their reason, with a "Copy details" link that copies the log path for bug reports.

### Every screen has all its states

| State | What the user sees |
| ----- | ------------------ |
| Loading | A skeleton in the shape of the content (course title, chapter rows), not a spinner on a blank page. |
| Empty | A short sentence on what to do next, e.g. "Paste a course link to see its chapters." |
| Error | An inline message next to the field or step it belongs to, with a retry action. Pop-up notices only for things that pass, like "Copied". |
| Offline | A banner across the top: "No internet connection. Downloads will continue when you're back online." |

### Error messages to write (Phase 1B)

At least: not signed in or sign-in expired, not enrolled in this course, link isn't a course link, Udemy is
blocking requests (Cloudflare), no internet, not enough disk space, folder can't be written to, a lecture is
protected, a lecture's video is missing, and an unexpected error (with "Copy details").

---

## Technology

**Recommended:** a Python desktop shell with **pywebview**, showing a small web frontend built with **React,
Vite and Tailwind v4**, packaged with **PyInstaller**.

- The download code stays in Python and is called directly, with no command line in between.
- pywebview uses Windows' own web view (Microsoft Edge WebView2, built into Windows 11 and installed on
  up-to-date Windows 10), so the app stays small and looks native enough.
- The frontend is built to static files at release time; users never need Node.js.
- Python and JavaScript talk through pywebview's `js_api` (calls from the page) and `evaluate_js` (progress
  events pushed to the page).

**Alternatives considered:** PySide6 (polished and fully native, but a bigger download and harder to style
calmly), Flet (fast to build but less control over accessibility), and Tkinter (no extra dependency, but looks
dated and is hard to make accessible).

---

## Phase 0: Decisions to sign off

Signed off on 2026-12-08.

- [x] Scope agreed: DRM-protected lectures stay in the command-line tool only; the app skips them and shows
      them as "Protected, can't be saved".
- [x] Windows-only (Windows 10 and 11, 64-bit) for now.
- [x] App name: **YouDemall Offline**. Icon designed in Track 1B (`docs/gui/icon/`), with no Udemy logo or colours.
- [x] Technology: pywebview showing a React, Vite and Tailwind v4 page, packaged with PyInstaller.
- [x] Code signing: ship **unsigned** builds at first. The README and help page show, with screenshots, how to
      get past the Windows SmartScreen warning ("More info", then "Run anyway"). Revisit buying a certificate
      once the app has users.
- [x] Bundled tools: a **GPL** build of ffmpeg (with libx265), aria2c (GPL-2.0) and yt-dlp (Unlicense), each listed in an
      **About** screen with its version, licence, a link to its source, and the licence text shipped inside the
      app.

### Decisions log

| Decision | Choice | Notes |
| -------- | ------ | ----- |
| DRM-protected lectures | Command line only | Not exposed anywhere in the app. |
| Platforms | Windows 10 and 11, 64-bit | Others under "Later: other platforms". |
| Name | YouDemall Offline | See the trademark row in Risks. |
| Technology | pywebview + React/Vite/Tailwind v4 + PyInstaller | |
| Code signing | Unsigned at first | SmartScreen warning documented with screenshots. |
| ffmpeg build | GPL, with libx265 | Changed from LGPL so H.265 works on every PC. The app only runs ffmpeg as a separate program, as it does with aria2c. |
| H.265 encoding | Graphics card's encoder when available, libx265 otherwise | Off by default, with a playback note. See below. |

### Decision: H.265 encoding

Decided on 2026-12-08: **option 2**. Bundle a GPL ffmpeg build that includes libx265, so H.265 works on every PC.

- When the app starts, a quick test encode finds a working graphics-card encoder (NVIDIA `hevc_nvenc`, Intel
  `hevc_qsv`, AMD `hevc_amf`). If there is one it is used, because it is much faster; otherwise libx265 encodes on
  the processor.
- The app only runs ffmpeg as a separate program, as it already does with aria2c (GPL), so About carries the
  licence text and a link to ffmpeg's source.
- "Smaller files (H.265)" stays **off by default**, with a note that it takes longer and that Windows' own player
  may need the "HEVC Video Extensions" add-on from the Microsoft Store (VLC plays the files without it).
- Options considered and not chosen: staying LGPL with only graphics-card encoders (works on fewer PCs), and AV1
  instead of H.265 (slower, and older PCs may not play it).

## Phase 1: Foundations (all tracks in parallel)

### Track 1A: Make the core embeddable

The command-line code assumes a terminal. These changes let a GUI drive it, and they make the CLI better too.

- [x] Replace the 19 `sys.exit()` calls in `Udemy.py` and `api.py` with specific exceptions (`NotSignedIn`,
      `NotEnrolled`, `CourseNotFound`, `BlockedByUdemy`, `KeyfileError`, ...). Only `main.py` turns them into
      exit codes. _Done: `udemy_downloader/errors.py`; the output-path check in `main.py` raises too._
- [x] Replace the `input("(y/n)")` prompt in `print_course_info` with a confirmation callback that the CLI
      answers on the terminal and the GUI answers with a dialog. _Done: `Udemy(config, confirm=...)`, with
      `terminal_confirm` in `udemy_downloader/prompts.py` as the default._
- [x] Add a progress-event interface (lecture started, bytes downloaded, lecture finished or failed or
      skipped, run finished) that the download code calls. The CLI keeps logging; the GUI updates its list.
      _Done: `udemy_downloader/events.py`; `Udemy(config, on_event=...)`. A lecture finishes as downloaded,
      already_present, skipped, skipped_protected, failed (with the parts that failed) or cancelled._
- [x] Read aria2c's and yt-dlp's progress output and turn it into those events (percentage, speed, size).
      _Done: `udemy_downloader/progress.py`. aria2c holds its readout back until it exits when its output goes
      to a pipe, so its control file (`.aria2`, rewritten every second) is read instead. HLS lectures now use
      yt-dlp's own downloader, which prints a progress line per step._
- [x] Add cancellation: a cancel flag checked between lectures, and termination of the running aria2c, yt-dlp
      or ffmpeg process; partial files are left to resume next time. _Done: `RunControl.cancel()` in
      `udemy_downloader/control.py`. It ends the tool and the programs it started (`taskkill /T` on Windows); the
      run raises `Cancelled` after its summary. Checked with the real aria2c and yt-dlp: the next run continues
      the partial file._
- [x] Add pause and resume on top of cancellation (stop after the current file, continue from the next one).
      _Done: `RunControl.pause()` and `resume()`; a paused run waits before it starts its next tool._
- [x] Report protected lectures as their own "skipped: protected" result instead of a failure, when the app runs
      without keys or a device. _Done: `DownloadConfig(skip_protected=True)`, which the app always sets. The
      command line is unchanged and still tries them with a device or keys._
- [x] Add a "check sign-in" function that makes one request and returns the account name or a typed error.
      _Done: `Udemy.check_sign_in()` (after `visit()` and `update_auth()`), raising `NotSignedIn`._
- [x] Allow the app to set the paths to bundled ffmpeg, aria2c and yt-dlp instead of finding them on `PATH`.
      _Done: `ffmpeg_path`, `aria2c_path` and `ytdlp_path` in `DownloadConfig`._
- [x] Pick the H.265 encoder automatically: test the graphics-card encoders once, use the first that works,
      and fall back to libx265. _Done: `h265_encoder="auto"`, also on the command line as
      `--h265-encoder auto`. Not yet tried on Windows with each graphics card: see Phase 1C._
- [x] Tests for each of the above, so the CLI's behaviour stays the same. _Done: `tests/test_events.py`,
      `test_control.py` and `test_progress.py`, and additions to the existing files; 475 tests pass._

### Track 1B: Design

Done. Everything is in [`docs/gui/`](gui/README.md).

- [x] Low-fidelity wireframes of the four steps, in both light and dark mode. _`docs/gui/wireframes/`: 8 frames
      (the four steps plus sign-in error, empty, loading, offline and the Stop dialog), built from the copy and
      error documents so the text can't drift, with PNGs of each in both themes._
- [x] A copy document with every visible string, written to the copy rules above. _`docs/gui/copy.md`;
      `tests/test_gui_copy.py` checks the rules, and caught "Other ways to sign in" (now "Other options")._
- [x] The error catalogue: each error's message and next action. _`docs/gui/errors.md`, with the exception or
      event each one comes from, the per-lecture reasons, and the errors the app never shows._
- [x] A small token sheet: colours (zinc plus emerald), radius rule, type sizes, spacing, focus ring.
      _`docs/gui/tokens.css` (used by the wireframes and, later, the frontend) and `tokens.md`._
- [x] Contrast check of every colour pair against WCAG AA (4.5:1 for text, 3:1 for large text and UI parts).
      _`docs/gui/contrast.py` reads `tokens.css`; all 22 pairs pass in both themes (`contrast.md`), and
      `tests/test_gui_design.py` runs it. It moved the light accent from emerald-600 to emerald-700._
- [x] The app icon. _`docs/gui/icon/`: the Phosphor download glyph on an emerald tile, with `icon.ico` for the
      Windows build._

### Track 1C: Packaging spike

The spike is in [`packaging/`](../packaging/README.md), and the `Windows` workflow
(`.github/workflows/windows.yml`) runs it on every push. Everything a GitHub Windows runner can check passed on
Windows Server 2022 (built on Windows 10) and Windows Server 2025 (built on Windows 11) on 2026-12-09. What needs
real PCs is listed under "Still to check by hand" below.

- [x] A "hello world" pywebview window packaged with PyInstaller for Windows (64-bit), built on a Windows runner
      in GitHub Actions. _`packaging/spike/`: one folder, no console window, the app icon, the 1B tokens and
      Geist (the self-test checks the font loaded). pywebview 6.2.1, PyInstaller 6.22.3, Python 3.13._
- [x] Bundle the Windows builds of ffmpeg (GPL, with libx265), aria2c and yt-dlp and check they run from inside the package,
      including from a folder whose path has spaces and non-English characters. _`packaging/fetch_tools.py` pins
      FFmpeg 8.1.2 (Gyan Doshi's essentials build: libx265, NVENC, QSV and AMF all built in), aria2 1.37.0 and
      yt-dlp 2026.12.06 by SHA-256, with their licences and a `tools.json` for the About screen. ffprobe and ffplay
      are left out (200 MB, not used). All three run from `Kurs wideo ü 日本 é`, and the downloader with its compiled
      parts (curl_cffi, pywidevine, browser_cookie3) loads inside the package._
- [ ] On Windows, check what Phase 1A could only test on Linux: Stop ends aria2c and yt-dlp with everything they
      started (`taskkill /T`), the progress of aria2c's control file (version 0 files use the machine's byte order),
      and `--h265-encoder auto` on an NVIDIA, an Intel and an AMD PC, and on one without a working encoder.
      _Done on the runner: the whole test suite (859 tests) passes on Windows with the bundled tools on `PATH` and
      none skipped, including Stop ending a process and the one it started, the real aria2c's progress from its
      control file, stopping and resuming the real aria2c, and `auto` falling back to libx265 on a PC without a
      graphics card encoder. Still to do: the NVIDIA, Intel and AMD PCs (see below)._
- [x] Measure installer size and start-up time, and record them in this document. _See the table below. There's no
      installer until Phase 4; the zipped package stands in for it._
- [ ] Check that WebView2 is present or installed automatically on Windows 10 and 11. _Present on both runners
      (WebView2 131 on Server 2022, 158 on Server 2025), and the window opened on both. Not yet checked: a Windows
      10 PC without WebView2. The Phase 4 installer must include Microsoft's WebView2 bootstrapper for that case._
- [x] Check the app runs for a standard (non-administrator) Windows user and isn't flagged by Microsoft
      Defender. _A new standard user ran the full self-test, window included, from `C:\Users\Public`. A Defender
      custom scan of the package with current signatures found nothing. The runners have real-time protection off,
      and SmartScreen's "unrecognised app" warning for an unsigned download can't be tested there (see Phase 4)._

#### Measurements

| | Windows Server 2022 | Windows Server 2025 |
| - | ------------------- | ------------------- |
| Package, unpacked | 185 MB | 185 MB |
| Package, zipped | 96 MB | 96 MB |
| ffmpeg.exe / yt-dlp.exe / aria2c.exe | 97 / 23 / 5 MB | 97 / 23 / 5 MB |
| Window open and page loaded, first start | 8.7 s | 31.6 s |
| Window open and page loaded, second start | 4.4 s | 8.4 s |
| The same as a new standard user | 2.0 s | 28.2 s |
| WebView2 | 131.0.2903.86 | 158.0.4370.45 |
| Defender scan | Nothing found | Nothing found |

The times are from shared cloud machines without a graphics card. They vary a lot between runs and are slower than
a home PC, so treat them as an upper bound. Even so, the first start on a new Windows profile can take long while
WebView2 sets up its data folder. **Consequence for Phase 2:** show a native "Starting…" window or splash at
once, so a slow first start never looks like nothing happened. ffmpeg is half the package; a build without unused
codecs could halve it later, but that's an optimisation, not a blocker.

Later runs showed the check itself was flaky: a standard user's first window took over 60 seconds once on Server
2022, and `Start-Process -Wait` hung for hours when a WebView2 helper process outlived the app. The check now waits
for the app alone with a time limit, the window gets 150 seconds, and the job stops after 30 minutes.

**Open problem:** since 9 December the spike's window sometimes never loads its page on the runners, for the
administrator and the standard user alike, on both Server 2022 and 2025. The same image and WebView2 version passed
every start on Phase 1's runs, and some runs since pass every start too (all four starts in 5 to 14 seconds). When
it fails, WebView2's setup appears to hang while holding Python's lock, so even the app's own watchdog can't run, and
the check stops it at 240 seconds. The cause isn't known yet. Phase 3 has to find it before relying on the window
start, starting with a real Windows PC (does it ever happen outside CI?) and WebView2's own logs. Until then the
packaging check reports a window that didn't load without failing the job; every other check still fails it.

#### Still to check by hand

These need real PCs, which GitHub's runners don't have. Download the `youdemall-spike-*` artifact from the
`Windows` workflow, unzip it and run `"YouDemall Offline.exe" --self-test results.json`:

- [ ] A PC with an NVIDIA graphics card: `auto_encoder` should be `nvenc`.
- [ ] A PC with Intel graphics: `qsv`. A PC with an AMD graphics card: `amf`.
- [ ] A Windows 10 PC without WebView2, to see the error the window shows (the installer will prevent this).
- [ ] An ordinary Windows 11 PC with Defender's real-time protection on, downloaded through a browser, to see
      SmartScreen's warning for an unsigned app.

## Phase 2: Build (all tracks in parallel)

Needs Phase 1A's interfaces agreed (they can be stubbed while 1A is finished).

### Track 2A: Python bridge

- [x] `bridge.py` exposing: `list_browsers`, `check_sign_in`, `load_course`, `start_download`, `pause`,
      `resume`, `cancel`, `retry_failed`, `open_folder`, `choose_folder`, `free_space`. Also settings, About,
      licences, links and "Copy details"; the whole contract is in [`gui/bridge.md`](gui/bridge.md).
- [x] Downloads run on a worker thread; progress events are batched (at most about 10 updates a second) and
      pushed to the page. A second thread watches the connection and holds the run while offline.
- [x] Every exception from Phase 1A is turned into a typed error the page can show from the error catalogue
      (`udemy_downloader/gui/messages.py`).
- [x] A GUI log handler so "Copy details" can point at the current log file (the newest 20 logs are kept).
- [x] `udemy_downloader/gui/app.py` opens the window with pywebview and asks the page before closing
      mid-download. The page is served by pywebview's own local HTTP server, not from `file://`, because WebView2
      won't run module scripts from `file://`.

Tests: `tests/test_gui_bridge.py` drives the bridge as the page does, against a real `Udemy()` answered from the
fixtures. The built page was also run once in Chromium against this real bridge, signing in, loading the fixture
course and downloading it to the Done step.

### Track 2B: Screens against a mocked bridge

- [x] Frontend project (React, Vite, Tailwind v4, Phosphor icons, self-hosted Geist) under `gui/`, with its
      own [README](../gui/README.md). Its text is read from `docs/gui/copy.md` and `errors.md` at build time, and
      a test checks that every key the screens use exists, and that every key of the copy document is used.
- [x] A mock bridge (`gui/src/bridge/mock.ts`) that plays a made-up course with failing, skipped and protected
      lectures, and situations picked with `?scenario=` (signed out, Chrome locked, not enrolled, blocked,
      offline, an error mid-run, a cancelled folder choice). The built page only uses it with `?mock`.
- [x] The four steps and the step indicator (finished steps can be opened again, except during a download).
- [x] Loading, empty, error and offline states for each step; the cancel, close and "many lectures" dialogs.
- [x] Light and dark themes from one set of tokens, following Windows unless Settings says otherwise.

Tests: `npm test` in `gui/` (Vitest: the copy, the reducer that applies Python's events, and the whole flow from
signing in to Done against the mock). `npm run screenshots` takes every step in both themes. CI runs the tests,
a Prettier check and the build in a new `frontend` job.

### Track 2C: Settings and sign-in

- [x] Remember browser choice, last folder, quality, caption language and "what to save", in the user's
      config folder (not next to the app): `%APPDATA%\YouDemall Offline\settings.json`
      (`udemy_downloader/gui/settings.py`).
- [x] Logs, the course cache and temp files also move to the user's app-data folder when run from the app
      (`%LOCALAPPDATA%\YouDemall Offline`).
- [x] Settings screen: theme, default folder, default quality, "Reset to defaults" (which keeps the sign in).
- [x] About screen: app name and version, and for ffmpeg (GPL), aria2c (GPL-2.0) and yt-dlp (Unlicense) their
      version, licence, a link to the source and the full licence text shipped with the app (read from the
      `tools.json` and `licences/` that `packaging/fetch_tools.py` writes).

### Left for Phase 3

- Done: `packaging/youdemall.spec` packages the real app (`packaging/launcher.py`, `gui/dist` as `ui/`, bundled
  tools, and `udemy_downloader/templates`), and `.github/workflows/windows.yml` builds `gui/` before PyInstaller and
  runs `packaging/check-package.ps1` with `--self-test` against the real `AppBridge` and built page.
- Done: a strict Content-Security-Policy (`default-src 'self'`, `'unsafe-inline'` only on `style-src` for progress
  bar widths) is injected into production builds by `gui/vite.config.ts` and verified by `--self-test`.
- Done: `udemy_downloader/gui/splash.py` shows a lightweight native Win32 "Starting..." splash immediately on startup
  and matches the pywebview window's initial background colour to the active light/dark theme.
- Still to confirm on a real PC: `keep_awake()` (`SetThreadExecutionState`) preventing sleep during a long download.

## Phase 3: Wire up and polish

- [ ] Swap the mock bridge for the real one and run a full download of a free course on Windows 10 and on Windows 11.
      _Wired up and packaged (`packaging/youdemall.spec`, returning users auto-advance to Course when their saved
      sign-in passes, `--self-test` verifies the real bridge and React page in CI). Still to do by hand: download a
      real free course on Windows 10 and Windows 11._
- [x] Keyboard: every action reachable with Tab, Enter and Space; visible focus ring; Escape closes dialogs.
      _Verified: dialogs explicitly focus the safe choice on every open and restore focus on close; Escape closes
      dialogs as well as Settings and About._
- [x] Screen readers: labels on every control, progress announced in a polite live region at sensible
      intervals, not every percent.
      _Verified: polite live region speaks every 10 lectures or 30 seconds; `aria-describedby` wired on folder
      Change buttons, H.265 and parallel downloads controls._
- [x] Reduced motion respected; nothing flashes.
      _Verified: `prefers-reduced-motion: reduce` disables transitions and animations, `Skeleton` uses
      `motion-safe:animate-pulse`, and the window background and native splash match dark mode from frame 0._
- [x] Window works from 900×600 up; text can be zoomed to 200% without breaking the layout.
      _Removed fixed `min-w-[900px]`; `TopBar`, `SignIn`, `Course`, `Screen` footers and `Title` wrap or stack to a
      single column cleanly at 450px CSS width (900px at 200% zoom)._
- [ ] Keep the computer awake during downloads, and ask before closing the window mid-download.
      _Implemented (`keep_awake()`, `window.events.closing` + `confirmClose()` dialog tested); real-PC sleep check
      still to confirm._
- [x] Copy self-check: every visible string re-read against the copy rules.
      _Re-read `docs/gui/copy.md` and `docs/gui/errors.md`; `tests/test_gui_copy.py` and `gui/src/test/copy.test.ts`
      enforce all rules._

## Phase 4: Installers and distribution

- [x] A Windows installer (`.exe` or `.msi`) that installs for the current user without needing administrator
      rights, adds a Start menu shortcut and has a normal uninstaller. Built by GitHub Actions on every release
      tag. _Done: `packaging/installer.iss` (Inno Setup 6, `PrivilegesRequired=lowest`, automatic WebView2
      bootstrapper for Windows 10), `packaging/build-installer.ps1`, `.github/workflows/release.yml`, and
      silent install/uninstall verification in `.github/workflows/windows.yml`._
- [ ] Code signing with a Windows code-signing certificate. Without it, Windows SmartScreen shows an "unknown
      publisher" warning that puts off exactly this audience. If you ship unsigned at first, add step-by-step
      screenshots for getting past the warning. _Unsigned for now per Phase 0; step-by-step guide added in
      `docs/gui/smartscreen.md` (Windows 11 screenshots to attach in Phase 5)._
- [x] An "update available" notice that checks GitHub releases (no automatic installs). _Done:
      `udemy_downloader/gui/updates.py`, `Bridge.check_update()`, and `UpdateBanner` in `gui/src/components/TopBar.tsx`._
- [x] Checksums published with each release. _Done: `packaging/build-installer.ps1` and `.github/workflows/release.yml`
      generate and attach `SHA256SUMS.txt`._

## Phase 5: Usability test and release

- [ ] Test with at least 5 non-technical people using the success measure above. Write down where each one
      gets stuck, fix the top problems, and test again. _Facilitator sheet ready in `docs/gui/usability-test.md`._
- [x] A "For non-technical users" section at the top of the README with download links and screenshots. _Done:
      `README.md`._
- [x] A short help page: signing in, choosing quality, what "protected" means, where files go. _Done:
      `docs/gui/help.md`._
- [x] Release notes and a version bump. _Done: bumped to `1.4.0` across `pyproject.toml`, `udemy_downloader/gui/bridge.py`,
      `gui/package.json` and `packaging/`; release notes finalized in `CHANGELOG.md` (ready to tag `v1.4.0`)._

---

## Parallel work at a glance

```
Phase 0:  [Decisions]                                         ← first
             │
Phase 1:  [1A Core embeddable] [1B Design] [1C Packaging spike]   ← all at once
             │
Phase 2:  [2A Bridge] [2B Screens on mock] [2C Settings]      ← all at once
             │
Phase 3:  [Wire up + accessibility]                           ← alone
             │
Phase 4:  [Installers + signing]                              ← can start once 1C is done
             │
Phase 5:  [Usability test + release]
```

## Risks

| Risk | Effect | What to do |
| ---- | ------ | ---------- |
| Chrome's cookie encryption on Windows | Sign-in fails for Chrome users | Recommend Firefox, keep the cookies.txt route, explain it in the sign-in error. |
| Udemy changes its API or Cloudflare rules | The app stops working for everyone at once | The update notice from Phase 4, and clear "Udemy is blocking requests" errors. |
| No code signing | Users are scared off by security warnings | Budget for certificates, or document the warning with screenshots. |
| Bundled tool licences | Legal problems with redistribution | ffmpeg and aria2c are run as separate programs; licence texts, versions and source links in About. |
| H.265 patents | HEVC is covered by patent pools | The same position as other free tools that ship libx265 (e.g. HandBrake); prefer graphics-card encoders, whose makers license HEVC. |
| Trademark | "YouDemall" still echoes "Udemy", so a takedown or rename request is possible | Own icon, no Udemy logo or colours, and a line in About and the README saying the app isn't made by or connected with Udemy. Be ready to rename. |
| Users on macOS or Linux ask for the app | Requests the project can't serve yet | Point them to the command line in the README, and keep "Later: other platforms" below as the path. |
| Windows-only test coverage | Problems on other Windows setups go unnoticed | Windows build and smoke test in CI from Phase 1C onwards; test on both Windows 10 and 11. |

## Design checklist before release

- [ ] One theme at a time, following the system, with no part of the window in the other theme.
- [ ] One accent colour (emerald) used the same way everywhere.
- [ ] One radius rule used everywhere.
- [ ] Every button's text passes WCAG AA against its background, in both themes.
- [ ] Every form field has a label above it, helper text where useful and the error below it.
- [ ] No button label wraps to two lines.
- [ ] One label per intent.
- [ ] Loading, empty, error and offline states exist for every step.
- [ ] Every animation is there to show feedback or a state change, and turns off with reduced motion.
- [ ] Icons are all Phosphor, with accessible names.
- [ ] No em-dashes, no jargon, every error says what to do next.

## Later: other platforms (not planned)

Kept here only so the choice stays cheap to reverse. Nothing below is part of the current plan.

- pywebview, the React frontend and the Phase 1A core changes all work on macOS and Linux, so no app code would
  need rewriting.
- New work would be: packaging (`.dmg` for Apple Silicon and Intel, AppImage for Linux), bundling ffmpeg,
  aria2c and yt-dlp for those systems, an Apple Developer account for notarisation, and testing on each.
- Until then, keep platform-specific code (folder defaults, keeping the computer awake, opening a folder) behind
  one small module, so another platform only needs its own version of that module.
