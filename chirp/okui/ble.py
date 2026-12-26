# KREEKET - BLE průzkum radiostanic (volitelné, vyžaduje knihovnu bleak)
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bezdrátové hledání radiostanic přes Bluetooth Low Energy.

Zatím jen **průzkum**: sken okolních BLE zařízení a výpis jejich GATT tabulky
(služby + charakteristiky). Z těch UUID (charakteristiky s vlastností ``write``
a ``notify``) se postaví BLE „roura" pro ovladač – rámce jsou stejné jako po
USB. Vyžaduje ``bleak`` (``pip install bleak``); když chybí, ``available()``
vrátí False a GUI nabídne instalaci.

Výsledky se zároveň logují (modul ``applog``), takže je lze zkopírovat ze
sekce „O programu" a poslat.
"""
from __future__ import annotations

import asyncio
import concurrent.futures
import contextlib
import logging
import sys
from typing import Optional

LOG = logging.getLogger("chirp.okui.ble")

# Názvy, které nejspíš patří rádiu (malými písmeny, hledá se podřetězec).
# Pozn.: BLE modul Quanshengů se umí hlásit i obecně (např. „K8_001"),
# proto bereme i k5–k10 varianty – rozhoduje stejně MAC a GATT služby.
LIKELY = ("uv-k10", "uvk10", "k10", "quansheng", "uv-k", "uvk",
          "uv-5r", "uv5r", "5rm", "baofeng", "walkie",
          "k5", "k6", "k8", "k9")

# Nordic UART Service (NUS) – „sériová linka přes BLE", kterou tyhle rádia
# používají. RX = kam zapisujeme do rádia, TX = odkud přijímáme (notifikace).
NUS_SERVICE = "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
NUS_RX = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"   # write (do rádia)
NUS_TX = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"   # notify (z rádia)

# Čitelné názvy běžných BLE služeb (16bitové i známé 128bitové) – „co to je".
KNOWN_SERVICES = {
    "1800": "Generic Access", "1801": "Generic Attribute",
    "180a": "Device Information", "180f": "Battery",
    "1812": "HID", "fe59": "Nordic DFU", "fd6f": "Exposure Notification",
    "ff12": "Vendor UART (ff12)", "fff0": "Vendor UART (fff0)",
    NUS_SERVICE: "Nordic UART (sériová linka)",
    "5833ff01-9b8b-5191-6142-22a4536ef123": "Vendor UART (Quansheng?)",
}

# Hrubá OUI → výrobce mapa běžných BLE/rádiových čipů. Nespolehlivé u náhodných
# (privacy) adres, ale u veřejných adres napoví „co to je".
OUI_VENDORS = {
    "espressif": ("0CB815", "240AC4", "A4CF12", "7C9EBD", "3C6105", "CCDBA7",
                  "8CAAB5", "E89F6D", "483FDA", "DCDA0C", "A848FA"),
    "Telink": ("A4C138", "D8A98B", "88C255", "C119BA"),
    "Nordic": ("F4B3B1", "C03E0F", "D9C9EF"),
    "Realtek": ("00E04C", "525400"),
    "Texas Instruments": ("00124B", "544A16", "9C65F9", "A0E6F8"),
    "Beken": ("C8C9A3",),
}


def oui_vendor(address: str) -> str:
    """Výrobce podle prvních 3 bajtů MAC (OUI). Prázdné, když neznámý."""
    if not address or ":" not in address:
        return ""
    oui = address.replace(":", "").upper()[:6]
    for vendor, prefixes in OUI_VENDORS.items():
        if oui in prefixes:
            return "Espressif" if vendor == "espressif" else vendor
    return ""


def service_names(uuids) -> list[str]:
    """Čitelné názvy pro seznam UUID služeb (neznámé vrátí zkráceně)."""
    out = []
    for u in uuids or []:
        key = str(u).lower()
        short = key[4:8] if key.startswith("0000") else key
        name = KNOWN_SERVICES.get(key) or KNOWN_SERVICES.get(short)
        out.append(name or (short if len(short) <= 8 else key))
    return out


def format_devices(devs) -> str:
    """Čitelný textový výpis nalezených zařízení (ke zkopírování a poslání)."""
    lines = [f"BLE sken – nalezeno {len(devs)} zařízení:"]
    for d in devs:
        mark = " ★" if d.get("likely") else ""
        rssi = f"{d['rssi']} dBm" if d.get("rssi") is not None else "?"
        lines.append(f"  {d.get('name') or '(bez názvu)'}{mark}")
        lines.append(f"      MAC: {d.get('address')}   RSSI: {rssi}"
                     + (f"   výrobce: {d['vendor']}" if d.get("vendor") else ""))
        svc = d.get("services_named") or []
        lines.append(f"      služby: {', '.join(svc) if svc else '—'}")
    return "\n".join(lines)


def available() -> bool:
    """True, pokud je k dispozici knihovna bleak."""
    try:
        import bleak  # noqa: F401
        return True
    except Exception:
        return False


# služby, podle kterých se hledají zařízení už připojená k systému: připojené
# rádio přestane vysílat ohlašování, takže ho sken nevidí (např. když ho
# správce Bluetooth po spárování rovnou připojí)
_CONNECTED_SVC = [NUS_SERVICE, "1800", "1801", "ffe0", "ff12", "fff0"]


async def _connected_devices() -> list:
    """BLE zařízení připojená k systému (bez skenu). Když to platforma
    neumí, prázdný seznam."""
    try:
        import bleak
        adapter = await bleak.BleakAdapter.get()
        return list(await adapter.get_connected_devices(_CONNECTED_SVC))
    except Exception as exc:  # noqa: BLE001
        LOG.debug("BLE připojená zařízení nelze zjistit: %s", exc)
        return []


def _device_uuids(dev) -> list:
    details = getattr(dev, "details", None)
    if isinstance(details, dict):
        return list((details.get("props") or {}).get("UUIDs") or [])
    return []


async def _target(address: str):
    """Co předat BleakClientu: je-li zařízení už připojené k systému, jeho
    BLEDevice (napojí se na existující spojení bez skenu), jinak adresu."""
    for dev in await _connected_devices():
        if str(dev.address).upper() == str(address).upper():
            LOG.info("BLE: %s je už připojené k systému, použije se "
                     "existující spojení", address)
            return dev
    return address


async def _open_client(address: str, timeout: float = 20.0):
    """Připojený BleakClient; na Linuxu se připojuje za běžícího hledání.

    Spárované rádio, které ve vzduchu střídá adresy (Open-UV5R-Mini to dělá
    2 minuty po zapnutí Bluetooth), BlueZ bez běžícího hledání nepřipojí:
    čeká na jeho stálou adresu a nedočká se, i když ho samotné hledání pod
    stálou adresou ukazuje. Ověřeno na rádiu: s hledáním spojení do 3 s,
    bez něj pokaždé vypršel limit."""
    from bleak import BleakClient, BleakScanner
    target = await _target(address)
    scanner = None
    if sys.platform.startswith("linux") and isinstance(target, str):
        seen = asyncio.Event()

        def cb(dev, _adv):
            nonlocal target
            if not seen.is_set() and dev.address.upper() == address.upper():
                target = dev
                seen.set()
        try:
            scanner = BleakScanner(cb)
            await scanner.start()
            await asyncio.wait_for(seen.wait(), 10.0)
        except (asyncio.TimeoutError, TimeoutError):
            LOG.info("BLE: %s teď není ve vzduchu", address)
        except Exception as exc:         # hledání nejde → aspoň přímo
            LOG.info("BLE: hledání při připojování nejde: %s", exc)
            scanner = None
    client = BleakClient(target, timeout=timeout)
    try:
        await client.connect()
    finally:
        if scanner is not None:
            try:
                await scanner.stop()
            except Exception as exc:
                LOG.debug("BLE konec hledání: %s", exc)
    return client


@contextlib.asynccontextmanager
async def _client(address: str):
    client = await _open_client(address)
    try:
        yield client
    finally:
        await client.disconnect()


async def _scan(seconds: float) -> list[dict]:
    from bleak import BleakScanner
    seen: dict[str, tuple] = {}
    found = asyncio.Event()

    def cb(dev, adv):
        seen[dev.address] = (dev, adv)
        # jakmile uvidíme pravděpodobné rádio (jméno nebo NUS služba),
        # skončíme dřív – nečekáme zbytečně celou dobu `seconds`
        name = (dev.name or getattr(adv, "local_name", None) or "").lower()
        uuids_low = [str(u).lower()
                     for u in (adv.service_uuids or [])] if adv else []
        if any(k in name for k in LIKELY) or NUS_SERVICE in uuids_low:
            found.set()

    async with BleakScanner(cb):
        try:
            # vyskoč hned po nalezení rádia; jinak doskenuj celou dobu
            await asyncio.wait_for(found.wait(), timeout=seconds)
            await asyncio.sleep(0.4)     # krátké doběhnutí pro další zařízení
        except asyncio.TimeoutError:
            pass

    connected = {}
    for dev in await _connected_devices():
        connected[dev.address] = dev
        if dev.address not in seen:
            seen[dev.address] = (dev, None)

    out: list[dict] = []
    for addr, (dev, adv) in seen.items():
        name = dev.name or (getattr(adv, "local_name", None)) or ""
        rssi = getattr(adv, "rssi", None)
        uuids = list(adv.service_uuids) if (adv and adv.service_uuids) else []
        if not uuids and addr in connected:
            uuids = _device_uuids(dev)
        uuids_low = [str(u).lower() for u in uuids]
        has_nus = NUS_SERVICE in uuids_low
        # pravděpodobné rádio: shoda názvu NEBO sériová služba NEBO velmi
        # silný signál (rádio je u uživatele → bývá nejblíž)
        likely = (any(k in name.lower() for k in LIKELY) or has_nus
                  or (rssi is not None and rssi >= -55))
        out.append({
            "name": name, "address": addr, "rssi": rssi, "uuids": uuids,
            "services_named": service_names(uuids),
            "vendor": oui_vendor(addr), "has_nus": has_nus, "likely": likely,
            "connected": addr in connected})
    # nejdřív pravděpodobná rádia, pak podle síly signálu (nejsilnější nahoře)
    out.sort(key=lambda r: (not r["likely"],
                            -(r["rssi"] if r["rssi"] is not None else -999)))
    return out


def scan(seconds: float = 8.0) -> list[dict]:
    """Proskenuje okolí a vrátí seznam zařízení (a zaloguje je)."""
    devs = asyncio.run(_scan(seconds))
    LOG.info("BLE sken: nalezeno %d zařízení", len(devs))
    for d in devs:
        LOG.info("  %s  %s  RSSI=%s%s%s  služby=%s",
                 d["name"], d["address"], d["rssi"],
                 "  (možná rádio)" if d["likely"] else "",
                 "  (připojeno k systému)" if d.get("connected") else "",
                 ",".join(d["uuids"]) or "-")
    return devs


def _format_gatt(address: str, client) -> str:
    lines = [f"GATT {address}  (připojeno={client.is_connected})"]
    for s in client.services:
        lines.append(f"Služba {s.uuid}  ({s.description})")
        for ch in s.characteristics:
            props = ",".join(ch.properties)
            lines.append(f"  char {ch.uuid}  [{props}]  ({ch.description})")
            for d in ch.descriptors:
                lines.append(f"      desc {d.uuid}")
    return "\n".join(lines)


async def _dump(address: str) -> str:
    async with _client(address) as client:
        return _format_gatt(address, client)


def dump_gatt(address: str) -> str:
    """Připojí se k zařízení a vrátí jeho GATT tabulku (a zaloguje ji)."""
    held = _PIPES.get((address or "").upper())
    if held is not None and held.is_connected():
        text = _format_gatt(address, held._client)   # nerušit držené spojení
    else:
        text = asyncio.run(_dump(address))
    LOG.info("BLE GATT %s:\n%s", address, text)
    return text


# systémové služby, které nenesou datovou linku (sdíleno s BlePipe)
_SKIP_SVC = ("00001800", "00001801", "0000180a", "0000fe59",
             "00001530-1212-efde")


def _pairs_from_services(services):
    """Seřazené kandidátské linky (rx_write, tx_notify, služba):
    Nordic UART → služba s read+write+notify → ostatní write+notify.

    Má-li služba charakteristiku se zápisem i notifikací (HM-10 / Baofeng
    ffe1), zkusí se jako obousměrná linka nejdřív – ostatní charakteristiky
    služby bývají jiné kanály (UV-5R Mini: zápis do ff31 odpovídá „!“).
    UV-K10 Pro (ff12: fff2 zápis / fff3 notify) zůstává beze změny."""
    found = []
    for s in services:
        su = str(s.uuid).lower()
        if any(su.startswith(p) for p in _SKIP_SVC):
            continue
        w = n = dual = None
        has_read = False
        for ch in s.characteristics:
            props = set(ch.properties)
            can_w = bool(props & {"write", "write-without-response"})
            if w is None and can_w:
                w = ch.uuid
            if n is None and "notify" in props:
                n = ch.uuid
            if dual is None and can_w and "notify" in props:
                dual = ch.uuid
            if "read" in props:
                has_read = True
        if w and n:
            prio = 0 if su == NUS_SERVICE else (1 if has_read else 2)
            if dual and not su.startswith("0000ff12") and (dual, dual) != (w, n):
                found.append((prio, dual, dual, su))
            found.append((prio, w, n, su))
    found.sort(key=lambda x: x[0])
    return [(w, n, su) for _, w, n, su in found]


async def _serial_pairs(address):
    found = []
    async with _client(address) as client:
        found = _pairs_from_services(client.services)
    return found


def serial_pairs(address: str):
    """Seřazené kandidátské dvojice (rx_write, tx_notify, služba) pro sériovou
    linku přes BLE – zkoušejí se v tomto pořadí, dokud ovladač nenaváže spojení.
    """
    pairs = asyncio.run(_serial_pairs(address))
    LOG.info("BLE kandidátské linky na %s: %s", address,
             ", ".join("%s (write %s / notify %s)" % (su, w, n)
                       for w, n, su in pairs) or "žádné")
    return pairs


# Otevřená BLE spojení podle adresy – drží se mezi operacemi (Připojit →
# Načíst → Zapsat), ať se nečeká na nové připojení. Rádio drží jen jedno
# spojení, proto se při ukončení programu (release_all) zavřou.
_PIPES: dict = {}


def get_pipe(address, rx_uuid=None, tx_uuid=None):
    """Vrátí živé spojení na adresu (znovu použité), jinak nové BlePipe."""
    key = (address or "").upper()
    pipe = _PIPES.get(key)
    if pipe is not None:
        if pipe.is_connected():
            LOG.info("BLE: používám otevřené spojení s %s", address)
            pipe.reset_input_buffer()
            if rx_uuid and tx_uuid and (rx_uuid, tx_uuid) != (
                    pipe._rx_uuid, pipe._tx_uuid):
                pipe.use_pair(rx_uuid, tx_uuid)
            return pipe
        _PIPES.pop(key, None)
        pipe.close()
    pipe = BlePipe(address, rx_uuid=rx_uuid, tx_uuid=tx_uuid)
    _PIPES[key] = pipe
    return pipe


def drop_pipe(address) -> None:
    """Zavře a zapomene spojení (po chybě – příště se připojí znovu)."""
    pipe = _PIPES.pop((address or "").upper(), None)
    if pipe is not None:
        pipe.close()


def release_all() -> None:
    """Zavře všechna držená spojení (ukončení programu)."""
    for key in list(_PIPES):
        drop_pipe(key)


class BleNoAnswerError(RuntimeError):
    """Rádio vysílá (nebo je v dosahu), ale spojení do limitu nepřijalo."""


class BlePairingError(RuntimeError):
    """Rádio vyžaduje spárování (šifrované spojení) a to se nepodařilo."""


class BlePipe:
    """Synchronní „roura" nad BLE Nordic UART, s rozhraním jako serial.Serial.

    Ovladače CHIRP volají ``write``/``read``/``timeout``/``reset_input_buffer``
    synchronně. BLE je ale asynchronní (bleak), proto si držíme vlastní
    asyncio smyčku na vlákně a mezi vlákny přemosťujeme. Zápis jde na RX
    charakteristiku (po částech dle MTU), příjem chodí notifikacemi z TX do
    bufferu, odkud ``read`` odebírá.
    """

    kreeket_ble = True      # pro ovladače CHIRPu: jde o BLE linku (viz comm)

    def __init__(self, address, rx_uuid=None, tx_uuid=None,
                 connect_timeout=20.0):
        import threading
        self._address = address
        self._rx_uuid = rx_uuid
        self._tx_uuid = tx_uuid
        self._write_no_resp = True
        # dočasné vynucení „Write Command" (bez ATT odpovědi) i na charakteristice,
        # která ho v properties nehlásí – experiment pro rychlejší čtení; ovladač
        # si ho zapíná/vypíná sám a při neúspěchu vrací zpět
        self._force_no_resp = False
        self._nus = False
        self._pairs = []
        self.timeout = 0.2
        self.write_timeout = 5.0
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._client = None
        self._loop = asyncio.new_event_loop()
        self._thr = threading.Thread(target=self._run_loop, daemon=True)
        self._thr.start()
        try:
            self._call(self._aconnect(connect_timeout),
                       timeout=connect_timeout + 20)
        except BaseException as exc:
            self.close()         # nenechat viset vlákno a rozdělané spojení
            # TimeoutError nemá text – uživatel by viděl jen „BLE chyba: “
            if isinstance(exc, (TimeoutError, asyncio.TimeoutError,
                                concurrent.futures.TimeoutError)):
                from chirp.okui.i18n import t
                raise BleNoAnswerError(t("ble.no_answer")) from exc
            raise

    # --- smyčka na vlákně ---
    def _run_loop(self):
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _call(self, coro, timeout=25):
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(timeout)

    # systémové služby, které nenesou datovou linku
    _SKIP_SVC = _SKIP_SVC

    async def _aconnect(self, connect_timeout):
        self._client = await _open_client(self._address, connect_timeout)
        # vyjednej skutečné MTU – jinak bleak hlásí 23 a zbytečně dělí rámce
        # na kusy po 20 B; rádio pak na půlený CONN rámec neodpoví
        try:
            if hasattr(self._client, "_acquire_mtu"):
                await self._client._acquire_mtu()
        except Exception as exc:
            LOG.debug("BLE MTU: %s", exc)
        # seznam kandidátských linek (write+notify)
        self._pairs = self._collect_pairs()
        if not (self._rx_uuid and self._tx_uuid):     # bez explicitní linky
            if self._pairs:
                self._rx_uuid, self._tx_uuid = self._pairs[0][0], \
                    self._pairs[0][1]
        if not (self._rx_uuid and self._tx_uuid):
            raise RuntimeError(
                "Na zařízení nebyla nalezena dvojice charakteristik "
                "write+notify (sériová linka přes BLE).")
        await self._astart(self._rx_uuid, self._tx_uuid)

    def _collect_pairs(self):
        """Seřazené kandidátské linky (rx_write, tx_notify, služba):
        Nordic UART → služba s read+write+notify → ostatní write+notify."""
        return _pairs_from_services(self._client.services)

    def candidate_pairs(self):
        """Kandidátské linky zjištěné při připojení (bez reconnectu)."""
        return list(self._pairs)

    async def _astart(self, rx, tx):
        """Aktivuje danou linku: režim zápisu + notifikace z TX."""
        self._rx_uuid, self._tx_uuid = rx, tx
        self._write_no_resp = True
        self._nus = False
        try:
            ch = self._client.services.get_characteristic(rx)
            if ch is not None:
                self._write_no_resp = "write-without-response" in ch.properties
                self._nus = str(getattr(ch, "service_uuid", "")).lower() == NUS_SERVICE
        except Exception:
            pass
        with self._lock:
            self._buf.clear()
        try:
            await self._client.start_notify(tx, self._on_notify)
        except Exception as exc:
            if not self._nus:
                raise
            # Nordic UART jen po spárování (např. firmware Open-UV5R-Mini):
            # nešifrované spojení rádio odmítne (Insufficient Authentication)
            # a zápisy bez odpovědi tiše zahodí → spárovat (kód z displeje
            # rádia zadá uživatel v dialogu systému) a zkusit znovu
            LOG.info("BLE: notifikace odmítnuty (%s) – zkouším spárovat", exc)
            try:
                await self._client.pair()
                await self._client.start_notify(tx, self._on_notify)
            except Exception as pexc:
                from chirp.okui.i18n import t
                raise BlePairingError("%s (%s)" % (t("ble.pair_needed"), pexc)) from pexc
        LOG.info("BLE linka na %s: RX=%s TX=%s, MTU=%s, zápis bez odpovědi=%s",
                 self._address, rx, tx,
                 getattr(self._client, "mtu_size", "?"), self._write_no_resp)

    def is_connected(self) -> bool:
        try:
            return bool(self._client is not None and self._client.is_connected
                        and self._loop.is_running())
        except Exception:
            return False

    def use_pair(self, rx, tx):
        """Přepne na jinou dvojici charakteristik bez odpojení."""
        self._call(self._ause_pair(rx, tx), timeout=15)

    async def _ause_pair(self, rx, tx):
        try:
            if self._tx_uuid:
                await self._client.stop_notify(self._tx_uuid)
        except Exception:
            pass
        await self._astart(rx, tx)

    def _on_notify(self, _sender, data):
        with self._lock:
            self._buf += bytes(data)

    # --- rozhraní jako serial.Serial ---
    def log(self, *a, **k):
        pass

    def reset_input_buffer(self):
        with self._lock:
            self._buf.clear()

    def drain(self, wait=0.8) -> bytes:
        """Počká a zahodí, co rádio (BLE modul) poslalo samo od sebe – např.
        úvodní hlášku po připojení, která by rozhodila handshake ovladače."""
        import time
        time.sleep(wait)
        with self._lock:
            junk = bytes(self._buf)
            self._buf.clear()
        if junk:
            LOG.info("BLE: zahozeno %d B od rádia před handshake: %s",
                     len(junk), junk[:32].hex(" "))
        return junk

    def reset_output_buffer(self):
        pass

    @property
    def in_waiting(self):
        with self._lock:
            return len(self._buf)

    def read(self, n=1):
        import time
        deadline = time.monotonic() + (self.timeout or 0)
        while True:
            with self._lock:
                if len(self._buf) >= n:        # máme dost – vrať přesně n
                    chunk = bytes(self._buf[:n])
                    del self._buf[:n]
                    return chunk
            if time.monotonic() >= deadline:   # timeout – vrať, co je
                with self._lock:
                    chunk = bytes(self._buf[:n])
                    del self._buf[:n]
                    return chunk
            time.sleep(0.002)

    def write(self, data):
        self._call(self._awrite(bytes(data)),
                   timeout=(self.write_timeout or 5) + 2)
        return len(data)

    async def _awrite(self, data):
        # Rámce rádia posíláme VCELKU v jednom GATT zápisu. BlueZ reálně
        # vyjednal MTU 247 (i když bleak hlásí 23) a dlouhý zápis zvládne
        # sám; dělení na 20 B by rádio rozhodilo (CONN by nedostalo celý).
        try:
            mtu = int(getattr(self._client, "mtu_size", 0))
        except Exception:
            mtu = 0
        if self._nus:
            # Nordic UART: skutečné MTU (Open-UV5R-Mini drží 23 → 20 B na
            # zápis a dlouhý zápis neumí); firmware si rámce skládá sám
            size = max(mtu - 3, 20)
        else:
            size = max(mtu - 3, 244)
        resp = not self._write_no_resp
        if self._force_no_resp:          # experiment: vynuť Write Command
            resp = False
        for i in range(0, len(data), size):
            await self._client.write_gatt_char(
                self._rx_uuid, data[i:i + size], response=resp)

    def close(self):
        try:
            if self._client is not None:
                self._call(self._adisconnect(), timeout=10)
        except Exception as exc:
            LOG.debug("BLE close: %s", exc)
        finally:
            try:
                self._loop.call_soon_threadsafe(self._loop.stop)
            except Exception:
                pass

    async def _adisconnect(self):
        try:
            await self._client.stop_notify(self._tx_uuid)
        except Exception:
            pass
        await self._client.disconnect()
