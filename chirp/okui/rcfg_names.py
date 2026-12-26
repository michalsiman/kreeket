# KREEKET – české popisky „Nastavení rádia" (sdílí desktop i web)
# Copyright (C) 2026 OK1SIM – GPLv3
"""Ovladače CHIRPu dávají názvy nastavení anglicky; tady jsou české
překlady. V ostatních jazycích zůstává originál z ovladače."""
import re

from chirp.okui import i18n

# --- překlad popisků „Nastavení rádia" do češtiny (fallback = originál) ---
# (zatím UV-K10 Pro; později lze přesunout do i18n pro víc jazyků)
RCFG_TR = {
    # volby kanálu navíc (Open-UV5R-Mini)
    "Channel squelch": "Squelch kanálu",
    "Channel step (kHz)": "Krok kanálu (kHz)",
    "Channel modulation": "Modulace kanálu",
    # skupiny
    "Basic": "Základní", "Display": "Displej", "Side keys": "Boční klávesy",
    "Radio": "Rádio", "DTMF": "DTMF", "5-Tone": "5tónová volba",
    "APRS": "APRS", "Broadcast": "Rozhlasový přijímač",
    "APRS messages": "APRS zprávy", "DTMF contacts": "DTMF kontakty",
    "5-tone contacts": "5tónové kontakty", "Scan lists": "Seznamy skenování",
    # Základní
    "Main (TX) channel": "Hlavní (vysílací) kanál",
    "TX time-out": "Časový limit vysílání", "VOX": "VOX",
    "Mic gain": "Citlivost mikrofonu", "Battery save": "Úspora baterie",
    "Dual watch": "Dvojitý příjem (Dual watch)",
    "Scan resume": "Obnovení skenování", "Key lock": "Zámek klávesnice",
    "Auto keypad lock": "Automatický zámek klávesnice",
    "Key beep": "Pípání kláves", "Roger tone": "Tón konce vysílání (Roger)",
    "Repeater tail elimination": "Potlačení ocasu převaděče (RTE)",
    "Squelch tail elimination": "Potlačení ocasu squelche (STE)",
    "Talk permit tone": "Tón povolení vysílání", "Alarm mode": "Režim alarmu",
    "VFO (frequency) mode allowed": "Povolit režim VFO (frekvence)",
    # Displej
    "Channel display": "Zobrazení kanálu", "Power-on display": "Úvodní obrazovka",
    "Backlight time": "Čas podsvícení", "Backlight on TX/RX": "Podsvícení při TX/RX",
    "S-meter bar": "S-metr", "Screen reset time (s)": "Čas návratu obrazovky (s)",
    "Backlight colour": "Barva podsvícení", "Custom colour…": "Vlastní barva…",
    "White": "Bílá", "Warm white": "Teplá bílá", "Red": "Červená",
    "Orange": "Oranžová", "Yellow": "Žlutá", "Lime": "Žlutozelená",
    "Green": "Zelená", "Cyan": "Tyrkysová", "Sky blue": "Nebeská modrá",
    "Blue": "Modrá", "Purple": "Fialová", "Magenta": "Purpurová",
    "Menu language": "Jazyk menu", "Red brightness": "Jas – červená",
    "Green brightness": "Jas – zelená", "Blue brightness": "Jas – modrá",
    "Welcome line 1": "Uvítací řádek 1", "Welcome line 2": "Uvítací řádek 2",
    # Boční klávesy
    "Side key 1 short": "Boční klávesa 1 – krátce",
    "Side key 1 long": "Boční klávesa 1 – dlouze",
    "Side key 2 short": "Boční klávesa 2 – krátce",
    "Side key 2 long": "Boční klávesa 2 – dlouze",
    "Side key 3 short": "Boční klávesa 3 – krátce",
    "Side key 3 long": "Boční klávesa 3 – dlouze",
    # Rádio
    "Bluetooth": "Bluetooth", "GPS": "GPS",
    "Broadcast RX mode": "Režim rozhlasového příjmu",
    "FM broadcast range": "Rozsah FM rozhlasu", "CW pitch (Hz)": "Výška tónu CW (Hz)",
    "NOAA auto search": "Automatické hledání NOAA", "NOAA squelch": "Squelch NOAA",
    "Time zone": "Časové pásmo", "Remote kill allowed": "Povolit dálkové vypnutí",
    "Bluetooth name": "Název Bluetooth", "Device name": "Název zařízení",
    # DTMF / 5-Tone (sdílené i vlastní)
    "Own DTMF ID": "Vlastní DTMF ID", "PTT-ID BOT code": "PTT-ID kód na začátku (BOT)",
    "PTT-ID EOT code": "PTT-ID kód na konci (EOT)", "Separator code": "Oddělovací kód",
    "Group code": "Skupinový kód", "DTMF side tone": "Odposlech DTMF",
    "Decode response": "Odezva při dekódování",
    "Frequency-match time-out": "Časový limit shody frekvence",
    "Auto-reset time (s)": "Čas automatického resetu (s)",
    "* / # code duration (ms)": "Délka kódu * / # (ms)",
    "Pre-load time (ms)": "Čas předběhu (ms)",
    "First-code duration (ms)": "Délka prvního kódu (ms)",
    "Code duration (ms)": "Délka kódu (ms)",
    "Inter-digit gap (ms)": "Mezera mezi číslicemi (ms)",
    "Kill (stun) code": "Kód vypnutí (stun)", "Revive code": "Kód oživení",
    "Own 5-tone ID": "Vlastní 5tónové ID", "BOT code": "Kód na začátku (BOT)",
    "EOT code": "Kód na konci (EOT)", "Standard": "Standard",
    "Repeat tone": "Opakovací tón", "Tone duration (ms)": "Délka tónu (ms)",
    "Inter-tone gap (ms)": "Mezera mezi tóny (ms)",
    # APRS
    "Own callsign": "Vlastní značka", "Own SSID": "Vlastní SSID",
    "Destination (tocall)": "Cíl (tocall)", "Target SSID": "Cílové SSID",
    "Digipeater path": "Cesta přes digipeatery", "Beacon comment": "Komentář majáku",
    "Symbol index": "Index symbolu", "Beacon interval": "Interval majáku",
    "Timed TX period (s)": "Perioda časovaného vysílání (s)",
    "Position source": "Zdroj polohy", "Fixed latitude (deg)": "Pevná zem. šířka (°)",
    "Latitude N/S": "Šířka S/J", "Fixed longitude (deg)": "Pevná zem. délka (°)",
    "Longitude E/W": "Délka V/Z", "Fixed altitude": "Pevná nadm. výška",
    "TX power": "Vysílací výkon", "Bandwidth": "Šířka pásma",
    "TX sub-tone type": "Typ podtónu při TX", "Pre-carrier time (ms)": "Čas náběhu nosné (ms)",
    "Packet side tone": "Odposlech paketu", "Message ACK": "Potvrzování zpráv (ACK)",
    "Beacon format": "Formát majáku", "Auto-reply": "Automatická odpověď",
    "Auto-reply interval (s)": "Interval auto-odpovědi (s)",
    "Auto-reply text": "Text auto-odpovědi", "RX filter bitmask": "Bitová maska RX filtru",
    # Rozhlasový přijímač
    "Broadcast demod": "Demodulace rozhlasu", "FM mode": "Režim FM", "FM step": "Krok FM",
    "FM AGC (0=auto)": "AGC FM (0=auto)", "LW mode": "Režim DV", "LW step": "Krok DV",
    "LW bandwidth": "Šířka pásma DV", "MW mode": "Režim SV", "MW step": "Krok SV",
    "MW bandwidth": "Šířka pásma SV", "SW mode": "Režim KV", "SW AM step": "Krok KV AM",
    "SW SSB step": "Krok KV SSB", "SW AM bandwidth": "Šířka pásma KV AM",
    "SW SSB bandwidth": "Šířka pásma KV SSB", "SW AGC (0=auto)": "AGC KV (0=auto)",
}

