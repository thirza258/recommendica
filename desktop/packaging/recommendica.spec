# PyInstaller build of Recommendica Desktop.
#
# From desktop/, with the package installed (pip install -e .) and the editor
# page built and copied into the package:
#
#     (cd ../frontend && npm run build:desktop)
#     python -c "import shutil; shutil.copytree('../frontend/dist-desktop', 'recommendica_desktop/web', dirs_exist_ok=True)"
#     pyinstaller --noconfirm packaging/recommendica.spec
#
# The result is dist/Recommendica.app on macOS and dist/Recommendica/ on
# Windows and Linux. `Recommendica --self-test` checks a build.

import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent
WEB = ROOT / "recommendica_desktop" / "web"
if not (WEB / "desktop.html").is_file():
    raise SystemExit(f"{WEB} has no desktop.html: build the editor page and copy frontend/dist-desktop there first.")
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "recommendica_desktop" / "__init__.py").read_text()).group(1)

a = Analysis(
    [str(ROOT / "packaging" / "launch.py")],
    pathex=[str(ROOT)],
    datas=[(str(WEB), "recommendica_desktop/web")],
    hiddenimports=collect_submodules("recommendica_desktop"),
    excludes=["tkinter", "pytest", "pyflakes"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Recommendica",
    console=False,
    debug=False,
    strip=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Recommendica")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Recommendica.app",
        bundle_identifier="id.nevatal.recommendica.desktop",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Recommendica",
            "CFBundleShortVersionString": VERSION,
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": False,
            "LSMinimumSystemVersion": "12.0",
        },
    )
