# PyInstaller spec for the Phase 1C packaging spike: one folder, no console window.
#
#   python packaging/fetch_tools.py packaging/build/tools
#   pyinstaller --noconfirm --distpath packaging/dist --workpath packaging/build/pyinstaller packaging/spike/youdemall-spike.spec
#
# YOUDEMALL_TOOLS points at another folder of fetched tools.
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

SPIKE = Path(SPECPATH)
ROOT = SPIKE.parents[1]
GUI = ROOT / "docs" / "gui"
TOOLS = Path(os.environ.get("YOUDEMALL_TOOLS", ROOT / "packaging" / "build" / "tools"))
if not (TOOLS / "tools.json").is_file():
    raise SystemExit(f"no tools in {TOOLS}: run packaging/fetch_tools.py first")

datas = [
    (str(SPIKE / "ui" / "index.html"), "ui"),
    (str(GUI / "tokens.css"), "ui"),
    (str(GUI / "wireframes" / "fonts" / "Geist-Variable.woff2"), "ui/fonts"),
    (str(GUI / "wireframes" / "fonts" / "GeistMono-Variable.woff2"), "ui/fonts"),
    (str(GUI / "wireframes" / "fonts" / "OFL.txt"), "ui/fonts"),
    (str(TOOLS), "tools"),
]
datas += collect_data_files("demoji") + collect_data_files("pywidevine")

a = Analysis(
    [str(SPIKE / "app.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=collect_submodules("udemy_downloader"),
    excludes=["tkinter", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="YouDemall Offline",
    icon=str(GUI / "icon" / "icon.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="YouDemall Offline", upx=False)
