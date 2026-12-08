# Fix & Improvement Plan

This plan comes from a full review of the codebase (December 2026). Fixes are grouped into **phases**: finish one
phase before starting the next. Inside a phase, the **tracks** (A, B, C…) touch different files or different
functions, so they can be worked on **in parallel** (separate branches or PRs) without merge conflicts.

**How to mark progress:** tick an item's box (`- [x]`) when its fix is merged, and put the commit hash or PR link
after it. When every box in a track is ticked, change its status in the table below to ✅ Done.

## Status overview

| Phase | Track | Area | Files | Status |
| ----- | ----- | ---- | ----- | ------ |
| 1 | A | Docker and security of the build | `Dockerfile`, `docker-compose.yml`, `.dockerignore` | ⬜ Not started |
| 1 | B | Tooling, tests and CI scaffolding | `pyproject.toml`, `.pre-commit-config.yaml`, `.github/workflows/`, `tests/` | ⬜ Not started |
| 1 | C | Documentation fixes | `README.md` | ⬜ Not started |
| 2 | A | Parser crash fixes (`None` guards) | `Udemy.py` (`_extract_*`, `_parse_lecture`, `_get_quiz_with_info`) | ⬜ Not started |
| 2 | B | Run-level robustness | `Udemy.py` (`process_parsed_content`, `process_lecture`, `print_course_info`, `load_keys`) | ⬜ Not started |
| 2 | C | Network layer | `Session.py` | ⬜ Not started |
| 3 | A | Download correctness | `utils.py` (`download_aria`, `log_subprocess_output`), `Udemy.py` download paths | ⬜ Not started |
| 3 | B | File output correctness | `Udemy.py` (articles, assets, captions, external links), `vtt_to_srt.py` | ⬜ Not started |
| 3 | C | Temp files and process state | `Udemy.py` (`handle_segments`, `_extract_m3u8`) | ⬜ Not started |
| 3 | D | Data handling and logging | `Udemy.py` (`init_logger`, `save_keys`, `parse_course_data`, save/load) | ⬜ Not started |
| 4 | — | Restructure `Udemy.py` (sequential) | whole package | ⬜ Not started |
| 5 | — | Tests for every fix and the release | `tests/`, `README.md`, version | ⬜ Not started |

Legend: ⬜ Not started · 🟨 In progress · ✅ Done

---

## Phase 1: Foundations (all tracks in parallel)

These changes are independent of the Python code, so they can all happen at the same time. Phase 1B comes first
so that later phases have a test suite and CI to check against.

### Track 1A: Docker and build security

- [ ] Add a `.dockerignore` that leaves out `cookies.txt`, `keyfile.json`, `.env`, `*.wvd`, `devices/`, `downloads/`,
      `output/`, `logs/`, `saved/`, `temp/`, `.git/` and `__pycache__/`, so secrets and downloads are never copied
      into image layers.
- [ ] Stop Docker from creating a `keyfile.json` **directory** when the file doesn't exist on the host: document
      `cp keyfile.example.json keyfile.json` as a setup step, or mount a `keys/` directory instead of a single file.
- [ ] Quote the variables in the compose `command` (`"$COURSE_URL"`, `"$UDEMY_BEARER"`).
- [ ] Choose the ffmpeg build by architecture (`TARGETARCH`: amd64 / arm64) so the image builds on ARM machines.
- [ ] Run the container as a non-root user.
- [ ] Copy `requirements.txt` and run `pip install` **before** `COPY . /app`, so dependency layers stay cached.

### Track 1B: Tooling, tests and CI scaffolding

- [ ] Add `pytest` as a dev dependency and create `tests/` with a `conftest.py` and a `tests/fixtures/` folder for
      saved (anonymised) API responses.
- [ ] Add first tests for the pure helpers that already work: `parse_chapter_filter`, `vtt_to_srt.convert` and
      `extract_role_play`.
- [ ] Replace isort with `ruff` (lint + format) in `pyproject.toml` and `.pre-commit-config.yaml`; fix the version
      mismatch (pre-commit pins isort 5.11.5, while `pyproject` asks for ^9).
- [ ] Add a GitHub Actions workflow that runs ruff and pytest on Python 3.11–3.13 for every push and PR.
- [ ] Run the formatter once over the package in its **own commit**, so later diffs only show real changes.

> ⚠️ Merge the one-off formatting commit before Phase 2 starts, otherwise every Phase 2 branch will conflict.

