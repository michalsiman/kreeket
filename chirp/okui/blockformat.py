# KREEKET – formát „bloků" kanálů (kreeket-block v1)
# Copyright (C) 2026 OK1SIM
#
# Tento soubor je záměrně čistě ze standardní knihovny Pythonu, aby šel
# 1:1 použít i jako samostatný validátor ve veřejném repozitáři bloků
# (github.com/michalsiman/kreeket-blocks, tools/kreeket_block.py).
# V aplikaci KREEKET je licencován pod GPLv3; kopie v repozitáři bloků pod
# CC0 1.0 (autor obě licence uděluje).

"""Načtení a validace jednoho bloku kanálů (JSON, formát ``kreeket-block``).

Blok = jeden JSON soubor: hlavička (název, popis, země, autor, data) +
seznam kanálů (RX/TX v MHz, mód, šířka pásma, výkon, tóny, souřadnice…).
Úplný popis formátu je v README repozitáře bloků.

Hlavní API::

    block = parse_block(data, path="blocks/cz/pmr446.json", strict=False)
    errors = validate_file("pmr446.json")      # pro CI / autory bloků

``strict=True`` (CI) navíc odmítne neznámé klíče a neznámou kategorii;
aplikace používá ``strict=False``, aby starší verze snesla novější bloky.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Optional

FORMAT_ID = "kreeket-block"
FORMAT_VERSION = 1

# --- číselníky ----------------------------------------------------------
# CTCSS (Hz) a DCS kódy – shodné s chirp_common.TONES / DTCS_CODES
CTCSS_TONES = (
    67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4, 88.5, 91.5, 94.8, 97.4,
    100.0, 103.5, 107.2, 110.9, 114.8, 118.8, 123.0, 127.3, 131.8, 136.5,
    141.3, 146.2, 151.4, 156.7, 159.8, 162.2, 165.5, 167.9, 171.3, 173.8,
    177.3, 179.9, 183.5, 186.2, 189.9, 192.8, 196.6, 199.5, 203.5, 206.5,
    210.7, 218.1, 225.7, 229.1, 233.6, 241.8, 250.3, 254.1)
DCS_CODES = (
    23, 25, 26, 31, 32, 36, 43, 47, 51, 53, 54, 65, 71, 72, 73, 74, 114, 115,
    116, 122, 125, 131, 132, 134, 143, 145, 152, 155, 156, 162, 165, 172, 174,
    205, 212, 223, 225, 226, 243, 244, 245, 246, 251, 252, 255, 261, 263, 265,
    266, 271, 274, 306, 311, 315, 325, 331, 332, 343, 346, 351, 356, 364, 365,
    371, 411, 412, 413, 423, 431, 432, 445, 446, 452, 454, 455, 462, 464, 465,
    466, 503, 506, 516, 523, 526, 532, 546, 565, 606, 612, 624, 627, 631, 632,
    654, 662, 664, 703, 712, 723, 731, 732, 734, 743, 754)

# módy (podmnožina chirp_common.MODES, která dává smysl v bloku)
MODES = ("FM", "NFM", "WFM", "AM", "NAM", "USB", "LSB", "CW", "DV", "DMR",
         "DN", "P25", "NXDN", "DIG", "PKT", "RTTY")

CATEGORIES = ("amateur", "repeater", "pmr", "cb", "shared", "marine",
              "aviation", "emergency", "weather", "satellite", "railway",
              "broadcast", "other")

POWER_WORDS = ("min", "low", "mid", "high", "max")

# skupiny zemí, které lze uvést místo výčtu kódů (ISO 3166-1 alpha-2)
REGIONS = {
    "EU": ("AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE",
           "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT",
           "RO", "SK", "SI", "ES", "SE"),
    # členové CEPT (Evropská konference poštovních a telekomunikačních správ)
    "CEPT": ("AL", "AD", "AT", "AZ", "BE", "BA", "BG", "HR", "CY", "CZ", "DK",
             "EE", "FI", "FR", "GE", "DE", "GR", "HU", "IS", "IE", "IT", "LV",
             "LI", "LT", "LU", "MT", "MD", "MC", "ME", "NL", "MK", "NO", "PL",
             "PT", "RO", "SM", "RS", "SK", "SI", "ES", "SE", "CH", "TR", "UA",
             "GB", "VA"),
}

TOP_KEYS = {"$schema", "format", "version", "name", "description", "i18n",
            "countries", "category", "tags", "author", "created", "updated",
            "source", "license", "channels", "dynamic"}

# Online („dynamické") bloky: místo seznamu kanálů odkazují na poskytovatele
# zabudovaného v aplikaci. Blok NIKDY neobsahuje kód – jen jméno poskytovatele
# a jeho parametry. Nový poskytovatel = nová verze KREEKETu (revidovaný kód).
# provider -> {parametr: (typ, povinný)}
PROVIDERS = {
    # české převaděče z veřejného GPX exportu prevadece.smoce.net
    "smoce-cz-repeaters": {},
    # RepeaterBook (export pro země mimo USA/Kanadu); potřebuje osobní token
    # uživatele (Nastavení → Převaděče). country = název země dle RB.
    "repeaterbook": {"country": (str, True)},
}
CHANNEL_KEYS = {"name", "rx", "tx", "rx_only", "mode", "bandwidth", "power",
                "tone_tx", "tone_rx", "comment", "comment_i18n", "lat", "lon",
                "locator", "location"}
AUTHOR_KEYS = {"name", "contact"}

MAX_CHANNELS = 2000
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LANG = re.compile(r"^[a-z]{2}$")
_COUNTRY = re.compile(r"^[A-Z]{2}$")
_DCS = re.compile(r"^D(\d{3})([NI]?)$", re.I)
_LOCATOR = re.compile(r"^[A-R]{2}(\d{2}([A-X]{2}(\d{2})?)?)?$", re.I)
_WATTS = re.compile(r"^(\d+(?:\.\d+)?)\s*(mw|w)?$", re.I)


class BlockError(ValueError):
    """Blok je neplatný. ``errors`` = seznam čitelných chyb (anglicky)."""

    def __init__(self, errors, path=""):
        self.errors = list(errors)
        self.path = path
        head = f"{path}: " if path else ""
        super().__init__(head + "; ".join(self.errors[:5])
                         + (" …" if len(self.errors) > 5 else ""))


@dataclass
class Tone:
    """Tón: CTCSS (``hz``) nebo DCS (``dcs`` + ``polarity`` 'N'/'I')."""
    hz: Optional[float] = None
    dcs: Optional[int] = None
    polarity: str = "N"

    @property
    def is_dcs(self) -> bool:
        return self.dcs is not None

    def __str__(self):
        if self.is_dcs:
            return f"D{self.dcs:03d}{self.polarity}"
        return f"{self.hz:.1f}"


@dataclass
class BlockChannel:
    name: str
    rx_hz: int
    tx_hz: Optional[int] = None          # None = simplex (TX = RX)
    rx_only: bool = False
    mode: str = "FM"
    bandwidth_khz: Optional[float] = None
    power: str = ""                      # "low"/"high"/… nebo "5W"/"500mW"
    tone_tx: Optional[Tone] = None
    tone_rx: Optional[Tone] = None
    comment: str = ""
    comment_i18n: dict = field(default_factory=dict)
    lat: Optional[float] = None
    lon: Optional[float] = None
    locator: str = ""
    location: str = ""

    def comment_for(self, lang: str) -> str:
        return self.comment_i18n.get(lang) or self.comment

    @property
    def effective_mode(self) -> str:
        """Mód upřesněný šířkou pásma (FM s 12,5 kHz → NFM apod.)."""
        m = self.mode
        bw = self.bandwidth_khz
        if bw:
            if m == "FM" and bw <= 12.5:
                return "NFM"
            if m == "NFM" and bw >= 20:
                return "FM"
            if m == "AM" and bw <= 6.25:
                return "NAM"
        return m

    @property
    def has_position(self) -> bool:
        return self.lat is not None and self.lon is not None


@dataclass
class Block:
    id: str
    name: str
    countries: list
    channels: list
    dynamic: Optional[dict] = None       # {"provider": …, "params": {…}}
    description: str = ""
    i18n: dict = field(default_factory=dict)
    category: str = "other"
    tags: list = field(default_factory=list)
    author_name: str = ""
    author_contact: str = ""
    created: str = ""
    updated: str = ""
    source: str = ""
    license: str = ""
    path: str = ""
    version: int = FORMAT_VERSION
    warnings: list = field(default_factory=list)

    def name_for(self, lang: str) -> str:
        return (self.i18n.get(lang) or {}).get("name") or self.name

    def description_for(self, lang: str) -> str:
        return ((self.i18n.get(lang) or {}).get("description")
                or self.description)

    def applies_to(self, country: str) -> bool:
        """Platí blok pro danou zemi (ISO kód)? Prázdná země = vše."""
        if not country:
            return True
        country = country.upper()
        for c in self.countries:
            if c == "all" or c == country:
                return True
            if country in REGIONS.get(c, ()):
                return True
        return False

    def search_text(self) -> str:
        """Text pro fulltextové hledání (malými písmeny, bez diakritiky)."""
        parts = [self.id, self.name, self.description, self.category,
                 (self.dynamic or {}).get("provider", ""),
                 self.author_name, " ".join(self.countries),
                 " ".join(self.tags)]
        for tr in self.i18n.values():
            parts.extend([tr.get("name", ""), tr.get("description", "")])
        for ch in self.channels:
            parts.extend([ch.name, ch.comment, ch.location, ch.locator,
                          f"{ch.rx_hz / 1e6:.4f}".rstrip("0"),
                          ch.mode])
            parts.extend(ch.comment_i18n.values())
        return fold(" ".join(p for p in parts if p))

    def matches(self, query: str) -> bool:
        """Všechna slova dotazu musí být v textu bloku (bez diakritiky)."""
        words = fold(query).split()
        if not words:
            return True
        text = self.search_text()
        return all(w in text for w in words)

    @property
    def is_dynamic(self) -> bool:
        return self.dynamic is not None

    @property
    def provider_supported(self) -> bool:
        return bool(self.dynamic) and self.dynamic.get("provider") in PROVIDERS

    @property
    def positioned_count(self) -> int:
        return sum(1 for c in self.channels if c.has_position)


def fold(s: str) -> str:
    """Malá písmena bez diakritiky (pro hledání)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", str(s or ""))
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def locator_to_latlon(loc: str) -> tuple[float, float]:
    """Maidenhead lokátor (4/6/8 znaků) → střed čtverce (lat, lon)."""
    loc = loc.strip().upper()
    lon = (ord(loc[0]) - 65) * 20 - 180
    lat = (ord(loc[1]) - 65) * 10 - 90
    w, h = 20.0, 10.0
    if len(loc) >= 4:
        lon += int(loc[2]) * 2
        lat += int(loc[3])
        w, h = 2.0, 1.0
    if len(loc) >= 6:
        lon += (ord(loc[4]) - 65) * (2 / 24)
        lat += (ord(loc[5]) - 65) * (1 / 24)
        w, h = 2 / 24, 1 / 24
    if len(loc) >= 8:
        lon += int(loc[6]) * (2 / 240)
        lat += int(loc[7]) * (1 / 240)
        w, h = 2 / 240, 1 / 240
    return round(lat + h / 2, 6), round(lon + w / 2, 6)


