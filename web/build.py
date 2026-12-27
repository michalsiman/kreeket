#!/usr/bin/env python3
# KREEKET Web - sestavení statického webu (GitHub Pages)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING).
"""Sestaví složku webu:

* aplikaci z ``web/app`` (HTML, CSS, JS, propojení s Pythonem),
* ``chirp.whl``: zip s Python kódem jádra CHIRP a ``chirp.okui`` (z gitu,
  bez GUI wx/Qt, obrázků a překladů gettext), který se v prohlížeči rozbalí,
* ``pyodide/``: Python pro prohlížeč (WebAssembly), stažený z oficiálního
  vydání a ověřený pevným otiskem SHA-256 (žádné cizí CDN za běhu),
* ``blocks.zip``: aktuální knihovna bloků z kreeket-blocks,
* ``version.json``.

Použití:  python web/build.py [--out web/_site] [--blocks-dir DIR] [--serve]
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PYODIDE_VERSION = "0.27.2"
PYODIDE_URL = ("https://github.com/pyodide/pyodide/releases/download/"
               f"{PYODIDE_VERSION}/pyodide-core-{PYODIDE_VERSION}.tar.bz2")
PYODIDE_SHA256 = ("0ca72c466059d9b9c1b974a60586dd07"
                  "f7b861088087fed0e03f898f737d566f")
PYODIDE_FILES = ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm",
                 "python_stdlib.zip", "pyodide-lock.json", "package.json")
BLOCKS_URL = ("https://github.com/michalsiman/kreeket-blocks/archive/"
              "refs/heads/main.zip")

# co z balíčku chirp do prohlížeče nepatří
EXCLUDE = re.compile(r"^chirp/(wxui/|locale/|share/|okui/assets/|okui/qt_\w+\.py$)")


def _download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "kreeket-web-build"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _cached(name: str, url: str) -> bytes:
    cache = os.path.join(HERE, ".cache")
    os.makedirs(cache, exist_ok=True)
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        print("  stahuji", url)
        data = _download(url)
        with open(path, "wb") as f:
            f.write(data)
    with open(path, "rb") as f:
        return f.read()


def build_core(out: str) -> int:
    files = [f for f in subprocess.run(
        ["git", "ls-files", "-z", "chirp"], cwd=ROOT, check=True,
        capture_output=True, text=True).stdout.split("\0") if f]
    n = 0
    with zipfile.ZipFile(os.path.join(out, "chirp.whl"), "w",
                         zipfile.ZIP_DEFLATED) as zf:
        for rel in sorted(files):
            if EXCLUDE.match(rel):
                continue
            if not (rel.endswith(".py") or rel.startswith("chirp/stock_configs/")):
                continue
            zf.write(os.path.join(ROOT, rel), rel)
            n += 1
    return n


def build_pyodide(out: str) -> None:
    blob = _cached(f"pyodide-core-{PYODIDE_VERSION}.tar.bz2", PYODIDE_URL)
    digest = hashlib.sha256(blob).hexdigest()
    if digest != PYODIDE_SHA256:
        sys.exit(f"Pyodide: nesouhlasí SHA-256 ({digest}) – build zastaven")
    dest = os.path.join(out, "pyodide")
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:bz2") as tf:
        for name in PYODIDE_FILES:
            member = tf.getmember(f"pyodide/{name}")
            with tf.extractfile(member) as src, \
                    open(os.path.join(dest, name), "wb") as dst:
                shutil.copyfileobj(src, dst)


def build_blocks(out: str, blocks_dir: str | None) -> None:
    target = os.path.join(out, "blocks.zip")
    if blocks_dir:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            base = os.path.join(blocks_dir, "blocks")
            for dirpath, _dirs, names in os.walk(base):
                for name in sorted(names):
                    if name.endswith(".json"):
                        full = os.path.join(dirpath, name)
                        rel = os.path.relpath(full, blocks_dir)
                        zf.write(full, "kreeket-blocks-main/" + rel)
    else:
        with open(target, "wb") as f:
            f.write(_download(BLOCKS_URL))


def build_themes(out: str) -> None:
    """themes.css ze všech barevných schémat desktopu (chirp/okui/theme.py)
    + themes.json (pořadí a názvy pro přepínač)."""
    sys.path.insert(0, ROOT)
    from chirp.okui import theme
    var = {"BG": "bg", "PANEL": "panel", "HEADER": "header", "ELEV": "elev",
           "LINE": "line", "LINE_SOFT": "line-soft", "TEXT": "text",
           "DIM": "dim", "FAINT": "faint", "ACCENT": "accent",
           "ACCENT_BG": "accent-bg", "HOVER": "hover", "WARNING": "warn",
           "ERROR": "err", "OK": "ok"}
    css = ["/* vygenerováno z chirp/okui/theme.py (web/build.py) */"]
    for name, (pal, dark) in theme.THEMES.items():
        body = " ".join(f"--{v}: {pal[k]};" for k, v in var.items())
        css.append(f'[data-theme="{name}"] {{ {body} color-scheme: {"dark" if dark else "light"}; }}')
    with open(os.path.join(out, "themes.css"), "w", encoding="utf-8") as f:
        f.write("\n".join(css) + "\n")
    with open(os.path.join(out, "themes.json"), "w", encoding="utf-8") as f:
        json.dump({"order": theme.THEME_ORDER, "labels": theme.THEME_LABELS,
                   "dark": {n: d for n, (_p, d) in theme.THEMES.items()}}, f)


def build_blankable(out: str) -> None:
    """blankable.json = modely, pro které jde prázdný obraz (značka ✓ jako na
    desktopu). Výpočet projde všechny ovladače (~100 s), proto se výsledek
    drží v mezipaměti podle otisku zdrojů ovladačů a backend.py."""
    h = hashlib.sha256()
    for d in ("chirp/drivers", "chirp/okui/drivers_ext"):
        for name in sorted(os.listdir(os.path.join(ROOT, d))):
            if name.endswith(".py"):
                with open(os.path.join(ROOT, d, name), "rb") as f:
                    h.update(name.encode() + f.read())
    for p in ("chirp/okui/backend.py", "chirp/okui/comm.py"):
        with open(os.path.join(ROOT, p), "rb") as f:
            h.update(f.read())
    key = h.hexdigest()[:16]
    cache_dir = os.path.join(os.path.expanduser("~"), ".cache", "kreeket-web")
    cache = os.path.join(cache_dir, f"blankable-{key}.json")
    data = None
    if os.path.exists(cache):
        with open(cache, encoding="utf-8") as f:
            data = json.load(f)
    if data is None:
        code = ("import json,sys,logging; logging.disable(logging.CRITICAL);"
                "sys.path.insert(0, sys.argv[1]);"
                "from chirp.okui import backend;"
                "print(json.dumps(backend.blankable_idents()[1]))")
        r = subprocess.run([sys.executable, "-c", code, ROOT], cwd=ROOT,
                           capture_output=True, text=True)
        try:
            data = json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            print("  ! blankable.json: výpočet selhal – web bez značky ✓")
            print(r.stderr[-800:])
            data = []
        if data:
            os.makedirs(cache_dir, exist_ok=True)
            with open(cache, "w", encoding="utf-8") as f:
                json.dump(data, f)
    with open(os.path.join(out, "blankable.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)
    print(f"  prázdný obraz: {len(data)} modelů")


# soubory aplikace, které dostanou ?v=<otisk buildu>: GitHub Pages dovolí
# prohlížeči držet soubory 10 minut, bez otisku by se po nasazení mohla
# smíchat nová stránka se starým jádrem (nebo naopak)
VERSIONED = ["app.css", "themes.css", "mobile.css", "desktop.css", "mobile.js", "history.js", "themes.json", "web_strings.js", "compat.js", "serial.js", "app.js",
             "kreeket_web.py", "chirp.whl", "blocks.zip", "version.json", "blankable.json"]


def stamp_build(out: str) -> str:
    h = hashlib.sha256()
    for name in VERSIONED:
        path = os.path.join(out, name)
        if os.path.exists(path):
            with open(path, "rb") as f:
                h.update(name.encode() + b"\0" + f.read())
    build = h.hexdigest()[:12]
    path = os.path.join(out, "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    for name in ("app.css", "themes.css", "mobile.css", "desktop.css", "mobile.js", "history.js", "web_strings.js", "compat.js", "serial.js", "app.js"):
        for attr in ("href", "src"):
            html = html.replace(f'{attr}="{name}"', f'{attr}="{name}?v={build}"')
    html = html.replace("<head>", f'<head>\n<meta name="kreeket-build" content="{build}">', 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return build


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "_site"))
    ap.add_argument("--blocks-dir", help="lokální klon kreeket-blocks")
    ap.add_argument("--serve", action="store_true", help="spustit lokální server")
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for name in os.listdir(os.path.join(HERE, "app")):
        if not name.startswith(".") and os.path.isfile(os.path.join(HERE, "app", name)):
            shutil.copy2(os.path.join(HERE, "app", name), out)
    shutil.copy2(os.path.join(ROOT, "chirp", "okui", "assets", "icon_256.png"),
                 os.path.join(out, "icon.png"))
    n = build_core(out)
    print(f"  jádro: {n} souborů")
    build_pyodide(out)
    build_blocks(out, args.blocks_dir)
    with open(os.path.join(ROOT, "chirp", "okui", "__init__.py"),
              encoding="utf-8") as f:
        APP_VERSION = re.search(r'APP_VERSION = "([^"]+)"', f.read()).group(1)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                            capture_output=True, text=True).stdout.strip()
    with open(os.path.join(out, "version.json"), "w") as f:
        json.dump({"version": APP_VERSION, "commit": commit,
                   "built": datetime.date.today().isoformat()}, f)
    build_themes(out)
    build_blankable(out)
    stamp_build(out)
    open(os.path.join(out, ".nojekyll"), "w").close()
    total = sum(os.path.getsize(os.path.join(d, f))
                for d, _, fs in os.walk(out) for f in fs)
    print(f"Hotovo: {out} ({total / 1e6:.1f} MB)")
    if args.serve:
        import http.server
        import functools
        handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                    directory=out)
        print("http://127.0.0.1:8765/")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8765),
                                        handler).serve_forever()


if __name__ == "__main__":
    main()
