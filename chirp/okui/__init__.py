# ChirpOK - moderní GUI nad jádrem CHIRP pro programování radiostanic
# Copyright (C) 2026 OK1SIM
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ChirpOK je fork projektu CHIRP (https://chirpmyradio.com), autor Dan Smith
# (KK7DS) a přispěvatelé CHIRP. Toto je odvozené dílo pod licencí GPLv3.

"""ChirpOK - moderní nástroj pro programování radiostanic."""

APP_NAME = "ChirpOK"
APP_VERSION = "0.1.0-dev"


def run():
    """Vstupní bod konzolového příkazu ``chirpok``."""
    import os
    from chirp.okui import singleton
    if not singleton.acquire():
        print("ChirpOK už běží – druhá instance se nespustí "
              "(zápis do radia přes USB vyžaduje jen jednu instanci).")
        return
    from chirp.okui import compat
    compat.ensure()
    from chirp.okui.app import main
    import flet as ft
    assets = os.path.join(os.path.dirname(__file__), "assets")
    try:
        ft.run(main, assets_dir=assets)
    finally:
        singleton.release()
