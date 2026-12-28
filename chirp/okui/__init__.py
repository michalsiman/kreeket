# KREEKET - moderní GUI nad jádrem CHIRP pro programování radiostanic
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
# KREEKET je fork projektu CHIRP (https://chirpmyradio.com), autor Dan Smith
# (KK7DS) a přispěvatelé CHIRP. Toto je odvozené dílo pod licencí GPLv3.

"""KREEKET - moderní nástroj pro programování radiostanic."""

APP_NAME = "KREEKET"
APP_VERSION = "0.2.0-beta.12"


def _pop_arg(argv, name, has_value=False):
    """Odebere přepínač z argv; vrátí jeho hodnotu (nebo True / None)."""
    for i, a in enumerate(list(argv)):
        if a == name:
            del argv[i]
            if has_value:
                return argv.pop(i) if i < len(argv) else None
            return True
        if has_value and a.startswith(name + "="):
            del argv[i]
            return a.split("=", 1)[1]
    return None


def selftest(result_path=None) -> int:
    """Kontrola zabaleného buildu (CI): ovladače, podpisy aktualizací, okno.

    Výsledek zapíše i do souboru (na Windows nemá GUI build konzoli)."""
    import os
    import traceback
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    # testovací okno se hned zavře – bez kontroly aktualizací na pozadí
    os.environ.setdefault("KREEKET_NO_UPDATE_CHECK", "1")
    lines = []
    code = 0
    try:
        from chirp.okui import compat
        compat.ensure()
        from chirp import directory
        directory.import_drivers()
        from chirp.okui import comm, updater
        comm.register_ext_drivers()
        n = len(directory.DRV_TO_RADIO)
        lines.append(f"drivers={n}")
        assert n > 300, "too few drivers"
        try:
            updater.verify_signature(b"x", b"A" * 88)
            raise AssertionError("bad signature accepted")
        except updater.UpdateError as exc:
            assert exc.code == "bad_signature"
        lines.append(f"update_keys={len(updater._public_keys())}")
        lines.append(f"platform={updater.platform_key()}")
        lines.append(f"install_root={updater.install_root()}")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from chirp.okui import qt_app
        win = qt_app.KreeketWindow()
        win.close()
        del app
        lines.append(f"version={APP_VERSION}")
        lines.append("SELFTEST OK")
    except Exception:
        code = 1
        lines.append("SELFTEST FAILED")
        lines.append(traceback.format_exc())
    text = "\n".join(lines)
    print(text)
    if result_path:
        try:
            with open(result_path, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
    return code


def run():
    """Vstupní bod konzolového příkazu ``kreeket``."""
    import sys
    argv = sys.argv
    if any(a == "--selftest" or a.startswith("--selftest=") for a in argv):
        out = None
        for a in argv:
            if a.startswith("--selftest="):
                out = a.split("=", 1)[1]
        sys.exit(selftest(out))
    scan = [a for a in argv if a.startswith("--blankable-scan=")]
    if scan:      # pomocný proces okna (viz backend.blankable_idents_subprocess)
        import logging
        import os
        import warnings
        try:
            os.nice(10)                    # ať má okno přednost
        except (AttributeError, OSError):
            pass
        logging.disable(logging.CRITICAL)  # tisíce řádků ladění z ovladačů
        warnings.simplefilter("ignore")
        from chirp.okui import compat, backend
        compat.ensure()
        sys.exit(backend.blankable_scan_to_file(scan[0].split("=", 1)[1]))
    # po aktualizaci: počkej, až stará verze skončí (uvolní zámek i soubory)
    wait_pid = _pop_arg(argv, "--wait-for-pid", has_value=True)
    if wait_pid and wait_pid.isdigit():
        from chirp.okui import updater
        updater.wait_for_pid(int(wait_pid))
    os_env = __import__("os").environ
    upd_from = _pop_arg(argv, "--updated-from", has_value=True)
    if upd_from:
        os_env["KREEKET_UPDATED_FROM"] = upd_from
    if _pop_arg(argv, "--update-failed"):
        os_env["KREEKET_UPDATE_FAILED"] = "1"
    try:
        from chirp.okui import paths
        paths.migrate_legacy()    # ~/ChirpOK a chirpok_* ze starších verzí
    except Exception:
        pass
    from chirp.okui import singleton
    if not singleton.acquire():
        print("KREEKET už běží – druhá instance se nespustí "
              "(zápis do radia přes USB vyžaduje jen jednu instanci).")
        return
    try:
        from chirp.okui import updater
        updater.cleanup_leftovers()          # zbytky po minulé aktualizaci
    except Exception:
        pass
    from chirp.okui import compat
    compat.ensure()
    from chirp.okui.qt_app import main
    try:
        main()
    finally:
        singleton.release()
