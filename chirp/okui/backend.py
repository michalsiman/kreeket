# KREEKET - backend: tenká vrstva nad jádrem CHIRP
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Napojení moderního GUI na jádro CHIRP.

Tento modul schválně neobsahuje žádný kód GUI - jen převádí objekty
jádra CHIRP (``chirp.directory``, ``chirp_common``) na jednoduché datové
struktury, se kterými se pohodlně pracuje v UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace as _dc_replace
from typing import Optional

import os
import re
import shutil
import unicodedata

from chirp import directory, chirp_common
from chirp.settings import (RadioSettingValueList, RadioSettingValueBoolean,
                            RadioSettingValueInteger, RadioSettingValueFloat)
from chirp.okui import compat, parts, zones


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
    # per-kanálové „extra" volby ovladače (APRS, scan-list, scrambler…),
    # zploštělé pro GUI: seznam dictů {name,label,kind,value,choices,min,max}.
    extra: list = field(default_factory=list)
    # tóny navíc (DCS na příjmu, polarita, cross režim) – hlavně z bloků
    rx_dtcs: int = 0
    dtcs_polarity: str = "NN"
    cross_mode: str = ""
    # poloha pevné stanice (převaděč, letiště…) – z bloků; do rádia se
    # nezapisuje, slouží pro budoucí hledání „v okolí"
    lat: Optional[float] = None
    lon: Optional[float] = None
    location: str = ""
    # názvy zón, ve kterých kanál je (None = rádio zóny nemá / neměnit)
    zones: Optional[list] = None

    @property
    def tone(self) -> float:
        """Tón, který kanál opravdu používá: u TSQL je to ``ctone``
        (``rtone`` tam může mít jakoukoli hodnotu, často 88.5)."""
        return self.ctone if self.tmode == "TSQL" else self.rtone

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
    compat.ensure()
    directory.import_drivers()
    # přidej i externí (komunitní) ovladače, aby byly v seznamu modelů
    from chirp.okui import comm
    comm.register_ext_drivers()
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
    compat.ensure()
    directory.import_drivers()
    return directory.get_radio_by_image(path)


def new_csv():
    """Vytvoří nový prázdný univerzální seznam kanálů (generic CSV).

    Stejně jako „New" v CHIRP: radio-agnostický editovatelný seznam, který
    se dá později zapsat do konkrétního radia. Ukládá se jako .csv.
    """
    compat.ensure()
    from chirp.drivers import generic_csv
    return generic_csv.CSVRadio(None)


def new_radio(ident: str):
    """Vytvoří nový PRÁZDNÝ obraz pro konkrétní model (jako „New" pro dané
    rádio) – počet pamětí i nastavení odpovídají tomu modelu. Vrací objekt
    radia; vyhodí, když model prázdný obraz nepodporuje (volající pak spadne
    na generic CSV).

    Klonovací rádia potřebují paměťovou mapu. Nejdřív zkusíme 0xFF (vymazaný
    flash), pak 0x00. Obraz bereme, jen když jde přečíst KAŽDOU paměť, všechny
    jsou prázdné a do první jde zapsat kanál – jinak by se v Pamětech
    neobjevil jediný řádek (např. Alinco, TYT TH-7800, Yaesu FT-60/VX).
    """
    compat.ensure()
    directory.import_drivers()
    from chirp.okui import comm
    comm.register_ext_drivers()
    cls = directory.get_radio(ident)
    radio = cls(None)
    if getattr(radio, "_mmap", None) not in (None, b""):
        return radio
    size = getattr(cls, "_memsize", 0) or 0
    if not size:
        raise ValueError("model %s nepodporuje prázdný obraz" % ident)
    radio = _blank_radio(cls, size)
    if radio is None:
        raise ValueError("model %s nepodporuje prázdný obraz" % ident)
    return radio


def _blank_mems_ok(radio) -> bool:
    """Každá paměť jde přečíst a je prázdná; nečitelné/neprázdné se zkusí
    vymazat ovladačem (erase_memory / prázdná set_memory)."""
    lo, hi = radio.get_features().memory_bounds
    for i in range(lo, hi + 1):
        try:
            if radio.get_memory(i).empty:
                continue
        except Exception:
            pass
        try:
            m = chirp_common.Memory()
            m.number = i
            m.empty = True
            radio.erase_memory(i) if hasattr(radio, "erase_memory") \
                else radio.set_memory(m)
            if not radio.get_memory(i).empty:
                return False
        except Exception:
            return False
    return True


