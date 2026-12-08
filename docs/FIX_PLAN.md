# Fix & Improvement Plan

This plan comes from a full review of the codebase (December 2026). Fixes are grouped into **phases**: finish one
phase before starting the next. Inside a phase, the **tracks** (A, B, C…) touch different files or different
functions, so they can be worked on **in parallel** (separate branches or PRs) without merge conflicts.

**How to mark progress:** tick an item's box (`- [x]`) when its fix is merged, and put the commit hash or PR link
after it. When every box in a track is ticked, change its status in the table below to ✅ Done.

## Status overview

| Phase | Track | Area | Files | Status |
| ----- | ----- | ---- | ----- | ------ |
| 1 | A | Docker and security of the build | `Dockerfile`, `docker-compose.yml`, `.dockerignore` | ✅ Done |
| 1 | B | Tooling, tests and CI scaffolding | `pyproject.toml`, `.pre-commit-config.yaml`, `.github/workflows/`, `tests/` | ✅ Done |
| 1 | C | Documentation fixes | `README.md` | ✅ Done |
| 2 | A | Parser crash fixes (`None` guards) | `Udemy.py` (`_extract_*`, `_parse_lecture`, `_get_quiz_with_info`) | ✅ Done |
| 2 | B | Run-level robustness | `Udemy.py` (`process_parsed_content`, `process_lecture`, `print_course_info`, `load_keys`) | ✅ Done |
| 2 | C | Network layer | `Session.py` | ✅ Done |
| 3 | A | Download correctness | `utils.py` (`download_aria`, `log_subprocess_output`), `Udemy.py` download paths | ✅ Done |
| 3 | B | File output correctness | `Udemy.py` (articles, assets, captions, external links), `vtt_to_srt.py` | ✅ Done |
| 3 | C | Temp files and process state | `Udemy.py` (`handle_segments`, `_extract_m3u8`) | ✅ Done |
| 3 | D | Data handling and logging | `Udemy.py` (`init_logger`, `save_keys`, `parse_course_data`, save/load) | ✅ Done |
| 4 | — | Restructure `Udemy.py` (sequential) | whole package | ✅ Done |
| 5 | — | Tests for every fix and the release | `tests/`, `README.md`, `CHANGELOG.md`, version | ✅ Done |

Legend: ⬜ Not started · 🟨 In progress · ✅ Done

---

## Phase 1: Foundations (all tracks in parallel)

These changes are independent of the Python code, so they can all happen at the same time. Phase 1B comes first
so that later phases have a test suite and CI to check against.

### Track 1A: Docker and build security

- [x] Add a `.dockerignore` that leaves out `cookies.txt`, `keyfile.json`, `.env`, `*.wvd`, `devices/`, `downloads/`,
      `output/`, `logs/`, `saved/`, `temp/`, `.git/` and `__pycache__/`, so secrets and downloads are never copied
      into image layers. _A pattern only matches the top of the build context unless it starts with `**/`, so
      `__pycache__` and `*.wvd` are written that way. `.venv/` and the ruff / pytest caches are left out too._
- [x] Stop Docker from creating a `keyfile.json` **directory** when the file doesn't exist on the host: document
      `cp keyfile.example.json keyfile.json` as a setup step, or mount a `keys/` directory instead of a single file.
      _Done with the setup step (README and `docker-compose.yml`). Setting `bind: create_host_path: false` was tried
      and does not stop Docker Desktop from creating the folder._
- [x] Quote the variables in the compose `command` (`"$COURSE_URL"`, `"$UDEMY_BEARER"`). _That exact form is not
      valid YAML, because the quoted value ends the scalar. The command uses the list form
      `["$COURSE_URL", "-b", "$UDEMY_BEARER", …]` instead, which has the intended effect: a value with spaces stays
      one argument._
- [x] Choose the ffmpeg build by architecture (`TARGETARCH`: amd64 / arm64) so the image builds on ARM machines.
      _Other architectures stop the build with a clear message._
- [x] Run the container as a non-root user. _The user has uid / gid 1000, so on Linux the `output` folder and
      `keyfile.json` have to be writable by that user (see the README)._
- [x] Copy `requirements.txt` and run `pip install` **before** `COPY . /app`, so dependency layers stay cached.

### Track 1B: Tooling, tests and CI scaffolding

- [x] Add `pytest` as a dev dependency and create `tests/` with a `conftest.py` and a `tests/fixtures/` folder for
      saved (anonymised) API responses.
