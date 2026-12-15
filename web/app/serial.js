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

// Web Serial (Chrome/Edge na počítači) + JSPI (synchronní čekání v Pythonu)
function serialSupported() {
  return !!(navigator.serial && typeof WebAssembly.Suspending === "function");
}
