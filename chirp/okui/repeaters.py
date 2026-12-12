# ChirpOK - stažení českých repeaterů
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Stažení seznamu českých repeaterů přes zabudovaný zdroj CHIRP.

Využívá ``chirp.sources.repeaterbook`` (data z mirroru CHIRP), takže
nepíšeme vlastního klienta ani neukládáme žádné volací značky do kódu -
seznam je čistě stažená data. CHIRP si výsledek sám cachuje na ~30 dní.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from chirp.okui import compat
from chirp.okui.backend import Channel

COUNTRY = "Czech Republic"


@dataclass
class FetchResult:
    channels: list[Channel]
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None


class _Status:
    """Adaptér na ``chirp.sources.base.QueryStatus`` s hláškou do callbacku."""

    def __init__(self, cb: Optional[Callable[[str, int], None]] = None):
        self._cb = cb
        self.failure: Optional[str] = None

    def send_status(self, status, percent):
        if self._cb:
            self._cb(str(status), int(percent))

    def send_end(self):
        if self._cb:
            self._cb("Hotovo", 100)

    def send_fail(self, reason):
        self.failure = str(reason)
        if self._cb:
            self._cb(f"Chyba: {reason}", 0)


def fetch_czech_repeaters(
        service: str = "",
        progress: Optional[Callable[[str, int], None]] = None) -> FetchResult:
    """Stáhne (nebo načte z cache) české repeatery.

    service: "" = analogové/FM, "DMR" apod. dle RepeaterBooku.
    """
    compat.ensure_wx_stub()
    try:
        from chirp.sources import repeaterbook
    except Exception as exc:  # pragma: no cover
        return FetchResult([], f"Nelze načíst modul RepeaterBook: {exc}")

    radio = repeaterbook.RepeaterBook()
    status = _Status(progress)
    params = dict(
        lat="", lon="", dist=0, distance_unit="km", filter="",
        bands=[], modes=[], fmconv=False, openonly=False, cached=False,
        country=COUNTRY, state="all", service=service)
    try:
        radio.do_fetch(status, dict(params))
    except Exception as exc:
        return FetchResult([], f"Stažení selhalo: {exc}")

    if status.failure:
        return FetchResult([], status.failure)

    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    channels: list[Channel] = []
    if hi >= lo:
        for i in range(lo, hi + 1):
            try:
                m = radio.get_memory(i)
            except Exception:
                continue
            if getattr(m, "empty", False):
                continue
            channels.append(Channel(
                number=m.number,
                name=(m.name or "").strip(),
                freq=m.freq,
                duplex=m.duplex or "",
                offset=m.offset,
                tmode=m.tmode or "",
                rtone=m.rtone,
                ctone=m.ctone,
                dtcs=m.dtcs,
                mode=m.mode or "",
                comment=(getattr(m, "comment", "") or "").strip(),
            ))
    if not channels:
        return FetchResult(
            [], "Server nevrátil žádná data (mirror může být dočasně "
                "nedostupný nebo blokovaný). Zkuste to prosím znovu později.")
    return FetchResult(channels)