def _blank_writable(cls, data: bytes) -> bool:
    """Do první paměti (na kopii obrazu) jde zapsat obyčejný kanál a přečíst
    ho zpět – jinak by prázdný obraz nešel naplnit."""
    from chirp import memmap
    try:
        r = cls(None)
        r._mmap = memmap.MemoryMapBytes(bytes(data))
        r.process_mmap()
        rf = r.get_features()
        lo = rf.memory_bounds[0]
        m = chirp_common.Memory()
        m.number = lo
        m.freq = 0
        for lo_hz, hi_hz in (rf.valid_bands or [(144000000, 148000000)]):
            if hi_hz - lo_hz >= 25000:
                m.freq = lo_hz + ((hi_hz - lo_hz) // 2 // 25000) * 25000
                break
        if rf.valid_modes:
            m.mode = "FM" if "FM" in rf.valid_modes else rf.valid_modes[0]
        if rf.valid_name_length:
            m.name = "T"
        if r.validate_memory(m):
            return False
        r.set_memory(m)
        return not r.get_memory(lo).empty
    except Exception:
        return False


def _blank_radio(cls, size: int):
    from chirp import memmap
    for fill in (b"\xff", b"\x00"):
        try:
            r = cls(None)
            r._mmap = memmap.MemoryMapBytes(fill * size)
            r.process_mmap()
            if not _blank_mems_ok(r):
                continue
            if not _blank_writable(cls, r._mmap.get_packed()):
                continue
            return r
        except Exception:
            continue
    return None


def _cls_can_blank(cls) -> bool:
    """True, když pro třídu ovladače lze vyrobit prázdný obraz – stejná
    kontrola jako new_radio() (čitelné prázdné paměti, zápis kanálu)."""
    size = getattr(cls, "_memsize", 0) or 0
    if not size:
        return False
    try:
        return _blank_radio(cls, size) is not None
    except Exception:
        return False


def model_blankable(ident: str) -> bool:
    """True, když pro daný model lze vytvořit prázdný obraz bez čtení z rádia.
    Přesné (ověří i process_mmap) – jeden ovladač, rychlé."""
    try:
        compat.ensure()
        directory.import_drivers()
        from chirp.okui import comm
        comm.register_ext_drivers()
        return _cls_can_blank(directory.get_radio(ident))
    except Exception:
        return False


def _driver_signature() -> str:
    """Otisk sady registrovaných ovladačů – pro bezpečné cacheování seznamu
    blankovatelných modelů mezi spuštěními (změní se při přidání/úbytku)."""
    import hashlib
    idents = sorted(directory.DRV_TO_RADIO.keys())
    # „v2“ = kontrola čitelných prázdných pamětí (starší cache neplatí)
    return hashlib.sha1(("v2\n" + "\n".join(idents)).encode("utf-8")).hexdigest()[:16]


def blankable_signature() -> str:
    compat.ensure()
    directory.import_drivers()
    from chirp.okui import comm
    comm.register_ext_drivers()
    return _driver_signature()


def blankable_idents() -> tuple[str, list[str]]:
    """Vrátí (signature, idents) – identy modelů, pro které lze vytvořit prázdný
    obraz bez čtení z rádia. POMALÉ (projde všechny ovladače) – volat na pozadí
    a výsledek cacheovat podle signature."""
    compat.ensure()
    directory.import_drivers()
    from chirp.okui import comm
    comm.register_ext_drivers()
    sig = _driver_signature()
    out = [ident for ident, cls in directory.DRV_TO_RADIO.items()
           if _cls_can_blank(cls)]
    out.sort()
    return sig, out


def setting_heading(rs) -> Optional[str]:
    """Některé ovladače (F4HWN) dělají nadpisy a oddělovače nastavení jako
    neměnné textové položky z řady „=====“ („====== Radio state ====…“).
    Pro takovou položku vrátí text nadpisu („Radio state“), pro čistý
    oddělovač nebo prázdnou mezeru prázdný řetězec; pro běžnou položku None."""
    from chirp.settings import RadioSetting, RadioSettingValueString
    if not isinstance(rs, RadioSetting):
        return None
    vals = rs.value if isinstance(rs.value, list) else [rs.value]
    if len(vals) != 1 or not isinstance(vals[0], RadioSettingValueString):
        return None
    v = vals[0]
    try:
        if v.get_mutable():
            return None
        value = str(v.get_value())
    except Exception:
        return None
    label = str(rs.get_shortname() or "")
    if "===" not in label and "===" not in value and (label.strip()
                                                     or value.strip()):
        return None
    head = label.strip("= \t")
    sub = value.strip("= \t")
    if sub and sub != head:
        return f"{head} – {sub}" if head else sub
    return head


def setting_link(rs, radio) -> Optional[str]:
    """Ovladače F4HWN mají zaškrtávátka „Go to the web page … select this
    box“, která ve wxPythonu otevřou okno a prohlížeč. Bez wx nefungují –
    UI místo nich ukáže odkaz. Vrátí URL, nebo None pro běžnou položku."""
    import sys
    from chirp.settings import RadioSetting, RadioSettingValueBoolean
    if not isinstance(rs, RadioSetting) or not isinstance(
            rs.value, RadioSettingValueBoolean):
        return None
    m = re.match(r"Update_(Firmware|Driver)", rs.get_name() or "")
    if not m:
        return None
    mod = sys.modules.get(type(radio).__module__)
    names = (("CHIRP_DRIVER_VERSION_UPDATE", "FIRMWARE_VERSION_UPDATE")
             if m.group(1) == "Driver" else ("FIRMWARE_VERSION_UPDATE",))
    for n in names:
        url = getattr(mod, n, None)
        if isinstance(url, str) and url.startswith("https://"):
            return url
    return None


def blankable_scan_to_file(path: str) -> int:
    """Obsluha ``kreeket --blankable-scan=PATH``: projde ovladače v tomto
    (samostatném) procesu s nízkou prioritou a výsledek zapíše jako JSON
    ``{"sig": ..., "idents": [...]}``. Okno KREEKETu tak během dlouhého
    průchodu (desítky sekund) nesoupeří o GIL a nesekne se."""
    import json
    try:
        sig, idents = blankable_idents()
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"sig": sig, "idents": idents}, f)
        os.replace(tmp, path)
        return 0
    except Exception:
        return 1


