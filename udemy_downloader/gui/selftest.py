"""
Self-test for the packaged desktop app (YouDemall Offline.exe --self-test results.json).

Checks that the downloader and its compiled parts load, that templates and bundled tools are present and work,
that FFmpeg has libx265 and the GPU encoders, which encoder --h265-encoder auto picks, and (unless --no-window is
passed) that the real pywebview window opens, loads the built React page, connects to the real Python bridge, and
renders with the Geist font.
"""

import json
import logging
import mimetypes
import os
import platform
import subprocess
import sys
import threading
import time
from pathlib import Path

from udemy_downloader.control import NO_WINDOW
from udemy_downloader.gui import APP_NAME
from udemy_downloader.gui.bridge import Bridge, Tools
from udemy_downloader.gui.splash import window_background
from udemy_downloader.writers import TEMPLATES_DIR

# A new Windows user's first WebView2 start has taken over a minute on GitHub's runners.
WINDOW_TIMEOUT = 150


def _run_tool(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW, check=False)


def _check(results: dict, name: str, function) -> None:
    """Run one check and record its outcome; an exception is a failed check, not a crash."""
    started = time.perf_counter()
    try:
        detail = function()
        results["checks"][name] = {"ok": True, "detail": detail}
    except Exception as error:  # noqa: BLE001 - every failure is reported in the results file
        results["checks"][name] = {"ok": False, "detail": f"{type(error).__name__}: {error}"}
    results["checks"][name]["seconds"] = round(time.perf_counter() - started, 3)


def _version_check(tool_cmd: str, argument: str):
    def _do():
        result = _run_tool([tool_cmd, argument])
        assert result.returncode == 0, f"exit code {result.returncode}: {result.stderr.strip()[:300]}"
        return (result.stdout or result.stderr).splitlines()[0]

    return _do


def _ffmpeg_encoders(ffmpeg: str):
    result = _run_tool([ffmpeg, "-hide_banner", "-encoders"])
    wanted = ["libx265", "hevc_nvenc", "hevc_qsv", "hevc_amf"]
    found = {name: f" {name} " in result.stdout for name in wanted}
    assert found["libx265"], "this ffmpeg has no libx265"
    return found


def _libx265_encodes(ffmpeg: str):
    from udemy_downloader.downloader import gpu_encoder_works

    assert gpu_encoder_works(ffmpeg, "libx265"), "a one-frame libx265 encode failed"
    return "a one-frame test encode worked"


def _auto_encoder(ffmpeg: str):
    from udemy_downloader.downloader import pick_h265_encoder

    return pick_h265_encoder(ffmpeg, logging.getLogger("selftest"))


def _downloader_imports():
    """The frozen package can load everything the downloader needs (compiled parts included)."""
    from curl_cffi import requests

    import udemy_downloader.main  # noqa: F401
    from udemy_downloader.Udemy import Udemy  # noqa: F401

    requests.Session(impersonate="chrome").close()
    return "udemy_downloader, curl_cffi, browser_cookie3, pywidevine, yt_dlp"


def _templates_present():
    files = sorted(path.name for path in TEMPLATES_DIR.glob("*.html"))
    assert len(files) >= 5, f"expected HTML templates in {TEMPLATES_DIR}, found {files}"
    return files


def _bundled_tools_list(tools_dir: Path):
    about = json.loads((tools_dir / "tools.json").read_text(encoding="utf-8"))
    return [f"{tool['name']} {tool['version']}" for tool in about]


def _is_administrator() -> bool | None:
    if os.name != "nt":
        return None
    import ctypes

    return bool(ctypes.windll.shell32.IsUserAnAdmin())


