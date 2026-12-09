"""Tests for clearing Windows Mark-of-the-Web (Zone.Identifier) streams from bundled binaries."""

from udemy_downloader.gui.unblock import unblock_bundle


def test_unblock_bundle_targets_only_binaries_on_windows(tmp_path):
    dll = tmp_path / "pythonnet" / "runtime" / "Python.Runtime.dll"
    pyd = tmp_path / "ext.pyd"
    exe = tmp_path / "tools" / "ffmpeg.exe"
    txt = tmp_path / "readme.txt"
    for path in (dll, pyd, exe, txt):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"data")

    removed: list[str] = []
    count = unblock_bundle(tmp_path, platform="nt", unlink=removed.append)

    assert count == 3
    assert set(removed) == {
        f"{dll}:Zone.Identifier",
        f"{pyd}:Zone.Identifier",
        f"{exe}:Zone.Identifier",
    }


def test_unblock_bundle_ignores_missing_or_readonly_streams(tmp_path):
    dll = tmp_path / "Python.Runtime.dll"
    dll.write_bytes(b"data")

    def fail(_path: str) -> None:
        raise PermissionError("read-only")

    assert unblock_bundle(tmp_path, platform="nt", unlink=fail) == 0


def test_unblock_bundle_is_noop_off_windows(tmp_path):
    dll = tmp_path / "Python.Runtime.dll"
    dll.write_bytes(b"data")
    called = False

    def track(_path: str) -> None:
        nonlocal called
        called = True

    assert unblock_bundle(tmp_path, platform="posix", unlink=track) == 0
    assert not called
