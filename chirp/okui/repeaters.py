# KREEKET - stažení českých převaděčů
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Stažení seznamu českých převaděčů z veřejného zdroje prevadece.smoce.net.

Původně se používal ``chirp.sources.repeaterbook``, ale ten přestal fungovat
(mirror CHIRP vrací 403 a RepeaterBook nově vyžaduje autorizační klíč).
Používáme proto veřejný GPX export ze serveru prevadece.smoce.net, který je
volně dostupný. Jde čistě o stažená data – žádné volací značky v kódu.

GPX ``cmt`` má tvar:  ``145.750MHz; Místo; Nosná---`` nebo ``…; CTCSS-103.5``.
Vstupní kmitočet (offset) GPX neuvádí, doderivuje se podle pásma (IARU R1).
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Callable, Optional

from chirp.okui.backend import Channel

# Veřejný GPX export (176+ převaděčů ČR), veřejná data.
SMOCE_GPX_URL = "https://prevadece.smoce.net/seznam_prevadecu.gpx"
# záloha bez TLS (starší systémy bez certifikátů); Android http nepovolí
SMOCE_GPX_URL_HTTP = "http://prevadece.smoce.net/seznam_prevadecu.gpx"
_TIMEOUT = 30


@dataclass
class FetchResult:
    channels: list[Channel]
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


# Standardní odstupy převaděčů podle pásma (IARU R1): (dolní, horní MHz) -> Hz.
_BAND_SHIFTS = [
    (29.0, 29.7, 100_000),       # 10 m
    (50.0, 52.0, 600_000),       # 6 m
    (145.0, 146.0, 600_000),     # 2 m
    (430.0, 440.0, 7_600_000),   # 70 cm
    (1240.0, 1300.0, 28_000_000),  # 23 cm
]


def _derive_offset(freq_hz: int) -> tuple[str, int]:
    """Odhadne duplex a odstup podle pásma (výstup převaděče = náš příjem)."""
    mhz = freq_hz / 1_000_000.0
    for lo, hi, shift in _BAND_SHIFTS:
        if lo <= mhz <= hi:
            return "-", shift
    return "", 0


def _parse_tone(tail: str):
    """Z textu za kmitočtem vytáhne CTCSS. Vrací (tmode, tone) nebo ("", 0)."""
    m = re.search(r"(\d{2,3}\.\d)", tail)
    if m:
        try:
            return "Tone", float(m.group(1))
        except ValueError:
            pass
    return "", 0.0


