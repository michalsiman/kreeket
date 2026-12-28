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
  WEB_STRINGS["web.experimental"] = WEB_STRINGS["web.app_badge"];
  // systémové lišty v barvě motivu (pruh nahoře = hlavička, dole = spodní menu)
  function syncBars() {
    const cs = getComputedStyle(document.documentElement);
    const top = cs.getPropertyValue(isMob() ? "--bg" : "--header").trim() || "#1B2220";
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
        const f = (...args) => pyCall(name, args);
        // dlouhé volání (síť) mimo vlákno stránky – UI se mezitím nezasekne
        f.callPromising = async (...args) => {
          const out = JSON.parse(await nativeAsync("callAsync", name, JSON.stringify(args.map(enc))));
          if (out.e) throw new Error(out.e);
          return out.r;
        };
        return f;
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
    if (typeof mobBack === "function" && typeof state !== "undefined" && mobBack()) return true;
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
  // ---------- aktualizace aplikace z GitHub Releases ----------
  // Automaticky jednou denně (lze vypnout), beta verze volitelně; nalezená
  // verze se nabídne dialogem, stáhne, ověří (SHA-256 + podpis) a předá
  // instalátoru Androidu. Bez automatické kontroly jen na vyžádání.
  const UPD_AUTO = "kreeket.upd_auto", UPD_BETA = "kreeket.upd_beta", UPD_LAST = "kreeket.upd_last";
  const UPD_FROM = "kreeket.upd_from", DAY = 24 * 3600 * 1000;
  const appVer = () => { try { return JSON.parse(N.appVersion()); } catch (e) { return { name: "?", code: 0 }; } };
  // jen číslo verze, stejné jako u vydání na GitHubu; build (versionCode) se
  // neukazuje – výjimka: starší vydání se stejným číslem verze (do beta.11)
  const verText = (name) => String(name);
  const verPair = (a, ac, b, bc) => a === b ? [`${a} (${ac})`, `${b} (${bc})`] : [a, b];
  const updAuto = () => localStorage.getItem(UPD_AUTO) !== "0";
  // výchozí stav: beta verze ano, pokud je nainstalovaná verze sama beta
  const updBeta = () => {
    const v = localStorage.getItem(UPD_BETA);
    return v === null ? /-/.test(appVer().name || "") : v === "1";
  };
  const upd = { busy: false, found: null, dl: false };
  const updErrText = (r) => {
    const map = { signer: "web.upd_err_signer", not_allowed: "web.upd_err_allow" };
    if (map[r.error]) return T(map[r.error]);
    const k = "upd.err." + r.error;
    const s = T(k, { err: r.detail || "" });
    return s !== k ? s : T("upd.failed", { err: r.detail || r.error });
  };

  function updRender() {
    const box = document.getElementById("set-upd");
    if (!box) return;
    const v = appVer();
    // verze z Google Play se aktualizuje přes obchod – sekce se neukazuje
    box.hidden = !v.updates;
    if (!v.updates) return;
    $("#set-upd-ver").textContent = verText(v.name);
    $("#set-upd-auto").checked = updAuto();
    $("#set-upd-beta").checked = updBeta();
    $("#set-upd-check").disabled = upd.busy;
    $("#set-upd-new").hidden = !upd.found;
    if (upd.found) {
      $("#set-upd-new-txt").textContent = T("upd.about_new", { v: verText(upd.found.version) })
        + (upd.found.beta ? "  (beta)" : "");
    }
    const last = +localStorage.getItem(UPD_LAST) || 0;
    $("#set-upd-last").textContent = upd.busy ? T("upd.checking")
      : last ? T("web.upd_last", { t: new Date(last).toLocaleString(state.lang) }) : "";
  }
  window.androidUpdRender = updRender;
  // verze aplikace pro stránku O programu (název + build, tag vydání na GitHubu)
  window.androidAppVer = () => { const v = appVer(); return { text: verText(v.name), tag: `android-v${v.name}.${v.code}` }; };

  async function updCheck(manual) {
    if (upd.busy || upd.dl) return;
    upd.busy = true;
    if (state.page === "settings") updRender();
    let r;
    try {
      r = JSON.parse(await nativeAsync("updCheck", updBeta(), localStorage.getItem("kreeket.updapi") || ""));
    } catch (e) { r = { error: "failed", detail: String(e) }; }
    upd.busy = false;
    if (r.error) {
      console.warn("KREEKET: kontrola aktualizací selhala", r.error, r.detail || "");
      if (manual) toast(T("upd.check_err", { err: updErrText(r) }), true);
    } else {
      localStorage.setItem(UPD_LAST, String(Date.now()));
      upd.found = r.found ? r.info : null;
      const dot = document.querySelector("#set-nav-dot");
      if (dot) dot.hidden = !upd.found;            // tečka u Nastavení v menu
      if (upd.found) openUpdDialog();
      else if (manual) toast(T("upd.latest"));
    }
    if (state.page === "settings") updRender();
  }

  function updProgress(text, frac) {
    $("#upd-status").textContent = text;
    $("#upd-bar-box").hidden = frac === null;
    if (frac !== null) $("#upd-bar").style.width = Math.min(100, Math.max(0, frac * 100)) + "%";
  }

  function openUpdDialog() {
    const f = upd.found;
    if (!f) return;
    const dlg = $("#upd-dlg");
    const v = appVer();
    const [cur, neu] = verPair(v.name, v.code, f.version, f.code);
    $("#upd-versions").textContent = T("upd.versions", { cur, new: neu });
    $("#upd-beta").hidden = !f.beta;
    // poznámky k vydání: jen text (Markdown bez hvězdiček)
    const notes = String(f.notes || "").replace(/\r/g, "").replace(/\*\*(.+?)\*\*/g, "$1").trim();
    $("#upd-notes").textContent = notes || T("upd.no_notes");
    $("#upd-err").textContent = "";
    updProgress("", null);
    $("#upd-go").disabled = false;
    $("#upd-later").disabled = false;
    if (!dlg.open) dlg.showModal();
  }

  window.__kreeketUpdProgress = (got, total) => {
    const mb = (n) => (n / 1e6).toFixed(1);
    updProgress(T("upd.progress", { done: mb(got), total: total ? mb(total) : "?" }), total ? got / total : 0);
  };
  // konec pokusu: chyba, nebo předáno instalátoru Androidu. Tlačítka zůstanou
  // k dispozici – po zavření systémového dialogu jde instalaci hned zopakovat
  function updEnd(r) {
    upd.dl = false;
    if (!r.ok) localStorage.removeItem(UPD_FROM);
    $("#upd-err").textContent = r.ok ? "" : updErrText(r);
    updProgress(r.ok ? T("web.upd_confirm") : "", null);
    $("#upd-go").disabled = false;
    $("#upd-later").disabled = false;
  }

  async function updInstall() {
    const f = upd.found;
    if (!f || upd.dl) return;
    // instalace aplikaci ukončí – neuložené paměti nejdřív uložit
    if (!(await confirmLeave())) return;
    upd.dl = true;
    $("#upd-go").disabled = true;
    $("#upd-err").textContent = "";
    window.__kreeketUpdProgress(0, f.size || 0);
    let r = JSON.parse(await nativeAsync("updDownload", JSON.stringify(f)));
    if (r.ok) {
      $("#upd-later").disabled = true;
      updProgress(T("web.upd_installing"), null);
      localStorage.setItem(UPD_FROM, JSON.stringify(appVer()));
      r = JSON.parse(await nativeAsync("updInstall"));
    }
    updEnd(r);
  }

  window.androidUpdInit = () => {
    // po aktualizaci: krátké oznámení, ze které verze
    try {
      const from = JSON.parse(localStorage.getItem(UPD_FROM) || "null");
      const v = appVer();
      if (from && from.code !== v.code) {
        const [old, neu] = verPair(from.name, from.code, v.name, v.code);
        toast(T("upd.done_from", { old, new: neu }));
      }
    } catch (e) { /* nic */ }
    localStorage.removeItem(UPD_FROM);
    // text o převaděčích platí jen pro prohlížeč; v aplikaci jsou online v knihovně bloků
    $("#set-rpt").hidden = true;
    if (!appVer().updates) return;           // verze z Google Play
    $("#set-upd-check").addEventListener("click", () => updCheck(true));
    $("#set-upd-open").addEventListener("click", openUpdDialog);
    $("#set-upd-auto").addEventListener("change", (e) => {
      localStorage.setItem(UPD_AUTO, e.target.checked ? "1" : "0");
      if (e.target.checked) autoCheck();
    });
    $("#set-upd-beta").addEventListener("change", (e) => {
      localStorage.setItem(UPD_BETA, e.target.checked ? "1" : "0");
      upd.found = null;
      updCheck(true);              // jako desktop: hned zkontrolovat
    });
    $("#upd-go").addEventListener("click", updInstall);
    $("#upd-later").addEventListener("click", () => {
      if (upd.dl) { N.updAbort(); return; }
      $("#upd-dlg").close();
    });
    $("#upd-dlg").addEventListener("cancel", (e) => { if (upd.dl) e.preventDefault(); });
    $("#upd-page").addEventListener("click", () => { if (upd.found && upd.found.page) location.href = upd.found.page; });
    // automatická kontrola: chvíli po startu a pak každou hodinu, zda už uplynul den
    const autoCheck = () => {
      if (!updAuto()) return;
      const last = +localStorage.getItem(UPD_LAST) || 0;
      if (Date.now() - last >= DAY) updCheck(false);
    };
    setTimeout(autoCheck, 4000);
    setInterval(autoCheck, 3600 * 1000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) autoCheck(); });
  };

  window.androidInfo = () => {
    try { return JSON.parse(N.deviceInfo()); } catch (e) { return [["Android", "?"]]; }
  };
})();