- [x] Add first tests for the pure helpers that already work: `parse_chapter_filter`, `vtt_to_srt.convert` and
      `extract_role_play`. _The role play fixture is hand-made, not a capture of a real page; see
      `tests/fixtures/README.md`._
- [x] Replace isort with `ruff` (lint + format) in `pyproject.toml` and `.pre-commit-config.yaml`; fix the version
      mismatch (pre-commit pins isort 5.11.5, while `pyproject` asks for ^9). _The rule set is pinned explicitly
      (`E4`, `E7`, `E9`, `F`, `I`). `E711`, `E712` and `E722` are ignored for `Udemy.py` until Tracks 3C and 4 fix
      the code they flag._
- [x] Add a GitHub Actions workflow that runs ruff and pytest on Python 3.11–3.13 for every push and PR.
      _`.github/workflows/ci.yml`; it installs from `poetry.lock` with Poetry._
- [x] Run the formatter once over the package in its **own commit**, so later diffs only show real changes.
      _Formatting and import sorting change no behaviour: apart from the order of imports, every file parses to the
      same syntax tree as before._

> ⚠️ Merge the one-off formatting commit before Phase 2 starts, otherwise every Phase 2 branch will conflict.

### Track 1C: Documentation fixes

- [x] Fix the example URL `https://www.udemy.com/courses/myawesomecourse`: `courses` (plural) is read as the course
      name. Use `/course/`.
- [x] Say that Python **3.11+** is needed (the README just says "Python 3").
- [x] Recommend installing into a virtual environment (some dependencies fail to build against the system
      setuptools on recent Debian/Ubuntu). _Added an Installation section; the README had no install steps at all._
- [x] Fix typos (e.g. "seperate"). _Also corrected two things that were wrong rather than misspelt: the
      `--use-h265 --h265-crf 20` example had a single dash and only printed the help, and the link to
      "Udemy Subscription Plans" pointed to a section that doesn't exist (it now links to "Cookies")._

---

## Phase 2: Stop crashes (all tracks in parallel)

Goal: one bad lecture or one unexpected API field must never end the whole run. Tracks A and B both edit
`Udemy.py` but **different functions**, so they merge cleanly.

### Track 2A: Parser `None` guards

- [x] `_parse_lecture`: `asset.get("asset_type").lower() or asset.get("assetType").lower()` raises on `None`, and the
      fallback never runs. Use `(asset.get("asset_type") or asset.get("assetType") or "").lower()`.
- [x] `_extract_sources`: check `label` and `type` for `None` before calling `.lower()` / `.replace()`; skip sources
      whose height isn't a number (e.g. `"Auto"`). _Phase 5 found that this also dropped every HLS playlist, whose
      label is `"Auto"`: the HLS check comes first now (see Phase 5)._
- [x] `_extract_supplementary_assets`: guard `entry.get("asset_type").lower()`.
- [x] `_extract_download`: handle a missing `filename` and an empty `download_urls[url_key]` list (no `[0]` on an
      empty list).