# --- parsování ------------------------------------------------------------
def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def _parse_tone(v, where, errs) -> Optional[Tone]:
    if v is None or v == "":
        return None
    if _is_num(v):
        for t in CTCSS_TONES:
            if abs(t - float(v)) < 0.05:
                return Tone(hz=t)
        errs.append(f"{where}: {v} is not a standard CTCSS tone")
        return None
    if isinstance(v, str):
        m = _DCS.match(v.strip())
        if m:
            code = int(m.group(1))
            if code not in DCS_CODES:
                errs.append(f"{where}: D{m.group(1)} is not a standard DCS "
                            "code")
                return None
            return Tone(dcs=code, polarity=(m.group(2) or "N").upper())
        try:
            return _parse_tone(float(v), where, errs)
        except ValueError:
            pass
    errs.append(f"{where}: tone must be a CTCSS number (e.g. 88.5) or a DCS "
                "code (e.g. \"D023N\")")
    return None


def _parse_power(v, where, errs) -> str:
    if v is None or v == "":
        return ""
    if _is_num(v):
        if v <= 0 or v > 1000:
            errs.append(f"{where}: power {v} W out of range")
            return ""
        return f"{float(v):g}W"
    if isinstance(v, str):
        s = v.strip().lower()
        if s in POWER_WORDS:
            return s
        m = _WATTS.match(s)
        if m:
            w = float(m.group(1))
            if (m.group(2) or "w").lower() == "mw":
                w /= 1000
            if 0 < w <= 1000:
                return f"{w:g}W"
    errs.append(f"{where}: power must be watts (e.g. 5, \"0.5 W\", "
                f"\"500 mW\") or one of {', '.join(POWER_WORDS)}")
    return ""


