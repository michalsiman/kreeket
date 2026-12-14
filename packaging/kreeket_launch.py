#!/usr/bin/env python3
# KREEKET - vstupní skript pro zabalený (PyInstaller) build.
# Copyright (C) 2026 OK1SIM · GPLv3 (fork CHIRP, KK7DS a přispěvatelé).
"""Spouštěč KREEKETu pro zamražené buildy.

PyInstaller potřebuje skutečný skript; ten jen zavolá ``chirp.okui.run``.
``multiprocessing.freeze_support()`` brání tomu, aby se na Windows znovu
spustilo celé GUI, kdyby něco použilo multiprocessing.
"""
import multiprocessing


def _main() -> None:
    from chirp.okui import run
    run()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    _main()