### Track 1C: Documentation fixes

- [ ] Fix the example URL `https://www.udemy.com/courses/myawesomecourse`: `courses` (plural) is read as the course
      name. Use `/course/`.
- [ ] Say that Python **3.11+** is needed (the README just says "Python 3").
- [ ] Recommend installing into a virtual environment (some dependencies fail to build against the system
      setuptools on recent Debian/Ubuntu).
- [ ] Fix typos (e.g. "seperate").

---

## Phase 2: Stop crashes (all tracks in parallel)

Goal: one bad lecture or one unexpected API field must never end the whole run. Tracks A and B both edit
`Udemy.py` but **different functions**, so they merge cleanly.

### Track 2A: Parser `None` guards

- [ ] `_parse_lecture`: `asset.get("asset_type").lower() or asset.get("assetType").lower()` raises on `None`, and the
      fallback never runs. Use `(asset.get("asset_type") or asset.get("assetType") or "").lower()`.
- [ ] `_extract_sources`: check `label` and `type` for `None` before calling `.lower()` / `.replace()`; skip sources
      whose height isn't a number (e.g. `"Auto"`).
- [ ] `_extract_supplementary_assets`: guard `entry.get("asset_type").lower()`.
- [ ] `_extract_download`: handle a missing `filename` and an empty `download_urls[url_key]` list (no `[0]` on an
      empty list).
- [ ] `_extract_subtitles`: use `track.get("locale_id")` instead of `track["locale_id"]`.
- [ ] `_extract_m3u8`: move `asset_id_re.search(url).group(...)` inside the `try` and handle no match.
- [ ] `_get_quiz_with_info`: handle a quiz with no assessments (don't read `quiz_json[0]` on an empty list).
- [ ] `parse_course_data`: handle a missing `object_index` / `title` on chapters, and an entry of an unknown class
      appearing before any chapter (`chapters[-1]` on an empty list).

### Track 2B: Run-level robustness

- [ ] `process_parsed_content`: wrap each lecture in `try/except`, log the traceback, add the lecture to
      `summary["failed"]` and continue.
- [ ] `process_lecture`: handle `sources` being `None` (lecture with no asset) instead of calling `sorted(None)`.
- [ ] `process_lecture` (DRM path): sort sources by height explicitly before choosing the best one, instead of
      relying on the order yt-dlp returns.
- [ ] `print_course_info`: handle `total_lectures` being `None` (empty course or failed parse) before `> 100`.
- [ ] `print_course_info`: fix width and height being swapped for non-DRM lectures (`"{}@{}x{}"` is passed
      height, width).
- [ ] `load_keys`: give a clear error if `keyfile.json` is a directory or isn't valid JSON, instead of a traceback.
- [ ] `get_course_info`: exit with a clear message if course info can't be loaded, instead of failing later on the
      missing `self.course_title`.

### Track 2C: Network layer (`Session.py`)

- [ ] `_get`: also retry on HTTP 429 and on timeouts / connection errors; use exponential backoff with jitter and
      respect a `Retry-After` header.
- [ ] `_post`: raise a specific exception type (e.g. `UdemyRequestError`) instead of a bare `Exception`.
- [ ] Remove the `Authorization: Bearer` header from `_set_auth_headers`. `update_auth` removes it straight away
      (headers are case-insensitive), so only `X-Udemy-Authorization` is ever sent. Keep the behaviour, drop the
      confusing code.

---

## Phase 3: Correct results (all tracks in parallel)

Needs Phase 2 merged (same functions are touched). Each track owns separate functions.

### Track 3A: Download correctness

- [ ] **Interrupted downloads look finished:** aria2c writes straight to the final filename, so a killed run leaves
      a partial `.mp4` that the next run skips as "already downloaded". Treat a file that has a matching `.aria2`
      control file as unfinished (or download to a `.part` name and rename when done).
- [ ] `download_aria` / every `subprocess.Popen`: pass `stdout=PIPE, stderr=PIPE` (or `STDOUT`) so
      `log_subprocess_output` actually records ffmpeg / aria2 / yt-dlp output in the log file; read the pipes in a
      way that can't deadlock (one merged stream, or a thread per pipe).
- [ ] Non-DRM HLS download: build the output template with `lecture_path.with_suffix(".%(ext)s")` instead of
      `str(path).replace(".mp4", …)`, which also changes any `.mp4` in a folder name.
- [ ] Downloaded assets: skip files that are already complete, like lectures do.

### Track 3B: File output correctness

- [ ] **Articles are written twice:** the main loop saves the raw HTML, then `--download-assets` overwrites the
      same file with the template. Pick one output (the template) and write it once.
- [ ] Article title: stop removing the number prefix with `lecture_title[4:]`, which breaks with 4-digit numbers
      under `-n`; keep the raw title separately and use it. Escape the title in the template.
- [ ] Sanitize asset filenames from the API (`sanitize_filename`) before passing them to aria2c `-o` and before
      creating `.url` files, so `/` or `..` can't write outside the chapter folder.
- [ ] Open every text file with `encoding="utf8"` (article template, `external-links.txt`, `.url` files).
- [ ] Captions: name them `<video name>.<lang>.srt` so media players load them automatically, and use the same
      name cleaning (`deEmojify`) as the video file.
- [ ] HTML lectures with empty content: log that they were skipped instead of skipping silently.

### Track 3C: Temp files and process state

- [ ] `handle_segments`: stop calling `os.chdir`; pass full paths (`chapter_dir / …`) to yt-dlp (`-P`), ffmpeg and
      the file checks, so an exception can't leave the process in the wrong directory.
- [ ] `handle_segments`: catch exceptions from the track-inspection step (e.g. yt-dlp saved a different file
      extension) and return `False` instead of crashing the run.
- [ ] `handle_segments`: delete the downloaded temporary track files on **every** failure path, not only on
      success; replace the bare `except:` with `except OSError:`.
- [ ] `_extract_m3u8`: write HLS playlists to a per-run temp folder and delete it when the run ends.

### Track 3D: Data handling and logging

- [ ] Log filenames: use `%H` (24-hour) instead of `%I`, so 2 AM and 2 PM runs don't look the same and files sort
      correctly.
- [ ] `save_keys`: write to a temp file and `os.replace` it, so a killed process can't corrupt `keyfile.json`.
- [ ] `parse_course_data`: don't put the bearer token into `parsed_data` at all (it is only removed again in
      `save_parsed_file`).
