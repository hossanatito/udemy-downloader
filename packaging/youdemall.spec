# PyInstaller spec for YouDemall Offline (Windows 64-bit, one folder, no console window).
#
#   npm --prefix gui ci && npm --prefix gui run build
#   python packaging/fetch_tools.py packaging/build/tools
#   pyinstaller --noconfirm --distpath packaging/dist --workpath packaging/build/pyinstaller packaging/youdemall.spec
#
# YOUDEMALL_TOOLS points at another folder of fetched tools.
import os
import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

PACKAGING = Path(SPECPATH)
ROOT = PACKAGING.parent
GUI_DIST = ROOT / "gui" / "dist"
ICON = ROOT / "docs" / "gui" / "icon" / "icon.ico"
EXE_CONFIG = PACKAGING / "YouDemall Offline.exe.config"
TOOLS = Path(os.environ.get("YOUDEMALL_TOOLS", ROOT / "packaging" / "build" / "tools"))

if not (GUI_DIST / "index.html").is_file():
    raise SystemExit(f"no built frontend in {GUI_DIST}: run `npm run build` in gui/ first")
if not (TOOLS / "tools.json").is_file():
    raise SystemExit(f"no tools in {TOOLS}: run packaging/fetch_tools.py first")

datas = [
    (str(GUI_DIST), "ui"),
    (str(TOOLS), "tools"),
    (str(ROOT / "udemy_downloader" / "templates"), "udemy_downloader/templates"),
]
datas += collect_data_files("demoji") + collect_data_files("pywidevine")

a = Analysis(
    [str(PACKAGING / "launcher.py")],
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
    icon=str(ICON),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="YouDemall Offline", upx=False)
shutil.copy2(EXE_CONFIG, Path(DISTPATH) / "YouDemall Offline" / EXE_CONFIG.name)