_SCAN_PROCS: set = set()
_SCAN_STOP = {"on": False}


def blankable_scan_stopped() -> bool:
    return _SCAN_STOP["on"]


def stop_blankable_scan() -> None:
    """Ukončí běžící pomocné procesy průchodu ovladači (při zavření okna),
    aby program na konci nečekal, než doběhnou."""
    _SCAN_STOP["on"] = True
    for p in list(_SCAN_PROCS):
        try:
            p.kill()
        except Exception:
            pass


def blankable_idents_subprocess(timeout: float = 900.0
                                ) -> Optional[tuple[str, list[str]]]:
    """Totéž co :func:`blankable_idents`, ale v samostatném procesu (viz
    :func:`blankable_scan_to_file`). Vrátí None, když se proces nepodaří
    spustit nebo nedoběhne – volající pak může počítat sám."""
    import json
    import subprocess
    import sys
    import tempfile
    fd, out = tempfile.mkstemp(prefix="kreeket-blank-", suffix=".json")
    os.close(fd)
    arg = "--blankable-scan=" + out
    if getattr(sys, "frozen", False):
        cmd = [sys.executable, arg]
    else:
        cmd = [sys.executable, "-c",
               "from chirp.okui import run; run()", arg]
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **kw)
        _SCAN_PROCS.add(proc)
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            return None
        finally:
            _SCAN_PROCS.discard(proc)
        if rc != 0:
            return None
        with open(out, "r", encoding="utf-8") as f:
            data = json.load(f)
        return str(data["sig"]), [str(x) for x in data["idents"]]
    except Exception:
        return None
    finally:
        try:
            os.unlink(out)
        except OSError:
            pass


def _tmode_to_str(mem: chirp_common.Memory) -> str:
    return mem.tmode or ""


def _extract_extra(mem) -> list[dict]:
    """Zploští ``mem.extra`` (RadioSettingGroup ovladače) na seznam dictů,
    se kterými GUI pohodlně pracuje (a lze je zapsat zpět). Prázdné, když
    ovladač per-kanálové volby nemá (např. generic CSV)."""
    group = getattr(mem, "extra", None)
    if not group:
        return []
    out: list[dict] = []
    for rs in group:
        try:
            v = rs.value
        except Exception:
            continue
        item = {"name": rs.get_name(),
                "label": rs.get_shortname() or rs.get_name()}
        try:
            if isinstance(v, RadioSettingValueList):
                item.update(kind="list", value=str(v.get_value()),
                            choices=list(v.get_options()))
            elif isinstance(v, RadioSettingValueBoolean):
                item.update(kind="bool", value=bool(v.get_value()))
            elif isinstance(v, RadioSettingValueInteger):
                item.update(kind="int", value=int(v.get_value()),
                            min=v.get_min(), max=v.get_max())
            elif isinstance(v, RadioSettingValueFloat):
                item.update(kind="float", value=float(v.get_value()))
            else:
                item.update(kind="str", value=str(v.get_value()))
        except Exception:
            continue
        out.append(item)
    return out


# Přeskočení kanálu při skenování (mem.skip == "S") – standardní pole paměti
# CHIRPu; GUI ho ukazuje jako první „extra" volbu kanálu, takže je vidět ve
# sloupcích tabulky i v editoru na desktopu, webu i Androidu.
SKIP_NAME = "__skip"
SKIP_LABEL = "Scan skip"


def _skip_supported(rf) -> bool:
    return "S" in (getattr(rf, "valid_skips", None) or [])


def _skip_item(mem) -> dict:
    return {"name": SKIP_NAME, "label": SKIP_LABEL, "kind": "bool",
            "value": (getattr(mem, "skip", "") or "") == "S"}