def _mhz(v, where, errs) -> Optional[int]:
    if not _is_num(v):
        errs.append(f"{where}: frequency must be a number in MHz")
        return None
    if not 0.01 <= v <= 30000:
        errs.append(f"{where}: {v} MHz is out of range")
        return None
    return int(round(float(v) * 1_000_000))


def _str(v, where, errs, maxlen, required=False) -> str:
    if v is None:
        if required:
            errs.append(f"{where}: missing")
        return ""
    if not isinstance(v, str):
        errs.append(f"{where}: must be a string")
        return ""
    v = v.strip()
    if required and not v:
        errs.append(f"{where}: must not be empty")
    if len(v) > maxlen:
        errs.append(f"{where}: longer than {maxlen} characters")
    return v


def _parse_countries(v, errs) -> list:
    if isinstance(v, str):
        items = [x.strip() for x in v.split(",")]
    elif isinstance(v, list) and all(isinstance(x, str) for x in v):
        items = [x.strip() for x in v]
    else:
        errs.append("countries: must be a list (or comma-separated string) "
                    "of country codes, region names or \"all\"")
        return []
    out = []
    for x in items:
        if not x:
            continue
        if x.lower() == "all":
            out.append("all")
        elif x.upper() in REGIONS:
            out.append(x.upper())
        elif _COUNTRY.match(x.upper()):
            out.append(x.upper())
        else:
            errs.append(f"countries: '{x}' is not an ISO 3166-1 alpha-2 code, "
                        f"\"all\" or one of {', '.join(REGIONS)}")
    if not out:
        errs.append("countries: at least one entry is required")
    if "all" in out and len(out) > 1:
        errs.append("countries: \"all\" cannot be combined with other codes")
    return list(dict.fromkeys(out))


