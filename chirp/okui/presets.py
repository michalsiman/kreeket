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


# --- APRS a ISS (amatérský packet / vesmírná stanice) -------------------
# Známé celosvětové/evropské frekvence. APRS 1200 bd AX.25 FM. ISS SSTV a
# hlasový downlink jsou poslechové (145,800); APRS přes ISS (145,825) je
# simplexní digipeater. Vysílat smí jen licencovaný operátor.
APRS_ISS: list[PresetChannel] = [
    PresetChannel("APRS 2m EU", int(144.800 * MHZ), "FM",
                  note="APRS 2 m – Evropa (1200 bd)"),
    PresetChannel("APRS 70cm", int(432.500 * MHZ), "FM",
                  note="APRS 70 cm – Evropa (1200 bd)"),
    PresetChannel("ISS APRS", int(145.825 * MHZ), "FM",
                  note="APRS přes ISS – digipeater (1200 bd)"),
    PresetChannel("ISS SSTV", int(145.800 * MHZ), "FM", rx_only=True,
                  note="ISS SSTV / hlasový downlink – jen poslech"),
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


# --- Sdílené kanály ČR (RSK) – generální povolení GP-05/1994 -------------
# Kmitočty v pásmech pozemní pohyblivé služby (RSK) určené pro sdílené
# používání přenosnými radiostanicemi. Platí POUZE na území České republiky
# a RSK smí být provozovány jen jako přenosné. U každého kanálu je uveden
# maximální povolený vyzářený výkon (ERP). NFM (rozteč 12,5 kHz), simplex.
_RSK_CR: list[tuple[float, float]] = [
    # VHF (MHz, max W)
    (172.650, 5), (172.950, 5), (172.975, 5), (172.725, 1), (173.050, 1),
    # UHF
    (448.490, 4), (448.570, 4), (448.610, 4), (449.770, 1), (449.810, 1),
]


def _rsk_cr() -> list[PresetChannel]:
    out = []
    counters = {"VHF": 0, "UHF": 0}
    for f, w in _RSK_CR:
        band = "VHF" if f < 300 else "UHF"
        counters[band] += 1
        wtxt = f"{w:g} W"
        out.append(PresetChannel(
            name=f"SD {band} {counters[band]}",
            freq=int(round(f * MHZ)),
            mode="NFM",
            note=f"Sdílený kanál ČR (GP-05/1994) – max {wtxt}, "
                 "jen přenosné radiostanice"))
    return out


RSK_SHARED_CR: list[PresetChannel] = _rsk_cr()


# --- Námořní / lodní VHF – JEN POSLECH -----------------------------------
# Mezinárodní simplexní kanály námořní pohyblivé služby (pásmo 156–157 MHz,
# FM, rozteč 25 kHz). Na amatérské/jiné radiostanici se na nich NESMÍ
# vysílat → duplex "off" + rx_only (slouží jen k poslechu). Kanál 16 je
# tísňový a volací, kanál 70 je digitální DSC (na FM uslyšíte jen pískání).
_MARINE_VHF: list[tuple[str, float, str]] = [
    ("06", 156.300, "Ship-ship (bezpečnost)"),
    ("08", 156.400, "Ship-ship"),
    ("09", 156.450, "Ship-ship, přístavy"),
    ("10", 156.500, "Ship-ship, přístavy"),
    ("11", 156.550, "Přístavní provoz (VTS)"),
    ("12", 156.600, "Přístavní provoz (VTS)"),
    ("13", 156.650, "Můstek-můstek (bezpečnost plavby)"),
    ("14", 156.700, "Přístavní provoz (VTS)"),
    ("15", 156.750, "Ship-ship, přístavy (nízký výkon)"),
    ("16", 156.800, "TÍSEŇ a volání (distress/calling)"),
    ("17", 156.850, "Ship-ship (nízký výkon)"),
    ("67", 156.375, "Bezpečnost, ship-ship"),
    ("68", 156.425, "Mariny, jachty"),
    ("69", 156.475, "Ship-ship, mariny"),
    ("70", 156.525, "DSC – digitální tísňové volání"),
    ("71", 156.575, "Mariny, přístavy"),
    ("72", 156.625, "Ship-ship"),
    ("73", 156.675, "Ship-ship, bezpečnost"),
    ("74", 156.725, "Přístavy, mariny"),
    ("77", 156.875, "Ship-ship (nízký výkon)"),
]


def _marine_vhf() -> list[PresetChannel]:
    out = []
    for ch, f, desc in _MARINE_VHF:
        out.append(PresetChannel(
            name=f"Lodní {ch}",
            freq=int(round(f * MHZ)),
            mode="FM",
            duplex="off",
            rx_only=True,
            note=f"Námořní VHF kanál {ch} – {desc}. JEN POSLECH, nevysílat!"))
    return out


MARINE_VHF: list[PresetChannel] = _marine_vhf()


# --- Námořní VHF – POBŘEŽNÍ stanice, CHORVATSKO – JEN POSLECH ------------
# Kanály, na kterých VYSÍLAJÍ chorvatské pobřežní radiostanice (Plovput:
# Rijeka / Split / Dubrovnik Radio). Jde o „coast TX" strany duplexních
# kanálů – pásmo 160,6–162,025 MHz (offset +4,6 MHz od lodního TX). Na nich
# uslyšíte přístavní provoz, bezpečnostní zprávy a hlavně pravidelné
# předpovědi počasí (meteo) v chorvatštině i angličtině (po ohlášení na
# ch 16). Vysílat na nich nelze (duplexní pobřežní pásmo) → duplex "off" +
# rx_only, slouží jen k poslechu. Zdroj: Plovput MSI (plovput.hr); před
# plavbou ověřte u správce přístavu / aktuálního rozpisu.
# (ch, coast TX MHz, které stanice kanál používají)
_MARINE_COAST_HR: list[tuple[str, float, str]] = [
    ("04", 160.800, "Rijeka, Dubrovnik Radio"),
    ("07", 160.950, "Split, Dubrovnik Radio"),
    ("19", 161.550, "Rijeka Radio"),
    ("20", 161.600, "Rijeka Radio"),
    ("21", 161.650, "Split Radio"),
    ("23", 161.750, "Rijeka, Split Radio"),
    ("24", 161.800, "Rijeka Radio"),
    ("28", 162.000, "Split, Dubrovnik Radio"),
    ("81", 161.675, "Rijeka, Split Radio"),
    ("84", 161.825, "Split Radio"),
    ("85", 161.875, "Rijeka, Dubrovnik Radio"),
]


def _marine_coast_hr() -> list[PresetChannel]:
    out = []
    for ch, f, who in _MARINE_COAST_HR:
        out.append(PresetChannel(
            name=f"Pobř {ch}",
            freq=int(round(f * MHZ)),
            mode="FM",
            duplex="off",
            rx_only=True,
            note=f"Pobřežní stanice {who} – kanál {ch} (coast TX "
                 f"{f:.3f} MHz), přístavy + počasí/MSI. JEN POSLECH, "
                 "nevysílat!"))
    return out


MARINE_COAST_HR: list[PresetChannel] = _marine_coast_hr()


# --- IARU R1 FM simplex kanály (hlasový provoz) --------------------------
# Generované z rastru 12,5 kHz v úsecích vyhrazených pro FM/digitální hlasový
# simplex podle bandplanu IARU Region 1. VHF = 2 m, UHF = 70 cm.
def _simplex_grid(start_mhz, end_mhz, step_khz, mode, calling, band):
    out = []
    step = step_khz / 1000.0
    n = round((end_mhz - start_mhz) / step) + 1
    for i in range(n):
        fr = round(start_mhz + i * step, 4)
        if abs(fr - calling) < 1e-6:
            note = f"{band} FM volací kanál (IARU R1)"
        else:
            note = f"{band} FM simplex (IARU R1)"
        out.append(PresetChannel(
            name=f"{fr:.3f}",
            freq=int(round(fr * MHZ)),
            mode=mode,
            note=note))
    return out


# 2 m: FM/digitální hlasový simplex 145,2000–145,5875 MHz (volací 145,500)
IARU_VHF_SIMPLEX: list[PresetChannel] = _simplex_grid(
    145.2000, 145.5875, 12.5, "NFM", 145.500, "2 m")

# 70 cm: FM hlasový simplex 433,4000–433,5750 MHz (volací 433,500)
IARU_UHF_SIMPLEX: list[PresetChannel] = _simplex_grid(
    433.4000, 433.5750, 12.5, "NFM", 433.500, "70 cm")


# --- HZS / hasiči – národní analogové kanály (JEN POSLECH) --------------
# Celostátní analogové kanály HZS ČR (pásmo 169 MHz, NFM), naladěné stejně
# po celé ČR; řídí je KOPIS kraje. HZS jede primárně digitálně (síť Pegas),
# analog je záloha a spojení s jednotkami SDH. Vysílat na nich smí jen IZS →
# rx_only (jen poslech). Hodnoty z veřejných zdrojů; ověřte proti aktuálnímu
# Řádu rádiových komunikací HZS ČR. Kanály S/P1/P2/V1/V2 zde nejsou – jejich
# kmitočty nejsou veřejně spolehlivě doložené a regionálně se liší.
_HZS_FIRE: list[tuple[str, float, str]] = [
    ("HZS K", 169.225, "Zásahový kanál K (primární, jednotky PO)"),
    ("HZS N", 169.325, "Zásahový kanál N (sekundární)"),
    ("HZS I", 169.175, "Součinnostní kanál I (IZS, letadla/vrtulníky)"),
]


def _hzs_fire() -> list[PresetChannel]:
    out = []
    for name, f, desc in _HZS_FIRE:
        out.append(PresetChannel(
            name=name,
            freq=int(round(f * MHZ)),
            mode="NFM",
            duplex="off",
            rx_only=True,
            note=f"HZS ČR – {desc}. JEN POSLECH, nevysílat!"))
    return out


HZS_FIRE: list[PresetChannel] = _hzs_fire()


GROUPS: dict[str, list[PresetChannel]] = {
    "Sdílené VKV/UKV": VHF_UHF_SHARED,
    "2 m FM simplex (IARU R1)": IARU_VHF_SIMPLEX,
    "70 cm FM simplex (IARU R1)": IARU_UHF_SIMPLEX,
    "APRS a ISS": APRS_ISS,
    "Sdílené kanály ČR (GP-05/1994)": RSK_SHARED_CR,
    "PMR446": PMR446,
    "CB 27 MHz": CB_27MHZ,
    "Lodní VHF (jen poslech)": MARINE_VHF,
    "Pobřežní VHF Chorvatsko (jen poslech)": MARINE_COAST_HR,
    "Hasiči HZS (jen poslech)": HZS_FIRE,
}


def all_presets() -> list[PresetChannel]:
    out: list[PresetChannel] = []
    for group in GROUPS.values():
        out.extend(group)
    return out
