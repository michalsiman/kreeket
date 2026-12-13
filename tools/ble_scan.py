#!/usr/bin/env python3
"""KREEKET – BLE průzkum pro Quansheng UV-K10 Pro.

Dvě fáze:
  1) Bez argumentu: proskenuje okolní BLE zařízení (~12 s) a vypíše je
     (název, adresa, RSSI, inzerované UUID služeb). Rádio bývá pojmenované
     nějak jako "UV-K10", "UVK10", "Quansheng" nebo podobně.
  2) S adresou jako argumentem: připojí se a vypíše celou GATT tabulku
     (služby, charakteristiky, jejich vlastnosti a popisovače). Právě ty
     UUID potřebujeme, abychom postavili BLE přenos pro ovladač.

Použití:
    python ble_scan.py                 # sken
    python ble_scan.py AA:BB:CC:DD:EE:FF   # detail GATT daného zařízení

Vyžaduje knihovnu bleak:  pip install bleak
"""
import asyncio
import sys

try:
    from bleak import BleakScanner, BleakClient
except ImportError:
    sys.exit("Chybí knihovna 'bleak'. Nainstaluj ji:  "
             ".venv/bin/pip install bleak")

# Názvy, které nejspíš patří rádiu (malými písmeny, hledá se podřetězec).
LIKELY = ("uv-k10", "uvk10", "k10", "quansheng", "uv-k", "uvk")


async def scan(seconds: float = 12.0):
    print(f"Skenuji BLE {seconds:.0f} s… (rádio mívá zapnuté Bluetooth a "
          "bývá vidět; u některých kousků je potřeba ho v menu 'spárovat')\n")
    seen = {}

    def cb(dev, adv):
        seen[dev.address] = (dev, adv)

    async with BleakScanner(cb):
        await asyncio.sleep(seconds)

    if not seen:
        print("Nic nenalezeno. Je na rádiu zapnuté BLE? Je Bluetooth v PC "
              "zapnutý (rfkill)?")
        return

    rows = []
    for addr, (dev, adv) in seen.items():
        name = dev.name or (adv.local_name if adv else None) or "?"
        rssi = getattr(adv, "rssi", None)
        uuids = ", ".join(adv.service_uuids) if adv and adv.service_uuids else ""
        likely = any(k in name.lower() for k in LIKELY)
        rows.append((likely, rssi if rssi is not None else -999,
                     name, addr, uuids))
    # nejdřív pravděpodobná rádia, pak podle síly signálu
    rows.sort(key=lambda r: (not r[0], -(r[1])))

    print(f"Nalezeno {len(rows)} zařízení:\n")
    for likely, rssi, name, addr, uuids in rows:
        mark = " <-- možná rádio" if likely else ""
        print(f"  {name:28} {addr}   RSSI {rssi:>5}{mark}")
        if uuids:
            print(f"      služby: {uuids}")
    print("\nAž najdeš rádio, spusť:  python ble_scan.py <ADRESA>")


async def dump(address: str):
    print(f"Připojuji se k {address} …")
    async with BleakClient(address, timeout=20.0) as client:
        print(f"Připojeno: {client.is_connected}\n")
        print("== GATT tabulka ==")
        for service in client.services:
            print(f"\nSlužba {service.uuid}  ({service.description})")
            for ch in service.characteristics:
                props = ",".join(ch.properties)
                print(f"  char {ch.uuid}  [{props}]  ({ch.description})")
                for d in ch.descriptors:
                    print(f"      desc {d.uuid}")
        print("\nHotovo. Pošli mi prosím celý tento výpis – podle UUID služby "
              "a charakteristik 'write' + 'notify' postavím BLE přenos.")


def main():
    if len(sys.argv) > 1:
        asyncio.run(dump(sys.argv[1]))
    else:
        asyncio.run(scan())


if __name__ == "__main__":
    main()
