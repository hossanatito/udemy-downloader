# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## 1.7.0 - 2026-12-12

### Added

-   **Library sections**: with "All" selected, saved courses are grouped under In progress, Not started and Completed,
    each with a count; empty sections are hidden. "Continue watching" now picks the most recently watched course that
    isn't finished.
-   **Sign out** on the Courses dashboard: after a confirmation, the app forgets the saved sign in (the session and its
    cookies in memory, its own `cookies.txt` copy, and the browser or cookies file remembered in settings) and returns
    to Sign in. Your browser and your saved courses are not touched. Refused while a download runs or waits.
-   **Check for updates** on the About screen, with the result shown in place (up to date, a new version with
    **Install update** and **Release notes**, or a failed check).
-   **Welcome screen on the first run**, before Sign in: checks Python, FFmpeg, aria2, yt-dlp, a supported browser,
    the connection to Udemy and free disk space, with a download link for every item and **Check again**.

### Fixed

-   The Library listed each chapter folder of a downloaded course as a course of its own (for example "Scripting in
    Postman" next to "Mastering Postman"). Folders inside a tracked course, numbered "01 - ..." chapter folders, and
    an added folder that is itself one course are now always read as one course with its chapters.
-   "1 lectures" now reads "1 lecture" on Library cards and the Courses list.
-   The Library player's controls were cut off: the video stage shrank inside its scrolling column and clipped the
    bottom of the video, where the built-in controls sit. The player now has its own control bar that is always shown
    below the picture (play and pause, 10 second skips, time, seek bar, volume, captions, mini player, full screen),
    and full screen keeps the controls on screen.

### Changed

-   Softer visual design: hairline translucent dividers and outlines instead of solid grey borders, filled quiet
    secondary buttons, a ghost button style, no emerald glow behind the workspace, sentence-case section headings in
    the Library, and a single toolbar row for Library search, filters and sort.

## 1.6.1 - 2026-12-11

### Fixed

-   Automatically clear WebView2's HTTP and code caches (`Cache`, `Code Cache`, `GPUCache`, `Service Worker`) on startup
    whenever the app version changes, preventing in-place upgrades from displaying a stale cached UI from an earlier
    version while preserving user settings and local storage.
-   Added `[InstallDelete]` for `_internal\ui` in the Windows Inno Setup installer so old hashed frontend bundles from
    previous versions are removed cleanly during in-place upgrades.

## 1.6.0 - 2026-12-09

### Added

-   **In-app "My courses" enrolled browser & Batch add**: browse all enrolled, Personal Plan, collection, and archived
    Udemy courses directly inside the app with search and multi-select (**Add selected** / **Download selected**),
    plus a **Batch add** dialog for pasting multiple course links at once.
-   **Udemy Business organization portal support**: optional portal subdomain field (`www` or `<company>.udemy.com`)
    in Sign in and Settings.
-   **Offline Learning Studio (Player & Library upgrade)**:
    -   Indexes and opens downloaded HTML articles, quizzes, coding assignments, role plays, and chapter downloadable
        resources (PDFs, ZIPs, source files) right inside the Library and Player.
    -   **Interactive Transcripts** tab with live active-line highlighting, search, and click-to-seek, plus
        **Cross-Library Transcript Search** from the Library screen that jumps straight to the matching lecture and
        second.
    -   **Timestamped Study Notes** (`notes.json`) with hotkey `B`, clickable timestamps, and 1-click **Export notes**
        to Markdown.
    -   **Autoplay next lecture** with a 5-second **Up next** overlay, persisted playback speed, **A-B Loop**,
        **Mini player (PiP)**, **Theatre mode**, and **External player** fallback for H.265/codec errors.
    -   Library status filters (`All` / `In progress` / `Not started` / `Completed`), sort controls, total disk usage,
        extra library folders, and safe **Delete files** storage cleanup.
-   **Pro Download Engine & Native Craft**:
    -   **Speed limit** control (`Unlimited`, `1M`–`20M`) wired to `aria2c` and `yt-dlp`, **All available** captions
        option (plus comma-separated multi-language support), queue reordering (`Move up` / `Move down`), and **Stop
        all** queue cancellation.
    -   **Pre-download size estimator & Disk safety guard**: estimates download size from lecture durations, quality,
        and H.265 next to available drive space, and auto-pauses if free space drops below the 500 MB safety floor.
    -   **Course Update Sync ("Check updates")**: checks saved courses for newly added remote lectures and downloads
        only the new ones in one click.
    -   **When queue finishes & Native Notifications**: configurable post-download action (`Show notification`,
        `Do nothing`, `Sleep computer`, or `Shut down computer` with a 60-second cancelable countdown).
    -   **Command Palette (`Ctrl+K`) & Keyboard Shortcuts (`?`)**: fast keyboard navigation and cheat-sheet modal.
    -   **In-app Updater, Windows Taskbar Progress & Portable Backup**: 1-click SHA-256 verified Windows installer
        updates in the update banner, `ITaskbarList3` taskbar progress, and **Export backup** (`.zip`).

### Fixed

-   Fixed `Bridge._close()` so closing the window clears pending queued courses instead of launching the next queued
    course mid-shutdown.
-   Fixed `clear_history()` silently removing `ready` courses (and added a confirmation dialog before clearing finished
    history).
-   Fixed parallel-lecture thread-safety bugs in `Udemy._download_practice_asset()` (per-lecture failure attribution)
    and `MediaDownloader.h265_encoder` (locking lazy GPU encoder probing).
-   Fixed missing or stale course cover images and titles on the Download and Done screens for 1-click and queued runs.
-   Fixed ETA drifting when paused by excluding paused duration, added aggregate live speed across parallel workers,
    and auto-refreshed the Library whenever a download finishes.

## 1.5.0 - 2026-12-09

### Added

-   **Tabbed workspace layout**: left navigation sidebar (`Courses`, `Library`, `Settings`, `Activity log`, and
    `About`) with a framed elevated canvas, subtle dark-mode ambient glow, and a live background-download pill so
    you can freely browse the app while downloads run.
-   **Persistent Courses Dashboard & multi-course queue**: looked-up courses are saved immediately as `Ready` in
    `courses.json` with a 4-stat summary strip (`Courses`, `Downloading`, `Finished`, `Lectures saved`), search,
    status filters, sort controls, 1-click **Download**, **Chapters** customization, **Download all**, and
    automatic queueing when adding courses while another is downloading.
-   **Individual lecture selection & collapsible chapter accordion**: expand any chapter in the course preview to
    inspect individual lectures, see `Protected` badges, and check/uncheck specific lectures.
-   **Parallel lecture downloads**: download 1 to 4 lectures simultaneously (default 2, configurable in Settings and
    More options) with per-lecture progress tracking and thread-safe pause/cancel across all active workers.
-   **Offline Library & built-in video player**: scans saved courses, shows a **Continue watching** hero card and
    course grid with watch progress (`watch_progress.json`), and plays videos offline via a token-gated localhost
    HTTP `Range` media server with on-the-fly `.srt` → WebVTT captions, speed pills (`0.75x`–`2x`), chapter
    playlist sidebar, and keyboard shortcuts.
-   **Expanded 2-column Settings**: manage Sign in (browser or `cookies.txt` + Test sign in), Saving options
    (including `Keep original VTT`, continuous numbering, and `Use course ID` folders), Video & speed (quality,
    parallel lectures, concurrent fragments, H.265 encoder/CRF/preset), and Appearance.
-   **Live Activity log tab**: real-time log viewer with `All` / `Warnings` / `Errors` filters, search, 1-click
    **Copy logs**, **Clear**, and **Open log folder**, plus inline background retry/warning notices during
    downloads.

### Fixed

-   Fixed downloads stalling at 100% after HLS video completion by removing `--disable-ipv6` and adding
    `--connect-timeout=20`, `--timeout=30`, and `--max-tries=2` to `aria2c` caption and asset downloads.
-   Added graceful thumbnail fallback icons on Dashboard and Library cards when a cover image is unavailable.

## 1.4.3 - 2026-12-09

### Fixed

-   Fixed Firefox sign-in detection when Firefox is open or on Firefox 142+: cookies are now read with
    `cookies.sqlite-wal`/`-shm` sidecars, schema v16 millisecond expiry timestamps are normalized, and all
    profiles (including Microsoft Store Firefox on Windows and XDG `~/.config/mozilla/firefox` on Linux) are
    checked to find the signed-in profile.
-   Fixed HLS lectures hanging indefinitely at `0 bytes saved`: dropped `--force-ipv4`, added `--ignore-config`,
    `--socket-timeout 30`, `--retries 3`, `--fragment-retries 3`, and `--abort-on-unavailable-fragments`, and
    passed `stdin=DEVNULL` to child tools.
-   Surfaced subprocess warnings/retries in the GUI log in real time and logged the last tool output lines on
    cancellation so download failures are never silent.
-   Prevented repeated Enter presses on the Course screen from triggering concurrent duplicate course loads.

## 1.4.2 - 2026-12-09

### Fixed

-   Fixed portable Windows `.zip` startup failure (`Failed to resolve Python.Runtime.Loader.Initialize from ...Python.Runtime.dll`)
    caused by Windows Mark of the Web (`Zone.Identifier`) on extracted DLLs: the bundle now ships
    `YouDemall Offline.exe.config` with `<loadFromRemoteSources enabled="true" />` and clears `:Zone.Identifier`
    from bundled binaries at startup before `pywebview` initializes `pythonnet`.

## 1.4.1 - 2026-12-09

### Added

-   Bespoke geometric app logo (`gui/public/icon.svg`, `docs/gui/icon/icon.ico`, `docs/gui/icon/icon-256.png`)
    integrated into the desktop app header, startup frame, and About screen.
-   Course cover image fetching via Udemy's API (`image_480x270` / `image_240x135`), delivered through the Python
    bridge as a `data:` URI (preserving the strict WebView CSP) and displayed on the Course, Download, and Done
    screens.

### Changed

-   Redesigned desktop app UI with elevated surface cards, a connected step indicator, tactile button and row
    micro-interactions, `tabular-nums` alignment, and fresh light/dark screenshots.
-   Cleaned and reorganized `README.md`, removing carried-over upstream fork text and adding theme-aware app
    screenshots.

## 1.4.0 - 2026-12-09

First release of **YouDemall Offline**, the Windows 10 and 11 (64-bit) desktop app for non-technical users, packaged
as a single per-user installer with FFmpeg (GPL + libx265), aria2c and yt-dlp bundled, alongside core embeddability
and CLI improvements.

### Added

-   User documentation for the desktop app: a "For non-technical users" section with screenshots at the top of
    `README.md`, a plain-language help page (`docs/gui/help.md`), a Windows SmartScreen guide
    (`docs/gui/smartscreen.md`), and a 5-user usability test sheet (`docs/gui/usability-test.md`).

-   `--h265-encoder` picks the H.265 encoder: `libx265` (the default), `nvenc` (NVIDIA), `qsv` (Intel), `amf`
    (AMD), or `auto`, which tries the graphics card encoders once with a tiny test encode and uses the first that
    works, falling back to libx265.
-   For the planned desktop app: a run reports its progress as events (`udemy_downloader/events.py`: a lecture
    started or finished and how, each file's percentage, speed and time left, the end of the run), can be stopped
    or paused from another thread (`udemy_downloader/control.py`), can skip DRM protected lectures as "skipped
    (protected)" instead of failing them, can check a sign in and return the account's name, and can use copies of
    ffmpeg, aria2c and yt-dlp that aren't on `PATH`.
-   The desktop app's design (`docs/gui/`): the copy document, the error catalogue, design tokens for light and dark
    mode with a WCAG AA contrast check, wireframes of each step and the app icon. `tests/test_gui_copy.py` and
    `tests/test_gui_design.py` keep the copy rules and the contrast check from drifting.
-   A Windows packaging spike for the desktop app (`packaging/`): pinned, hash-checked Windows builds of FFmpeg
    (GPL, with libx265), aria2c and yt-dlp, and a PyInstaller build with a self-test. A new Windows workflow runs
    the test suite on Windows with those tools, and builds and checks the package on Windows Server 2022 and 2025.
-   The desktop app's Python side (`udemy_downloader/gui/`): the bridge the window's page calls (sign in, load a
    course, download with progress, pause, resume, cancel, retry what failed, offline handling, About, "Copy
    details"), plain-words errors from the error catalogue, remembered settings in the user's app-data folders, the
    browsers found on the computer, and the pywebview window (`python -m udemy_downloader.gui`). The contract is in
    `docs/gui/bridge.md`.
-   The desktop app's page (`gui/`): React, Vite and Tailwind, with the Sign in, Course, Download and Done steps,
    Settings and About, light and dark themes, and every text read from `docs/gui/copy.md` and `errors.md`. A mock
    bridge lets the screens run in a browser without Python. CI runs its tests and build in a new `frontend` job.
-   Phase 3 packaging and polish for the desktop app: `packaging/youdemall.spec` bundles the real app (`gui/dist`,
    bundled tools and HTML templates) and the Windows workflow builds and self-tests it; a lightweight native Win32
    startup splash and theme-matched window background avoid a blank or white flash in dark mode; production builds
    ship with a strict Content-Security-Policy; returning users start straight on the Course step if their saved
    sign-in still passes; layouts adapt cleanly at 200% zoom, dialogs always focus the safe choice and restore focus
    on close, and Escape closes Settings and About.
-   Phase 4 installer and distribution for the desktop app: per-user Windows installer (`packaging/installer.iss` and
    `packaging/build-installer.ps1`, Inno Setup 6, no admin rights, Start menu shortcut, uninstaller, and automatic
    WebView2 Runtime bootstrapper), GitHub Actions release workflow (`.github/workflows/release.yml`) publishing the
    `.exe` installer, portable `.zip` and `SHA256SUMS.txt` on `v*` tags, an "update available" banner checking GitHub
    Releases (`udemy_downloader/gui/updates.py` and `UpdateBanner`), and a SmartScreen guide (`docs/gui/smartscreen.md`).

### Changed

-   When the sign in can't be read from the browser (for example Chrome has its cookie database locked) or the
    cookies file is missing or isn't a cookies.txt file, the run stops with a message naming the browser and what
    to try instead of a Python traceback (`CookiesUnreadable`, a kind of `NotSignedIn`).
-   ffmpeg, aria2c, yt-dlp and the other tools are started without a console window on Windows, so the planned
    desktop app doesn't flash one for each lecture. The command line is unaffected.
-   Errors that stop a run are now raised as typed exceptions (`udemy_downloader/errors.py`) instead of ending the
    program from deep inside the code. The command line logs the same messages and exits with the same codes as
    before; other programs (such as the planned desktop app) can catch them.
-   The "this course has a lot of lectures" question for `--info` is asked through a `confirm` function that can be
    passed to `Udemy`. The command line still asks in the terminal.
-   Lectures that are HLS streams are downloaded by yt-dlp's own downloader instead of through aria2c, so their
    progress is known while they download. yt-dlp still fetches `--concurrent-downloads` fragments at a time.
-   aria2c no longer prints its progress readout into the debug log: it only reached the log once the file was
    complete. The progress is read from aria2c's control file instead.

### Fixed

-   A curriculum item without a `_class` no longer stops the run while the chapters and lectures are counted.
-   A quiz question without a `_class` no longer stops the quiz from being saved.
-   A DRM lecture's media sources that aren't objects are skipped instead of crashing the parser.
-   The Docker image no longer includes the tests, docs and GitHub settings.

## 1.3.0 - 2026-12-08

A pass over the whole program: it no longer stops on a lecture it can't make sense of, an interrupted download
can't pass for a finished one any more, and it has a test suite and continuous integration.

### Added

-   `--base-dir` keeps everything the program stores in one folder: the downloads, the course cache, the log
    files, device files, `keyfile.json` and `cookies.txt`. Without it they lie next to where the program is run
    from, as before.
-   The Docker image builds on ARM64 machines.
-   A test suite that runs without a Udemy account or network access, and a GitHub Actions workflow that runs it
    with the linter on Python 3.11 to 3.13.

### Changed

-   Caption files are saved next to the video as `<video name>.<language>.srt` (for example
    `001 Welcome.en.srt`) instead of `001 Welcome_en.srt`, so media players load them by themselves.
-   Articles are written once, from the template, under the article's own title. The main loop used to save the
    raw HTML first and `--download-assets` then wrote over it with a copy whose title had lost its first four
    characters.
-   The files in `saved/` no longer contain `media_license_token` values or the bearer token. Files written by
    earlier versions still load.
-   Log file names use a 24-hour clock: a run at 2 AM and one at 2 PM no longer get the same name.
-   The Docker container runs as an unprivileged user (uid and gid 1000) instead of root, and a `.dockerignore`
    keeps keys, cookies and downloads out of the image. See the upgrade notes.

### Fixed

Lectures and courses that used to end the run:

-   A lecture whose entry is missing a field: the type of its asset, the label or type of a source, the language
    of a caption, the type or title of a supplementary asset, the name of a file, the asset itself.
-   A quiz without questions, a chapter without an index or a title, and a curriculum that starts without a
    chapter or contains an item of a kind the program doesn't handle.
-   `--info` on a course without lectures, and a lecture without any source to download.

What a run left behind or got wrong:

-   **Interrupted downloads looked finished.** aria2c wrote straight to the final name, so a run that was cut off
    left a partial `.mp4` that the next run skipped. Downloads now go to a `.part` file and only get their final
    name once they are complete; the next run continues where the last one stopped.
-   The output of aria2c, ffmpeg and yt-dlp never reached the log file. It is logged now, and when one of them
    fails, the last lines of its output are logged as an error.
-   One lecture that raises an unexpected error is reported with its traceback and the run goes on.
-   Assets that are already downloaded are skipped, like lectures.
-   An HLS lecture in a folder whose name contains `.mp4` was saved under a wrong name.
-   A file name from Udemy that contains `/` or `..` could be written outside the chapter folder.
-   Text files (article pages, `.url` shortcuts, `external-links.txt`) are written as UTF-8 on every system.
-   A lecture without HTML content, or an article without content, is reported instead of being passed over
    silently.
-   A DRM lecture with several streams of the same quality takes the largest one, not the last one yt-dlp lists.

State and files:

-   The temporary tracks of a DRM lecture are deleted after every failure, not only after a success, and the
    program no longer changes its working directory to find them.
-   HLS playlists are written to a folder for the current run, which is deleted afterwards. With `--save-to-file`
    they are kept for the next `--load-from-file`.
-   `keyfile.json` is written through a temporary file, so that a killed run can't leave it half written.
-   A chapter that Udemy lists twice is downloaded once.
-   Role plays work on business portals: the session cookie is set for the course's portal, not always for
    `www.udemy.com`.
-   A local DASH manifest (`file://` address) is removed after use on Windows too.

Messages:

-   A `keyfile.json` that is a folder (as Docker creates when the file is missing), that isn't valid JSON or that
    holds no object stops the program with a message instead of a traceback.
-   The same when the course information can't be loaded, with a hint about the URL and the enrolment.
-   Timeouts, connection errors and the HTTP statuses 429, 502 and 503 are retried with growing waits, and a
    `Retry-After` header is honoured, instead of ending the run at the first failure.
-   `--info` shows width and height the right way round for lectures without DRM.

### For developers

-   The 2,000-line `Udemy` class is split into `api.py` (requests), `parser.py` (curriculum), `downloader.py`
    (videos, captions, DRM), `writers.py` (HTML pages) and `config.py` (options and folders). `UdemyAuth` is gone.
-   **`Udemy` is now created with one `DownloadConfig`** instead of 27 keyword arguments. Scripts that import the
    package have to change: `Udemy(DownloadConfig(course_url=..., bearer_token=..., ...))`.
-   The folders the program uses are derived from one base directory (`AppPaths`).
-   isort is replaced by ruff, which also formats; the rule set is pinned in `pyproject.toml`.

### Upgrade notes

-   **Docker on Linux:** the container runs as uid 1000. Create the output folder first (`mkdir -p output`) and
    make sure that user can write to it; a folder Docker creates as root is refused. `keyfile.json` has to exist
    before `docker compose up`, otherwise Docker creates a folder of that name.
-   Captions downloaded by earlier versions keep their old names and stay where they are; the next run downloads
    them again under the new name.
-   Without `--base-dir` nothing moves: `downloads/`, `saved/`, `logs/`, `devices/`, `keyfile.json` and
    `cookies.txt` stay where they were.
