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

# Externí (komunitní) CHIRP ovladače pro konkrétní alternativní firmwary.
# Klíč = podřetězec (malými písmeny) hlášeného firmwaru stanice; hodnota =
# (modul v chirp.okui.drivers_ext, MODEL registrované třídy). Takový ovladač
# umí do stanice i zapisovat, na rozdíl od read-only náhrady výše.
# Importují se líně až v okamžiku potřeby (viz _load_ext_driver), aby chyba
# v nich nerozbila celou aplikaci a aby se cizí kód nenačítal zbytečně.
_EXT_FW_DRIVERS = {
    "f4hwn": ("chirp.okui.drivers_ext.f4hwn_v7_0_0",
              "UV-K1 & UV-K5 V3 (F4HWN)"),
}
_ext_cache: dict[str, Optional[str]] = {}

# Externí ovladače pro *samostatné modely* (ne firmware varianty UV-K5).
# Mají vlastní protokol i vlastní detekční sondu. Importují se, aby se model
# objevil v seznamu modelů a šel ručně vybrat i detekovat.
# Klíč -> (modul v chirp.okui.drivers_ext, MODEL registrované třídy).
# Volitelně i VARIANT, když MODEL sdílí s ovladačem jádra.
_EXT_MODEL_DRIVERS = {
    "uvk10pro": ("chirp.okui.drivers_ext.uvk10pro_f4wat",
                 "UV-K10 Pro (F4WAT)"),
    "uv5rmini_open": ("chirp.okui.drivers_ext.uv5rmini_open",
                      "UV-5R Mini", "Open-UV5R-Mini"),
    # UV-K10 Pro s firmwarem F4HWN Fusion: mluví protokolem UV-K5 (ne
    # protokolem originálního FW), pozná se v _probe_uvk5 podle bajtu modelu.
    "f4hwn_k10pro": ("chirp.okui.drivers_ext.f4hwn_k10pro_v8_0_0",
                     "UV-K10 Pro (F4HWN Fusion)"),
}
_model_cache: dict[str, Optional[str]] = {}


def _load_model_driver(key: str) -> Optional[str]:
    """Líně naimportuje externí ovladač samostatného modelu a vrátí jeho ident
    (nebo None). Narozdíl od _load_ext_driver nepotřebuje wx stub. Kešuje se."""
    if key in _model_cache:
        return _model_cache[key]
    ident = None
    try:
        import importlib
        from chirp.okui import compat
        compat.ensure_wx_stub()                # některé ovladače dělají `import wx`
        spec = _EXT_MODEL_DRIVERS[key]
        module_path, model = spec[0], spec[1]
        variant = spec[2] if len(spec) > 2 else ""
        importlib.import_module(module_path)   # @directory.register se spustí
        for cand, cls in directory.DRV_TO_RADIO.items():
            if (getattr(cls, "MODEL", None) == model
                    and (getattr(cls, "VARIANT", "") or "") == variant):
                ident = cand
                break
        if ident is None:
            LOG.warning("ovladač modelu %s se naimportoval, ale model %r "
                        "nebyl v registru", module_path, model)
    except Exception as e:
        LOG.warning("ovladač modelu %r nelze načíst: %s", key, e)
    _model_cache[key] = ident
    return ident


def register_ext_drivers() -> None:
    """Zajistí, že se externí (komunitní) ovladače objeví v registru modelů,
    aby je bylo vidět v seznamu modelů (sekce Rádio). Volá se při stavbě
    seznamu. Chyba jednoho ovladače nerozbije ostatní."""
    for key in _EXT_MODEL_DRIVERS:
        _load_model_driver(key)
    for key in _EXT_FW_DRIVERS:
        _load_ext_driver(key)