- [x] `_extract_subtitles`: use `track.get("locale_id")` instead of `track["locale_id"]`.
- [x] `_extract_m3u8`: move `asset_id_re.search(url).group(...)` inside the `try` and handle no match.
- [x] `_get_quiz_with_info`: handle a quiz with no assessments (don't read `quiz_json[0]` on an empty list).
- [x] `parse_course_data`: handle a missing `object_index` / `title` on chapters, and an entry of an unknown class
      appearing before any chapter (`chapters[-1]` on an empty list).

_Notes: sources whose label isn't a number (including a missing one) are skipped because they can't be ranked by height; assets with no download url and caption tracks with no language are skipped too; a quiz with no questions is reported as failed._

### Track 2B: Run-level robustness

- [x] `process_parsed_content`: wrap each lecture in `try/except`, log the traceback, add the lecture to
      `summary["failed"]` and continue.
- [x] `process_lecture`: handle `sources` being `None` (lecture with no asset) instead of calling `sorted(None)`.
- [x] `process_lecture` (DRM path): sort sources by height explicitly before choosing the best one, instead of
      relying on the order yt-dlp returns.
- [x] `print_course_info`: handle `total_lectures` being `None` (empty course or failed parse) before `> 100`.
- [x] `print_course_info`: fix width and height being swapped for non-DRM lectures (`"{}@{}x{}"` is passed
      height, width).
- [x] `load_keys`: give a clear error if `keyfile.json` is a directory or isn't valid JSON, instead of a traceback.
- [x] `get_course_info`: exit with a clear message if course info can't be loaded, instead of failing later on the
      missing `self.course_title`.

_Notes: the per-lecture part of `process_parsed_content` moved into a new method, `_process_lecture_entry`, so that one `try/except` can cover it; a broken keyfile or missing course info exits with code 1._

### Track 2C: Network layer (`Session.py`)

- [x] `_get`: also retry on HTTP 429 and on timeouts / connection errors; use exponential backoff with jitter and
      respect a `Retry-After` header.
- [x] `_post`: raise a specific exception type (e.g. `UdemyRequestError`) instead of a bare `Exception`.
- [x] Remove the `Authorization: Bearer` header from `_set_auth_headers`. `update_auth` removes it straight away
      (headers are case-insensitive), so only `X-Udemy-Authorization` is ever sent. Keep the behaviour, drop the
      confusing code.

_Notes: timeouts and connection errors are retried up to 10 times and then raised; 429 / 502 / 503 responses are retried and the last response is returned; a `Retry-After` longer than 120 s is capped._

---

## Phase 3: Correct results (all tracks in parallel)

Needs Phase 2 merged (same functions are touched). Each track owns separate functions.

### Track 3A: Download correctness

- [x] **Interrupted downloads look finished:** aria2c writes straight to the final filename, so a killed run leaves
      a partial `.mp4` that the next run skips as "already downloaded". Treat a file that has a matching `.aria2`
      control file as unfinished (or download to a `.part` name and rename when done).
- [x] `download_aria` / every `subprocess.Popen`: pass `stdout=PIPE, stderr=PIPE` (or `STDOUT`) so
      `log_subprocess_output` actually records ffmpeg / aria2 / yt-dlp output in the log file; read the pipes in a
      way that can't deadlock (one merged stream, or a thread per pipe). _Phase 5 found that the output still
      didn't reach the log file: `utils.py` logged to a separate logger. Fixed (see Phase 5)._
- [x] Non-DRM HLS download: build the output template with `lecture_path.with_suffix(".%(ext)s")` instead of
      `str(path).replace(".mp4", …)`, which also changes any `.mp4` in a folder name.
- [x] Downloaded assets: skip files that are already complete, like lectures do.

### Track 3B: File output correctness

- [x] **Articles are written twice:** the main loop saves the raw HTML, then `--download-assets` overwrites the
      same file with the template. Pick one output (the template) and write it once.
- [x] Article title: stop removing the number prefix with `lecture_title[4:]`, which breaks with 4-digit numbers
      under `-n`; keep the raw title separately and use it. Escape the title in the template.
- [x] Sanitize asset filenames from the API (`sanitize_filename`) before passing them to aria2c `-o` and before
      creating `.url` files, so `/` or `..` can't write outside the chapter folder.
- [x] Open every text file with `encoding="utf8"` (article template, `external-links.txt`, `.url` files).
- [x] Captions: name them `<video name>.<lang>.srt` so media players load them automatically, and use the same
      name cleaning (`deEmojify`) as the video file.
- [x] HTML lectures with empty content: log that they were skipped instead of skipping silently.

### Track 3C: Temp files and process state

- [x] `handle_segments`: stop calling `os.chdir`; pass full paths (`chapter_dir / …`) to yt-dlp (`-P`), ffmpeg and
      the file checks, so an exception can't leave the process in the wrong directory.
- [x] `handle_segments`: catch exceptions from the track-inspection step (e.g. yt-dlp saved a different file
      extension) and return `False` instead of crashing the run.
- [x] `handle_segments`: delete the downloaded temporary track files on **every** failure path, not only on
      success; replace the bare `except:` with `except OSError:` (then drop `E722` from the per-file ignores in
      `pyproject.toml`).
- [x] `_extract_m3u8`: write HLS playlists to a per-run temp folder and delete it when the run ends.

### Track 3D: Data handling and logging

- [x] Log filenames: use `%H` (24-hour) instead of `%I`, so 2 AM and 2 PM runs don't look the same and files sort
      correctly.
- [x] `save_keys`: write to a temp file and `os.replace` it, so a killed process can't corrupt `keyfile.json`.
- [x] `parse_course_data`: don't put the bearer token into `parsed_data` at all (it is only removed again in
      `save_parsed_file`).
- [x] `save_content_file`: remove `media_license_token` values before saving the cache to disk.
- [x] Rename the confusing keys: `parsed_data["course_title"]` holds the **slug** and `"title"` holds the title.
      Keep reading the old keys when loading so existing saved files still work.
