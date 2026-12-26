// KREEKET Web – sériová linka přes Web Serial (pro ovladače CHIRP v Pyodide)
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
"use strict";

// Obal portu z navigator.serial. Příchozí data se průběžně čtou do bufferu;
// read(n, ms) počká, než je k dispozici n bajtů, nebo vyprší čas (jako
// pyserial). Python volá tyto metody synchronně přes pyodide.ffi.run_sync.
class SerialLink {
  constructor(port) {
    this.port = port;
    this.buf = new Uint8Array(0);
    this.waiter = null;
    this.opened = false;
    this.error = null;
  }

  async open(baud, hardwareFlow) {
    this.baud = baud;
    this.hw = !!hardwareFlow;
    await this.port.open({
      baudRate: baud, dataBits: 8, stopBits: 1, parity: "none",
      flowControl: this.hw ? "hardware" : "none", bufferSize: 65536,
    });
    this.opened = true;
    this.writer = this.port.writable.getWriter();
    this.reader = this.port.readable.getReader();
    this.loop = (async () => {
      try {
        for (;;) {
          const { value, done } = await this.reader.read();
          if (done) break;
          if (value && value.length) this._push(value);
        }
      } catch (e) {
        this.error = e;
      } finally {
        try { this.reader.releaseLock(); } catch (e) { /* už uvolněno */ }
      }
    })();
  }

  _push(chunk) {
    const merged = new Uint8Array(this.buf.length + chunk.length);
    merged.set(this.buf, 0);
    merged.set(chunk, this.buf.length);
    this.buf = merged;
    if (this.waiter && this.buf.length >= this.waiter.n) this.waiter.done();
  }

  available() { return this.buf.length; }

  resetInput() { this.buf = new Uint8Array(0); }

  read(n, ms) {
    return new Promise((resolve) => {
      let timer = null;
      const done = () => {
        if (timer !== null) clearTimeout(timer);
        this.waiter = null;
        const k = Math.min(n, this.buf.length);
        const out = this.buf.slice(0, k);
        this.buf = this.buf.slice(k);
        resolve(out);
      };
      if (this.buf.length >= n || !this.opened) { done(); return; }
      this.waiter = { n, done };
      if (ms >= 0) timer = setTimeout(done, ms);
    });
  }

  async write(data) {
    if (!this.opened) throw new Error("port closed");
    await this.writer.write(data);
  }

  async setSignals(rts, dtr) {
    if (this.opened && this.port.setSignals) {
      await this.port.setSignals({ requestToSend: !!rts, dataTerminalReady: !!dtr });
    }
  }

  async setBaud(baud) {
    // Web Serial neumí změnit rychlost za běhu → zavřít a znovu otevřít
    await this.close();
    await this.open(baud, this.hw);
  }

  async close() {
    if (!this.opened) return;
    this.opened = false;
    if (this.waiter) this.waiter.done();
    try { await this.reader.cancel(); } catch (e) { /* nic */ }
    try { await this.loop; } catch (e) { /* nic */ }
    try { this.writer.releaseLock(); } catch (e) { /* nic */ }
    try { await this.port.close(); } catch (e) { /* nic */ }
  }
}

// ---------- Bluetooth LE (Web Bluetooth) – POKUSNĚ ----------
// Stejná „roura“ jako SerialLink (buffer, read s timeoutem), jen data jdou
// zápisem do charakteristiky a notifikacemi zpět – jako desktop (ble.py).
// Služby se musí vyjmenovat předem (prohlížeč jiné nepustí).
const BLE_NUS = "6e400001-b5a3-f393-e0a9-e50e24dcca9e";
const BLE_SERVICES = [
  BLE_NUS,
  "0000ff12-0000-1000-8000-00805f9b34fb",       // UV-K10 Pro (fff2 zápis / fff3 notify)
  "0000fff0-0000-1000-8000-00805f9b34fb",
  "0000ffe0-0000-1000-8000-00805f9b34fb",
  "5833ff01-9b8b-5191-6142-22a4536ef123",
];