def _apply_skip(mem, spec, rf=None) -> None:
    """Zapíše „Scan skip" z extra položek předlohy do ``mem.skip``."""
    if rf is not None and not _skip_supported(rf):
        return
    for it in (getattr(spec, "extra", None) or []):
        if it.get("name") == SKIP_NAME:
            mem.skip = "S" if it.get("value") else ""
            return


def _one_tone(rf) -> bool:
    return rf is not None and not getattr(rf, "has_ctone", True)


def _fit_tsql(mem, rf) -> None:
    """Rádio s jediným tónem bere tón pro TSQL z ``rtone``."""
    if mem.tmode == "TSQL" and _one_tone(rf):
        mem.rtone = mem.ctone


def _mem_to_channel(mem, number: int | None = None, rf=None) -> Channel:
    """Převede ``chirp_common.Memory`` na zploštělý :class:`Channel`."""
    num = mem.number if number is None else number
    if getattr(mem, "empty", False):
        return Channel(number=num, empty=True)
    extra = _extract_extra(mem)
    # ovladač se scan-listy (UV-K10 Pro) řeší přeskočení vlastní volbou
    if (rf is not None and _skip_supported(rf)
            and not any(e.get("name") == "scanlist" for e in extra)):
        extra.insert(0, _skip_item(mem))
    return Channel(
        number=mem.number,
        name=(mem.name or "").strip(),
        # int: ovladač umí vrátit živý prvek mapy, ten by se měnil s obrazem
        freq=None if mem.freq is None else int(mem.freq),
        duplex=mem.duplex or "",
        offset=None if mem.offset is None else int(mem.offset),
        tmode=_tmode_to_str(mem),
        rtone=mem.rtone,
        # rádia s jediným tónem (Yaesu…) ho mají i pro TSQL v rtone
        ctone=mem.rtone if _one_tone(rf) else mem.ctone,
        dtcs=mem.dtcs,
        mode=mem.mode or "",
        power=str(mem.power) if mem.power else "",
        comment=(getattr(mem, "comment", "") or "").strip(),
        extra=extra,
    )


def read_channels(radio) -> tuple[list[Channel], object]:
    """Načte paměťové kanály z objektu radia.

    Vrací (seznam kanálů, features), kde features je ``RadioFeatures``.
    """
    radio = parts.mem(radio, fresh=True)
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    channels: list[Channel] = []
    zmap = zones.by_channel(radio) if zones.supported(radio) else None
    for i in range(lo, hi + 1):
        try:
            mem = radio.get_memory(i)
        except Exception:
            continue
        ch = _mem_to_channel(mem, number=i, rf=rf)
        if zmap is not None and not ch.empty:
            ch.zones = zmap.get(i, [])
        channels.append(ch)
    return channels, rf


def read_one(radio, number: int) -> Channel:
    """Načte jeden kanál (paměť) – levné obnovení po úpravě buňky."""
    radio = parts.mem(radio)
    try:
        mem = radio.get_memory(number)
    except Exception:
        return Channel(number=number, empty=True)
    try:
        rf = radio.get_features()
    except Exception:
        rf = None
    ch = _mem_to_channel(mem, number=number, rf=rf)
    if zones.supported(radio) and not ch.empty:
        ch.zones = zones.names_for(radio, number)
    return ch


# ---- zápis kanálů do radia a uložení ---------------------------------

def _find_empty_slots(radio, count: int) -> list[int]:
    radio = parts.mem(radio)
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    slots: list[int] = []
    for i in range(lo, hi + 1):
        try:
            mem = radio.get_memory(i)
        except Exception:
            continue
        if getattr(mem, "empty", False):
            slots.append(i)
            if len(slots) >= count:
                break
    return slots


def apply_channels_to_radio(radio, specs) -> tuple[int, list[str]]:
    """Zapíše kanály (Channel apod.) do volných pamětí radia.

    Vrací (počet zapsaných, seznam varování). Nevalidní kanály přeskočí.
    ``duplex == "off"`` znamená příjem bez vysílání (RX only).
    """
    radio = parts.mem(radio)
    rf = radio.get_features()
    warnings: list[str] = []
    slots = _find_empty_slots(radio, len(specs))
    if len(slots) < len(specs):
        warnings.append(
            f"Volných pamětí jen {len(slots)} z potřebných {len(specs)} – "
            f"zapíše se jen část.")
    written = 0
    for slot, spec in zip(slots, specs):
        ok, warn = _write_spec(radio, rf, slot, spec)
        if ok:
            written += 1
        elif warn:
            warnings.append(warn)
    return written, warnings


