"""Clear Windows Mark-of-the-Web (Zone.Identifier) streams from bundled binaries before pythonnet loads them."""

import os
import sys
from collections.abc import Callable
from pathlib import Path

_BINARY_SUFFIXES = frozenset({".dll", ".pyd", ".exe"})


def unblock_bundle(
    root: Path | None = None,
    *,
    platform: str | None = None,
    unlink: Callable[[str], None] = os.unlink,
) -> int:
    """Remove :Zone.Identifier alternate data streams from bundled DLLs/EXEs on Windows.

    When a user extracts the portable .zip downloaded from a browser, Windows Explorer propagates the
    Mark of the Web onto every extracted file. .NET Framework (used by pywebview via pythonnet) refuses
    to load assemblies marked with Zone.Identifier unless unblocked or opted in via exe.config.
    """
    if (platform if platform is not None else os.name) != "nt":
        return 0
    if root is None:
        meipass = getattr(sys, "_MEIPASS", None)
        if not meipass:
            return 0
        root = Path(meipass)
    if not root.is_dir():
        return 0

    cleared = 0
    for path in root.rglob("*"):
        if path.suffix.lower() not in _BINARY_SUFFIXES or not path.is_file():
            continue
        try:
            unlink(f"{path}:Zone.Identifier")
            cleared += 1
        except OSError:
            # No Zone.Identifier stream, non-NTFS drive, or read-only install directory.
            pass
    return cleared