class BleLink extends SerialLink {
  constructor(device) {
    super(null);
    this.device = device;
    this.pairs = [];
    this.pairIdx = 0;
    this.rx = null;
    this.tx = null;
    this._onNotify = (e) => {
      const v = e.target.value;
      this._push(new Uint8Array(v.buffer.slice(v.byteOffset, v.byteOffset + v.byteLength)));
    };
  }

  async open() {
    if (this.opened) return;
    const dev = this.device;
    const t0 = performance.now();
    let server;
    if (dev.gatt.connected && dev._kreeketPairs) {
      server = dev.gatt;                 // spojení z minula (čtení → zápis) zůstalo
    } else {
      this._phase("connect");
      const stopWatch = await bleWatch(dev);
      try {
      // Chrome na Androidu po odpojení občas connect() nikdy nedokončí –
      // proto časový limit a jeden nový pokus, ať se aspoň ukáže chyba
      for (let attempt = 0; ; attempt++) {
        try {
          console.info(`BLE: připojuji ${dev.name || dev.id} (pokus ${attempt + 1})`);
          server = await withTimeout(dev.gatt.connect(), BleLink.connectTimeout, "BLE: connect timeout");
          break;
        } catch (e) {
          try { dev.gatt.disconnect(); } catch (x) { /* nic */ }
          if (attempt >= 1) throw e;
          this._phase("retry");
          await new Promise((r) => setTimeout(r, 600));
        }
      }
      } finally { stopWatch(); }
      dev._kreeketPairs = null;
    }
    if (!this.pairs.length) this.pairs = dev._kreeketPairs || await bleCollectPairs(server);
    dev._kreeketPairs = this.pairs;
    if (!this.pairs.length) throw new Error("BLE: no write+notify characteristic pair (serial link) found");
    this.opened = true;
    await this.usePair(Math.min(this.pairIdx, this.pairs.length - 1));
    console.info(`BLE: spojeno za ${((performance.now() - t0) / 1000).toFixed(1)} s`);
    this._phase("talk");
  }

  // průběh připojování pro dialog: connect → (retry) → talk
  _phase(p) { if (this.onPhase) this.onPhase(p); }

  pairCount() { return this.pairs.length; }

  pairName(i) {
    const p = this.pairs[i];
    return p ? `${p.service.slice(0, 8)} (${p.rx.uuid.slice(0, 8)}/${p.tx.uuid.slice(0, 8)})` : "";
  }

  async usePair(i) {
    if (this.tx) {
      this.tx.removeEventListener("characteristicvaluechanged", this._onNotify);
      try { await this.tx.stopNotifications(); } catch (e) { /* nic */ }
    }
    const p = this.pairs[i];
    this.pairIdx = i;
    this.rx = p.rx;
    this.tx = p.tx;
    // jako desktop: „Write Command“ (bez odpovědi), když ho charakteristika umí
    this.noResp = !!p.rx.properties.writeWithoutResponse;
    // Nordic UART (např. Open-UV5R-Mini): MTU 23 → zápisy po 20 B, dlouhý zápis rádio neumí
    this.nus = p.service === BLE_NUS;
    this.resetInput();
    this.tx.addEventListener("characteristicvaluechanged", this._onNotify);
    await this.tx.startNotifications();
    console.info(`BLE: linka ${p.service} RX=${p.rx.uuid} TX=${p.tx.uuid} bez odpovědi=${this.noResp}`);
  }

  async write(data) {
    if (!this.opened) throw new Error("BLE closed");
    const size = this.nus ? 20 : 244;    // jinak celý rámec najednou (jako desktop)
    for (let i = 0; i < data.length; i += size) {
      const part = data.slice(i, i + size);
      if (this.noResp) await this.rx.writeValueWithoutResponse(part);
      else await this.rx.writeValueWithResponse(part);
    }
  }

  async setSignals() { /* BLE nemá RTS/DTR */ }

  async setBaud() { /* BLE nemá rychlost linky */ }

