# KREEKET - komunikace s radiostanicí (detekce portů, identifikace, čtení)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Vrstva pro spojení s připojenou radiostanicí.

Záměrně obsahuje jen *čtení* ze stanice (download). Zápis do stanice
tu není – je rizikový a uživatel ho nevyžádal.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, Optional

import serial

from chirp import directory

LOG = logging.getLogger(__name__)

# Známé USB-sériové čipy programovacích kabelů / rozhraní (VID, PID) -> název
KNOWN_CABLES = {
    (0x10C4, 0xEA60): "Silicon Labs CP210x",
    (0x1A86, 0x7523): "QinHeng CH340",
    (0x1A86, 0x55D4): "QinHeng CH9102",
    (0x067B, 0x2303): "Prolific PL2303",
    (0x0403, 0x6001): "FTDI FT232",
    (0x0403, 0x6015): "FTDI FT231X",
    (0x36B7, 0xFFFF): "PUYA CDC (UV-K5 USB FW)",
}

# Typické přenosové rychlosti radiostanic (nejčastější první)
TYPICAL_BAUDS = [38400, 9600, 57600, 115200, 19200, 4800]


class _Pipe(serial.Serial):
    """serial.Serial doplněný o metodu log(), kterou některé ovladače
    CHIRP volají (jinak by vyžadovaly chirp.wxui)."""

    def log(self, *args, **kwargs):
        pass


@dataclass
class PortInfo:
    device: str
    description: str = ""
    hwid: str = ""
    cable: Optional[str] = None       # rozpoznaný čip kabelu/rozhraní

    @property
    def likely_cable(self) -> bool:
        return self.cable is not None

    @property
    def label(self) -> str:
        parts = [self.device]
        if self.cable:
            parts.append(self.cable)
        elif self.description and self.description not in ("n/a", ""):
            parts.append(self.description)
        return " — ".join(parts)


@dataclass
class Detection:
    device: str
    ident: str                        # ident ovladače CHIRP pro čtení
    label: str                        # čitelný název stanice
    firmware: str = ""
    baud: int = 38400
    cable: Optional[str] = None


def list_ports(usb_only: bool = True) -> list[PortInfo]:
    """Vrátí sériové porty. usb_only vynechá vestavěné ttyS* bez popisu."""
    import serial.tools.list_ports as lp
    out: list[PortInfo] = []
    for p in lp.comports():
        vid = getattr(p, "vid", None)
        pid = getattr(p, "pid", None)
        cable = KNOWN_CABLES.get((vid, pid)) if (vid and pid) else None
        info = PortInfo(p.device, p.description or "", p.hwid or "", cable)
        if usb_only and cable is None:
            dev = (p.device or "").lower()
            desc = (p.description or "").strip().lower()
            # vynech vestavěné sériové porty bez identifikace
            is_builtin = ("ttys" in dev and "ttyusb" not in dev
                          and "ttyacm" not in dev and desc in ("", "n/a"))
            if is_builtin:
                continue
        out.append(info)
    return out


def _open_pipe(rclass, device: str, baud: Optional[int] = None) -> _Pipe:
    """Otevře sériový port podle požadavků daného ovladače."""
    pipe = _Pipe()
    pipe.port = device
    pipe.baudrate = baud or getattr(rclass, "BAUD_RATE", 9600)
    pipe.timeout = 0.5
    pipe.write_timeout = 2
    pipe.rtscts = getattr(rclass, "HARDWARE_FLOW", False)
    pipe.open()
    try:
        pipe.rts = getattr(rclass, "WANTS_RTS", False)
        pipe.dtr = getattr(rclass, "WANTS_DTR", False)
    except Exception as e:      # některé ovladače/porty rts/dtr neumí
        LOG.debug("rts/dtr se nepodařilo nastavit: %s", e)
    return pipe


# ---- identifikace ---------------------------------------------------------
# Ovladač, který přečte UV-K5/K1 bez ohledu na (i cizí) firmware.
UVK5_READ_IDENT = "Quansheng_UV-K5_unsupported"


