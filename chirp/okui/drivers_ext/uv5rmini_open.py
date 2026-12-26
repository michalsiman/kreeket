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

* **Zóny** (firmware od v1.0.24): tabulka 4 KB na 0xC000 se čte za kanály a
  zapisuje jen při změně, až po kanálech (viz ``chirp.okui.zones``). Zápis
  na 0xC000 celou starou tabulku smaže, proto se po zápisu čte zpět.
  Starší firmware při čtení vrací samé 0xFF a zápis odmítne.

* Bluetooth LE: služba Nordic UART (6E400001-…), MTU 23 a jen spárovaný
  telefon/počítač (párování řeší ``chirp.okui.ble`` a aplikace pro Android).

Z firmwaru (MIT + Commons Clause) se nepřebírá žádný kód, jen fakta
o protokolu. V registru jako „Baofeng UV-5R Mini (Open-UV5R-Mini)“ (VARIANT),
MODEL zůstává „UV-5R Mini“, aby platily všechny modelové větve ovladače.
"""

import logging
import time

from chirp import chirp_common, directory, errors
from chirp.drivers import baofeng_common as bfc
from chirp.drivers import baofeng_uv17Pro as bf
from chirp.okui import zones
from chirp.okui.i18n import t

LOG = logging.getLogger(__name__)
ZONES_ADDR = 0xC000


@directory.register
class UV5RMiniOpen(bf.UV5RMini):
    """Baofeng UV-5R Mini s firmwarem Open-UV5R-Mini"""
    VARIANT = "Open-UV5R-Mini"

    # přes BLE stejně velké bloky jako přes kabel (viz docstring modulu)
    BLE_UP_BLOCK_SIZE = bf.UV5RMini.BLOCK_SIZE

    HAS_ZONES = True

    def download_function(self):
        try:
            return self._download_all()
        finally:
            self._end_session()

    def upload_function(self):
        try:
            data = bf.UV5RMini._upload(self)
            want = zones.get(self)
            if want is not None:
                self._write_zones(want)
            return data
        finally:
            self._end_session()

    def _end_session(self):
        """Příkaz „konec“. Bez něj rádio čeká v programování ještě 3 s
        a další čtení nebo zápis v té době skončí chybou."""
        try:
            bfc._rawsend(self, b"E")
        except Exception as exc:
            LOG.debug("konec programování: %s", exc)

    def _download_all(self):
        data = self._read_memory()
        # hned za kanály: po 3 s ticha rádio programování ukončí
        try:
            table = self._read_zone_table()
        except errors.RadioError as exc:
            LOG.warning("zóny se nepodařilo přečíst: %s", exc)
            return data
        found = zones.decode(table, self.CHANNELS)
        if found is None:
            LOG.warning("tabulka zón v rádiu je poškozená nebo neznámá")
        else:
            zones.put(self, found)
        return data

    def _read_memory(self):
        """Jako CHIRPové ``_download``, ale s kontrolou každé odpovědi."""
        bf._do_ident(self)
        status = chirp_common.Status()
        status.msg = "Cloning from radio..."
        status.cur, status.max = 0, self.MEM_TOTAL // self.BLOCK_SIZE
        self.status_fn(status)
        data = b""
        for start, size in zip(self.MEM_STARTS, self.MEM_SIZES):
            for addr in range(start, start + size, self.BLOCK_SIZE):
                data += self._read_block(addr)
                status.cur = len(data) // self.BLOCK_SIZE
                self.status_fn(status)
        return data

    def _read_block(self, addr):
        """Blok paměti; odpověď musí patřit k dotazu (R, adresa, délka).

        Když je k rádiu přes Bluetooth připojený i jiný program, odpovědi
        se pomíchají a bez kontroly by vznikl tiše poškozený obraz."""
        size = self.BLOCK_SIZE
        frame = self._make_read_frame(addr, size)
        for attempt in range(3):
            if attempt:
                time.sleep(0.5)
                self.pipe.reset_input_buffer()
            bfc._rawsend(self, frame)
            raw = bfc._rawrecv(self, size + 4)
            if raw[:4] == frame:
                return bf._crypt(self._encrsym, raw[4:])
            LOG.warning("blok %04x: cizí odpověď %s", addr, raw[:8].hex(" "))
        raise errors.RadioError(
            "Unexpected reply from the radio (block %04x). Is another "
            "program connected to it?" % addr)

    def _read_zone_table(self):
        table = self._read_block(ZONES_ADDR)
        if zones.is_blank(table):
            return table.ljust(zones.TABLE_SIZE, b"\xff")
        for off in range(self.BLOCK_SIZE, zones.TABLE_SIZE, self.BLOCK_SIZE):
            table += self._read_block(ZONES_ADDR + off)
        return table

    def _write_block(self, addr, data):
        """True = rádio blok přijalo."""
        bfc._rawsend(self, self._make_frame(
            b"W", addr, len(data), bf._crypt(self._encrsym, data)))
        return bfc._rawrecv(self, 1) == b"\x06"

    def _write_zones(self, want):
        size = self.BLOCK_SIZE
        old = self._read_zone_table()
        if zones.decode(old, self.CHANNELS) == want:
            return                       # beze změny: tabulky se nedotkneme
        if not zones.is_blank(old):
            LOG.info("původní tabulka zón: %s", old.rstrip(b"\xff").hex())
        new = zones.encode(want, self.CHANNELS)
        # hlavička první (smaže celý sektor), prázdné bloky netřeba posílat
        blocks = [off for off in range(0, len(new), size)
                  if off == 0 or new[off:off + size] != b"\xff" * size]
        for off in blocks:
            if not self._write_block(ZONES_ADDR + off, new[off:off + size]):
                raise errors.RadioError(
                    t("zone.err_fw") if off == 0 else t("zone.err_write"))
        if self._read_zone_table() != new:
            raise errors.RadioError(t("zone.err_write"))
        # Rádio zatím odpovídá z vyrovnávací paměti; do flash ji uloží po
        # 0,5 s ticha. Selhání pozná jen další zápis: pošleme stejný blok.
        time.sleep(0.8)
        off = blocks[-1]
        if off and not self._write_block(ZONES_ADDR + off,
                                         new[off:off + size]):
            raise errors.RadioError(t("zone.err_write"))

    @classmethod
    def match_model(cls, filedata, filename):
        # obraz bez metadat patří původnímu ovladači (rozložení je stejné)
        return False