def _load_ext_driver(key: str) -> Optional[str]:
    """Líně naimportuje externí ovladač a vrátí jeho ident do CHIRP registru
    (nebo None, když ho nelze načíst). Výsledek se kešuje."""
    if key in _ext_cache:
        return _ext_cache[key]
    ident = None
    try:
        import importlib
        from chirp.okui import compat
        compat.ensure_wx_stub()                # ovladač dělá `import wx`
        module_path, model = _EXT_FW_DRIVERS[key]
        importlib.import_module(module_path)   # @directory.register se spustí
        for cand, cls in directory.DRV_TO_RADIO.items():
            if getattr(cls, "MODEL", None) == model:
                ident = cand
                break
        if ident is None:
            LOG.warning("externí ovladač %s se naimportoval, ale model %r "
                        "nebyl nalezen v registru", module_path, model)
    except Exception as e:
        LOG.warning("externí ovladač pro %r nelze načíst: %s", key, e)
    _ext_cache[key] = ident
    return ident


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
    k10_ident = None
    try:
        pipe = _open_pipe(cls, device, 38400)
        fw = _sayhello(pipe)
        if fw and "f4hwn" in fw.lower():
            k10_ident = _probe_f4hwn_k10(pipe)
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
    if k10_ident:
        return Detection(device=device, ident=k10_ident,
                         label=f"Quansheng UV-K10 Pro ({fw})",
                         firmware=fw, baud=38400)
    # Pro známé alternativní firmwary použij plnohodnotný (zapisovatelný)
    # ovladač; jinak zůstává read-only náhrada.
    ident = UVK5_READ_IDENT
    fw_low = fw.lower()
    for key in _EXT_FW_DRIVERS:
        if key in fw_low:
            ext_ident = _load_ext_driver(key)
            if ext_ident:
                ident = ext_ident
            break
    label = f"Quansheng UV-K5/K1 ({fw})"
    if ident == UVK5_READ_IDENT:
        label += " – jen čtení"
    return Detection(device=device, ident=ident, label=label,
                     firmware=fw, baud=38400)


def _probe_f4hwn_k10(pipe) -> Optional[str]:
    """F4HWN běží na UV-K1/K5 V3 i na UV-K10 Pro se stejným protokolem;
    K10 Pro se pozná podle bajtu modelu v odpovědi na pozdrav. Ovladač F4HWN
    pro K10 Pro pozdrav odmítne (RadioError), když na druhé straně K10 není.
    Vrátí ident ovladače K10 Pro (F4HWN), nebo None."""
    ident = _load_model_driver("f4hwn_k10pro")
    if not ident:
        return None
    try:
        import sys
        mod = sys.modules[_get_radio(ident).__module__]
        mod._sayhello(pipe)
    except Exception as e:
        LOG.debug("není UV-K10 Pro s F4HWN: %s", e)
        return None
    return ident


def _probe_uvk10(device: str) -> Optional[Detection]:
    """Zkusí navázat spojení s Quansheng UV-K10 Pro (originální FW). Pošle
    jeho CONN_REQ a čeká CONN_RSP – rychlý, nedestruktivní handshake."""
    ident = _load_model_driver("uvk10pro")
    if not ident:
        return None
    cls = _get_radio(ident)
    pipe = None
    info = None
    try:
        pipe = _open_pipe(cls, device, 38400)
        radio = cls(None)
        radio.pipe = pipe
        info = radio._link()          # CONN_REQ -> CONN_RSP (parse_conn_rsp)
    except Exception as e:
        LOG.debug("UV-K10 Pro handshake na %s selhal: %s", device, e)
        info = None
    finally:
        if pipe is not None:
            try:
                pipe.close()
            except Exception:
                pass
    if not info:
        return None
    ver = (info.get("version") or "").strip()
    label = f"Quansheng UV-K10 Pro ({ver})" if ver else "Quansheng UV-K10 Pro"
    return Detection(device=device, ident=ident, label=label,
                     firmware=ver, baud=38400)


# Registr sond pro automatickou identifikaci. Každá sonda dostane device
# a vrátí Detection nebo None. Lze přidávat další rodiny stanic.
# UV-K5/K1 první (nejčastější), pak UV-K10 Pro.
_PROBES: list[Callable[[str], Optional[Detection]]] = [_probe_uvk5, _probe_uvk10]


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
def ble_capable(ident: Optional[str]) -> bool:
    """True, když ovladač daného modelu umí komunikovat přes Bluetooth LE
    (má HAS_BLE=True). Podle toho se v UI nabízí (ne)nabízí hledání BLE."""
    if not ident:
        return False
    ensure_ble_support()
    try:
        return bool(getattr(_get_radio(ident), "HAS_BLE", False))
    except Exception:
        return False


# Ovladače CHIRPu, které umí stejný protokol i přes BLE sériovou linku rádia
# (transparentní UART, u Baofengů FFE0/FFE1). Podtřídy dědí (UV-5G Mini).
_BLE_SERIAL_DRIVERS = (("chirp.drivers.baofeng_uv17Pro", "UV5RMini"),)
_ble_ready = False


