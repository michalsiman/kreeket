#!/usr/bin/env python3
# KREEKET pro Android – příprava zdrojů pro Gradle
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
"""Sestaví web (web/build.py) a z výsledku připraví:

* ``app/src/main/assets/web/`` – webové UI bez Pyodide, s ``android.js``,
* ``app/src/main/python-gen/`` – jádro CHIRPu (stejné jako chirp.whl webu)
  a ``kreeket_web.py``; Chaquopy je zkompiluje do .pyc.

Použití: ``python3 android/prepare.py [--blocks-dir ~/src/kreeket-blocks]``
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ASSETS = os.path.join(HERE, "app", "src", "main", "assets", "web")
PYGEN = os.path.join(HERE, "app", "src", "main", "python-gen")
SKIP = {"pyodide", "chirp.whl", "kreeket_web.py", ".nojekyll"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks-dir", help="lokální klon kreeket-blocks")
    ap.add_argument("--python", default=sys.executable, help="Python pro web/build.py")
    args = ap.parse_args()

    site = os.path.join(HERE, "build", "site")
    cmd = [args.python, os.path.join(ROOT, "web", "build.py"), "--out", site]
    if args.blocks_dir:
        cmd += ["--blocks-dir", args.blocks_dir]
    subprocess.run(cmd, check=True)

    shutil.rmtree(ASSETS, ignore_errors=True)
    os.makedirs(ASSETS)
    for name in os.listdir(site):
        if name in SKIP:
            continue
        src = os.path.join(site, name)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(ASSETS, name))
        else:
            shutil.copy2(src, ASSETS)

    # index.html: bez Pyodide, s mostem do nativní aplikace
    path = os.path.join(ASSETS, "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    html, n = re.subn(r'<script src="pyodide/pyodide\.js[^"]*"></script>\n?', "", html)
    assert n == 1, "pyodide script tag nenalezen"
    m = re.search(r'<script src="serial\.js(\?v=[^"]*)?"></script>\n', html)
    assert m, "serial.js script tag nenalezen"
    tag = f'<script src="android.js{m.group(1) or ""}"></script>\n'
    html = html[:m.end()] + tag + html[m.end():]
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)

    # jádro: přesně to, co dostává web (chirp.whl z git ls-files)
    shutil.rmtree(PYGEN, ignore_errors=True)
    os.makedirs(PYGEN)
    with zipfile.ZipFile(os.path.join(site, "chirp.whl")) as z:
        members = [n for n in z.namelist() if n.startswith("chirp/")]
        z.extractall(PYGEN, members)
    shutil.copy2(os.path.join(ROOT, "web", "app", "kreeket_web.py"), PYGEN)
    # v APK nejsou .py soubory (jen .pyc v archivu) → seznam ovladačů staticky,
    # stejně jako ve frozen buildu pro Windows
    ddir = os.path.join(PYGEN, "chirp", "drivers")
    mods = sorted(f[:-3] for f in os.listdir(ddir) if f.endswith(".py") and not f.startswith("__"))
    with open(os.path.join(ddir, "__init__.py"), "w", encoding="utf-8") as f:
        f.write("# generuje android/prepare.py – statický seznam ovladačů\n")
        f.write("__all__ = %r\n" % mods)
    n_py = sum(len([f for f in fs if f.endswith(".py")]) for _, _, fs in os.walk(PYGEN))
    print(f"Android: web → {ASSETS}, jádro {n_py} .py → {PYGEN}")


if __name__ == "__main__":
    main()
