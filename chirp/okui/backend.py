# ChirpOK - backend: tenká vrstva nad jádrem CHIRP
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Napojení moderního GUI na jádro CHIRP.

Tento modul schválně neobsahuje žádný kód GUI - jen převádí objekty
jádra CHIRP (``chirp.directory``, ``chirp_common``) na jednoduché datové
struktury, se kterými se pohodlně pracuje v UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from chirp import directory, chirp_common


@dataclass
class RadioModel:
    vendor: str
    model: str
    variant: str = ""
    ident: str = ""

    @property
    def label(self) -> str:
        parts = [self.vendor, self.model]
        if self.variant:
            parts.append(f"({self.variant})")
        return " ".join(parts)


@dataclass
class Channel:
    """Jeden paměťový kanál, zploštělý pro zobrazení v tabulce."""

    number: int
    name: str = ""
    freq: Optional[int] = None          # RX frekvence v Hz
    duplex: str = ""
    offset: Optional[int] = None        # offset v Hz
    tmode: str = ""                     # "", "Tone", "TSQL", "DTCS"...
    rtone: float = 0.0
    ctone: float = 0.0
    dtcs: int = 0
    mode: str = ""                      # FM, NFM, AM...
    power: str = ""
    comment: str = ""
    empty: bool = False

    @property
    def freq_mhz(self) -> str:
        return f"{self.freq / 1_000_000:.5f}" if self.freq else ""

    @property
    def offset_mhz(self) -> str:
        if not self.offset or self.duplex in ("", "off"):
            return ""
        return f"{self.offset / 1_000_000:.5f}"


def list_radio_models() -> list[RadioModel]:
    """Seznam všech podporovaných modelů radií (seřazený)."""
    directory.import_drivers()
    seen: set[tuple] = set()
    out: list[RadioModel] = []
    for ident, cls in directory.DRV_TO_RADIO.items():
        vendor = getattr(cls, "VENDOR", None)
        if not vendor:
            continue
        model = getattr(cls, "MODEL", "")
        variant = getattr(cls, "VARIANT", "")
        key = (vendor, model, variant)
        if key in seen:
            continue
        seen.add(key)
        out.append(RadioModel(vendor=vendor, model=model,
                              variant=variant, ident=ident))
    out.sort(key=lambda r: (r.vendor.lower(), r.model.lower(), r.variant))
    return out


def list_vendors() -> list[str]:
    return sorted({m.vendor for m in list_radio_models()}, key=str.lower)


def open_image(path: str):
    """Otevře uložený obraz radia (.img) a vrátí objekt radia CHIRP."""
    return directory.get_radio_by_image(path)


def _tmode_to_str(mem: chirp_common.Memory) -> str:
    return mem.tmode or ""


def read_channels(radio) -> tuple[list[Channel], object]:
    """Načte paměťové kanály z objektu radia.

    Vrací (seznam kanálů, features), kde features je ``RadioFeatures``.
    """
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    channels: list[Channel] = []
    for i in range(lo, hi + 1):
        try:
            mem = radio.get_memory(i)
        except Exception:
            continue
        if getattr(mem, "empty", False):
            channels.append(Channel(number=i, empty=True))
            continue
        channels.append(Channel(
            number=mem.number,
            name=(mem.name or "").strip(),
            freq=mem.freq,
            duplex=mem.duplex or "",
            offset=mem.offset,
            tmode=_tmode_to_str(mem),
            rtone=mem.rtone,
            ctone=mem.ctone,
            dtcs=mem.dtcs,
            mode=mem.mode or "",
            power=str(mem.power) if mem.power else "",
            comment=(getattr(mem, "comment", "") or "").strip(),
        ))
    return channels, rf