def ensure_ble_support() -> None:
    """Označí BLE-schopné ovladače CHIRPu (HAS_BLE) a naučí
    ``platform.is_ble_serial`` poznat naše BLE linky (atribut ``kreeket_ble``).

    Ovladač UV-5R Mini podle toho volí menší bloky při zápisu přes BLE
    (oprava CHIRPu #12251); původní test podle názvu portu (/tmp/ttyBLE,
    registry Windows) na naše linky nesedí. Idempotentní."""
    global _ble_ready
    if _ble_ready:
        return
    _ble_ready = True
    import importlib
    for mod, name in _BLE_SERIAL_DRIVERS:
        try:
            setattr(getattr(importlib.import_module(mod), name), "HAS_BLE", True)
        except Exception as exc:
            LOG.debug("BLE příznak pro %s.%s: %s", mod, name, exc)
    try:
        from chirp import platform as cp
    except Exception:
        return
    for kname in ("Platform", "UnixPlatform", "Win32Platform"):
        klass = getattr(cp, kname, None)
        if klass is None:
            continue
        orig = klass.__dict__.get("is_ble_serial")
        if orig is None and kname != "Platform":
            continue
        if getattr(orig, "_kreeket", False):
            continue

        def is_ble_serial(self, serial, _orig=orig):
            if getattr(serial, "kreeket_ble", False):
                return True
            if _orig is None:
                return False
            try:
                return bool(_orig(self, serial))
            except Exception:           # např. roura bez atributu .port
                return False
        is_ble_serial._kreeket = True
        setattr(klass, "is_ble_serial", is_ble_serial)


def _get_radio(ident: str):
    """directory.get_radio(ident), ale když ident chybí (externí ovladač ještě
    nenaregistrovaný – třeba po obnově posledního spojení), doregistruje je."""
    ensure_ble_support()
    try:
        return directory.get_radio(ident)
    except Exception:
        register_ext_drivers()
        return directory.get_radio(ident)


def read_memories(ident: str, device: str, baud: Optional[int] = None,
                  progress: Optional[Callable[[object], None]] = None):
    """Stáhne obsah stanice a vrátí (channels, info, radio).

    channels: list backend.Channel; info: dict(firmware, model, vendor);
    radio: samotný objekt rádia CHIRP s načteným obrazem (pipe je už zavřená,
    ale objekt lze dál editovat a uložit jako nativní .img).
    """
    from chirp.okui import backend
    cls = _get_radio(ident)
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
    return channels, info, radio


# zapamatovaná funkční BLE sériová dvojice (rx, tx) pro danou adresu –
# aby zápis použil stejné charakteristiky jako úspěšné čtení
_ble_pair_cache: dict = {}


def read_memories_ble(ident: str, address: str,
                      progress: Optional[Callable[[object], None]] = None):
    """Jako read_memories, ale přes Bluetooth LE.

    Rádio nemusí používat Nordic UART (UV-K10 Pro má vlastní vendor službu),
    proto zkusíme kandidátské dvojice charakteristik write+notify postupně,
    dokud ovladač nenaváže spojení. Vrací (channels, info, radio).
    """
    from chirp.okui import backend, ble
    cls = _get_radio(ident)
    pipe = ble.get_pipe(address)         # držené spojení (bez reconnectů)
    ok = False
    try:
        pairs = pipe.candidate_pairs()
        if not pairs:
            pairs = [(pipe._rx_uuid, pipe._tx_uuid, "")]
        known = _ble_pair_cache.get(address)
        if known in [(p[0], p[1]) for p in pairs]:   # osvědčená linka napřed
            pairs = sorted(pairs, key=lambda p: (p[0], p[1]) != known)
        last_exc = None
        for i, (rx, tx, su) in enumerate(pairs):
            if (rx, tx) != (pipe._rx_uuid, pipe._tx_uuid):
                pipe.use_pair(rx, tx)    # jen přepni linku, zůstává připojeno
            # ovladač bez vlastního BLE handshake (Baofeng UV-5R Mini…): BLE
            # modul může po připojení poslat hlášku → zahodit, 1× zopakovat
            generic = not hasattr(cls, "_link")
            radio = None
            for attempt in range(2 if generic else 1):
                if generic:
                    pipe.drain()
                radio = cls(pipe)
                # Přes BLE jede UV-K10 Pro protokol v PLAINTEXTU (bez XOR
                # obfuskace) – ověřeno odposlechem originální appky.
                radio._obfuscate = False
                if progress:
                    radio.status_fn = progress
                try:
                    radio.sync_in()
                    break
                except Exception as exc:  # tahle linka nefunguje
                    last_exc = exc
                    radio = None
                    LOG.info("BLE linka %s nefunguje (%s)", su, exc)
            if radio is None:
                continue
            radio._ble_pair = (rx, tx)   # zapamatuj pro zápis
            _ble_pair_cache[address] = (rx, tx)
            channels, features = backend.read_channels(radio)
            info = {
                "vendor": getattr(radio, "VENDOR", ""),
                "model": getattr(radio, "MODEL", ""),
                "firmware": "",
            }
            ok = True
            return channels, info, radio
        raise last_exc or RuntimeError(
            "Přes BLE se nepodařilo navázat spojení s rádiem "
            "(žádná sériová linka neodpověděla).")
    finally:
        if not ok:
            ble.drop_pipe(address)


