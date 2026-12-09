# Packaging (Phase 1C spike)

Builds YouDemall Offline for Windows with PyInstaller and the tools it bundles. For now it packages a one-screen
spike (`spike/app.py`), to prove the packaging before the real app is written in Phase 2. Results are recorded in
[`../docs/GUI_PLAN.md`](../docs/GUI_PLAN.md#track-1c-packaging-spike).

| File | What it does |
| ---- | ------------ |
| `fetch_tools.py` | Downloads the pinned Windows builds of FFmpeg (GPL, with libx265), aria2c and yt-dlp, checks their SHA-256, and unpacks them with their licences and a `tools.json` for the About screen. |
| `spike/app.py` | The spike: a pywebview window using the design tokens, and `--self-test RESULTS.json` to check a package. |
| `spike/youdemall-spike.spec` | PyInstaller spec: one folder, no console window, the app icon. |
| `spike/check-package.ps1` | Run by CI on Windows: size, WebView2 version, self-test from a path with spaces and non-English characters, as a standard user, and a Microsoft Defender scan. |

The Windows workflow (`.github/workflows/windows.yml`) runs all of this on Windows Server 2022 and 2025 and uploads
`results.md`, the self-test results and the zipped package as an artifact.

## Building on Windows

```powershell
python packaging/fetch_tools.py packaging/build/tools
pip install pyinstaller==6.22.3 pywebview==6.2.1
pyinstaller --noconfirm --distpath packaging/dist --workpath packaging/build/pyinstaller packaging/spike/youdemall-spike.spec
"packaging/dist/YouDemall Offline/YouDemall Offline.exe"
```

## The self-test

`YouDemall Offline.exe --self-test results.json` checks that the downloader and its compiled parts load, that
each bundled tool runs, that the FFmpeg build has libx265 and the graphics card encoders, that a libx265 test
encode works, which encoder `--h265-encoder auto` picks, and that the window opens and its page loads with the
Geist font. `--no-window` skips the window. The exit code is 0 when every check passed.
