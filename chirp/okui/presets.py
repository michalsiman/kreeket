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


# --- PMR446 (jen pro poslech, nevysílat na amatérském radiu) -------------
# 8 analogových kanálů, rozteč 12,5 kHz, NFM.
def _pmr446() -> list[PresetChannel]:
    base = 446.00625
    out = []
    for i in range(8):
        f = round(base + i * 0.0125, 5)
        out.append(PresetChannel(
            name=f"PMR {i + 1}",
            freq=int(round(f * MHZ)),
            mode="NFM",
            duplex="off",
            rx_only=True,
            note="Jen pro poslech – na amatérském radiu nevysílat"))
    return out


PMR446: list[PresetChannel] = _pmr446()


GROUPS: dict[str, list[PresetChannel]] = {
    "Sdílené VKV/UKV": VHF_UHF_SHARED,
    "PMR446 (jen poslech)": PMR446,
}


def all_presets() -> list[PresetChannel]:
    out: list[PresetChannel] = []
    for group in GROUPS.values():
        out.extend(group)
    return out