def connect_ble(ident: str, address: str) -> str:
    """Jen naváže a OVĚŘÍ BLE spojení s rádiem (CONN handshake) – BEZ čtení
    pamětí. Zjistí funkční dvojici charakteristik (write+notify) a zapamatuje
    ji (``_ble_pair_cache``) pro pozdější zápis. Vrací štítek s verzí firmwaru;
    při neúspěchu vyhodí výjimku.

    Použití: uživatel má v programu načtený vlastní obraz a chce ho jen nahrát
    do rádia přes BLE, aniž by nejdřív stahoval obsah rádia.
    """
    from chirp.okui import ble
    cls = _get_radio(ident)
    pipe = ble.get_pipe(address)         # spojení zůstane pro čtení/zápis
    ok = False
    try:
        pairs = pipe.candidate_pairs()
        if not pairs:
            pairs = [(pipe._rx_uuid, pipe._tx_uuid, "")]
        last_exc = None
        for i, (rx, tx, su) in enumerate(pairs):
            if (rx, tx) != (pipe._rx_uuid, pipe._tx_uuid):
                pipe.use_pair(rx, tx)    # jen přepni linku, zůstává připojeno
            if not hasattr(cls, "_link"):
                # ovladač bez lehkého handshake (např. Baofeng UV-5R Mini):
                # ověřili jsme jen spojení a sériovou linku, zbytek ukáže čtení
                _ble_pair_cache[address] = (rx, tx)
                ok = True
                return ("%s %s" % (getattr(cls, "VENDOR", ""),
                                   getattr(cls, "MODEL", ""))).strip() or ident
            radio = cls(pipe)
            radio._obfuscate = False     # BLE = plaintext rámce (viz read)
            try:
                info = radio._link()     # jen handshake (CONN), NEčte paměti
            except Exception as exc:     # tahle linka neodpověděla, zkus další
                last_exc = exc
                LOG.info("BLE linka %s neodpověděla na handshake (%s)", su, exc)
                continue
            _ble_pair_cache[address] = (rx, tx)   # pro pozdější zápis
            ver = info.get("version", "") if isinstance(info, dict) else ""
            label = ("%s %s" % (getattr(cls, "VENDOR", ""),
                                getattr(cls, "MODEL", ""))).strip() or ident
            ok = True
            return (label + ("  " + ver if ver else "")).strip()
        raise last_exc or RuntimeError(
            "Přes BLE se nepodařilo navázat spojení s rádiem "
            "(žádná sériová linka neodpověděla).")
    finally:
        if not ok:
            ble.drop_pipe(address)


def connect_cable(ident: str, device: str,
                  baud: Optional[int] = None) -> tuple[bool, str]:
    """Jen OVĚŘÍ spojení s vybraným modelem na daném portu – BEZ stažení pamětí
    a bez zápisu. Vrací (verified, label):

    * verified=True  – rádio odpovědělo na rychlý handshake (máme i firmware),
    * verified=False – port se povedlo otevřít, ale tento model rychlý test
      komunikace nemá (skutečné spojení ověří až „Načíst z rádia").

    Při nedostupném portu (neexistuje, obsazený, bez práv) vyhodí výjimku.
    """
    cls = _get_radio(ident)
    vendor = getattr(cls, "VENDOR", "")
    model = getattr(cls, "MODEL", "")
    base = ("%s %s" % (vendor, model)).strip() or ident
    pipe = _open_pipe(cls, device, baud or 38400)   # vyhodí při nedostupném portu
    try:
        # UV-K10 Pro (a příbuzné s lehkým CONN handshake)
        if hasattr(cls, "_link"):
            radio = cls(None)
            radio.pipe = pipe
            info = radio._link()
            ver = ((info.get("version", "") if isinstance(info, dict) else "")
                   or "").strip()
            return True, (base + ("  " + ver if ver else "")).strip()
        # UV-K5/K1 rodina (včetně alternativních firmwarů): _sayhello
        try:
            from chirp.drivers import uvk5
            is_uvk5 = issubclass(cls, uvk5.UVK5RadioBase)
        except Exception:
            uvk5 = None
            is_uvk5 = False
        if is_uvk5 and uvk5 is not None:
            fw = uvk5._sayhello(pipe)
            if fw:
                return True, (base + "  " + str(fw)).strip()
            raise RuntimeError(
                "Rádio na portu neodpovědělo – zkontroluj kabel a zapnuté rádio.")
        # ostatní modely: umíme ověřit jen dostupnost portu
        return False, base
    finally:
        try:
            pipe.close()
        except Exception:
            pass