def ascii_name(name, rf=None) -> str:
    """Jméno kanálu pro zápis do rádia: VŽDY ASCII bez diakritiky a bez
    znaků, které většina radiostanic neumí zobrazit.

    Diakritiku rozloží a akcenty zahodí (á→a, č→c, ř→r, ě→e, š→s …),
    ponechá jen tisknutelné ASCII a (když to rádio hlásí) jen znaky z jeho
    povolené sady ``valid_characters``.
    """
    if not name:
        return ""
    s = unicodedata.normalize("NFKD", str(name))
    s = s.encode("ascii", "ignore").decode("ascii")
    s = "".join(ch for ch in s if 32 <= ord(ch) < 127)
    valid = getattr(rf, "valid_characters", None) if rf is not None else None
    if valid:
        s = "".join(ch for ch in s if ch in valid)
    return s


def _write_spec(radio, rf, slot: int, spec) -> tuple[bool, str | None]:
    """Zapíše jednu předlohu kanálu do paměti `slot`. (ok, varování)."""
    name_len = getattr(rf, "valid_name_length", 8) or 8
    valid_modes = set(getattr(rf, "valid_modes", []) or [])
    try:
        mem = chirp_common.Memory()
        mem.number = slot
        mem.freq = int(spec.freq)
        mem.name = ascii_name(getattr(spec, "name", ""), rf)[:name_len]
        try:
            mem.comment = getattr(spec, "comment", "") or ""
        except Exception:
            pass
        mem.mode = pick_mode(valid_modes, getattr(spec, "mode", "") or "FM")
        mem.duplex = _coerce_duplex(rf, getattr(spec, "duplex", "") or "")
        mem.offset = int(getattr(spec, "offset", 0) or 0)
        _apply_tones(mem, spec)
        _fit_tsql(mem, rf)
        lvl = pick_power(rf, getattr(spec, "power", ""))
        if lvl is not None:
            mem.power = lvl
        _apply_skip(mem, spec, rf)
        msgs = radio.validate_memory(mem)
        hard = [str(m) for m in msgs
                if isinstance(m, chirp_common.ValidationError)
                or not isinstance(m, chirp_common.ValidationWarning)]
        if hard:
            return False, f"{getattr(spec, 'name', '?')}: {'; '.join(hard)}"
        radio.set_memory(mem)
        # přepsaný kanál zóny nedědí; kopie z tabulky si nese svoje
        zones.set_for(radio, slot, getattr(spec, "zones", None) or ())
        return True, None
    except Exception as exc:
        return False, f"{getattr(spec, 'name', '?')}: {exc}"


# do tohoto rozdílu RX/TX se přímo zadaná TX frekvence ukládá jako +/− posun
# (běžné převaděče: 0,6 / 1,6 / 7,6 / 28 MHz…); větší rozdíl jde jako split
TX_SHIFT_MAX = 50_000_000


def tx_to_duplex(rx: int, tx: int, valid_duplexes=None) -> tuple[str, int]:
    """Převede přímo zadanou TX frekvenci na duplex/offset podle CHIRPu.

    Výsledek je standardní CHIRP (``+``/``-`` s posunem, nebo ``split``
    s TX frekvencí v ``offset``), takže obraz i CSV zůstávají kompatibilní.
    Split se použije jen pro velký rozdíl a jen když ho rádio umí; jinak se
    zkusí posun (validaci rozsahu pak provede ovladač rádia)."""
    valid = (list(valid_duplexes) if valid_duplexes is not None
             else ["", "+", "-", "split"])
    diff = int(tx) - int(rx)
    if diff == 0:
        return "", 0
    sign = "+" if diff > 0 else "-"
    if abs(diff) <= TX_SHIFT_MAX and sign in valid:
        return sign, abs(diff)
    if "split" in valid:
        return "split", int(tx)
    return sign, abs(diff)


def _coerce_duplex(rf, duplex: str) -> str:
    """Vrátí duplex, který rádio umí. Když kanál „jen poslech" (duplex 'off')
    rádio nepodporuje (nemá 'off' ve valid_duplexes), zapíše se jako simplex
    ('') – poslouchat na něm jde, jen rádio neumí zakázat vysílání."""
    valid = getattr(rf, "valid_duplexes", None)
    # jen „off" lze bezpečně nahradit simplexem (poslech); split/+/- ne –
    # to by vysílalo na špatném kmitočtu, takže ať to zachytí validace
    if duplex == "off" and valid is not None and duplex not in valid:
        return ""
    return duplex


# náhrada módu, když ho rádio neumí (úzké ↔ široké stejného druhu)
_MODE_FALLBACK = {"NFM": ("FM",), "FM": ("NFM",), "WFM": ("FM",),
                  "NAM": ("AM",), "AM": ("NAM",), "LSB": ("USB",),
                  "USB": ("LSB",), "CW": ("USB",)}


def pick_mode(valid_modes, mode: str) -> str:
    """Mód, který rádio umí: požadovaný, jinak příbuzný, jinak FM."""
    mode = mode or "FM"
    if not valid_modes or mode in valid_modes:
        return mode
    for alt in _MODE_FALLBACK.get(mode, ()):
        if alt in valid_modes:
            return alt
    return "FM" if "FM" in valid_modes else next(iter(valid_modes))


