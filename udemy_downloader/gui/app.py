"""
Start YouDemall Offline: a pywebview window showing the built frontend (gui/dist), with the bridge as its js_api.

    python -m udemy_downloader.gui                         the built page (npm run build in gui/ first)
    python -m udemy_downloader.gui --dev http://localhost:5173   the Vite dev server, with hot reload
"""

import argparse
import json
import logging
import mimetypes
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.control import NO_WINDOW
from udemy_downloader.gui import APP_NAME
from udemy_downloader.gui.bridge import Bridge, Tools

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

FROZEN = bool(getattr(sys, "frozen", False))
# inside the PyInstaller bundle: ui/ and tools/; from source: gui/dist and packaging/build/tools
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
PAGE = BUNDLE / "ui" / "index.html" if FROZEN else BUNDLE / "gui" / "dist" / "index.html"
TOOLS = (
    BUNDLE / "tools" if FROZEN else Path(os.environ.get("YOUDEMALL_TOOLS", BUNDLE / "packaging" / "build" / "tools"))
)


class WebviewUi:
    """The window side of the bridge (see bridge.Ui)."""

    def __init__(self):
        self.window = None

    def send(self, events: list[dict]) -> None:
        if self.window is not None:
            self.window.evaluate_js(f"window.__youdemall && window.__youdemall.receive({json.dumps(events)})")

    def choose_folder(self, start: str | None) -> str | None:
        import webview

        chosen = self.window.create_file_dialog(webview.FileDialog.FOLDER, directory=start or "")
        return chosen[0] if chosen else None

    def choose_file(self) -> str | None:
        import webview

        chosen = self.window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=("Cookies files (*.txt)", "All files (*.*)")
        )
        return chosen[0] if chosen else None

    def open_path(self, path: str) -> None:
        if os.name == "nt":
            os.startfile(path)  # noqa: S606 - Explorer opens the folder or the licence's text file
        else:
            subprocess.Popen(["xdg-open", path], creationflags=NO_WINDOW)  # noqa: S603, S607

    def open_url(self, url: str) -> None:
        webbrowser.open(url)

    def copy(self, text: str) -> None:
        if os.name == "nt":
            _windows_clipboard(text)
        elif self.window is not None:
            self.window.evaluate_js(f"navigator.clipboard.writeText({json.dumps(text)})")


def _windows_clipboard(text: str) -> None:
    import ctypes
    from ctypes import wintypes

    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    data = text.encode("utf-16-le") + b"\0\0"
    if not user32.OpenClipboard(None):
        return
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        pointer = kernel32.GlobalLock(handle)
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(13, handle)  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()


class AppBridge(Bridge):
    """The bridge plus what only makes sense with a window: closing it."""

    def close_window(self) -> None:
        """Close, stopping any download (the page has asked first)."""
        self._force_close = True
        self._close()
        self._ui.window.destroy()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=APP_NAME)
    parser.add_argument("--dev", metavar="URL", help="show the Vite dev server instead of the built page")
    args = parser.parse_args(argv)

    import webview

    # a plain path, not a file:// address: pywebview then serves the page from its own local HTTP server, which the
    # page's module scripts need (WebView2 won't load them from file://)
    url = args.dev or str(PAGE)
    # some Windows registries map .js to text/plain, and WebView2 refuses a module script served as that
    mimetypes.add_type("text/javascript", ".js")
    mimetypes.add_type("font/woff2", ".woff2")
    if not args.dev and not PAGE.is_file():
        print(f"The page isn't built: run npm run build in gui/ ({PAGE} is missing)", file=sys.stderr)
        return 1
    ui = WebviewUi()
    bridge = AppBridge(ui, tools=Tools.in_folder(TOOLS))
    bridge._force_close = False
    window = webview.create_window(
        APP_NAME, url=url, js_api=bridge, width=1040, height=720, min_size=(900, 600), background_color="#fafafa"
    )
    ui.window = window

    def closing() -> bool:
        # mid-download the page asks first ("Close while downloading?"), and calls close_window() if the user agrees
        if bridge.is_downloading() and not bridge._force_close:
            window.evaluate_js("window.__youdemall && window.__youdemall.confirmClose()")
            return False
        bridge._close()
        return True

    window.events.closing += closing
    webview.start(private_mode=False, storage_path=str(Path(bridge._log.folder).parent / "webview"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
