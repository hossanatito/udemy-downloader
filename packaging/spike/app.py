"""
YouDemall Offline packaging spike (Phase 1C).

A window built with pywebview, packaged by PyInstaller with the bundled tools, to find out before Phase 2 whether
the packaging works on Windows. It isn't the app: it shows one screen.

    YouDemall Offline.exe                         open the window
    YouDemall Offline.exe --self-test out.json    check the package, open the window, close it, write the results
    YouDemall Offline.exe --self-test out.json --no-window   the same without the window

A windowed program has no console, so results go to the file. The exit code is 0 if every check passed.
"""

import time

STARTED = time.perf_counter()

import argparse  # noqa: E402 - the clock starts before the imports, which are part of the start-up time
import json  # noqa: E402
import logging  # noqa: E402
import os  # noqa: E402
import platform  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
from pathlib import Path  # noqa: E402

FROZEN = bool(getattr(sys, "frozen", False))
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
# from source: the downloader is two folders up, and YOUDEMALL_TOOLS can point at fetched tools
if not FROZEN:
    sys.path.insert(0, str(HERE.parents[1]))
TOOLS = HERE / "tools" if FROZEN else Path(os.environ.get("YOUDEMALL_TOOLS", HERE / "tools"))
UI = HERE / "ui" / "index.html"
# a new Windows user's first WebView2 start has taken over a minute on GitHub's runners
WINDOW_TIMEOUT = 150


def tool_path(name: str) -> str:
    """The bundled tool, or the one on PATH when running from source without fetched tools."""
    bundled = TOOLS / (name + ".exe" if os.name == "nt" else name)
    return str(bundled) if bundled.is_file() else name


def run(args: list[str]) -> subprocess.CompletedProcess:
    from udemy_downloader.control import NO_WINDOW

    return subprocess.run(args, capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW, check=False)


def check(results: dict, name: str, function) -> None:
    """Run one check and record its outcome; an exception is a failed check, not a crash."""
    started = time.perf_counter()
    try:
        detail = function()
        results["checks"][name] = {"ok": True, "detail": detail}
    except Exception as error:  # noqa: BLE001 - every failure is reported in the results file
        results["checks"][name] = {"ok": False, "detail": f"{type(error).__name__}: {error}"}
    results["checks"][name]["seconds"] = round(time.perf_counter() - started, 3)


def version_check(name: str, argument: str):
    def _check():
        result = run([tool_path(name), argument])
        assert result.returncode == 0, f"exit code {result.returncode}: {result.stderr.strip()[:300]}"
        return (result.stdout or result.stderr).splitlines()[0]

    return _check


def ffmpeg_encoders():
    result = run([tool_path("ffmpeg"), "-hide_banner", "-encoders"])
    wanted = ["libx265", "hevc_nvenc", "hevc_qsv", "hevc_amf"]
    found = {name: f" {name} " in result.stdout for name in wanted}
    assert found["libx265"], "this ffmpeg has no libx265"
    return found


def libx265_encodes():
    from udemy_downloader.downloader import gpu_encoder_works

    assert gpu_encoder_works(tool_path("ffmpeg"), "libx265"), "a one-frame libx265 encode failed"
    return "a one-frame test encode worked"


def auto_encoder():
    from udemy_downloader.downloader import pick_h265_encoder

    return pick_h265_encoder(tool_path("ffmpeg"), logging.getLogger("spike"))


def downloader_imports():
    """The frozen package can load everything the downloader needs (compiled parts included)."""
    from curl_cffi import requests

    import udemy_downloader.main  # noqa: F401
    from udemy_downloader.Udemy import Udemy  # noqa: F401

    requests.Session(impersonate="chrome").close()
    return "udemy_downloader, curl_cffi, browser_cookie3, pywidevine, yt_dlp"


def bundled_tools_list():
    about = json.loads((TOOLS / "tools.json").read_text(encoding="utf-8"))
    return [f"{tool['name']} {tool['version']}" for tool in about]


def is_administrator() -> bool | None:
    if os.name != "nt":
        return None
    import ctypes

    return bool(ctypes.windll.shell32.IsUserAnAdmin())


class Api:
    """Called from the page through pywebview's js_api."""

    def __init__(self):
        self.window = None
        self.loaded = threading.Event()
        self.page = {}

    def ready(self, page: dict):
        self.page = {**page, "seconds_since_start": round(time.perf_counter() - STARTED, 3)}
        self.loaded.set()

    def tools(self):
        try:
            return bundled_tools_list()
        except OSError:
            return []


def open_window(api: Api, close_when_loaded: bool) -> None:
    import webview

    api.window = webview.create_window(
        "YouDemall Offline", url=UI.as_uri(), js_api=api, width=960, height=640, min_size=(800, 560)
    )

    def watch():
        if close_when_loaded:
            api.loaded.wait(WINDOW_TIMEOUT)
            time.sleep(0.5)
            api.window.destroy()

    webview.start(watch, private_mode=True)


def self_test(output: Path, with_window: bool) -> int:
    results = {
        "python": sys.version,
        "frozen": FROZEN,
        "executable": sys.executable,
        "windows": platform.platform(),
        "administrator": is_administrator(),
        "checks": {},
    }
    check(results, "path_has_spaces_and_non_ascii", lambda: {"path": str(HERE), "non_ascii": not str(HERE).isascii()})
    check(results, "downloader_imports", downloader_imports)
    check(results, "bundled_tools_list", bundled_tools_list)
    check(results, "ffmpeg", version_check("ffmpeg", "-version"))
    check(results, "aria2c", version_check("aria2c", "--version"))
    check(results, "yt-dlp", version_check("yt-dlp", "--version"))
    check(results, "ffmpeg_encoders", ffmpeg_encoders)
    check(results, "libx265_encodes", libx265_encodes)
    check(results, "auto_encoder", auto_encoder)
    results["seconds_to_checks_done"] = round(time.perf_counter() - STARTED, 3)

    def save():
        results["ok"] = all(item["ok"] for item in results["checks"].values())
        output.write_text(json.dumps(results, indent=2), encoding="utf-8")

    if with_window:
        api = Api()
        # what is known so far, in case the window never closes
        results["checks"]["window"] = {"ok": False, "detail": "the window was still open when the app was stopped"}
        save()

        def watchdog():
            # if WebView2 never loads the page, closing the window can hang webview.start() for good: record that
            # and stop, rather than leave the check waiting
            time.sleep(WINDOW_TIMEOUT + 30)
            results["checks"]["window"] = {
                "ok": False,
                "detail": f"the page didn't load within {WINDOW_TIMEOUT} seconds, and the window didn't close",
                "page_loaded": api.loaded.is_set(),
            }
            save()
            os._exit(1)

        threading.Thread(target=watchdog, daemon=True).start()

        def window():
            open_window(api, close_when_loaded=True)
            assert api.loaded.is_set(), f"the page didn't load within {WINDOW_TIMEOUT} seconds"
            return api.page

        check(results, "window", window)
    save()
    return 0 if results["ok"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="YouDemall Offline")
    parser.add_argument("--self-test", type=Path, metavar="RESULTS.json")
    parser.add_argument("--no-window", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test(args.self_test, with_window=not args.no_window)
    open_window(Api(), close_when_loaded=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
