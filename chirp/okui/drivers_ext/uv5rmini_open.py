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

* **Volby kanálu navíc:** bajty 16–19 záznamu kanálu (16 režim aplikace,
  17 modulace/režim/krok, 18 squelch, 19 kontrolní 0x5A ^ součet). Krok 15
  a squelch 15 znamenají „podle rádia“. CHIRP tyto bajty při každém zápisu
  kanálu maže, tady se zachovají a jdou upravit.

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
from chirp.settings import RadioSetting, RadioSettingGroup, \
    RadioSettingValueList
from chirp.okui.i18n import t

LOG = logging.getLogger(__name__)
ZONES_ADDR = 0xC000

# Volby kanálu navíc: název → (popisek, možnosti); „—“ = podle rádia
_DEF = "—"
_STEPS = ["2.5", "5", "6.25", "10", "12.5", "20", "25", "50", "100"]
_CH_EXT = {
    "ow_squelch": ("Channel squelch", [_DEF] + [str(i) for i in range(10)]),
    "ow_step": ("Channel step (kHz)", [_DEF] + _STEPS),
    "ow_mod": ("Channel modulation", ["AUTO", "FM", "AM", "USB"]),
}


def _ext_decode(raw):
    """4 bajty → (režim, jeho varianta, indexy voleb podle _CH_EXT)."""
    if raw[3] != 0x5A ^ (sum(raw[:3]) & 0xFF):
        return 0, 0, {"ow_squelch": 0, "ow_step": 0, "ow_mod": 0}
    sq, step = raw[2] & 15, raw[1] >> 4
    return raw[0], raw[1] >> 2 & 3, {
        "ow_squelch": sq + 1 if sq <= 9 else 0,
        "ow_step": step + 1 if step < len(_STEPS) else 0,
        "ow_mod": raw[1] & 3}


def _ext_encode(mode, variant, idx):
    if not (mode or variant or any(idx.values())):
        return b"\xff" * 4               # nic navíc, jako po zápisu z CHIRPu
    b17 = idx["ow_mod"] | variant << 2 | ((idx["ow_step"] - 1) & 15) << 4
    b18 = (idx["ow_squelch"] - 1) & 15
    return bytes([mode, b17, b18, 0x5A ^ ((mode + b17 + b18) & 0xFF)])


@directory.register
class UV5RMiniOpen(bf.UV5RMini):
    """Baofeng UV-5R Mini s firmwarem Open-UV5R-Mini"""
    VARIANT = "Open-UV5R-Mini"

    # přes BLE stejně velké bloky jako přes kabel (viz docstring modulu)
    BLE_UP_BLOCK_SIZE = bf.UV5RMini.BLOCK_SIZE

    HAS_ZONES = True

    def get_memory(self, number):
        mem = super().get_memory(number)
        if mem.empty:
            return mem
        at = (number - 1) * 32 + 16
        mode, variant, idx = _ext_decode(bytes(self._mmap[at:at + 4]))
        for name, (label, options) in _CH_EXT.items():
            mem.extra.append(RadioSetting(name, label, RadioSettingValueList(
                options, current_index=idx[name])))
        # režim aplikace (např. digitální) neupravujeme, jen jde s kanálem
        # (Memory.__setattr__ neznámé atributy odmítá)
        object.__setattr__(mem, "ow_mode", (mode, variant))
        return mem

    def set_memory(self, mem):
        extra = mem.extra
        idx = dict.fromkeys(_CH_EXT, 0)
        rest = RadioSettingGroup("extra", "Extra")
        for rs in extra or []:
            if rs.get_name() in _CH_EXT:
                idx[rs.get_name()] = int(rs.value)
            else:
                rest.append(rs)
        mem.extra = rest if len(rest) else []
        try:
            super().set_memory(mem)      # vlastní volby ovladač CHIRPu nezná
        finally:
            mem.extra = extra
        if not mem.empty:
            self._mmap[(mem.number - 1) * 32 + 16] = _ext_encode(
                *getattr(mem, "ow_mode", (0, 0)), idx)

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
