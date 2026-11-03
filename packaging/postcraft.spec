# PyInstaller build for Postcraft.exe (Python bundled inside).
# Build:  pyinstaller packaging/postcraft.spec --noconfirm
# Output: dist/Postcraft/  (the installer packs this folder)

import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "postcraft_app.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "web", "dist"), os.path.join("web", "dist"))],
    hiddenimports=[
        *collect_submodules("uvicorn"),  # uvicorn picks its parts at runtime
        "pystray._win32",
        "python_multipart",
    ],
    excludes=["tkinter", "pytest", "playwright"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Postcraft",
    icon=os.path.join(SPECPATH, "postcraft.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
    console=False,  # no black window
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Postcraft", upx=False)
