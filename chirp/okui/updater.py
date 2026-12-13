# ChirpOK - automatická aktualizace
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Kontrola a stažení nové verze ChirpOK.

Aplikace si stáhne malý JSON ("appcast") s informací o nejnovější verzi
a porovná ji s běžící verzí. Pokud je novější, nabídne uživateli
aktualizaci. Vlastní instalace závisí na platformě (viz ``download_update``).

Adresa appcastu se nastavuje konstantou ``APPCAST_URL`` nebo proměnnou
prostředí ``CHIRPOK_APPCAST_URL``. Formát souboru::

    {
      "version": "0.2.0",
      "notes": "Co je nového…",
      "downloads": {
        "linux":   "https://…/ChirpOK-0.2.0.AppImage",
        "windows": "https://…/ChirpOK-0.2.0.exe",
        "macos":   "https://…/ChirpOK-0.2.0.dmg"
      }
    }
"""

from __future__ import annotations

import os
import platform
import re
from dataclasses import dataclass
from typing import Optional

import requests

from chirp.okui import APP_VERSION

# Výchozí adresa – nasměrujte na svůj server (např. vlastní VPS).
APPCAST_URL = os.environ.get(
    "CHIRPOK_APPCAST_URL",
    "https://ok1sim.cz/chirpok/appcast.json")

TIMEOUT = 8


@dataclass
class UpdateInfo:
    version: str
    notes: str = ""
    download_url: Optional[str] = None
    is_beta: bool = False


# ---- volba "nabízet beta verze" (ukládá se do konfigurace) -------------

def _beta_cfg_path():
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file("chirpok_beta")
    except Exception:
        return None


def beta_enabled() -> bool:
    p = _beta_cfg_path()
    if p and os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read().strip() == "1"
        except Exception:
            return False
    return False


def set_beta_enabled(on: bool) -> None:
    p = _beta_cfg_path()
    if p:
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write("1" if on else "0")
        except Exception:
            pass


def _platform_key() -> str:
    s = platform.system().lower()
    if s.startswith("win"):
        return "windows"
    if s == "darwin":
        return "macos"
    return "linux"


def _parse(v: str) -> tuple:
    """Rozloží verzi na porovnatelnou n-tici; předvydání (dev/rc) je nižší."""
    v = v.strip().lstrip("vV")
    m = re.match(r"(\d+(?:\.\d+)*)(.*)", v)
    if not m:
        return ((0,), 0)
    nums = tuple(int(x) for x in m.group(1).split("."))
    pre = 0 if not m.group(2) or m.group(2)[0] not in "-+abrc." else -1
    return (nums, pre)


def is_newer(candidate: str, current: str) -> bool:
    return _parse(candidate) > _parse(current)


def check_for_update(current: str = APP_VERSION,
                     url: str = APPCAST_URL,
                     allow_beta: Optional[bool] = None) -> Optional[UpdateInfo]:
    """Vrátí UpdateInfo, pokud je k dispozici novější verze, jinak None.

    Když ``allow_beta`` není zadáno, použije se uložená volba (``beta_enabled``).
    Při zapnutých beta verzích se bere v úvahu i blok ``"beta"`` v appcastu
    a nabídne se ta novější z (stabilní, beta).

    Při nedostupnosti serveru vrací None (tiše – aby to neotravovalo).
    """
    if allow_beta is None:
        allow_beta = beta_enabled()
    try:
        r = requests.get(url, timeout=TIMEOUT,
                         headers={"User-Agent": f"KREEKET/{current}"})
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None

    best = data
    best_ver = str(data.get("version", "")).strip()
    is_beta = False
    if allow_beta:
        beta = data.get("beta") or {}
        bver = str(beta.get("version", "")).strip()
        if bver and is_newer(bver, best_ver):
            best, best_ver, is_beta = beta, bver, True

    if not best_ver or not is_newer(best_ver, current):
        return None

    downloads = best.get("downloads") or {}
    return UpdateInfo(
        version=best_ver,
        notes=str(best.get("notes", "")),
        download_url=downloads.get(_platform_key()),
        is_beta=is_beta)


def download_update(info: UpdateInfo, dest_dir: str) -> str:
    """Stáhne instalační soubor nové verze do dest_dir a vrátí cestu k němu."""
    if not info.download_url:
        raise RuntimeError("Pro tuto platformu není k dispozici soubor "
                           "ke stažení.")
    os.makedirs(dest_dir, exist_ok=True)
    fname = os.path.basename(info.download_url.split("?")[0]) or "KREEKET-update"
    dest = os.path.join(dest_dir, fname)
    with requests.get(info.download_url, stream=True, timeout=60,
                      headers={"User-Agent": f"KREEKET/{APP_VERSION}"}) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
    try:
        os.chmod(dest, 0o755)
    except Exception:
        pass
    return dest
