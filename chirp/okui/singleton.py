# KREEKET - kontrola jediné instance
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Zajištění, že běží jen jedna instance KREEKET.

Důvod: zápis do radia přes USB/sériový port – dvě současně běžící instance
by se mohly plést a kolidovat. Zámek je nad souborem pomocí ``flock`` (Unix),
takže se uvolní i při pádu procesu (žádné osiřelé zámky). Na platformách bez
``fcntl`` (Windows) se kontrola zatím přeskočí a spuštění se nebrání.
"""

from __future__ import annotations

import os

# Zámkový deskriptor se drží otevřený po celou dobu běhu procesu.
_lock_fd = None


def _lock_path() -> str:
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file("kreeket.lock")
    except Exception:
        return os.path.join(os.path.expanduser("~"), ".kreeket.lock")


def acquire() -> bool:
    """Zkusí získat zámek jediné instance.

    Vrací True, když tato instance smí běžet, False když už jiná běží.
    """
    global _lock_fd
    try:
        import fcntl
    except ImportError:
        # Windows apod. – zámek přes flock není; neblokujeme spuštění.
        return True

    path = _lock_path()
    try:
        fd = open(path, "w")
    except Exception:
        # Když nejde ani otevřít zámkový soubor, raději nebránit startu.
        return True

    try:
        fcntl.flock(fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fd.close()
        return False

    try:
        fd.seek(0)
        fd.truncate()
        fd.write(str(os.getpid()))
        fd.flush()
    except Exception:
        pass

    _lock_fd = fd  # držet otevřené, aby zámek platil
    return True


def release() -> None:
    """Uvolní zámek (volitelné – OS ho uvolní i sám při ukončení procesu)."""
    global _lock_fd
    if _lock_fd is not None:
        try:
            _lock_fd.close()
        except Exception:
            pass
        _lock_fd = None
