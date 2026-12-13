# ChirpOK - předvolby sdílených kanálů
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Předdefinované sdílené kanály: amatérské VKV/UKV simplexy a PMR446.

Žádné volací značky (jsou to frekvenční kanály). PMR446 kanály jsou
označeny ``rx_only=True`` - na amatérské radiostanici se na nich NESMÍ
vysílat, slouží jen pro poslech. Při zápisu do radia se u nich nastaví
duplex "off" (vysílání zakázáno).
"""

from __future__ import annotations

from dataclasses import dataclass

MHZ = 1_000_000


@dataclass
class PresetChannel:
    name: str
    freq: int                 # Hz
    mode: str = "FM"          # FM / NFM
    duplex: str = ""          # "", "+", "-", "off"
    offset: int = 0           # Hz
    tmode: str = ""           # "", "Tone", "TSQL"
    rtone: float = 88.5
    rx_only: bool = False
    note: str = ""


# --- Amatérské VKV/UKV sdílené (simplexní) kanály, IARU R1 / OK ----------
# Pozor: upravte podle aktuálního band planu OK dle potřeby.
VHF_UHF_SHARED: list[PresetChannel] = [
    PresetChannel("Volací 2m", int(145.500 * MHZ), "FM",
                  note="2m FM volací kanál (S20)"),
    PresetChannel("2m simplex", int(145.2875 * MHZ), "FM"),
    PresetChannel("2m simplex", int(145.3125 * MHZ), "FM"),
    PresetChannel("2m simplex", int(145.5625 * MHZ), "FM"),
    PresetChannel("2m simplex", int(145.5875 * MHZ), "FM"),
    PresetChannel("Volací 70cm", int(433.500 * MHZ), "FM",
                  note="70cm FM volací kanál"),
    PresetChannel("70cm simplex", int(433.400 * MHZ), "FM"),
    PresetChannel("70cm simplex", int(433.450 * MHZ), "FM"),
    PresetChannel("70cm simplex", int(433.475 * MHZ), "FM"),
]


# --- PMR446 – bezlicenční pro veřejnost (ČTÚ VO-R) -----------------------
# 16 analogových kanálů (harmonizace 2021), rozteč 12,5 kHz, NFM, 500 mW.
# Vysílat smí jen certifikovaná PMR446 stanice; na amatérském radiu NE →
# proto duplex "off" (rx_only). Při programování skutečné PMR446 stanice
# si uživatel vysílání povolí ručně.
def _pmr446() -> list[PresetChannel]:
    base = 446.00625
    out = []
    for i in range(16):
        f = round(base + i * 0.0125, 5)
        out.append(PresetChannel(
            name=f"PMR {i + 1}",
            freq=int(round(f * MHZ)),
            mode="NFM",
            duplex="off",
            rx_only=True,
            note="PMR446 – vysílat jen certifikovanou PMR stanicí"))
    return out


PMR446: list[PresetChannel] = _pmr446()


# --- CB 27 MHz – občanské radiostanice, bezlicenční pro veřejnost --------
# 40 kanálů dle harmonizovaného CEPT plánu (v ČR povoleno FM), 4 W FM.
# Pozor: běžné VKV/UKV radiostanice 27 MHz neumí (pak se kanály nezapíšou).
_CB_FREQS = {
    1: 26.965, 2: 26.975, 3: 26.985, 4: 27.005, 5: 27.015,
    6: 27.025, 7: 27.035, 8: 27.055, 9: 27.065, 10: 27.075,
    11: 27.085, 12: 27.105, 13: 27.115, 14: 27.125, 15: 27.135,
    16: 27.155, 17: 27.165, 18: 27.175, 19: 27.185, 20: 27.205,
    21: 27.215, 22: 27.225, 23: 27.255, 24: 27.235, 25: 27.245,
    26: 27.265, 27: 27.275, 28: 27.285, 29: 27.295, 30: 27.305,
    31: 27.315, 32: 27.325, 33: 27.335, 34: 27.345, 35: 27.355,
    36: 27.365, 37: 27.375, 38: 27.385, 39: 27.395, 40: 27.405,
}


def _cb27() -> list[PresetChannel]:
    out = []
    for ch in range(1, 41):
        f = _CB_FREQS[ch]
        note = "CB – občanské pásmo (volné pro veřejnost)"
        if ch == 9:
            note = "CB kanál 9 – tísňové volání"
        elif ch == 19:
            note = "CB kanál 19 – silniční provoz"
        out.append(PresetChannel(
            name=f"CB {ch}",
            freq=int(round(f * MHZ)),
            mode="FM",
            note=note))
    return out


CB_27MHZ: list[PresetChannel] = _cb27()


GROUPS: dict[str, list[PresetChannel]] = {
    "Sdílené VKV/UKV": VHF_UHF_SHARED,
    "PMR446": PMR446,
    "CB 27 MHz": CB_27MHZ,
}


def all_presets() -> list[PresetChannel]:
    out: list[PresetChannel] = []
    for group in GROUPS.values():
        out.extend(group)
    return out
