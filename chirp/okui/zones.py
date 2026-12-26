# KREEKET – zóny (pojmenované skupiny kanálů)
# Copyright (C) 2026 OK1SIM
# SPDX-License-Identifier: GPL-3.0-or-later
"""Zóny kanálů: uložení v obraze a tabulka „MMZ1“ v rádiu.

V obraze (.img) jsou zóny v metadatech pod klíčem ``kreeket_zones`` jako
``[["Název", [1, 2, 5]], …]`` (čísla pamětí). Samotná paměťová část obrazu se
nemění a CHIRP cizí metadata zachovává, takže soubor jde otevřít v obou
programech. Chybějící klíč = zóny neznáme a na rádio se kvůli nim nesahá.

Tabulka v rádiu má 4 KB (rozložení je fakt z dokumentace firmwaru):
0x000 hlavička 64 B: "MMZ1", verze 1, počet zón, 0, 0, u16 počet pamětí, nuly
      a na 62 CRC-16/XMODEM přes bajty 0–61, názvy a mapy použitých zón
0x200 16 B na zónu: 12 B název (ASCII, doplněný nulami), u16 počet členů, 0, 0
0x400 128 B na zónu: bit n & 7 bajtu n >> 3 = paměť n (od nuly)
"""

import binascii
import struct

KEY = "kreeket_zones"
TABLE_SIZE = 0x1000
MAX_ZONES = 24
NAME_LEN = 12
_NAMES, _BITS, _BITS_LEN = 0x200, 0x400, 128


class ZoneError(ValueError):
    """Neplatná úprava zón; ``code`` je klíč překladu."""

    def __init__(self, code, **kw):
        super().__init__(code)
        self.code, self.kw = code, kw


# ---------------------------------------------------------------- tabulka MMZ1

def encode(zones, slots: int) -> bytes:
    """Celá 4KB tabulka; nevyužité místo je 0xFF (smazaná flash)."""
    if len(zones) > MAX_ZONES:
        raise ZoneError("zone.err_max", n=MAX_ZONES)
    names, maps = b"", b""
    for name, members in zones:
        raw = name.encode("ascii")
        if not raw or len(raw) > NAME_LEN:
            raise ZoneError("zone.err_name")
        bits = bytearray(_BITS_LEN)
        good = {n for n in members if 1 <= n <= slots}
        for n in good:
            bits[(n - 1) >> 3] |= 1 << ((n - 1) & 7)
        names += raw.ljust(NAME_LEN, b"\0") + struct.pack("<HH", len(good), 0)
        maps += bytes(bits)
    head = (b"MMZ1" + bytes([1, len(zones), 0, 0])
            + struct.pack("<H", slots)).ljust(62, b"\0")
    crc = binascii.crc_hqx(head + names + maps, 0)
    table = bytearray(b"\xff" * TABLE_SIZE)
    table[0:64] = head + struct.pack("<H", crc)
    table[_NAMES:_NAMES + len(names)] = names
    table[_BITS:_BITS + len(maps)] = maps
    return bytes(table)


def is_blank(table: bytes) -> bool:
    """V rádiu žádná tabulka není (nebo ji starší firmware nezná)."""
    return table[:4] in (b"\xff" * 4, b"\0" * 4)


def decode(table: bytes, slots: int):
    """Zóny z tabulky, ``[]`` když v rádiu žádná není, ``None`` když je
    poškozená nebo v neznámé verzi (té se bez vyžádání nedotkneme)."""
    if is_blank(table):
        return []
    count = table[5]
    if (table[:5] != b"MMZ1\x01" or count > MAX_ZONES or table[6]
            or struct.unpack_from("<H", table, 8)[0] != slots):
        return None
    names = table[_NAMES:_NAMES + 16 * count]
    maps = table[_BITS:_BITS + _BITS_LEN * count]
    if (binascii.crc_hqx(table[:62] + names + maps, 0)
            != struct.unpack_from("<H", table, 62)[0]):
        return None
    out, seen = [], set()
    for z in range(count):
        raw = names[16 * z:16 * z + NAME_LEN].rstrip(b"\0")
        name = raw.decode("ascii", "replace").replace("\ufffd", "?").strip()
        name = _unique(name or "Zone %d" % (z + 1), seen)
        seen.add(name.lower())
        bits = maps[_BITS_LEN * z:_BITS_LEN * (z + 1)]
        out.append([name, [n + 1 for n in range(slots)
                           if bits[n >> 3] >> (n & 7) & 1]])
    return out


