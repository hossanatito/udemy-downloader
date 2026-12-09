<p align="center">
  <img src="docs/gui/icon/icon-256.png" alt="YouDemall Offline logo" width="84" height="84" />
</p>

<h1 align="center">YouDemall Offline</h1>

<p align="center">
  Save your enrolled Udemy courses for offline viewing — via a Windows desktop app or cross-platform CLI.
</p>

<p align="center">
  <a href="https://github.com/hossanatito/udemy-downloader/releases/latest">
    <img src="https://img.shields.io/github/v/release/hossanatito/udemy-downloader?style=flat-square&color=047857" alt="Latest release" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/github/license/hossanatito/udemy-downloader?style=flat-square" alt="MIT License" />
  </a>
</p>

---

## Desktop App (Windows)

Save Udemy courses you are enrolled in to watch offline without touching a terminal. **YouDemall Offline** is a self-contained Windows 10/11 (64-bit) installer with `ffmpeg`, `aria2c`, and `yt-dlp` bundled inside.

- **Download:** Get `YouDemall-Offline-*-win64-setup.exe` from the [Latest Release](https://github.com/hossanatito/udemy-downloader/releases/latest) (per-user install, no administrator rights required).
- **Windows SmartScreen:** The installer is currently unsigned. If Windows prompts you, choose **More info → Run anyway** ([step-by-step guide](docs/gui/smartscreen.md)).
- **User Guide:** See the [help page](docs/gui/help.md) for signing in, video quality, protected lectures, and where courses are saved.
- **Scope:** Downloads unprotected lecture videos, captions, course files, articles, quizzes, and exercises. Copy-protected (DRM) lectures are skipped automatically. For macOS, Linux, or DRM-encrypted courses (with your own keys), use the [CLI](#command-line-usage) below.

| 1. Sign in | 2. Course & chapters |
| :---: | :---: |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/gui/screens/1-sign-in-dark.png"><img alt="Sign in screen" src="docs/gui/screens/1-sign-in-light.png"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/gui/screens/2-course-dark.png"><img alt="Course and chapters screen" src="docs/gui/screens/2-course-light.png"></picture> |
| **3. Downloading** | **4. Done** |
| <picture><source media="(prefers-color-scheme: dark)" srcset="docs/gui/screens/3-download-dark.png"><img alt="Download progress screen" src="docs/gui/screens/3-download-light.png"></picture> | <picture><source media="(prefers-color-scheme: dark)" srcset="docs/gui/screens/4-done-dark.png"><img alt="Download summary screen" src="docs/gui/screens/4-done-light.png"></picture> |

---

## Command-Line Usage

The CLI works on Windows, Linux, and macOS, and supports chapter filtering, H.265 transcoding (CPU or GPU), Docker, and user-supplied decryption keys.

### Requirements

Make sure these tools are installed and available on your `PATH`:

- [Python 3.11+](https://www.python.org/)
- [ffmpeg](https://www.ffmpeg.org/) (5.0+; [yt-dlp patched builds](https://github.com/yt-dlp/FFmpeg-Builds/releases/tag/latest) recommended)
- [aria2c](https://github.com/aria2/aria2/)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp/)

### Installation

Install into a virtual environment:

```bash
git clone https://github.com/hossanatito/udemy-downloader.git
cd udemy-downloader
python -m venv .venv
source .venv/bin/activate          # Linux / macOS
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Windows cmd:        .venv\Scripts\activate.bat
pip install -r requirements.txt
```

### Authentication

Pass either browser cookies (`--browser`) or a Udemy Bearer token (`-b` / `--bearer`), not both:

- **Browser cookies (recommended, required for subscription plans):** `--browser <browser>` where `<browser>` is one of `chrome`, `firefox`, `edge`, `brave`, `opera`, `chromium`, `vivaldi`, `safari`, or `file` (reads `cookies.txt`).
- **Bearer token:** `-b <BEARER_TOKEN>`.

### Common Examples

```bash
# Download a course using Firefox cookies
python -m udemy_downloader https://www.udemy.com/course/my-course/ --browser firefox

# Download specific chapters at 720p with English captions and course files
python -m udemy_downloader <COURSE_URL> --browser firefox --chapter "1,3-5" -q 720 --download-captions -l en --download-assets

# Download quizzes, practice assignments, and role plays as HTML
python -m udemy_downloader <COURSE_URL> --browser firefox --download-quizzes

# Save to a custom folder with continuous lecture numbering
python -m udemy_downloader <COURSE_URL> --browser firefox -o /path/to/courses --continue-lecture-numbers

# Re-encode to H.265 using the best available GPU encoder (falls back to libx265)
python -m udemy_downloader <COURSE_URL> --browser firefox --h265-encoder auto

# Print course structure without downloading
python -m udemy_downloader <COURSE_URL> --browser firefox --info
```

Run `python -m udemy_downloader --help` to see all options.

### Encrypted Courses & Docker

- **Decryption keys:** To download DRM-encrypted lectures via the CLI, copy `keyfile.example.json` to `keyfile.json` and supply your own Key ID and Key (or pass `--device <name>` for a `.wvd` file in `devices/`).
- **Docker Compose:** Copy `.env.sample` to `.env`, fill in `COURSE_URL` and `UDEMY_BEARER`, and create `keyfile.json` and `output/` before running `docker compose up` (on Linux, the container runs as UID 1000).

### Output Layout & Resuming

Courses are saved under `downloads/<course name>/` (override with `-o` / `--out`). Supporting files live in the working directory (override with `--base-dir`):

| Path | Purpose |
| :--- | :--- |
| `downloads/` | Downloaded courses, one folder per chapter |
| `keyfile.json` | User-supplied decryption keys (CLI) |
| `cookies.txt` | Exported cookies for `--browser file` |
| `devices/` | `.wvd` files for `--device` |
| `saved/` | Cached course data for `--save-to-file` / `--load-from-file` |
| `logs/` | Per-run log files |

Interrupted downloads and failed lectures are safe to resume: re-run the same command and already-complete files are skipped automatically.

---

## Development

### Python Tests & Linting

Tests run offline against saved fixtures in `tests/fixtures/` with faked external tools:

```bash
pip install pytest ruff
pytest
ruff check .
ruff format --check .
```

### Desktop GUI

```bash
cd gui
npm ci
npm run dev      # preview in a browser with the mock bridge
npm test         # run Vitest component and flow tests
npm run build    # type-check and build gui/dist
```

---

## Disclaimer

*YouDemall Offline is not affiliated with or endorsed by Udemy.* Downloading courses may violate Udemy's Terms of Service. Use this software responsibly and only with courses you are legitimately enrolled in. The software is provided as-is without warranty.

## Credits & License

Originally forked from [Puyodead1/udemy-downloader](https://github.com/Puyodead1/udemy-downloader), with foundational work from [Drm-Dash-stream-downloader](https://github.com/Jayapraveen/Drm-Dash-stream-downloader), [pywvpssh](https://github.com/alastairmccormack/pywvpssh), [pymp4parse](https://github.com/alastairmccormack/pymp4parse), [vtt-to-srt](https://github.com/lbrayner/vtt-to-srt), and [udemy-dl](https://github.com/r0oth3x49/udemy-dl).

Licensed under the [MIT License](LICENSE).
