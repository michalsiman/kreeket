# KREEKET – Baofeng UV-5R Mini s firmwarem Open-UV5R-Mini
# Copyright (C) 2026 OK1SIM
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ovladač pro Baofeng UV-5R Mini s otevřeným firmwarem Open-UV5R-Mini
(https://github.com/MegaTheLEGEND/Open-UV5R-Mini).

Firmware mluví protokolem původního firmwaru (PROGRAMCOLORPROU, R/W bloky,
XOR) a má stejné rozložení paměti, takže ovladač je podtřídou CHIRPového
``UV5RMini`` a liší se jen tím, co firmware jinak přijímá:

* **Zápis po 64 B i přes Bluetooth.** Původní firmware chce přes BLE bloky
  po 128 B (CHIRP #12251), kratší úseky doplní výplní 0xFF. Open-UV5R-Mini
  přijme na 0x8000 (VFO) a 0x9000 (nastavení) jen přesně 64 B a jinak
  odpoví NAK (0x15) – zápis pak skončí „Bad ack writing block 8000“.
  Po 64 B zapisuje stejně jako přes kabel.

* Bluetooth LE: služba Nordic UART (6E400001-…), MTU 23 a jen spárovaný
  telefon/počítač (párování řeší ``chirp.okui.ble`` a aplikace pro Android).

Z firmwaru (MIT + Commons Clause) se nepřebírá žádný kód, jen fakta
o protokolu. V registru jako „Baofeng UV-5R Mini (Open-UV5R-Mini)“ (VARIANT),
MODEL zůstává „UV-5R Mini“, aby platily všechny modelové větve ovladače.
"""

from chirp import directory
from chirp.drivers import baofeng_uv17Pro as bf


@directory.register
class UV5RMiniOpen(bf.UV5RMini):
    """Baofeng UV-5R Mini s firmwarem Open-UV5R-Mini"""
    VARIANT = "Open-UV5R-Mini"

    # přes BLE stejně velké bloky jako přes kabel (viz docstring modulu)
    BLE_UP_BLOCK_SIZE = bf.UV5RMini.BLOCK_SIZE

    @classmethod
    def match_model(cls, filedata, filename):
        # obraz bez metadat patří původnímu ovladači (rozložení je stejné)
        return False