- [ ] `save_content_file`: remove `media_license_token` values before saving the cache to disk.
- [ ] Rename the confusing keys: `parsed_data["course_title"]` holds the **slug** and `"title"` holds the title.
      Keep reading the old keys when loading so existing saved files still work.
- [ ] Remove the duplicate-chapter check `if chapter_title not in self.parsed_data["chapters"]` (it compares a
      string with a list of dicts, so it is always true) or replace it with a real check on chapter id.
- [ ] Role plays: set the `access_token` cookie for the course's portal domain instead of always `www.udemy.com`,
      so business portals work.

---

## Phase 4: Restructure (sequential, one branch)

This touches the whole package, so **nothing else should be in progress** while it runs. Do it only after
Phases 2–3 are merged and covered by tests.

- [ ] Split the ~2,000-line `Udemy` class into modules, for example:
  - `api.py`: course lookup, curriculum, quizzes, practices (`_get_json`, `_get_all_pages`, URL building)
  - `parser.py`: `_parse_lecture`, `_extract_*`, `parse_course_data`
  - `downloader.py`: lecture / asset / caption downloads, subprocess helpers
  - `writers.py`: HTML templates, quizzes, practices, role plays, external links
  - `config.py`: a dataclass for the command-line options instead of 27 constructor arguments
- [ ] Remove the repetition in `_parse_lecture` (four nearly identical dicts) and stop it modifying its input with
      `lecture.pop("data")`.
- [ ] Remove `UdemyAuth`, which only wraps `Session` and adds nothing.
- [ ] Fix type hints (`quality` is an `int`; `Union[str | None]` → `str | None`).
- [ ] Replace `== None` / `!= None` with `is None` / `is not None`.
- [ ] Move hard-coded paths (`downloads/`, `saved/`, `logs/`, `temp/`) under one base directory option.

---

## Phase 5: Tests and release

Tests can also be written **alongside** each Phase 2–3 track (recommended); this phase makes sure nothing was
missed.

- [ ] Regression tests with saved API responses for every crash fixed in Phase 2 (each `None` case).
- [ ] Tests for the partial-download check, filename sanitizing and caption naming (Phase 3).
- [ ] Test that a failing lecture is reported in the summary and the run continues.
- [ ] CI is green on all supported Python versions.
- [ ] Update `README.md` for any changed behaviour (caption names, Docker setup, new options).
- [ ] Bump the version in `pyproject.toml` and write release notes.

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
