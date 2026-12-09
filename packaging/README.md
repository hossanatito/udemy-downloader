# Packaging

Builds YouDemall Offline for Windows (64-bit) with PyInstaller, the built React frontend (`gui/dist`), and the tools
it bundles. Results and remaining hardware checks are tracked in
[`../docs/GUI_PLAN.md`](../docs/GUI_PLAN.md).

| File | What it does |
| ---- | ------------ |
| `fetch_tools.py` | Downloads the pinned Windows builds of FFmpeg (GPL, with libx265), aria2c and yt-dlp, checks their SHA-256, and unpacks them with their licences and a `tools.json` for the About screen. |
| `launcher.py` | PyInstaller entry point calling `udemy_downloader.gui.app.main()`. |
| `youdemall.spec` | PyInstaller spec: one folder, no console window, the app icon, `gui/dist` as `ui/`, bundled tools as `tools/`, and HTML templates. |
| `check-package.ps1` | Run by CI on Windows: size, WebView2 version, self-test from a path with spaces and non-English characters, as a standard user, and a Microsoft Defender scan. |
| `spike/` | Original Phase 1C packaging spike kept for reference. |

The Windows workflow (`.github/workflows/windows.yml`) builds the frontend, runs PyInstaller and `check-package.ps1`
on Windows Server 2022 and 2025, and uploads `results.md`, the self-test results and the zipped app
(`YouDemall-Offline.zip`) as an artifact.

## Building on Windows

```powershell
npm --prefix gui ci
npm --prefix gui run build
python packaging/fetch_tools.py packaging/build/tools
pip install pyinstaller==6.22.3 pywebview==6.2.1
pyinstaller --noconfirm --distpath packaging/dist --workpath packaging/build/pyinstaller packaging/youdemall.spec
"packaging/dist/YouDemall Offline/YouDemall Offline.exe"
```

## The self-test

`YouDemall Offline.exe --self-test results.json` checks that the downloader and its compiled parts load, that the
HTML templates are present, that each bundled tool runs, that the FFmpeg build has libx265 and the graphics card
encoders, that a libx265 test encode works, which encoder `--h265-encoder auto` picks, and that the real window opens,
connects to the Python bridge, enforces its Content-Security-Policy, and renders with the Geist font. `--no-window`
skips the window. The exit code is 0 when every check passed.
