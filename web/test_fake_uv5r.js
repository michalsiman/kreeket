// KREEKET Web – testovací emulátor Baofeng UV-5R na „sériovém portu“
// Copyright (C) 2026 OK1SIM – GPLv3. Jen pro web/test_web.py, na web se nedává.
//
// Napodobí port z Web Serial (open, readable, writable, setSignals, close) a
// klonovací protokol UV-5R: úvodní „magic“ → ACK, 0x02 → identifikace,
// 0x06 → ACK, "S" adr velikost → "X" adr velikost + data, "X" … → zápis + ACK.
"use strict";
class FakeUV5RPort {
  constructor(img) {
    this.ident = img.slice(0, 8);
    this.mem = new Uint8Array(0x2000).fill(0xff);
    this.mem.set(img.slice(8, 8 + 0x1800), 0);
    this.mem.set(img.slice(8 + 0x1800, 8 + 0x1800 + 0x140), 0x1ec0);
    this.reads = 0;
    this.writes = 0;
    this.opens = [];
  }
  async open(opts) {
    this.opts = opts;
    this.opens.push(opts.baudRate);
    this.inq = [];
    this.magic = [];
    this.state = "magic";
    const self = this;
    this.readable = new ReadableStream({
      start(c) { self.ctrl = c; },
      cancel() { self.ctrl = null; },
    });
    this.writable = new WritableStream({ write(chunk) { self._rx(chunk); } });
  }
  async setSignals(s) { this.signals = s; }
  async close() { this.ctrl = null; this.readable = null; this.writable = null; }
  _send(bytes) {
    const data = new Uint8Array(bytes);
    setTimeout(() => { if (this.ctrl) this.ctrl.enqueue(data); }, 1);
  }
  _rx(chunk) {
    for (const b of chunk) this.inq.push(b);
    while (this.inq.length) {
      if (this.state === "magic") {
        this.magic.push(this.inq.shift());
        if (this.magic.length === 7) { this.state = "cmd"; this._send([0x06]); }
        continue;
      }
      const b = this.inq[0];
      if (b === 0x02) { this.inq.shift(); this._send(Array.from(this.ident)); continue; }
      if (b === 0x06) { this.inq.shift(); this._send([0x06]); continue; }
      if (b === 0x53) {                                   // "S" – čtení bloku
        if (this.inq.length < 4) break;
        const [, a1, a2, size] = this.inq.splice(0, 4);
        const addr = (a1 << 8) | a2;
        this._send([0x58, a1, a2, size, ...this.mem.slice(addr, addr + size)]);
        this.reads++;
        continue;
      }
      if (b === 0x58) {                                   // "X" – zápis bloku
        if (this.inq.length < 4 || this.inq.length < 4 + this.inq[3]) break;
        const [, a1, a2, size] = this.inq.splice(0, 4);
        this.mem.set(this.inq.splice(0, size), (a1 << 8) | a2);
        this.writes++;
        this._send([0x06]);
        continue;
      }
      this.inq.shift();
    }
  }
}
