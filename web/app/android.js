// KREEKET pro Android – most mezi webovým UI a nativní aplikací
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
//
// V aplikaci pro Android běží jádro CHIRPu v nativním Pythonu (Chaquopy),
// ne v Pyodide. Tento soubor se načítá jen v APK (po serial.js, před app.js):
// state.kw volá Python přes KreeketNative.call(), kabel (USB OTG) a Bluetooth
// LE obsluhuje Android – webové SerialLink/BleLink jsou tu jen popisy linek.
"use strict";

(function () {
  const N = window.KreeketNative;
  if (!N) return;

  // texty, které na webu mluví o prohlížeči a počítači
  WEB_STRINGS["web.privacy"] = WEB_STRINGS["web.app_privacy"];
  WEB_STRINGS["web.cable_info"] = WEB_STRINGS["web.app_cable"];
  WEB_STRINGS["web.pick_port"] = WEB_STRINGS["web.app_pick_port"];
  WEB_STRINGS["web.ble_hint"] = WEB_STRINGS["web.app_ble_hint"];
  // systémové lišty v barvě motivu (pruh nahoře = hlavička, dole = spodní menu)
  function syncBars() {
    const cs = getComputedStyle(document.documentElement);
    const top = cs.getPropertyValue("--header").trim() || "#1B2220";
    const bottom = cs.getPropertyValue("--panel").trim() || "#141917";
    const m = top.match(/^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})/i);
    const lum = m ? (0.299 * parseInt(m[1], 16) + 0.587 * parseInt(m[2], 16) + 0.114 * parseInt(m[3], 16)) : 0;
    try { N.setBars(top, bottom, lum > 150); } catch (e) { /* starší APK */ }
  }
  new MutationObserver(syncBars).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  document.addEventListener("DOMContentLoaded", syncBars);
  const t0 = performance.now();
  window.addEventListener("load", () => console.info(`KREEKET: stránka načtena za ${Math.round(performance.now() - t0)} ms`));

  // asynchronní volání: Kotlin odpoví přes window.__kreeketResolve(id, hodnota)
  const pending = new Map();
  const progressFns = new Map();
  let seq = 0;
  window.__kreeketResolve = (id, value) => {
    const r = pending.get(id);
    pending.delete(id);
    progressFns.delete(id);
    if (r) r(value);
  };
  window.__kreeketProgress = (id, cur, max) => {
    const f = progressFns.get(id);
    if (f) f(cur, max);
  };
  function nativeAsync(method, ...args) {
    return new Promise((resolve) => {
      const id = ++seq;
      pending.set(id, resolve);
      N[method](id, ...args);
    });
  }

  const b64e = (u8) => {
    let s = "";
    for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
    return btoa(s);
  };
  const b64d = (str) => {
    const s = atob(str);
    const u = new Uint8Array(s.length);
    for (let i = 0; i < s.length; i++) u[i] = s.charCodeAt(i);
    return u;
  };
  const enc = (a) => (a instanceof Uint8Array ? { __b64: b64e(a) }
    : a instanceof ArrayBuffer ? { __b64: b64e(new Uint8Array(a)) } : a);

  function pyCall(name, args) {
    const out = JSON.parse(N.call(name, JSON.stringify(args.map(enc))));
    if (out.e) throw new Error(out.e);
    if (out.b !== undefined) {
      const bytes = b64d(out.b);
      return { toJs: () => bytes, destroy() {} };    // jako PyProxy z Pyodide
    }
    return out.r;
  }

  // čtení / zápis rádia běží v Pythonu na pozadí; průběh a výsledek chodí zpět
  function rwCall(name, a) {
    const read = name === "read_radio";
    const [ident, link, prog, ble] = read ? a : [null, ...a];
    return new Promise((resolve) => {
      const id = ++seq;
      pending.set(id, resolve);
      progressFns.set(id, prog);
      N.startRw(id, read ? "read" : "write", ident || "",
        JSON.stringify({ kind: link.kind, id: link.id, pair: link.pairIdx || 0 }), !!ble);
    });
  }

  window.androidKw = async (progress) => {
    // Python startuje už se spuštěním aplikace (ovladače se načítají na pozadí)
    for (;;) {
      const st = JSON.parse(N.status());
      if (st.error) throw new Error(st.error);
      progress(st.pct || 10);
      if (st.ready) { console.info(`KREEKET: Python a ovladače připraveny za ${Math.round(performance.now())} ms od startu stránky`); break; }
      await new Promise((r) => setTimeout(r, 60));
    }
    return new Proxy({}, {
      get(_, name) {
        if (typeof name !== "string" || name === "then" || name === "toJSON") return undefined;
        if (name === "read_radio" || name === "write_radio") {
          const f = () => { throw new Error(name + ": use callPromising"); };
          f.callPromising = (...a) => rwCall(name, a);
          return f;
        }
        return (...args) => pyCall(name, args);
      },
    });
  };

  // texty nativních dialogů v jazyce aplikace
  const labels = () => JSON.stringify({
    title: T("conn.ble_title"), noname: T("conn.ble_noname"), cancel: T("edit.cancel"),
    scanning: T("conn.ble_scanning"), none: T("conn.ble_none"),
    usbTitle: T("web.other_port"), noports: T("conn.no_ports"),
    pick: T("web.ble_pick"), searching: T("web.ble_searching"), radio: T("web.ble_radio"),
    last: T("web.ble_last"), unnamed: T("web.ble_unnamed"), wait: T("web.ble_wait"),
    lastId: localStorage.getItem("kreeket.ble") || "",
    demo: localStorage.getItem("kreeket.bledemo") === "1",   // jen ladicí APK
    model: (typeof rw !== "undefined" && rw.ident) ? modelLabel(rw.ident) : "",
  });

  // systémové „Zpět“: nejdřív zavře otevřený dialog / kontextové menu
  window.androidBack = () => {
    const d = [...document.querySelectorAll("dialog[open]")].pop();
    if (d) {
      // běžící čtení/zápis se Zpět nezavírá (jako Esc na počítači)
      if (!(d.id === "rw-dlg" && typeof rw !== "undefined" && rw.busy)) d.close();
      return true;
    }
    const ctx = document.querySelector("#ctx-menu:not([hidden])");
    if (ctx && typeof closeCtx === "function") { closeCtx(); return true; }
    if (typeof state !== "undefined" && state.page && state.page !== "mem") { showPage("mem"); return true; }
    return false;
  };

  const cancelled = () => { const e = new Error("cancelled"); e.name = "NotFoundError"; return e; };

  // výběr USB kabelu (OTG): jeden připojený se vezme rovnou, víc → dialog
  window.androidChoosePort = async (forcePick) => {
    const r = JSON.parse(await nativeAsync("pickUsb", !!forcePick, localStorage.getItem("kreeket.port") || "", labels()));
    if (r.cancel) throw cancelled();
    if (r.error) throw new Error(r.error);
    localStorage.setItem("kreeket.port", JSON.stringify({ v: r.v, p: r.p }));
    return { id: r.id, name: r.name };
  };

  // Bluetooth LE: vyhledání a výběr rádia v nativním dialogu
  bleRequestDevice = async () => {
    const r = JSON.parse(await nativeAsync("pickBle", labels()));
    if (r.cancel) throw cancelled();
    if (r.error) throw new Error(r.error);
    localStorage.setItem("kreeket.ble", r.id);
    return { id: r.id, name: r.name, gatt: { disconnect() { N.bleClose(r.id, true); } } };
  };
  serialSupported = () => true;
  bleSupported = () => !!N.hasBle();

  // popisy linek – samotný přenos dělá Android
  SerialLink = class {
    constructor(port) { this.kind = "usb"; this.id = port.id; }
    async close() { /* port zavírá Python po přenosu */ }
  };
  BleLink = class {
    constructor(device) { this.kind = "ble"; this.id = device.id; this.pairIdx = 0; this.dropOnClose = false; }
    async close() { N.bleClose(this.id, !!this.dropOnClose); }
  };

  window.androidSaveFile = async (name, bytes) => {
    const r = await nativeAsync("saveFile", name, b64e(bytes));
    if (r === "ok") return true;
    if (r !== "cancel") toast(T("save.error", { err: r }), true);
    return false;
  };
  window.androidInfo = () => {
    try { return JSON.parse(N.deviceInfo()); } catch (e) { return [["Android", "?"]]; }
  };
})();