def _probe_uvk5(device: str) -> Optional[Detection]:
    """Zkusí pozdravit radiostanici rodiny Quansheng UV-K5/K1 (i s cizím
    firmwarem) a vrátí její firmware. Rychlý a bezpečný handshake."""
    try:
        from chirp.drivers.uvk5 import _sayhello
    except Exception as e:
        LOG.debug("uvk5 ovladač nelze načíst: %s", e)
        return None
    cls = directory.get_radio(UVK5_READ_IDENT)
    pipe = None
    try:
        pipe = _open_pipe(cls, device, 38400)
        fw = _sayhello(pipe)
    except Exception as e:
        LOG.debug("UV-K5 handshake na %s selhal: %s", device, e)
        fw = None
    finally:
        if pipe is not None:
            try:
                pipe.close()
            except Exception:
                pass
    if not fw:
        return None
    label = "Quansheng UV-K5/K1"
    if fw:
        label += f" ({fw})"
    return Detection(device=device, ident=UVK5_READ_IDENT, label=label,
                     firmware=fw, baud=38400)


# Registr sond pro automatickou identifikaci. Každá sonda dostane device
# a vrátí Detection nebo None. Lze přidávat další rodiny stanic.
_PROBES: list[Callable[[str], Optional[Detection]]] = [_probe_uvk5]


def identify(devices: Optional[list[str]] = None,
             progress: Optional[Callable[[str], None]] = None
             ) -> list[Detection]:
    """Projde porty a pokusí se identifikovat připojené stanice."""
    if devices is None:
        devices = [p.device for p in list_ports(usb_only=True)]
    found: list[Detection] = []
    for dev in devices:
        if progress:
            progress(dev)
        for probe in _PROBES:
            try:
                det = probe(dev)
            except Exception as e:
                LOG.debug("sonda selhala na %s: %s", dev, e)
                det = None
            if det is not None:
                # doplň info o kabelu
                for p in list_ports(usb_only=False):
                    if p.device == dev:
                        det.cable = p.cable
                        break
                found.append(det)
                break
    return found


# ---- čtení pamětí ---------------------------------------------------------
def read_memories(ident: str, device: str, baud: Optional[int] = None,
                  progress: Optional[Callable[[object], None]] = None):
    """Stáhne obsah stanice a vrátí (channels, info).

    channels: list backend.Channel; info: dict(firmware, model, vendor).
    """
    from chirp.okui import backend
    cls = directory.get_radio(ident)
    pipe = _open_pipe(cls, device, baud)
    radio = cls(pipe)
    if progress:
        radio.status_fn = progress
    try:
        radio.sync_in()
    finally:
        try:
            pipe.close()
        except Exception:
            pass
    channels, features = backend.read_channels(radio)
    info = {
        "vendor": getattr(radio, "VENDOR", ""),
        "model": getattr(radio, "MODEL", ""),
        "firmware": (getattr(radio, "metadata", {}) or {}).get(
            "uvk5_firmware", ""),
    }
    return channels, info


class ReadOnlyRadio(Exception):
    """Rádio/firmware je jen pro čtení – zápis není možný."""


def write_memories(ident: str, device: str, channels, baud=None,
                   progress: Optional[Callable[[object], None]] = None) -> int:
    """Zapíše kanály do stanice (upload).

    Bezpečný postup CHIRPu: nejdřív načte aktuální obraz, vloží do něj
    kanály a teprve pak ho nahraje zpět – ostatní nastavení zůstanou.
    Vrací počet zapsaných kanálů. U stanic s nepodporovaným firmwarem
    (jen pro čtení) vyhodí ReadOnlyRadio.
    """
    from chirp.okui import backend
    cls = directory.get_radio(ident)
    if getattr(cls, "VARIANT", "") == "unsupported":
        raise ReadOnlyRadio(
            "Rádio má nepodporovaný firmware – obraz je jen pro čtení.")
    pipe = _open_pipe(cls, device, baud)
    radio = cls(pipe)
    if progress:
        radio.status_fn = progress
    try:
        radio.sync_in()                       # načti aktuální obraz
        rf = radio.get_features()
        lo, _hi = rf.memory_bounds
        used = [c for c in channels if not getattr(c, "empty", False)]
        try:
            written, _warn = backend.place_channels_at(radio, used, lo)
        except Exception as e:                # read-only set_memory apod.
            msg = str(e).lower()
            if "read-only" in msg or "read only" in msg:
                raise ReadOnlyRadio(str(e))
            raise
        radio.sync_out()                      # nahraj zpět do rádia
    finally:
        try:
            pipe.close()
        except Exception:
            pass
    return written
