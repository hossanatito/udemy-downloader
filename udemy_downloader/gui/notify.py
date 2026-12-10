"""
Cross-platform desktop notifications and post-download power actions (Sleep / Shut down).

All operations fail safely without raising so headless runners or restricted environments are never disrupted.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys

from udemy_downloader.constants import LOGGER_NAME
from udemy_downloader.control import NO_WINDOW

logger = logging.getLogger(f"{LOGGER_NAME}.gui")


def send_notification(title: str, message: str) -> bool:
    """Display a lightweight native OS notification. Returns True if dispatched."""
    clean_title = (title or "YouDemall Offline").replace('"', "'").replace("\n", " ")[:120]
    clean_msg = (message or "").replace('"', "'").replace("\n", " ")[:240]
    try:
        if os.name == "nt":
            # PowerShell Windows Forms balloon tip works on Windows 10/11 without extra Python packages.
            script = (
                "Add-Type -AssemblyName System.Windows.Forms;"
                "$n = New-Object System.Windows.Forms.NotifyIcon;"
                "$n.Icon = [System.Drawing.SystemIcons]::Information;"
                "$n.BalloonTipIcon = 'Info';"
                f"$n.BalloonTipTitle = '{clean_title}';"
                f"$n.BalloonTipText = '{clean_msg}';"
                "$n.Visible = $true;"
                "$n.ShowBalloonTip(5000);"
                "Start-Sleep -Seconds 6;"
                "$n.Dispose();"
            )
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
            )  # noqa: S603, S607
            return True
        if sys.platform == "darwin":
            subprocess.Popen(
                ["osascript", "-e", f'display notification "{clean_msg}" with title "{clean_title}"'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )  # noqa: S603, S607
            return True
        if shutil.which("notify-send"):
            subprocess.Popen(
                ["notify-send", clean_title, clean_msg],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )  # noqa: S603, S607
            return True
    except Exception:
        logger.debug("Desktop notification failed", exc_info=True)
    return False


def perform_power_action(action: str) -> bool:
    """Put the computer to sleep or shut it down after the user-confirmed countdown completes."""
    if action not in ("sleep", "shutdown"):
        return False
    try:
        if os.name == "nt":
            if action == "sleep":
                import ctypes

                return bool(ctypes.windll.powrprof.SetSuspendState(False, True, False))
            subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=NO_WINDOW)  # noqa: S603, S607
            return True
        if sys.platform == "darwin":
            cmd = (
                ["pmset", "sleepnow"]
                if action == "sleep"
                else ["osascript", "-e", 'tell app "System Events" to shut down']
            )
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603
            return True
        if action == "sleep" and shutil.which("systemctl"):
            subprocess.Popen(["systemctl", "suspend"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603, S607
            return True
        if action == "shutdown" and shutil.which("systemctl"):
            subprocess.Popen(["systemctl", "poweroff"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603, S607
            return True
    except Exception:
        logger.warning("Couldn't execute power action %s", action, exc_info=True)
    return False
