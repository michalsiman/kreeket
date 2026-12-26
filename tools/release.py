#!/usr/bin/env python3
# KREEKET - podepsání vydání (spouští se LOKÁLNĚ u vydavatele)
# Copyright (C) 2026 OK1SIM · GPLv3
"""Podepíše vydání KREEKETu na GitHubu a zveřejní ho.

Postup vydání:
  1. zvýšit ``APP_VERSION`` v ``chirp/okui/__init__.py``, commit, push
  2. ``git tag vX.Y.Z[-beta.N] && git push origin vX.Y.Z…``
     → CI sestaví Linux/Windows/macOS a založí *koncept* (draft) vydání
  3. ``python tools/release.py sign vX.Y.Z… --publish``
     → stáhne balíčky z konceptu, spočítá SHA-256, vytvoří manifest
       ``kreeket-update.json``, podepíše ho soukromým klíčem (Ed25519),
       ověří podpis stejným kódem jako aplikace, nahraje manifest + podpis
       + SHA256SUMS.txt a vydání zveřejní.

Soukromé klíče jsou jen v ``~/.config/kreeket-release/`` (nikdy na GitHubu).
Další příkazy: ``keys`` (vypíše veřejné klíče), ``verify <tag>``.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

KEY_DIR = os.path.expanduser("~/.config/kreeket-release")
ASSET_RE = re.compile(
    r"^kreeket-(linux|windows|macos)-(x86_64|arm64)\.(tar\.gz|zip)$")


# vždy výslovně náš repozitář – v klonu je i remote „upstream" (CHIRP)
# a gh by bez -R mohl sáhnout na něj
REPO = os.environ.get("KREEKET_REPO", "michalsiman/kreeket")


def gh(*args, capture=True):
    r = subprocess.run(["gh", *args, "-R", REPO], check=True, text=True,
                       capture_output=capture)
    return r.stdout if capture else ""


def load_key(name):
    from cryptography.hazmat.primitives import serialization
    path = os.path.join(KEY_DIR, f"kreeket-{name}.pem")
    with open(path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), None)


def pub_b64(key):
    from cryptography.hazmat.primitives import serialization
    return base64.b64encode(key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest(version, prerelease, files):
    assets = {}
    for path in files:
        m = ASSET_RE.match(os.path.basename(path))
        if not m:
            continue
        assets[f"{m.group(1)}-{m.group(2)}"] = {
            "name": os.path.basename(path),
            "size": os.path.getsize(path),
            "sha256": sha256(path),
        }
    if not assets:
        raise SystemExit("Ve vydání nejsou žádné balíčky kreeket-*")
    return {
        "format": "kreeket-update",
        "schema": 1,
        "app": "KREEKET",
        "version": version,
        "prerelease": bool(prerelease),
        "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "assets": dict(sorted(assets.items())),
    }


def cmd_keys(_a):
    for name in ("primary", "backup"):
        try:
            print(name, pub_b64(load_key(name)))
        except FileNotFoundError:
            print(name, "(chybí)")


def fetch_assets(tag, assets, folder, tries=4):
    """Stáhne balíčky souběžně; hotové (podle otisku z GitHubu) přeskočí
    a po výpadku spojení opakuje jen chybějící."""
    os.makedirs(folder, exist_ok=True)
    # otisky umí jen API (gh release view je u starších verzí nevrací)
    digests = dict(line.split("\t") for line in subprocess.run(
        ["gh", "api", f"repos/{REPO}/releases", "-q",
         f'.[]|select(.tag_name=="{tag}")|.assets[]|[.name,.digest]|@tsv'],
        check=True, text=True, capture_output=True).stdout.splitlines())

    def good(x):
        path = os.path.join(folder, x["name"])
        return (os.path.exists(path) and os.path.getsize(path) == x["size"]
                and digests[x["name"]] == "sha256:" + sha256(path))

    def one(x):
        for i in range(tries):
            if good(x):
                return os.path.join(folder, x["name"])
            try:
                gh("release", "download", tag, "-p", x["name"], "-D", folder,
                   "--clobber")
            except subprocess.CalledProcessError:
                print(f"{x['name']}: pokus {i + 1} selhal", flush=True)
        if good(x):
            return os.path.join(folder, x["name"])
        raise SystemExit(f"{x['name']}: nepodařilo se stáhnout")

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(one, assets))


def cmd_sign(a):
    from chirp.okui import updater
    tag = a.tag
    version = tag.lstrip("vV")
    info = json.loads(gh("release", "view", tag, "--json",
                         "assets,isDraft,isPrerelease,tagName"))
    with tempfile.TemporaryDirectory(prefix="kreeket-sign-") as tmp:
        names = [x["name"] for x in info["assets"]
                 if ASSET_RE.match(x["name"])]
        print("Balíčky:", ", ".join(names) or "—")
        files = fetch_assets(tag, [x for x in info["assets"]
                                   if x["name"] in names], a.dir or tmp)
        manifest = build_manifest(version, info["isPrerelease"], files)
        data = (json.dumps(manifest, indent=2, ensure_ascii=False)
                + "\n").encode("utf-8")
        key = load_key(a.key)
        sig = base64.b64encode(key.sign(data)) + b"\n"
        # ověření stejným kódem a klíči, jaké má aplikace
        used = updater.verify_signature(data, sig)
        updater.parse_manifest(data)
        print(f"Podpis ověřen (klíč {used}).")
        mpath = os.path.join(tmp, updater.MANIFEST_NAME)
        spath = os.path.join(tmp, updater.SIG_NAME)
        sums = os.path.join(tmp, "SHA256SUMS.txt")
        with open(mpath, "wb") as f:
            f.write(data)
        with open(spath, "wb") as f:
            f.write(sig)
        with open(sums, "w", encoding="utf-8") as f:
            for v in manifest["assets"].values():
                f.write(f"{v['sha256']}  {v['name']}\n")
        gh("release", "upload", tag, mpath, spath, sums, "--clobber")
        print(json.dumps(manifest, indent=2))
    if a.publish:
        args = ["release", "edit", tag, "--draft=false"]
        gh(*args)
        print(f"Vydání {tag} zveřejněno.")


def cmd_verify(a):
    from chirp.okui import updater
    with tempfile.TemporaryDirectory(prefix="kreeket-verify-") as tmp:
        gh("release", "download", a.tag, "-p", updater.MANIFEST_NAME,
           "-p", updater.SIG_NAME, "-D", tmp)
        data = open(os.path.join(tmp, updater.MANIFEST_NAME), "rb").read()
        sig = open(os.path.join(tmp, updater.SIG_NAME), "rb").read()
        m = updater.load_verified_manifest(data, sig)
        print("OK", m["version"], ", ".join(m["assets"]))


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawTextHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keys").set_defaults(fn=cmd_keys)
    s = sub.add_parser("sign")
    s.add_argument("tag")
    s.add_argument("--key", default="primary", choices=["primary", "backup"])
    s.add_argument("--publish", action="store_true",
                   help="po podpisu vydání zveřejnit (zrušit koncept)")
    s.add_argument("--dir", help="složka pro balíčky; při opakování se "
                   "stáhnou jen chybějící")
    s.set_defaults(fn=cmd_sign)
    v = sub.add_parser("verify")
    v.add_argument("tag")
    v.set_defaults(fn=cmd_verify)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