def _parse_i18n(v, where, errs, allowed) -> dict:
    if v is None:
        return {}
    if not isinstance(v, dict):
        errs.append(f"{where}: must be an object keyed by language code")
        return {}
    out = {}
    for lang, val in v.items():
        if not isinstance(lang, str) or not _LANG.match(lang):
            errs.append(f"{where}: '{lang}' is not a 2-letter language code")
            continue
        if allowed is None:          # hodnota = řetězec
            if not isinstance(val, str):
                errs.append(f"{where}.{lang}: must be a string")
                continue
            out[lang] = val.strip()
        else:                        # hodnota = objekt {name, description}
            if not isinstance(val, dict):
                errs.append(f"{where}.{lang}: must be an object")
                continue
            bad = set(val) - allowed
            if bad:
                errs.append(f"{where}.{lang}: unknown keys {sorted(bad)}")
            out[lang] = {k: str(val[k]).strip() for k in allowed if k in val}
    return out


def _parse_channel(c, i, errs, strict) -> Optional[BlockChannel]:
    where = f"channels[{i}]"
    if not isinstance(c, dict):
        errs.append(f"{where}: must be an object")
        return None
    if strict:
        bad = set(c) - CHANNEL_KEYS
        if bad:
            errs.append(f"{where}: unknown keys {sorted(bad)}")
    n0 = len(errs)
    name = _str(c.get("name"), f"{where}.name", errs, 40, required=True)
    rx = _mhz(c.get("rx"), f"{where}.rx", errs) if "rx" in c else None
    if "rx" not in c:
        errs.append(f"{where}.rx: missing")
    tx = None
    if c.get("tx") is not None:
        tx = _mhz(c.get("tx"), f"{where}.tx", errs)
    rx_only = c.get("rx_only", False)
    if not isinstance(rx_only, bool):
        errs.append(f"{where}.rx_only: must be true or false")
        rx_only = False
    if rx_only and tx is not None:
        errs.append(f"{where}: rx_only channel must not have tx")
    if tx is not None and rx is not None and tx == rx:
        tx = None
    mode = c.get("mode", "FM")
    if not isinstance(mode, str) or mode.strip().upper() not in MODES:
        errs.append(f"{where}.mode: '{mode}' is not one of {', '.join(MODES)}")
        mode = "FM"
    mode = mode.strip().upper()
    bw = c.get("bandwidth")
    if bw is not None and (not _is_num(bw) or not 0 < bw <= 500):
        errs.append(f"{where}.bandwidth: must be kHz in (0, 500]")
        bw = None
    power = _parse_power(c.get("power"), f"{where}.power", errs)
    ttx = _parse_tone(c.get("tone_tx"), f"{where}.tone_tx", errs)
    trx = _parse_tone(c.get("tone_rx"), f"{where}.tone_rx", errs)
    comment = _str(c.get("comment"), f"{where}.comment", errs, 200)
    comment_i18n = _parse_i18n(c.get("comment_i18n"), f"{where}.comment_i18n",
                               errs, None)
    location = _str(c.get("location"), f"{where}.location", errs, 120)
    lat, lon = c.get("lat"), c.get("lon")
    if (lat is None) != (lon is None):
        errs.append(f"{where}: lat and lon must be given together")
        lat = lon = None
    if lat is not None:
        if not _is_num(lat) or not -90 <= lat <= 90:
            errs.append(f"{where}.lat: must be a number in [-90, 90]")
            lat = None
        if not _is_num(lon) or not -180 <= lon <= 180:
            errs.append(f"{where}.lon: must be a number in [-180, 180]")
            lon = None
    locator = c.get("locator") or ""
    if locator:
        if not isinstance(locator, str) or not _LOCATOR.match(locator.strip()) \
                or len(locator.strip()) not in (2, 4, 6, 8):
            errs.append(f"{where}.locator: '{locator}' is not a Maidenhead "
                        "locator (e.g. JO70fc)")
            locator = ""
        else:
            locator = locator.strip()
            locator = locator[:4].upper() + locator[4:6].lower() + locator[6:]
            if lat is None:
                lat, lon = locator_to_latlon(locator)
    if len(errs) > n0 or rx is None:
        return None
    return BlockChannel(
        name=name, rx_hz=rx, tx_hz=tx, rx_only=rx_only, mode=mode,
        bandwidth_khz=float(bw) if bw is not None else None, power=power,
        tone_tx=ttx, tone_rx=trx, comment=comment, comment_i18n=comment_i18n,
        lat=float(lat) if lat is not None else None,
        lon=float(lon) if lon is not None else None,
        locator=locator, location=location)


