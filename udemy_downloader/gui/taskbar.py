"""
Windows taskbar progress helper using COM ITaskbarList3.

Safely acts as a no-op on non-Windows platforms or whenever COM initialization isn't available.
"""

from __future__ import annotations

import os

# TBPFLAG values from ShObjIdl_core.h
TBPF_NOPROGRESS = 0x0
TBPF_INDETERMINATE = 0x1
TBPF_NORMAL = 0x2
TBPF_ERROR = 0x4
TBPF_PAUSED = 0x8


class TaskbarProgress:
    """Updates the Windows taskbar button progress indicator for the desktop app window."""

    def __init__(self) -> None:
        self._com = None
        self._failed = False

    def _find_hwnd(self) -> int:
        if os.name != "nt":
            return 0
        try:
            import ctypes

            hwnd = ctypes.windll.user32.GetActiveWindow()
            if hwnd:
                return int(hwnd)
            return int(ctypes.windll.user32.GetForegroundWindow())
        except Exception:
            return 0

    def _ensure(self):
        if os.name != "nt" or self._failed:
            return None
        if self._com is not None:
            return self._com
        try:
            import comtypes.client as cc  # type: ignore[import-not-found]

            cc.GetModule(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "shell32.dll"))
            import comtypes.gen.TaskbarLib as tbl  # type: ignore[import-not-found]

            taskbar = cc.CreateObject("{56FDF344-FD6D-11d0-958A-006097C9A090}", interface=tbl.ITaskbarList3)
            taskbar.HrInit()
            self._com = taskbar
        except Exception:
            self._failed = True
            self._com = None
        return self._com

    def set_progress(self, completed: int, total: int, state: str = "normal") -> None:
        """Set progress bar fill and state ('normal', 'paused', 'error', 'none')."""
        taskbar = self._ensure()
        if taskbar is None:
            return
        hwnd = self._find_hwnd()
        if not hwnd:
            return
        flag_map = {
            "none": TBPF_NOPROGRESS,
            "normal": TBPF_NORMAL,
            "paused": TBPF_PAUSED,
            "error": TBPF_ERROR,
            "indeterminate": TBPF_INDETERMINATE,
        }
        flag = flag_map.get(state, TBPF_NOPROGRESS)
        try:
            taskbar.SetProgressState(hwnd, flag)
            if total > 0 and state in ("normal", "paused", "error"):
                taskbar.SetProgressValue(hwnd, max(0, int(completed)), max(1, int(total)))
        except Exception:
            pass

    def clear(self) -> None:
        self.set_progress(0, 0, state="none")