- [x] Remove the duplicate-chapter check `if chapter_title not in self.parsed_data["chapters"]` (it compares a
      string with a list of dicts, so it is always true) or replace it with a real check on chapter id.
- [x] Role plays: set the `access_token` cookie for the course's portal domain instead of always `www.udemy.com`,
      so business portals work.

---

## Phase 4: Restructure (sequential, one branch)

This touches the whole package, so **nothing else should be in progress** while it runs. Do it only after
Phases 2–3 are merged and covered by tests.

- [x] Split the ~2,000-line `Udemy` class into modules, for example:
  - `api.py`: course lookup, curriculum, quizzes, practices (`_get_json`, `_get_all_pages`, URL building)
  - `parser.py`: `_parse_lecture`, `_extract_*`, `parse_course_data`
  - `downloader.py`: lecture / asset / caption downloads, subprocess helpers
  - `writers.py`: HTML templates, quizzes, practices, role plays, external links
  - `config.py`: a dataclass for the command-line options instead of 27 constructor arguments
- [x] Remove the repetition in `_parse_lecture` (four nearly identical dicts) and stop it modifying its input with
      `lecture.pop("data")`.
- [x] Remove `UdemyAuth`, which only wraps `Session` and adds nothing.
- [x] Fix type hints (`quality` is an `int`; `Union[str | None]` → `str | None`).
- [x] Replace `== None` / `!= None` with `is None` / `is not None` (then drop `E711` / `E712` from the per-file
      ignores in `pyproject.toml`).
- [x] Move hard-coded paths (`downloads/`, `saved/`, `logs/`, `temp/`) under one base directory option.

---

## Phase 5: Tests and release

Tests can also be written **alongside** each Phase 2–3 track (recommended); this phase makes sure nothing was
missed.

- [x] Regression tests with saved API responses for every crash fixed in Phase 2 (each `None` case).
      _`tests/fixtures/` holds a small course in the shape of the api's responses; each test copies it and blanks
      the one field it is about. The responses are **hand-made**, not captured from Udemy (see
      `tests/fixtures/README.md`)._
- [x] Tests for the partial-download check, filename sanitizing and caption naming (Phase 3).
      _The partial-download check is also run against the real `aria2c` where it is installed (tests marked
      `real_tools`): a connection that drops leaves a `.part` file and its control file, and the next run
      continues from there._
- [x] Test that a failing lecture is reported in the summary and the run continues.
      _`tests/test_run.py`: for a download that fails, an unexpected exception inside a lecture, a quiz, a caption
      and an asset._
- [x] CI is green on all supported Python versions. _[#2](https://github.com/hossanatito/udemy-downloader/pull/2)_
      _Green on GitHub: the linter and the suite on Python 3.11, 3.12 and 3.13 (Linux). The runner image ships
      `aria2c` but not `ffmpeg`, so the one test that needs `ffmpeg` was skipped there; the workflow installs it
      from here on. Locally the suite also passes on Python 3.14._
- [x] Update `README.md` for any changed behaviour (caption names, Docker setup, new options).
- [x] Bump the version in `pyproject.toml` and write release notes. _`1.3.0`; the notes are in `CHANGELOG.md`._

_The suite has 384 tests (it had 25). Two guards keep it offline and quick: a request that leaves the process, or
a start of `aria2c`, `ffmpeg` or `yt-dlp` by a test that isn't marked `real_tools`, fails that test._

_The tests turned up three defects, which are fixed:_

- _Track 3A wasn't finished: `utils.py` logged to a logger of its own (`udemy_downloader.utils`), separate from
  the application's (`udemy-downloader`), so the tools' output still never reached the log file. It now logs to
  a child of the application logger._
- _Track 2A overreached: the new guard for heights that aren't numbers ran **before** the HLS check, so every HLS
  playlist was dropped (its label is "Auto"), which made `--skip-hls` effectively always on. The HLS check comes
  first now._
- _Older than this plan: `handle_segments` never removed a local `file://` manifest on Windows, because `url[7:]`
  gives `/C:/…` there. It uses `url2pathname` now._

---

## Parallel work at a glance

```
Phase 1:  [1A Docker] [1B Tooling/CI] [1C README]          ← all at once
             │
Phase 2:  [2A Parser guards] [2B Run robustness] [2C Session.py]   ← all at once
             │
Phase 3:  [3A Downloads] [3B File output] [3C Temp/state] [3D Data/logging]   ← all at once
             │
Phase 4:  [Restructure Udemy.py]                            ← alone
             │
Phase 5:  [Tests + release]                                 ← can overlap with 2–3
```