def _parse_dynamic(v, errs, strict, warnings) -> Optional[dict]:
    if not isinstance(v, dict):
        errs.append("dynamic: must be an object {\"provider\": …, "
                    "\"params\": {…}}")
        return None
    if strict:
        bad = set(v) - {"provider", "params"}
        if bad:
            errs.append(f"dynamic: unknown keys {sorted(bad)}")
    prov = v.get("provider")
    if not isinstance(prov, str) or not re.match(r"^[a-z0-9][a-z0-9-]*$",
                                                 prov or ""):
        errs.append("dynamic.provider: must be a provider name "
                    "(lowercase letters, digits, dashes)")
        return None
    params = v.get("params", {})
    if not isinstance(params, dict):
        errs.append("dynamic.params: must be an object")
        return None
    spec = PROVIDERS.get(prov)
    if spec is None:
        msg = (f"dynamic.provider: unknown provider '{prov}' (known: "
               f"{', '.join(PROVIDERS)})")
        if strict:
            errs.append(msg)
        else:
            warnings.append(msg)     # novější blok – ukáže se, ale nepůjde
        return {"provider": prov, "params": params}
    for key, (typ, required) in spec.items():
        if key not in params:
            if required:
                errs.append(f"dynamic.params.{key}: missing")
        elif not isinstance(params[key], typ) or (
                typ is str and not params[key].strip()):
            errs.append(f"dynamic.params.{key}: must be a non-empty "
                        f"{typ.__name__}")
    bad = set(params) - set(spec)
    if bad:
        errs.append(f"dynamic.params: unknown parameters {sorted(bad)} for "
                    f"provider '{prov}'")
    return {"provider": prov, "params": dict(params)}


def block_id_from_path(path: str) -> str:
    base = re.split(r"[\\/]", path or "")[-1]
    if base.lower().endswith(".json"):
        base = base[:-5]
    return base or "block"


