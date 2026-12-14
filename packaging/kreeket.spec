# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec pro KREEKET (onedir build pro Linux i Windows).
# Build:  pyinstaller packaging/kreeket.spec   (z kořene projektu)
import os
from PyInstaller.utils.hooks import (collect_submodules, collect_data_files,
                                     collect_all)

ROOT = os.path.dirname(os.path.abspath(SPECPATH))      # kořen projektu
ICON_ICO = os.path.join(ROOT, "chirp", "okui", "assets", "kreeket.ico")

# --- moduly, které se importují dynamicky (podle jména), musí být v bundlu ---
hiddenimports = []
hiddenimports += collect_submodules("chirp.drivers")       # 215 ovladačů
hiddenimports += collect_submodules("chirp.okui")          # vč. drivers_ext
hiddenimports += ["serial", "serial.tools.list_ports", "certifi", "yaml"]

# --- datové soubory ---
datas = []
# .py ovladačů přibalíme i jako data, aby fungoval glob v chirp/drivers/__init__
# (sestaví __all__) i glob v directory.import_drivers na Linuxu
datas += collect_data_files("chirp.drivers", include_py_files=True)
datas += collect_data_files("chirp.okui")                  # ikony/assety
datas += collect_data_files("chirp", includes=["stock_configs/*", "share/*",
                                               "locale/**/*"])
datas += collect_data_files("certifi")

# --- bleak (Bluetooth LE) – platformní backendy a jejich data ---
binaries = []
for _pkg in ("bleak",):
    _d, _b, _h = collect_all(_pkg)
    datas += _d
    binaries += _b
    hiddenimports += _h

a = Analysis(
    [os.path.join(ROOT, "packaging", "kreeket_launch.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["wx", "chirp.wxui", "tkinter", "PyQt5", "PyQt6", "PySide2",
              "matplotlib", "pytest", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="kreeket",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON_ICO if os.path.exists(ICON_ICO) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="kreeket",
)