def upload_radio_ble(radio, address: str,
                     progress: Optional[Callable[[object], None]] = None) -> None:
    """Jako upload_radio, ale přes Bluetooth LE (nahraje nativní obraz).

    Použije stejnou dvojici charakteristik, jaká fungovala při čtení.
    """
    from chirp.okui import ble
    pair = getattr(radio, "_ble_pair", None) or _ble_pair_cache.get(address)
    rx, tx = pair if pair else (None, None)
    pipe = ble.get_pipe(address, rx_uuid=rx, tx_uuid=tx)
    radio.pipe = pipe
    ok = False
    radio._obfuscate = False             # BLE = plaintext rámce (viz read)
    if progress:
        radio.status_fn = progress
    try:
        if not hasattr(type(radio), "_link"):
            pipe.drain()                 # úvodní hláška BLE modulu (viz čtení)
        try:
            radio.sync_out()
            ok = True
        except Exception as exc:
            better = _with_hint(radio, exc)
            if better is None:
                raise
            raise better from exc
    finally:
        if not ok:
            ble.drop_pipe(address)


def open_fw_hint(radio, exc) -> Optional[str]:
    """Rada k zamítnutému zápisu: původní ovladač UV-5R Mini přes Bluetooth
    na rádiu s firmwarem Open-UV5R-Mini skončí NAKem na bloku 0x8000/0x9000
    (128B bloky s výplní) – správný je model „UV-5R Mini (Open-UV5R-Mini)“."""
    import re
    from chirp.okui.i18n import t
    if (getattr(radio, "VENDOR", "") != "Baofeng"
            or getattr(radio, "MODEL", "") != "UV-5R Mini"
            or getattr(radio, "VARIANT", "")):
        return None
    m = re.search(r"Bad ack writing block (8000|9000)\b", str(exc))
    return t("ble.open_fw", block=m.group(1)) if m else None


def _with_hint(radio, exc):
    """Výjimka zápisu doplněná o radu (open_fw_hint), jinak None."""
    from chirp import errors
    hint = open_fw_hint(radio, exc)
    return errors.RadioError("%s (%s)" % (hint, exc)) if hint else None


class ReadOnlyRadio(Exception):
    """Rádio/firmware je jen pro čtení – zápis není možný."""


def upload_radio(radio, device: str, baud=None,
                 progress: Optional[Callable[[object], None]] = None) -> None:
    """Nahraje do stanice přímo aktuální (editovaný) obraz daného radia.

    Používá se, když je v programu načtený nativní obraz rádia (stejný model
    jako připojené rádio) – nahraje se přesně to, co je v obraze, včetně
    pozic a všech nastavení (jako CHIRP). Objekt rádia má zavřenou pipe
    z předchozího čtení, tak mu dáme novou.
    """
    pipe = _open_pipe(type(radio), device, baud)
    radio.pipe = pipe
    if "_obfuscate" in vars(radio):
        # obraz načtený přes BLE má plaintext rámce; kabel chce původní (XOR)
        del radio._obfuscate
    if progress:
        radio.status_fn = progress
    try:
        radio.sync_out()
    finally:
        try:
            pipe.close()
        except Exception:
            pass


def write_memories(ident: str, device: str, channels, baud=None,
                   progress: Optional[Callable[[object], None]] = None) -> int:
    """Zapíše kanály do stanice (upload).

    Bezpečný postup CHIRPu: nejdřív načte aktuální obraz, vloží do něj
    kanály a teprve pak ho nahraje zpět – ostatní nastavení zůstanou.
    Vrací počet zapsaných kanálů. U stanic s nepodporovaným firmwarem
    (jen pro čtení) vyhodí ReadOnlyRadio.
    """
    from chirp.okui import backend, parts
    cls = _get_radio(ident)
    if getattr(cls, "VARIANT", "") == "unsupported":
        raise ReadOnlyRadio(
            "Rádio má nepodporovaný firmware – obraz je jen pro čtení.")
    pipe = _open_pipe(cls, device, baud)
    radio = cls(pipe)
    if progress:
        radio.status_fn = progress
    try:
        radio.sync_in()                       # načti aktuální obraz
        lo, _hi = parts.mem(radio).get_features().memory_bounds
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