def parse_block(data, path: str = "", strict: bool = False) -> Block:
    """Z JSON objektu (dict) nebo textu/bytes udělá :class:`Block`.

    Vyhodí :class:`BlockError` se seznamem všech nalezených chyb.
    """
    errs: list[str] = []
    if isinstance(data, (bytes, bytearray)):
        try:
            data = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise BlockError(["file is not UTF-8"], path)
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as exc:
            raise BlockError([f"invalid JSON: {exc}"], path)
    if not isinstance(data, dict):
        raise BlockError(["top level must be a JSON object"], path)

    if data.get("format") != FORMAT_ID:
        errs.append(f"format: must be \"{FORMAT_ID}\"")
    ver = data.get("version")
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        errs.append("version: must be a positive integer")
        ver = FORMAT_VERSION
    elif ver > FORMAT_VERSION:
        raise BlockError([f"block uses format version {ver}, this program "
                          f"understands up to {FORMAT_VERSION} – please "
                          "update KREEKET"], path)
    if strict:
        bad = set(data) - TOP_KEYS
        if bad:
            errs.append(f"unknown top-level keys {sorted(bad)}")

    name = _str(data.get("name"), "name", errs, 80, required=True)
    desc = _str(data.get("description"), "description", errs, 500)
    i18n = _parse_i18n(data.get("i18n"), "i18n", errs,
                       {"name", "description"})
    countries = _parse_countries(data.get("countries"), errs) \
        if "countries" in data else []
    if "countries" not in data:
        errs.append("countries: missing")
    warnings = []
    cat = data.get("category", "other")
    if not isinstance(cat, str) or cat not in CATEGORIES:
        if strict:
            errs.append(f"category: '{cat}' is not one of "
                        f"{', '.join(CATEGORIES)}")
        else:
            warnings.append(f"unknown category '{cat}'")
        cat = "other"
    tags = data.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        errs.append("tags: must be a list of strings")
        tags = []

    author = data.get("author")
    a_name = a_contact = ""
    if not isinstance(author, dict):
        errs.append("author: must be an object {\"name\": …, \"contact\": …}")
    else:
        if strict:
            bad = set(author) - AUTHOR_KEYS
            if bad:
                errs.append(f"author: unknown keys {sorted(bad)}")
        a_name = _str(author.get("name"), "author.name", errs, 80,
                      required=True)
        a_contact = _str(author.get("contact"), "author.contact", errs, 200,
                         required=True)

    dates = {}
    for key in ("created", "updated"):
        v = data.get(key)
        if not isinstance(v, str) or not _DATE.match(v):
            errs.append(f"{key}: must be a date \"YYYY-MM-DD\"")
            dates[key] = ""
        else:
            dates[key] = v
    if dates["created"] and dates["updated"] \
            and dates["updated"] < dates["created"]:
        errs.append("updated: must not be earlier than created")

    source = _str(data.get("source"), "source", errs, 300)
    lic = _str(data.get("license"), "license", errs, 60)

    chans_raw = data.get("channels")
    channels = []
    dynamic = None
    if "dynamic" in data:
        if "channels" in data:
            errs.append("use either \"channels\" or \"dynamic\", not both")
        dynamic = _parse_dynamic(data.get("dynamic"), errs, strict, warnings)
    elif not isinstance(chans_raw, list) or not chans_raw:
        errs.append("channels: must be a non-empty list")
    elif len(chans_raw) > MAX_CHANNELS:
        errs.append(f"channels: more than {MAX_CHANNELS} entries")
    else:
        for i, c in enumerate(chans_raw):
            ch = _parse_channel(c, i, errs, strict)
            if ch is not None:
                channels.append(ch)

    if errs:
        raise BlockError(errs, path)
    return Block(
        id=block_id_from_path(path) if path else fold(name).replace(" ", "-"),
        name=name, description=desc, i18n=i18n, countries=countries,
        category=cat, tags=[t.strip() for t in tags if t.strip()],
        author_name=a_name, author_contact=a_contact,
        created=dates["created"], updated=dates["updated"],
        source=source, license=lic, channels=channels, dynamic=dynamic,
        path=path,
        version=ver, warnings=warnings)


def validate_file(path: str, strict: bool = True) -> list[str]:
    """Zkontroluje soubor bloku; vrací seznam chyb (prázdný = v pořádku)."""
    try:
        with open(path, "rb") as f:
            parse_block(f.read(), path=path, strict=strict)
    except BlockError as exc:
        return exc.errors
    except OSError as exc:
        return [str(exc)]
    return []


def main(argv=None) -> int:
    """CLI: ``python kreeket_block.py soubor.json […]`` (pro CI a autory)."""
    import sys
    import glob
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        args = sorted(glob.glob("blocks/**/*.json", recursive=True))
    bad = 0
    ids = {}
    for p in args:
        errs = validate_file(p)
        bid = block_id_from_path(p)
        if bid in ids:
            errs.append(f"duplicate block id '{bid}' (also {ids[bid]}) – "
                        "file names must be unique")
        ids.setdefault(bid, p)
        if errs:
            bad += 1
            print(f"FAIL {p}")
            for e in errs:
                print(f"     - {e}")
        else:
            print(f"ok   {p}")
    print(f"\n{len(args) - bad}/{len(args)} blocks valid")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
