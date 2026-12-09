"""
Download the Windows builds of the tools YouDemall Offline bundles, check them against pinned SHA-256 hashes, and
unpack them into one folder with their licences and a tools.json the About screen reads.

    python packaging/fetch_tools.py packaging/build/tools

Changing a version: update the url and sha256 below. A hash that doesn't match stops the build.
"""

import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

TOOLS = [
    {
        "name": "FFmpeg",
        "version": "8.1.2 (essentials build by Gyan Doshi)",
        "licence": "GPL v3 (includes libx265)",
        "homepage": "https://ffmpeg.org",
        "source": "https://github.com/FFmpeg/FFmpeg/tree/n8.1.2",
        "url": "https://github.com/GyanD/codexffmpeg/releases/download/8.1.2/ffmpeg-8.1.2-essentials_build.zip",
        "sha256": "db580001caa24ac104c8cb856cd113a87b0a443f7bdf47d8c12b1d740584a2ec",
        # ffprobe and ffplay aren't used: yt-dlp only needs ffmpeg for merging, and leaving them out saves 200 MB
        "extract": {"bin/ffmpeg.exe": "ffmpeg.exe", "LICENSE": "licences/FFmpeg-LICENSE.txt"},
    },
    {
        "name": "aria2",
        "version": "1.37.0",
        "licence": "GPL v2 or later",
        "homepage": "https://aria2.github.io",
        "source": "https://github.com/aria2/aria2/tree/release-1.37.0",
        "url": "https://github.com/aria2/aria2/releases/download/release-1.37.0/aria2-1.37.0-win-64bit-build1.zip",
        "sha256": "67d015301eef0b612191212d564c5bb0a14b5b9c4796b76454276a4d28d9b288",
        "extract": {
            "aria2c.exe": "aria2c.exe",
            "COPYING": "licences/aria2-COPYING.txt",
            "LICENSE.OpenSSL": "licences/aria2-LICENSE.OpenSSL.txt",
        },
    },
    {
        "name": "yt-dlp",
        "version": "2026.12.06",
        "licence": "Unlicense",
        "homepage": "https://github.com/yt-dlp/yt-dlp",
        "source": "https://github.com/yt-dlp/yt-dlp/tree/2026.12.06",
        "url": "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.06/yt-dlp.exe",
        "sha256": "ac8abef21e2c2a6a341cff7969b05497aad40390b22beb5ab1bd1cdcf8792df5",
        "file": "yt-dlp.exe",
    },
]


def download(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sha256:
        raise SystemExit(f"{url}\n  expected sha256 {sha256}\n  got             {digest}")
    return data


def unpack(data: bytes, extract: dict[str, str], target: Path) -> None:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.namelist():
            # members sit in a top-level folder named after the build
            inner = str(PurePosixPath(*PurePosixPath(member).parts[1:]))
            if inner in extract:
                destination = target / extract[inner]
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(member))
    missing = [name for name in extract.values() if not (target / name).is_file()]
    if missing:
        raise SystemExit(f"not found in the archive: {', '.join(missing)}")


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    target = Path(argv[0])
    target.mkdir(parents=True, exist_ok=True)
    for tool in TOOLS:
        print(f"{tool['name']} {tool['version']}: {tool['url']}")
        data = download(tool["url"], tool["sha256"])
        if "file" in tool:
            (target / tool["file"]).write_bytes(data)
        else:
            unpack(data, tool["extract"], target)
    about = [{key: tool[key] for key in ("name", "version", "licence", "homepage", "source")} for tool in TOOLS]
    (target / "tools.json").write_text(json.dumps(about, indent=2), encoding="utf-8")
    print(f"unpacked into {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
