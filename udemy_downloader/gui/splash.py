"""
Native startup splash and theme-aware window background for Windows.

On a first launch WebView2 can take several seconds to initialise its data folder before the web page paints.
Showing a lightweight native Win32 window right away guarantees the user sees "Starting..." immediately, and
picking the window's initial background colour from the saved theme (or Windows' light/dark setting) prevents a
white flash in dark mode.
"""

import logging
import os
import threading

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.gui import APP_NAME

logger = logging.getLogger(f"{LOGGER_NAME}.gui")

# Matches docs/gui/tokens.css (--bg in light and dark mode: zinc-50 and zinc-950)
LIGHT_BG = "#fafafa"
DARK_BG = "#09090b"


def is_windows_dark_mode() -> bool:
    """Return True if Windows apps are set to dark mode, False otherwise (or on non-Windows)."""
    if os.name != "nt":
        return False
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
    except OSError:
        return False


def is_dark_theme(theme: str | None) -> bool:
    """Resolve the saved theme ('system', 'light', 'dark') to whether dark mode is active."""
    if theme == "dark":
        return True
    if theme == "light":
        return False
    return is_windows_dark_mode()


def window_background(theme: str | None) -> str:
    """Initial background colour for the pywebview window, matching the active theme."""
    return DARK_BG if is_dark_theme(theme) else LIGHT_BG


class NativeSplash:
    """
    A tiny borderless native Win32 "Starting..." window shown on a daemon thread until close() is called.
    No-op on non-Windows platforms and strictly best-effort so a Win32 error never prevents the app from opening.
    """

    def __init__(self, *, dark: bool = False, title: str = APP_NAME, subtitle: str = "Starting..."):
        self._dark = dark
        self._title = title
        self._subtitle = subtitle
        self._hwnd: int | None = None
        self._closed = threading.Event()
        self._thread: threading.Thread | None = None

    def show(self) -> None:
        if os.name != "nt":
            return
        self._thread = threading.Thread(target=self._run, name="youdemall-splash", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._closed.set()
        hwnd = self._hwnd
        if hwnd and os.name == "nt":
            try:
                import ctypes

                wm_close = 0x0010
                ctypes.windll.user32.PostMessageW(hwnd, wm_close, 0, 0)
            except Exception:
                logger.debug("Couldn't close native splash", exc_info=True)

    def _run(self) -> None:
        try:
            self._run_win32()
        except Exception:
            logger.debug("Native splash failed", exc_info=True)

    def _run_win32(self) -> None:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        gdi32 = ctypes.windll.gdi32
        kernel32 = ctypes.windll.kernel32

        ws_popup = 0x80000000
        ws_visible = 0x10000000
        ws_ex_topmost = 0x00000008
        ws_ex_toolwindow = 0x00000080
        wm_paint = 0x000F
        wm_destroy = 0x0002
        wm_close = 0x0010
        dt_center = 0x00000001
        dt_singleline = 0x00000020
        transparent = 1

        # RGB in COLORREF is 0x00BBGGRR
        bg_color = 0x000B0909 if self._dark else 0x00FAFAFA
        border_color = 0x002A2727 if self._dark else 0x00E7E4E4
        title_color = 0x00FAFAFA if self._dark else 0x001B1818
        sub_color = 0x00AAA1A1 if self._dark else 0x005B5252

        class PAINTSTRUCT(ctypes.Structure):
            _fields_ = [
                ("hdc", wintypes.HDC),
                ("fErase", wintypes.BOOL),
                ("rcPaint", wintypes.RECT),
                ("fRestore", wintypes.BOOL),
                ("fIncUpdate", wintypes.BOOL),
                ("rgbReserved", ctypes.c_byte * 32),
            ]

        wndproc_type = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
        )

        class WNDCLASSEXW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("style", wintypes.UINT),
                ("lpfnWndProc", wndproc_type),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
                ("hIconSm", wintypes.HICON),
            ]

        width, height = 340, 128
        bg_brush = gdi32.CreateSolidBrush(bg_color)
        border_brush = gdi32.CreateSolidBrush(border_color)
        title_font = gdi32.CreateFontW(-19, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
        sub_font = gdi32.CreateFontW(-14, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")

        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == wm_paint:
                ps = PAINTSTRUCT()
                hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                full = wintypes.RECT(0, 0, width, height)
                user32.FillRect(hdc, ctypes.byref(full), bg_brush)
                user32.FrameRect(hdc, ctypes.byref(full), border_brush)
                gdi32.SetBkMode(hdc, transparent)

                old_font = gdi32.SelectObject(hdc, title_font)
                gdi32.SetTextColor(hdc, title_color)
                title_rect = wintypes.RECT(16, 32, width - 16, 64)
                user32.DrawTextW(hdc, self._title, -1, ctypes.byref(title_rect), dt_center | dt_singleline)

                gdi32.SelectObject(hdc, sub_font)
                gdi32.SetTextColor(hdc, sub_color)
                sub_rect = wintypes.RECT(16, 68, width - 16, 96)
                user32.DrawTextW(hdc, self._subtitle, -1, ctypes.byref(sub_rect), dt_center | dt_singleline)

                gdi32.SelectObject(hdc, old_font)
                user32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
            if msg == wm_close:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == wm_destroy:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        proc = wndproc_type(wndproc)
        hinstance = kernel32.GetModuleHandleW(None)
        class_name = f"YouDemallSplash_{os.getpid()}_{id(self)}"

        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = proc
        wc.hInstance = hinstance
        wc.hbrBackground = bg_brush
        wc.lpszClassName = class_name
        user32.RegisterClassExW(ctypes.byref(wc))

        screen_w = user32.GetSystemMetrics(0)
        screen_h = user32.GetSystemMetrics(1)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)

        hwnd = user32.CreateWindowExW(
            ws_ex_topmost | ws_ex_toolwindow,
            class_name,
            self._title,
            ws_popup | ws_visible,
            x,
            y,
            width,
            height,
            None,
            None,
            hinstance,
            None,
        )
        if not hwnd:
            return
        self._hwnd = hwnd
        if self._closed.is_set():
            user32.PostMessageW(hwnd, wm_close, 0, 0)

        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        self._hwnd = None
        for obj in (bg_brush, border_brush, title_font, sub_font):
            gdi32.DeleteObject(obj)
        user32.UnregisterClassW(class_name, hinstance)