def _unique(name, seen):
    """V programu se zóny určují názvem, stejné názvy proto rozlišíme."""
    base, i = name, 2
    while name.lower() in seen:
        tail = "~%d" % i
        name, i = base[:NAME_LEN - len(tail)] + tail, i + 1
    return name


# ----------------------------------------------------------- zóny v obraze rádia

def supported(radio) -> bool:
    return bool(getattr(radio, "HAS_ZONES", False))


def get(radio):
    """Zóny jako ``[[název, [čísla]], …]`` (kopie), ``None`` = neznámé."""
    if not supported(radio):
        return None
    raw = radio.metadata.get(KEY)
    if raw is None:
        return None
    return [[str(n), sorted({int(m) for m in ms})] for n, ms in raw]


def put(radio, zones) -> None:
    radio.metadata = {KEY: [[n, sorted(set(ms))] for n, ms in zones]}


def clean_name(name) -> str:
    """Název, jaký umí rádio: ASCII bez diakritiky, nejvýš 12 znaků."""
    from chirp.okui.backend import ascii_name
    return ascii_name(name).strip()[:NAME_LEN].strip()


def _find(zones, name):
    for i, z in enumerate(zones):
        if z[0].lower() == str(name).lower():
            return i
    return -1


def add(radio, name) -> str:
    zones = get(radio) or []
    name = clean_name(name)
    if not name:
        raise ZoneError("zone.err_name")
    if _find(zones, name) >= 0:
        raise ZoneError("zone.err_dup", name=name)
    if len(zones) >= MAX_ZONES:
        raise ZoneError("zone.err_max", n=MAX_ZONES)
    put(radio, zones + [[name, []]])
    return name


def rename(radio, old, new) -> str:
    zones = get(radio) or []
    i = _find(zones, old)
    new = clean_name(new)
    if i < 0 or not new:
        raise ZoneError("zone.err_name")
    if _find(zones, new) not in (-1, i):
        raise ZoneError("zone.err_dup", name=new)
    zones[i][0] = new
    put(radio, zones)
    return new


def remove(radio, name) -> None:
    zones = get(radio) or []
    i = _find(zones, name)
    if i >= 0:
        del zones[i]
        put(radio, zones)


def assign(radio, name, numbers, on=True) -> None:
    """Přidá kanály do zóny, nebo je z ní odebere."""
    zones = get(radio) or []
    i = _find(zones, name)
    if i < 0:
        raise ZoneError("zone.err_name")
    have, nums = set(zones[i][1]), {int(n) for n in numbers}
    zones[i][1] = sorted(have | nums if on else have - nums)
    put(radio, zones)


def set_for(radio, number, names) -> None:
    """Kanál bude přesně v zadaných zónách (neznámé názvy se vynechají)."""
    want = {str(n).lower() for n in names}
    # rychlá cesta bez kopírování (mazání stovek pamětí najednou)
    if not want and not names_for(radio, number):
        return
    zones = get(radio)
    if not zones:
        return
    for z in zones:
        z[1] = [m for m in z[1] if m != number]
        if z[0].lower() in want:
            z[1].append(number)
    put(radio, zones)


def names_for(radio, number) -> list:
    """Názvy zón jednoho kanálu."""
    if not supported(radio):
        return []
    return [n for n, ms in radio.metadata.get(KEY) or [] if number in ms]


def by_channel(radio) -> dict:
    """{číslo paměti: [názvy zón]} pro sloupec v tabulce."""
    out: dict = {}
    for name, members in get(radio) or []:
        for n in members:
            out.setdefault(n, []).append(name)
    return out


def remap(radio, mapping, keep_others=False) -> None:
    """Přečísluje členy po přesunu pamětí. Kdo v ``mapping`` není, ze zón
    vypadne (smazaný kanál), nebo zůstane při ``keep_others``."""
    zones = get(radio)
    if not zones:
        return
    for z in zones:
        z[1] = [mapping.get(m, m if keep_others else None) for m in z[1]]
        z[1] = [m for m in z[1] if m is not None]
    put(radio, zones)