def _watts(level) -> float:
    try:
        return chirp_common.dBm_to_watts(float(level))
    except Exception:
        return 0.0


def pick_power(rf, power):
    """Výkon z textu ("low"/"high"/"5W"/"500mW"/štítek rádia) → úroveň
    z ``rf.valid_power_levels`` (nejbližší). None = nenastavovat."""
    levels = list(getattr(rf, "valid_power_levels", None) or [])
    if not levels or not power:
        return None
    s = str(power).strip().lower()
    for lvl in levels:
        if str(lvl).strip().lower() == s:
            return lvl
    by_w = sorted(levels, key=_watts)
    if s in ("min", "low"):
        return by_w[0]
    if s in ("max", "high"):
        return by_w[-1]
    if s in ("mid", "medium"):
        return by_w[len(by_w) // 2]
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(mw|w)?$", s)
    if not m:
        return None
    w = float(m.group(1)) / (1000 if m.group(2) == "mw" else 1)
    if w <= 0:
        return None
    import math
    return min(by_w, key=lambda lvl: abs(math.log(max(_watts(lvl), 1e-3) / w)))


def _apply_tones(mem, spec) -> None:
    """Tóny předlohy (Tone/TSQL/DTCS/Cross) → paměť CHIRP."""
    tmode = getattr(spec, "tmode", "") or ""
    if not tmode:
        return
    mem.tmode = tmode
    mem.rtone = getattr(spec, "rtone", 88.5) or 88.5
    mem.ctone = getattr(spec, "ctone", 0) or mem.rtone
    dtcs = getattr(spec, "dtcs", 0) or 23
    mem.dtcs = dtcs
    try:
        mem.rx_dtcs = getattr(spec, "rx_dtcs", 0) or dtcs
        mem.dtcs_polarity = getattr(spec, "dtcs_polarity", "") or "NN"
        if tmode == "Cross":
            mem.cross_mode = getattr(spec, "cross_mode", "") or "Tone->Tone"
    except Exception:
        pass


def place_channels_at(radio, specs, start: int) -> tuple[int, list[str]]:
    """Vloží (přepíše) kanály do pamětí počínaje pozicí `start`."""
    radio = parts.mem(radio)
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    warnings: list[str] = []
    written = 0
    slot = start
    for spec in specs:
        if slot > hi:
            warnings.append(f"Pozice {slot} je za koncem paměti ({hi}).")
            break
        ok, warn = _write_spec(radio, rf, slot, spec)
        if ok:
            written += 1
        elif warn:
            warnings.append(warn)
        slot += 1
    return written, warnings


def _apply_extra_to_mem(mem, spec) -> None:
    """Zapíše upravené per-kanálové „extra" hodnoty z UI zpět do živé
    RadioSettingGroup paměti (když ovladač i spec nějaké extra mají)."""
    group = getattr(mem, "extra", None)
    items = getattr(spec, "extra", None)
    if not group or not items:
        return
    for it in items:
        name = it.get("name")
        if not name or name == SKIP_NAME:
            continue
        try:
            val = group[name].value
        except Exception:
            continue
        kind = it.get("kind")
        try:
            if kind == "bool":
                val.set_value(bool(it.get("value")))
            elif kind == "int":
                val.set_value(int(it.get("value")))
            elif kind == "float":
                val.set_value(float(it.get("value")))
            else:                       # list / str
                val.set_value(str(it.get("value")))
        except Exception:
            pass


def _put(mem, field: str, value) -> None:
    """Nastaví jen to, co se liší: pevně dané položky kanálu (GMRS…) jinak
    ovladač odmítne, i když se nemění."""
    if getattr(mem, field, None) != value:
        setattr(mem, field, value)


def set_channel(radio, number: int, spec) -> tuple[bool, str | None]:
    """Upraví jeden konkrétní kanál (číslo paměti).

    Vychází z živé paměti rádia, takže zůstanou zachovány per-kanálové „extra"
    volby i bajty, které UI nemodeluje; upravené extra hodnoty z UI se zapíší
    zpět.
    """
    radio = parts.mem(radio)
    rf = radio.get_features()
    name_len = getattr(rf, "valid_name_length", 8) or 8
    valid_modes = set(getattr(rf, "valid_modes", []) or [])
    try:
        try:
            mem = radio.get_memory(number)
        except Exception:
            mem = None
        if mem is None or getattr(mem, "empty", False):
            mem = chirp_common.Memory()
            mem.number = number
        _put(mem, "empty", False)
        _put(mem, "freq", int(spec.freq))
        name = getattr(spec, "name", "") or ""
        if name.strip() != (mem.name or "").strip():
            # nezměněný název nech být, i když není v ASCII
            _put(mem, "name", ascii_name(name, rf)[:name_len])
        try:
            _put(mem, "comment", getattr(spec, "comment", "") or "")
        except Exception:
            pass
        mode = getattr(spec, "mode", "") or "FM"
        if valid_modes and mode not in valid_modes and mode != mem.mode:
            mode = "FM" if "FM" in valid_modes else next(iter(valid_modes))
        _put(mem, "mode", mode)
        duplex = getattr(spec, "duplex", "") or ""
        if duplex != mem.duplex:
            mem.duplex = _coerce_duplex(rf, duplex)
        _put(mem, "offset", int(getattr(spec, "offset", 0) or 0))
        tmode = getattr(spec, "tmode", "") or ""
        _put(mem, "tmode", tmode)
        if tmode:
            ctone = getattr(spec, "ctone", 88.5) or 88.5
            one = tmode == "TSQL" and _one_tone(rf)
            _put(mem, "rtone",
                 ctone if one else getattr(spec, "rtone", 88.5) or 88.5)
            _put(mem, "ctone", ctone)
        if tmode == "DTCS" and getattr(spec, "dtcs", 0):
            _put(mem, "dtcs", int(spec.dtcs))
        lvl = pick_power(rf, getattr(spec, "power", ""))
        if lvl is not None:
            _put(mem, "power", lvl)
        _apply_skip(mem, spec, rf)
        _apply_extra_to_mem(mem, spec)
        msgs = radio.validate_memory(mem)
        hard = [str(m) for m in msgs
                if isinstance(m, chirp_common.ValidationError)
                or not isinstance(m, chirp_common.ValidationWarning)]
        if hard:
            return False, f"{getattr(spec, 'name', '?')}: {'; '.join(hard)}"
        radio.set_memory(mem)
        if getattr(spec, "zones", None) is not None:
            zones.set_for(radio, number, spec.zones)
        return True, None
    except Exception as exc:
        return False, f"{getattr(spec, 'name', '?')}: {exc}"


# pole kanálu, která jde měnit hromadně („Upravit vybrané…")
BULK_FIELDS = ("power", "mode", "tmode", "rtone", "ctone", "dtcs")


def bulk_edit(radio, numbers, changes: dict) -> tuple[int, list[str]]:
    """Změní vybrané vlastnosti u všech zadaných (neprázdných) kanálů.

    ``changes`` obsahuje jen měněná pole: power, mode, tmode, rtone, ctone,
    dtcs, zone_add / zone_del (název zóny) a ``extra`` = {název volby: hodnota} (i „Scan skip" = SKIP_NAME).
    Ostatní hodnoty kanálů zůstanou. Vrací (počet změněných, varování)."""
    radio = parts.mem(radio)
    fields = {k: v for k, v in changes.items() if k in BULK_FIELDS}
    extra = dict(changes.get("extra") or {})
    if fields.get("tmode") and "rtone" in fields and "ctone" not in fields:
        fields["ctone"] = fields["rtone"]
    done, warnings = 0, []
    nums = sorted(set(int(n) for n in numbers))
    if changes.get("zone_add") or changes.get("zone_del"):
        used = [n for n in nums if not read_one(radio, n).empty]
        if changes.get("zone_add"):
            zones.assign(radio, changes["zone_add"], used)
        if changes.get("zone_del"):
            zones.assign(radio, changes["zone_del"], used, on=False)
        if not fields and not extra:
            return len(used), warnings
    for num in nums:
        ch = read_one(radio, num)
        if ch.empty:
            continue
        new = _dc_replace(ch, **fields)
        if extra:
            items = []
            for e in (ch.extra or []):
                e = dict(e)
                if e.get("name") in extra:
                    e["value"] = extra[e["name"]]
                items.append(e)
            new.extra = items
        ok, warn = set_channel(radio, num, new)
        if ok:
            done += 1
        else:
            warnings.append(f"{num}: {warn}")
    return done, warnings


def delete_channel(radio, number: int) -> None:
    """Smaže (vyprázdní) paměť `number`."""
    radio = parts.mem(radio)
    zones.set_for(radio, number, ())
    try:
        radio.erase_memory(number)
    except Exception:
        mem = chirp_common.Memory()
        mem.number = number
        mem.empty = True
        radio.set_memory(mem)


def _blank_mem(number: int = 0):
    mem = chirp_common.Memory()
    mem.number = number
    mem.empty = True
    return mem


def _read_all_raw(radio) -> list:
    radio = parts.mem(radio)
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    return [radio.get_memory(i) for i in range(lo, hi + 1)]


def _rewrite(radio, mems) -> None:
    """Zapíše `mems` do pamětí od spodní hranice; zbytek vyprázdní."""
    radio = parts.mem(radio)
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    cap = hi - lo + 1
    mems = mems[:cap]
    moved = {m.number: slot for slot, m in enumerate(mems, lo) if not m.empty}
    zones.remap(radio, moved)            # zóny jdou s kanály
    for i, slot in enumerate(range(lo, lo + len(mems))):
        m = mems[i]
        m.number = slot
        radio.set_memory(m)
    for slot in range(lo + len(mems), hi + 1):
        delete_channel(radio, slot)


def _swap_raw(radio, a: int, b: int) -> None:
    radio = parts.mem(radio)
    ma = radio.get_memory(a)
    mb = radio.get_memory(b)
    ma.number, mb.number = b, a
    radio.set_memory(ma)
    radio.set_memory(mb)
    zones.remap(radio, {a: b, b: a}, keep_others=True)


def move_block(radio, numbers, delta: int) -> tuple[set, bool]:
    """Posune vybrané paměti o `delta` (-1 nahoru, +1 dolů).

    Vrací (nová množina čísel vybraných pamětí, zda se něco posunulo).
    Vybraný blok drží tvar – nepřesune se přes jinou vybranou paměť.
    """
    radio = parts.mem(radio)
    rf = radio.get_features()
    lo, hi = rf.memory_bounds
    numbers = set(numbers)
    if not numbers:
        return numbers, False
    # Celý blok se posune jen tehdy, vejde-li se v daném směru.
    if delta < 0 and min(numbers) <= lo:
        return numbers, False
    if delta > 0 and max(numbers) >= hi:
        return numbers, False
    for n in sorted(numbers, reverse=(delta > 0)):
        _swap_raw(radio, n, n + delta)
    return {n + delta for n in numbers}, True


def insert_blanks(radio, at: int, count: int = 1) -> None:
    """Vloží `count` prázdných řádků od pozice `at`; konec přeteče pryč."""
    radio = parts.mem(radio)
    mems = _read_all_raw(radio)
    rf = radio.get_features()
    lo, _ = rf.memory_bounds
    idx = max(0, at - lo)
    blanks = [_blank_mem() for _ in range(count)]
    new = mems[:idx] + blanks + mems[idx:]
    _rewrite(radio, new)


def delete_shift_up(radio, numbers) -> None:
    """Smaže vybrané paměti a posune zbytek nahoru (uzavře mezery)."""
    radio = parts.mem(radio)
    numbers = set(numbers)
    mems = _read_all_raw(radio)
    keep = [m for m in mems if m.number not in numbers]
    _rewrite(radio, keep)


def erase_in_place(radio, numbers) -> None:
    """Vyprázdní vybrané paměti bez posunu zbytku."""
    radio = parts.mem(radio)
    for n in numbers:
        delete_channel(radio, n)


_FREQ_RE = re.compile(
    r"^[\s,;]*([0-9]+(?:[.,][0-9]+)?)\s*(?:mhz|MHz|Mhz|MHZ)?[\s,;]*(.*)$")


def parse_freq_list(text: str) -> list[Channel]:
    """Rozparsuje prostý textový seznam frekvencí/kanálů.

    Každý řádek: frekvence (MHz nebo Hz) a volitelně název, oddělené mezerou,
    čárkou, středníkem nebo tabulátorem. Řádky začínající #, ; nebo // jsou
    komentáře. Název smí obsahovat i další pole – vezme se prvních pár slov.
    """
    out: list[Channel] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s[0] in "#;" or s.startswith("//"):
            continue
        m = _FREQ_RE.match(s)
        if not m:
            continue
        try:
            val = float(m.group(1).replace(",", "."))
        except ValueError:
            continue
        if val <= 0:
            continue
        # < 100000 => bereme jako MHz, jinak jako Hz
        hz = int(round(val * 1_000_000)) if val < 100_000 else int(round(val))
        if hz <= 0:
            continue
        name = m.group(2).strip()
        # usekni případné další číselné sloupce za názvem na rozumnou délku
        name = re.split(r"[\t,;]", name)[0].strip()[:16]
        mode = "NFM" if hz >= 400_000_000 else "FM"
        out.append(Channel(number=0, freq=hz, name=name, mode=mode))
    return out


def import_channels_file(path: str) -> tuple[list[Channel], str]:
    """Načte kanály ze souboru pro dočasný seznam.

    Vrací (channels, kind), kind je 'image' (CHIRP obraz/CSV) nebo
    'freqlist' (prostý textový seznam frekvencí). Vrací jen neprázdné kanály.
    """
    ext = os.path.splitext(path)[1].lower()
    # .txt bereme rovnou jako seznam frekvencí
    if ext not in (".txt",):
        try:
            radio = open_image(path)
            channels, _ = read_channels(radio)
            used = [c for c in channels if not c.empty]
            if used:
                return used, "image"
        except Exception:
            pass  # zkusíme textový parser níže
    # fallback / .txt: prostý seznam frekvencí
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return parse_freq_list(text), "freqlist"


def save_radio(radio, path: str) -> None:
    """Uloží obraz radia na disk; z existujícího souboru udělá .bak zálohu."""
    if os.path.exists(path):
        try:
            shutil.copy2(path, path + ".bak")
        except Exception:
            pass
    radio.save(path)