  async close() {
    if (!this.opened) return;
    this.opened = false;
    if (this.waiter) this.waiter.done();
    if (this.tx) {
      this.tx.removeEventListener("characteristicvaluechanged", this._onNotify);
      try { await this.tx.stopNotifications(); } catch (e) { /* nic */ }
    }
    // GATT spojení necháme otevřené: další přenos (typicky zápis po čtení)
    // ho jen převezme – nové připojení na Androidu umí viset
    if (this.dropOnClose) {
      try { this.device.gatt.disconnect(); } catch (e) { /* nic */ }
      this.device._kreeketPairs = null;
    }
  }
}

BleLink.connectTimeout = 12000;

// Spárované rádio, které střídá adresy (Open-UV5R-Mini), připojí Linux jen za
// běžícího hledání – stejně jako desktop. Chrome ho umí spustit přes
// watchAdvertisements (jen když je k dispozici); jinak se připojí jako dřív.
async function bleWatch(dev) {
  if (typeof dev.watchAdvertisements !== "function") return () => {};
  const ac = new AbortController();
  try {
    const seen = new Promise((r) => dev.addEventListener("advertisementreceived", r, { once: true, signal: ac.signal }));
    await withTimeout(dev.watchAdvertisements({ signal: ac.signal }), 3000, "watch timeout");
    await Promise.race([seen, new Promise((r) => setTimeout(r, BleLink.watchTime))]);
    console.info("BLE: připojuji za běžícího hledání");
  } catch (e) { console.info(`BLE: hledání při připojování nejde (${e.message || e})`); }
  return () => ac.abort();
}
BleLink.watchTime = 6000;

function withTimeout(promise, ms, msg) {
  let t;
  return Promise.race([promise, new Promise((_, rej) => { t = setTimeout(() => rej(new Error(msg)), ms); })])
    .finally(() => clearTimeout(t));
}

// kandidátské linky (zápis + notifikace) seřazené jako ble._collect_pairs:
// Nordic UART → služba s read+write+notify → ostatní
async function bleCollectPairs(server) {
  const found = [];
  for (const s of await server.getPrimaryServices()) {
    let chars;
    try { chars = await s.getCharacteristics(); } catch (e) { continue; }
    let w = null, n = null, hasRead = false;
    for (const ch of chars) {
      const pr = ch.properties;
      if (!w && (pr.write || pr.writeWithoutResponse)) w = ch;
      if (!n && pr.notify) n = ch;
      if (pr.read) hasRead = true;
    }
    if (!(w && n)) continue;
    // známá linka UV-K10 Pro (ff12, ověřeno odposlechem) první
    const prio = s.uuid.startsWith("0000ff12") ? -1 : s.uuid === BLE_NUS ? 0 : hasRead ? 1 : 2;
    // charakteristika se zápisem i notifikací (HM-10 / Baofeng ffe1) = obousměrná linka;
    // jinde ve službě bývají jiné kanály (UV-5R Mini: ff31 odpovídá „!“) → zkusit první
    const dual = chars.find((ch) => (ch.properties.write || ch.properties.writeWithoutResponse) && ch.properties.notify);
    if (dual && prio !== -1 && (dual !== w || dual !== n)) found.push({ prio, rx: dual, tx: dual, service: s.uuid });
    found.push({ prio, rx: w, tx: n, service: s.uuid });
  }
  found.sort((a, b) => a.prio - b.prio);
  return found;
}

function bleSupported() {
  return !!(navigator.bluetooth && typeof WebAssembly.Suspending === "function");
}

// spojení se vůbec nenavázalo (limit, nebo hlášky Chromu) → poradit přepnutí BT v rádiu
function bleNoAnswer(err) {
  return /connect timeout|connection attempt failed|connection failed|unsupported device|no longer in range/i.test(err || "");
}

async function bleRequestDevice() {
  return navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices: BLE_SERVICES });
}

// Web Serial (Chrome/Edge na počítači) + JSPI (synchronní čekání v Pythonu)
function serialSupported() {
  return !!(navigator.serial && typeof WebAssembly.Suspending === "function");
}