def _latlon(lat, lon):
    """(lat, lon) jako float, nebo (None, None) když chybí/nedávají smysl."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None, None
    if -90 <= la <= 90 and -180 <= lo <= 180 and (la or lo):
        return la, lo
    return None, None


def _parse_gpx(data: bytes) -> list[Channel]:
    """Rozparsuje GPX a vrátí převaděče jako seznam Channel."""
    root = ET.fromstring(data)
    # namespace GPX 1.0
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag[: root.tag.index("}") + 1]
    out: list[Channel] = []
    n = 0
    for wpt in root.iter(f"{ns}wpt"):
        name = (wpt.findtext(f"{ns}name") or "").strip()
        cmt = (wpt.findtext(f"{ns}cmt") or "").strip()
        if not cmt:
            continue
        parts = [p.strip() for p in cmt.split(";")]
        fm = re.search(r"([\d]+\.?[\d]*)\s*MHz", parts[0], re.IGNORECASE)
        if not fm:
            continue
        try:
            freq = int(round(float(fm.group(1)) * 1_000_000))
        except ValueError:
            continue
        location = parts[1] if len(parts) > 1 else ""
        tail = " ".join(parts[2:]) if len(parts) > 2 else ""
        tmode, tone = _parse_tone(tail)
        duplex, offset = _derive_offset(freq)
        lat, lon = _latlon(wpt.get("lat"), wpt.get("lon"))
        n += 1
        comment = location
        if tail and "nosn" not in tail.lower() and "ctcss" not in tail.lower():
            comment = f"{location} ({tail})" if location else tail
        out.append(Channel(
            number=n,
            name=name[:16],
            freq=freq,
            duplex=duplex,
            offset=offset,
            tmode=tmode,
            rtone=tone or 88.5,
            ctone=tone or 88.5,
            mode="FM",
            comment=comment.strip(),
            lat=lat, lon=lon, location=location,
        ))
    return out


def fetch_czech_repeaters(
        service: str = "",
        progress: Optional[Callable[[str, int], None]] = None) -> FetchResult:
    """Stáhne a rozparsuje české převaděče z veřejného GPX exportu.

    service: ponecháno kvůli kompatibilitě; GPX obsahuje vše dohromady.
    """
    import urllib.request

    if progress:
        progress("Stahuji seznam převaděčů…", 10)
    data = None
    first_exc = None
    # https server smoce občas spojení shodí → zkusit znovu, pak http
    for url in (SMOCE_GPX_URL, SMOCE_GPX_URL, SMOCE_GPX_URL_HTTP):
        req = urllib.request.Request(
            url, headers={"User-Agent": "KREEKET-hamradio"})
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
                data = resp.read()
            break
        except Exception as exc:
            first_exc = first_exc or exc
    if data is None:
        return FetchResult(
            [], f"Stažení selhalo ({first_exc}). Zkuste to prosím později.")

    if progress:
        progress("Zpracovávám data…", 70)
    try:
        channels = _parse_gpx(data)
    except Exception as exc:
        return FetchResult([], f"Nelze zpracovat data: {exc}")

    if not channels:
        return FetchResult([], "Server nevrátil žádné převaděče.")
    if progress:
        progress("Hotovo", 100)
    return FetchResult(channels)


# --- RepeaterBook (volitelně, vyžaduje per-user token) ---------------------
# ČR je mimo US/Kanadu → endpoint exportROW.php. Autorizace tokenem v hlavičce
# X-RB-App-Token + smysluplný User-Agent (s kontaktem – ten určuje uživatel,
# NIKDY ne jeho osobní e-mail bez jeho vědomí).
RB_ROW_URL = "https://www.repeaterbook.com/api/exportROW.php"
RB_COUNTRY_CZ = "Czech Republic"


def _rb_user_agent(contact: str) -> str:
    try:
        from chirp.okui import APP_VERSION
    except Exception:
        APP_VERSION = "0.1"
    base = f"KREEKET/{APP_VERSION} (+https://ok1sim.cz/"
    contact = (contact or "").strip()
    return f"{base}; {contact})" if contact else f"{base})"


def _rb_open(req):
    """Dotaz s tokenem: přesměrování se nesleduje, aby hlavička s tokenem
    nikdy neodešla na jiný server (požadavek RepeaterBooku)."""
    import urllib.request

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None                 # → HTTPError s kódem 3xx

    return urllib.request.build_opener(_NoRedirect).open(req, timeout=_TIMEOUT)


def _rb_http_error(exc) -> str:
    code = getattr(exc, "code", 0)
    if code == 429:
        wait = str((exc.headers or {}).get("Retry-After") or "").strip()
        return ("RepeaterBook: příliš mnoho dotazů, zkuste to znovu "
                + (f"za {wait} s." if wait.isdigit() else "později."))
    if 300 <= code < 400:
        return f"RepeaterBook: nečekané přesměrování ({code}), dotaz zastaven."
    return f"RepeaterBook: stažení selhalo ({exc})."


def _rb_num(v) -> int:
    try:
        return int(round(float(str(v).strip()) * 1_000_000))
    except (TypeError, ValueError):
        return 0


def _parse_repeaterbook(obj) -> list[Channel]:
    results = obj.get("results") or []
    out: list[Channel] = []
    n = 0
    for r in results:
        freq = _rb_num(r.get("Frequency"))
        if not freq:
            continue
        inp = _rb_num(r.get("Input Freq"))
        duplex, offset = "", 0
        if inp and inp != freq:
            duplex = "+" if inp > freq else "-"
            offset = abs(inp - freq)
        # tón: PL = tón pro vysílání (uplink), TSQ = tón pro příjem (downlink)
        pl = str(r.get("PL") or "").strip()
        tsq = str(r.get("TSQ") or "").strip()
        tmode, rtone, ctone = "", 88.5, 88.5
        try:
            if pl and float(pl) > 0:
                tmode = "TSQL" if (tsq and float(tsq) > 0) else "Tone"
                rtone = float(pl)
                ctone = float(tsq) if (tsq and float(tsq) > 0) else float(pl)
        except ValueError:
            pass
        name = (r.get("Callsign") or "").strip()
        where = (r.get("Landmark") or r.get("Region")
                 or r.get("Nearest City") or "").strip()
        lat, lon = _latlon(r.get("Lat"), r.get("Long"))
        n += 1
        out.append(Channel(
            number=n, name=name[:16], freq=freq, duplex=duplex,
            offset=offset, tmode=tmode, rtone=rtone, ctone=ctone,
            mode="FM", comment=where, lat=lat, lon=lon, location=where))
    return out


def fetch_repeaterbook(
        token: str, contact: str = "", country: str = RB_COUNTRY_CZ,
        progress: Optional[Callable[[str, int], None]] = None) -> FetchResult:
    """Stáhne převaděče z RepeaterBooku přes per-user token.

    token: hodnota přesně jak ji vydal RepeaterBook (vč. prefixu app_/rbuapp_).
    contact: kontakt do User-Agent (volí uživatel; NE jeho osobní e-mail bez
             jeho vědomí). country: název země dle RepeaterBooku.
    """
    import json
    import urllib.parse
    import urllib.request

    token = (token or "").strip()
    if not token:
        return FetchResult([], "Chybí RepeaterBook token (zadejte v Nastavení).")

    url = RB_ROW_URL + "?" + urllib.parse.urlencode({"country": country})
    req = urllib.request.Request(url, headers={
        "X-RB-App-Token": token,
        "User-Agent": _rb_user_agent(contact),
        "Accept": "application/json",
    })
    if progress:
        progress("Stahuji z RepeaterBooku…", 10)
    try:
        with _rb_open(req) as resp:
            raw = resp.read()
    except Exception as exc:
        return FetchResult([], _rb_http_error(exc))

    try:
        obj = json.loads(raw.decode("utf-8", "replace"))
    except Exception as exc:
        return FetchResult([], f"RepeaterBook: neplatná odpověď ({exc}).")

    # chybová odpověď API: {"ok": false, "error_code": ..., "message": ...}
    if isinstance(obj, dict) and obj.get("ok") is False:
        code = obj.get("error_code", "")
        msg = obj.get("message", "autorizace selhala")
        return FetchResult([], f"RepeaterBook: {msg} ({code}).")

    if progress:
        progress("Zpracovávám data…", 70)
    channels = _parse_repeaterbook(obj if isinstance(obj, dict) else {})
    if not channels:
        return FetchResult([], "RepeaterBook nevrátil žádné převaděče.")
    if progress:
        progress("Hotovo", 100)
    return FetchResult(channels)