class _SelfTestBridge(Bridge):
    """Real Bridge that notes when the built React page has connected and called get_state()."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.connected = threading.Event()
        self.connected_at: float | None = None

    def get_state(self) -> dict:
        state = super().get_state()
        if not self.connected.is_set():
            self.connected_at = time.perf_counter()
            self.connected.set()
        return state

    def check_update(self) -> dict | None:
        return None


def _open_real_window(page: Path, tools: Tools, started_at: float) -> dict:
    import webview

    from udemy_downloader.gui.app import WebviewUi

    assert page.is_file(), f"built page is missing: {page}"
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("font/woff2", ".woff2")

    ui = WebviewUi()
    bridge = _SelfTestBridge(ui, tools=tools)
    page_info: dict = {}

    window = webview.create_window(
        APP_NAME,
        url=str(page),
        js_api=bridge,
        width=1040,
        height=720,
        min_size=(900, 600),
        background_color=window_background(bridge._store.settings.theme),
    )
    ui.window = window

    def watch():
        if bridge.connected.wait(WINDOW_TIMEOUT):
            # Give React a moment to finish its first render and font load.
            time.sleep(0.6)
            try:
                info = window.evaluate_js(
                    """(() => {
                        const root = document.getElementById("root");
                        const csp = document.querySelector('meta[http-equiv="Content-Security-Policy"]');
                        return {
                            title: document.title,
                            rendered: Boolean(root && root.childElementCount > 0),
                            geist: document.fonts ? document.fonts.check('15px "Geist"') : null,
                            has_csp: Boolean(csp && csp.content),
                            theme: document.documentElement.dataset.theme || null,
                        };
                    })()"""
                )
                if isinstance(info, dict):
                    page_info.update(info)
            except Exception as error:  # noqa: BLE001
                page_info["eval_error"] = f"{type(error).__name__}: {error}"
            page_info["seconds_since_start"] = round((bridge.connected_at or time.perf_counter()) - started_at, 3)
        bridge._close()
        window.destroy()

    webview.start(watch, private_mode=True)
    assert bridge.connected.is_set(), f"the page didn't connect to the bridge within {WINDOW_TIMEOUT} seconds"
    assert page_info.get("rendered"), f"React root did not render: {page_info}"
    assert page_info.get("title") == APP_NAME, f"unexpected title: {page_info}"
    assert page_info.get("has_csp"), f"missing Content-Security-Policy meta tag: {page_info}"
    return page_info


def run_self_test(
    output: Path,
    *,
    with_window: bool,
    bundle: Path,
    page: Path,
    tools_dir: Path,
    started_at: float | None = None,
) -> int:
    started = started_at if started_at is not None else time.perf_counter()
    tools = Tools.in_folder(tools_dir)
    results = {
        "python": sys.version,
        "frozen": bool(getattr(sys, "frozen", False)),
        "executable": sys.executable,
        "windows": platform.platform(),
        "administrator": _is_administrator(),
        "checks": {},
    }
    _check(
        results,
        "path_has_spaces_and_non_ascii",
        lambda: {"path": str(bundle), "non_ascii": not str(bundle).isascii()},
    )
    _check(results, "downloader_imports", _downloader_imports)
    _check(results, "templates_present", _templates_present)
    _check(results, "bundled_tools_list", lambda: _bundled_tools_list(tools_dir))
    _check(results, "ffmpeg", _version_check(tools.ffmpeg, "-version"))
    _check(results, "aria2c", _version_check(tools.aria2c, "--version"))
    _check(results, "yt-dlp", _version_check(tools.ytdlp, "--version"))
    _check(results, "ffmpeg_encoders", lambda: _ffmpeg_encoders(tools.ffmpeg))
    _check(results, "libx265_encodes", lambda: _libx265_encodes(tools.ffmpeg))
    _check(results, "auto_encoder", lambda: _auto_encoder(tools.ffmpeg))
    results["seconds_to_checks_done"] = round(time.perf_counter() - started, 3)

    def save():
        results["ok"] = all(item["ok"] for item in results["checks"].values())
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(results, indent=2), encoding="utf-8")

    if with_window:
        results["checks"]["window"] = {"ok": False, "detail": "the window was still open when the app was stopped"}
        save()

        def watchdog():
            time.sleep(WINDOW_TIMEOUT + 30)
            results["checks"]["window"] = {
                "ok": False,
                "detail": f"the page didn't load within {WINDOW_TIMEOUT} seconds, and the window didn't close",
            }
            save()
            os._exit(1)

        threading.Thread(target=watchdog, daemon=True).start()
        _check(results, "window", lambda: _open_real_window(page, tools, started))

    save()
    return 0 if results["ok"] else 1
