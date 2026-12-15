# KREEKET - umístění dokumentů a konfigurace
# Copyright (C) 2026 OK1SIM · GPLv3 (fork CHIRP, KK7DS a přispěvatelé).
"""Kde KREEKET ukládá obrazy a nastavení.

- obrazy a seznamy: ``~/KREEKET`` (``docs_dir()``),
- nastavení: soubory ``kreeket_*`` v konfigurační složce CHIRPu
  (``config_file()``).

Starší verze (pracovní název ChirpOK) používaly ``~/ChirpOK`` a soubory
``chirpok_*``. ``migrate_legacy()`` je při startu jednou přejmenuje, takže
uživatel o nic nepřijde a nic se nezdvojí.
"""

import glob
import logging
import os

LOG = logging.getLogger(__name__)

DOCS_NAME = "KREEKET"
CFG_PREFIX = "kreeket_"
_OLD_DOCS = "ChirpOK"
_OLD_PREFIX = "chirpok_"


def docs_dir(create: bool = False) -> str:
    """Složka pro obrazy načtené z rádia a nové seznamy."""
    d = os.path.join(os.path.expanduser("~"), DOCS_NAME)
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def config_dir() -> str | None:
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_dir()
    except Exception:
        return None


def config_file(name: str) -> str | None:
    """Plná cesta ke konfiguračnímu souboru KREEKETu (``kreeket_<name>``)."""
    d = config_dir()
    if not d:
        return None
    if not name.startswith(CFG_PREFIX):
        name = CFG_PREFIX + name
    return os.path.join(d, name)


def migrate_legacy(home: str | None = None, cfg: str | None = None) -> list:
    """Přejmenuje složku a nastavení ze staré verze. Vrací provedené přesuny.

    Nic nepřepisuje: když nové jméno už existuje, staré zůstane, jak je.
    """
    moved = []
    home = home or os.path.expanduser("~")
    old = os.path.join(home, _OLD_DOCS)
    new = os.path.join(home, DOCS_NAME)
    # „KREEKET“ a „ChirpOK“ se liší i bez ohledu na velikost písmen,
    # takže na Windows/macOS nejde o tutéž složku
    if os.path.isdir(old) and os.path.isdir(new) and not os.listdir(new):
        try:
            os.rmdir(new)            # prázdná nová složka nevadí
        except OSError:
            pass
    if os.path.isdir(old) and not os.path.lexists(new):
        try:
            os.rename(old, new)
            moved.append((old, new))
        except OSError as exc:
            LOG.warning("Nelze přejmenovat %s: %s", old, exc)
    cfg = cfg or config_dir()
    if cfg and os.path.isdir(cfg):
        for src in glob.glob(os.path.join(cfg, _OLD_PREFIX + "*")):
            dst = os.path.join(cfg, CFG_PREFIX
                               + os.path.basename(src)[len(_OLD_PREFIX):])
            if os.path.lexists(dst):
                continue
            try:
                os.rename(src, dst)
                moved.append((src, dst))
            except OSError as exc:
                LOG.warning("Nelze přejmenovat %s: %s", src, exc)
        stale = os.path.join(cfg, "chirpok.lock")   # zámek staré verze
        if os.path.exists(stale):
            try:
                os.remove(stale)
            except OSError:
                pass
    return moved