_RCFG_RE = [
    (re.compile(r"^User freq ([0-9A-F]) \(Hz\)$"), r"Uživ. frekvence \1 (Hz)"),
    (re.compile(r"^APRS TX freq (\d+) \(MHz\)$"), r"APRS TX frekvence \1 (MHz)"),
    (re.compile(r"^Message (\d+)$"), r"Zpráva \1"),
    (re.compile(r"^Contact (\d+) name$"), r"Kontakt \1 – jméno"),
    (re.compile(r"^Contact (\d+) code$"), r"Kontakt \1 – kód"),
    (re.compile(r"^List (\d+) name$"), r"Seznam \1 – název"),
    (re.compile(r"^List (\d+) prio1 channel \(0=none\)$"),
     r"Seznam \1 – priorita 1 (kanál, 0=žádný)"),
    (re.compile(r"^List (\d+) prio2 channel \(0=none\)$"),
     r"Seznam \1 – priorita 2 (kanál, 0=žádný)"),
]


def rcfg_tr(s: str) -> str:
    """Český popisek nastavení rádia; fallback = originál (angličtina).

    Překlady jsou české (ovladače dávají anglické názvy), proto je používej jen
    v češtině – v ostatních jazycích ponech anglický originál z ovladače."""
    if i18n.get_lang() != "cs":
        return s
    if s in RCFG_TR:
        return RCFG_TR[s]
    for rx, repl in _RCFG_RE:
        if rx.match(s):
            return rx.sub(repl, s)
    return s
