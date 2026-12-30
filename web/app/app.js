// KREEKET Web – rozhraní nad jádrem CHIRP v Pyodide
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING). Fork projektu CHIRP.
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
// otisk buildu (doplní web/build.py) – nové soubory po každém nasazení
const BUILD = (document.querySelector('meta[name="kreeket-build"]') || {}).content || "dev";
const vurl = (name) => `${name}?v=${BUILD}`;
// aplikace pro Android: Python běží nativně (Chaquopy), ne v Pyodide – viz android.js
const ANDROID = !!window.KreeketNative;

const state = {
  py: null, kw: null, lang: "en", S: {}, info: null, dirty: false,
  page: "mem", models: null, blocksLoaded: false, blockSel: null, editing: null,
  editTarget: "mem", scr: [], scrFeatures: null, rcfgOpen: new Set(),
  hist: { undo: false, redo: false, on: false, changed: [], set: new Set(), groups: [], parts: [], part: 0, others: 0 }, group: "",
};
// dvě tabulky se stejným ovládáním: paměti a dočasný seznam
const grids = {
  mem: { table: "#mem-table", info: "#sel-info", sel: new Set(), anchor: null },
  scr: { table: "#scr-table", info: "#scr-sel-info", sel: new Set(), anchor: null },
};

// ---------- texty ----------
// dotykový displej (telefon): nápovědy o myši nahradit dotykovými
const TOUCH = matchMedia("(pointer: coarse)").matches;
const TOUCH_KEYS = { "web.hint_rows": "web.hint_rows_touch", "temp.intro": "web.temp_intro_touch" };
function T(key, params) {
  if (TOUCH && TOUCH_KEYS[key]) key = TOUCH_KEYS[key];
  let s = state.S[key];
  const w = WEB_STRINGS[key];
  if (w) s = w[state.lang] || w.en;
  if (s === undefined) s = key;
  if (params) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in params ? params[k] : m));
  return s;
}
function applyTexts() {
  document.documentElement.lang = state.lang;
  $$("[data-t]").forEach((el) => { el.textContent = T(el.dataset.t); });
  // popisek i jako nápověda (na mobilu je Uložit jen ikona)
  $$(".actions button").forEach((b) => { const l = b.querySelector("span[data-t]"); if (l) b.title = l.textContent; });
  $$("[data-t-ph]").forEach((el) => { el.placeholder = T(el.dataset.tPh); });
  $$("[data-t-title]").forEach((el) => { el.title = T(el.dataset.tTitle); el.setAttribute("aria-label", el.title); });
}
function sysLang() {
  return state.kw.system_lang(JSON.stringify(navigator.languages || [navigator.language]));
}
function setLangPref(v) {
  localStorage.setItem("kreeket.lang", v);
  setLang(v === "auto" ? sysLang() : v);
}
function setLang(code) {
  state.lang = code;
  state.S = JSON.parse(state.kw.strings(code));
  const auto = $("#lang").querySelector('option[value="auto"]');
  if (auto) auto.textContent = T("settings.lang_auto");
  // bez vlastní volby (nová instalace) = „Automaticky (podle systému)“
  const pref = localStorage.getItem("kreeket.lang");
  $("#lang").value = !pref || pref === "auto" ? "auto" : code;
  applyTexts();
  renderThemeBtn();
  renderTitle();
  if (state.info) {
    if (state.info.features.extra_cols.length) state.info.features.extra_cols = JSON.parse(state.kw.extra_cols());
    renderTable();
  }
  renderScratch();
  renderWhatsNew();
  renderCompat();
  renderModels();
  if (state.page === "settings") renderSettingsPage();
  if (state.page === "radio" && !state.rcfgPending) renderSettings();
  if (state.blocksLoaded) { fillBlockFilters(); renderBlocks(); if (state.blockSel) showBlock(state.blockSel); }
}

// ---------- barevná témata (stejná jako desktop, z theme.py) ----------
let THEMES = { order: ["auto", "light", "dark"], labels: {}, dark: { light: false, dark: true } };
const sysTheme = () => (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
function applyTheme(pref) {
  const t = pref === "auto" || !(pref in THEMES.dark) ? sysTheme() : pref;
  document.documentElement.dataset.theme = t;
}
function renderThemeBtn() {
  const sel = $("#theme-sel");
  const cur = localStorage.getItem("kreeket.theme") || "auto";
  sel.innerHTML = "";
  for (const n of THEMES.order) {
    const label = n === "auto" ? T("settings.theme_auto") : n === "light" ? T("settings.theme_light")
      : n === "dark" ? T("settings.theme_dark") : n === "contrast" ? T("settings.theme_contrast")
        : (THEMES.labels[n] || n);
    sel.add(new Option(label, n));
  }
  sel.value = THEMES.order.includes(cur) ? cur : "auto";
}

// ---------- drobnosti ----------
let toastTimer = null;
// chyby a varování prohlížeče pro diagnostiku (O programu → Log)
const jsLog = [];
function jsLogAdd(level, args) {
  const t = new Date().toTimeString().slice(0, 8);
  const msg = Array.from(args).map((a) => (a && a.stack) ? a.stack : String(a)).join(" ");
  jsLog.push(`${t} ${level.padEnd(7)} ${msg}`);
  if (jsLog.length > 500) jsLog.shift();
}
for (const lvl of ["error", "warn"]) {
  const orig = console[lvl].bind(console);
  console[lvl] = (...a) => { jsLogAdd(lvl.toUpperCase(), a); orig(...a); };
}
// undo = přidat do hlášky tlačítko Zpět (vrátí právě provedenou změnu)
function toast(msg, isError, undo) {
  if (isError) jsLogAdd("TOAST", [msg]);
  const el = $("#toast");
  el.textContent = msg;
  if (undo && state.hist.undo) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = T("hist.undo");
    b.addEventListener("click", () => historyStep(-1));
    el.appendChild(b);
  }
  el.classList.toggle("act", !!undo);
  el.classList.toggle("error", !!isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), isError || undo ? 7000 : 3500);
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const mhz = (hz) => (hz ? (hz / 1e6).toFixed(5) : "");
function parseMHz(text) {
  const v = parseFloat(String(text).trim().replace(",", "."));
  if (!isFinite(v) || v <= 0) return null;
  return Math.round(v * 1e6);
}
function fold(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }
function call(fn, ...args) {
  let out;
  try { out = JSON.parse(state.kw[fn](...args)); } catch (e) { jsLogAdd("ERROR", [`${fn}: ${(e && e.message) || e}`]); throw e; }
  if (out && out.hist) takeHist(out.hist);
  if (out && out.ok === false && out.error) jsLogAdd("WARNING", [`${fn}: ${out.code || ""} ${out.error}`]);
  return out;
}

// ---------- načtení ----------
function progress(msg, pct) { $("#load-msg").textContent = msg; $("#load-bar").style.width = pct + "%"; }

// otevřená karta drží starou verzi – občas se podívej, jestli nevyšla nová
let lastVerCheck = 0;
async function checkNewVersion() {
  if (ANDROID || BUILD === "dev" || Date.now() - lastVerCheck < 5 * 60 * 1000) return;
  lastVerCheck = Date.now();
  try {
    const r = await fetch("index.html?nv=" + Date.now(), { cache: "no-store" });
    const m = (await r.text()).match(/name="kreeket-build" content="([^"]+)"/);
    if (m && m[1] !== BUILD) $("#new-ver").hidden = false;
  } catch (e) { /* offline – nevadí */ }
}
// prohlížeč, který aplikaci spustí, ale rádio nepřipojí (Firefox, Safari,
// iPhone) nebo je na to moc starý (bez JSPI) → upozornění nahoře (zavíratelné)
function compatKind() {
  if (ANDROID) return "";
  const jspi = typeof WebAssembly.Suspending === "function";
  if (!navigator.serial && !navigator.bluetooth) return "radio";
  if (!jspi) return "update";
  return "";
}
function renderCompat() {
  const k = compatKind();
  const hide = !k || localStorage.getItem("kreeket.compat_closed") === k;
  $("#compat").hidden = hide;
  if (!hide) $("#compat-msg").textContent = T(k === "radio" ? "web.compat_radio" : "web.compat_update");
}
async function bootPyodide() {
  const py = await loadPyodide({ indexURL: new URL("pyodide/", location.href).href });
  state.py = py;
  progress(T("web.loading"), 40);
  const [whl, glue] = await Promise.all([
    fetch(vurl("chirp.whl")).then((r) => { if (!r.ok) throw new Error("chirp.whl " + r.status); return r.arrayBuffer(); }),
    fetch(vurl("kreeket_web.py")).then((r) => r.text()),
  ]);
  py.FS.writeFile("/tmp/chirp.whl", new Uint8Array(whl));
  py.FS.writeFile("/tmp/kreeket_web.py", glue);
  py.runPython(`
import site, sys, zipfile
zipfile.ZipFile("/tmp/chirp.whl").extractall(site.getsitepackages()[0])
sys.path.insert(0, "/tmp")
`);
  progress(T("web.drivers"), 60);
  await new Promise((r) => setTimeout(r, 30));
  state.kw = py.pyimport("kreeket_web");
}
async function boot() {
  if (window.KREEKET_FATAL) return;
  applyTheme(localStorage.getItem("kreeket.theme") || "auto");
  // jazyk načítací obrazovky: volba z Nastavení, jinak jazyk prohlížeče
  // (Američan uvidí angličtinu), jinak angličtina
  const has = (c) => !!WEB_STRINGS["web.loading"][c];
  const pref = localStorage.getItem("kreeket.lang");
  const nav = (navigator.languages || [navigator.language || "en"])
    .map((l) => String(l).toLowerCase().replace(/^(no|nn)\b.*/, "nb").slice(0, 2)).find(has);
  state.lang = pref && pref !== "auto" && has(pref) ? pref : nav || "en";
  document.documentElement.lang = state.lang;
  progress(T("web.loading"), 10);
  if (ANDROID) state.kw = await androidKw((pct) => progress(T(pct < 60 ? "web.loading" : "web.drivers"), pct));
  else await bootPyodide();
  const init = JSON.parse(state.kw.init());
  progress(T("web.drivers"), 95);
  try { THEMES = await fetch(vurl("themes.json")).then((r) => r.json()); } catch (e) { /* jen světlé/tmavé */ }
  applyTheme(localStorage.getItem("kreeket.theme") || "auto");
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => applyTheme(localStorage.getItem("kreeket.theme") || "auto"));
  // dočasný seznam z minula (drží se v prohlížeči)
  try { state.scr = call("scratch_restore", localStorage.getItem("kreeket.scratch") || "[]").items; } catch (e) { state.scr = []; }

  // jazyky
  const sel = $("#lang");
  sel.add(new Option("Automaticky", "auto"));
  init.langs.forEach(([code, name]) => sel.add(new Option(name, code)));
  const saved = localStorage.getItem("kreeket.lang");
  setLang(saved && init.langs.some((l) => l[0] === saved) ? saved : sysLang());

  try {
    const v = await fetch(vurl("version.json")).then((r) => r.json());
    $("#ver").textContent = window.androidAppVer ? window.androidAppVer().text : (v.version || "");
    $("#build-info").textContent = `web build ${v.commit || ""} · ${v.built || ""} · ${init.drivers} drivers`;
    state.blocksDate = v.built || "";
  } catch (e) { /* lokální vývoj bez version.json */ }

  wire();
  if (ANDROID && window.androidUpdInit) androidUpdInit();
  renderWhatsNew();
  $("#loader").hidden = true;
  $("#app").hidden = false;
  showPage("mem");
}

// ---------- navigace ----------
function showPage(p) {
  // rozpracované nastavení rádia se při odchodu ze stránky uloží do obrazu
  if (state.page === "radio" && p !== "radio") flushSettings();
  state.page = p;
  $$(".page").forEach((el) => { el.hidden = el.id !== "page-" + p; });
  // knihovna bloků se otevírá z Dočasného seznamu (jako na desktopu)
  // O programu je záložka Nastavení (nastavení programu jsou v menu dole)
  const navP = p === "blocks" ? "scr" : p === "models" ? "mem" : p === "about" ? "settings" : p;
  $$("button.nav").forEach((b) => b.classList.toggle("active", b.dataset.page === navP));
  $$(".set-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === p));
  // obraz + čtení/zápis rádia jen v Pamětech a Rádiu (do rádia se zapisuje
  // i samotné nastavení); v Dočasném seznamu a Nastavení skryté
  $("#top").classList.toggle("no-actions", !["mem", "models", "radio"].includes(p));
  if (p === "blocks") ensureBlocks();
  if (p === "models") ensureModels();
  if (p === "radio") renderSettings();
  if (p === "scr") renderScratch();
  if (p === "settings") renderSettingsPage();
  closeCtx();
  if (p !== "blocks" || isMob()) $("#page-blocks").classList.remove("detail");
  renderTitle();
  mobSel();
  refreshPanel();
}
function renderTitle() {
  const key = { mem: "nav.channels", radio: "nav.radio_cfg", blocks: "blk.title", models: "web.new_nav",
    settings: "nav.settings", scr: isMob() ? "nav.temp" : "temp.title" }[state.page] || "nav.settings";
  $("#title").textContent = T(key);
  $("#save-btn").disabled = !state.info;
  $("#write-btn").disabled = !state.info;
  mobTitle();
  renderHist();
}

// ---------- nastavení rádia ----------
function settingInput(v) {
  let el;
  if (v.kind === "str" && !v.mutable) {     // informace ovladače: jen text
    el = document.createElement("span");
    el.className = "rcfg-ro";
    el.textContent = v.value;
    return el;
  }
  if (v.kind === "bool") {
    el = document.createElement("input");
    el.type = "checkbox";
    el.checked = !!v.value;
  } else if (v.kind === "list") {
    el = document.createElement("select");
    v.options.forEach((o) => el.add(new Option(o, o)));
    el.value = String(v.value);
  } else {
    el = document.createElement("input");
    el.autocomplete = "off";
    if (v.kind === "int" || v.kind === "float") {
      el.type = "number";
      if (v.min != null) el.min = v.min;
      if (v.max != null) el.max = v.max;
      el.step = v.kind === "int" ? String(v.step || 1) : "any";
    } else {
      el.type = "text";
      if (v.maxlen) el.maxLength = v.maxlen;
    }
    el.value = v.value;
  }
  el.disabled = !v.mutable;
  el.dataset.id = v.id;
  el.dataset.kind = v.kind;
  return el;
}
// barva podsvícení: tři složky (jas R/G/B) jako jedna barva s paletou
function rgbHex(vals) {
  const lo = vals[0].min, hi = vals[0].max;
  return "#" + vals.map((v) => Math.round((Math.min(Math.max(v.value, lo), hi) - lo) / (hi - lo) * 255)
    .toString(16).padStart(2, "0")).join("");
}
function rgbVals(hex, it) {
  const lo = it.values[0].min, hi = it.values[0].max;
  return [0, 1, 2].map((i) => lo + Math.round(parseInt(hex.substr(1 + i * 2, 2), 16) / 255 * (hi - lo)));
}
function rgbItem(it) {
  const row = document.createElement("div");
  row.className = "rcfg-item rcfg-rgb";
  const sp = document.createElement("span");
  sp.textContent = it.label;
  const box = document.createElement("div");
  box.className = "rcfg-vals rgb-box";
  const prev = document.createElement("span");
  prev.className = "rgb-preview";
  const nums = document.createElement("span");
  nums.className = "faint rgb-nums";
  const sw = document.createElement("div");
  sw.className = "rgb-swatches";
  const pick = document.createElement("input");
  pick.type = "color";
  pick.title = it.custom;
  const show = () => {
    const hex = rgbHex(it.values);
    prev.style.background = hex;
    pick.value = hex;
    nums.textContent = it.values.map((v) => v.value).join(" / ");
    // vybraný vzorek podle skutečných hodnot (stupnice rádia může být hrubší)
    const cur = it.values.map((v) => v.value).join(",");
    sw.querySelectorAll("button").forEach((b) => b.classList.toggle("on", rgbVals(b.dataset.hex, it).join(",") === cur));
  };
  const apply = (hex) => {
    const nv = rgbVals(hex, it);
    for (let i = 0; i < 3; i++) {
      const v = nv[i];
      const res = call("set_setting", it.values[i].id, JSON.stringify(v));
      if (!res.ok) { toast(T("rcfg.invalid", { err: res.error || "?" }), true); return; }
      it.values[i].value = v;
    }
    setRcfgPending(true);
    show();
  };
  for (const p of it.palette) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "rgb-sw";
    b.dataset.hex = p.hex;
    b.title = p.label;
    b.style.background = p.hex;
    b.addEventListener("click", () => apply(p.hex));
    sw.appendChild(b);
  }
  pick.addEventListener("input", (e) => apply(e.target.value));
  const custom = document.createElement("label");
  custom.className = "rgb-custom";
  custom.append(pick, document.createTextNode(" " + it.custom));
  box.append(prev, sw, custom, nums);
  row.append(sp, box);
  show();
  return row;
}
function settingsGroup(g, sub) {
  const card = document.createElement(sub ? "div" : "section");
  if (!sub) card.className = "rcfg-card" + (state.rcfgOpen.has(g.label) ? " open" : "");
  const h = document.createElement(sub ? "h4" : "h3");
  h.textContent = g.label;
  card.appendChild(h);
  if (g.items.length) {
    const grid = document.createElement("div");
    grid.className = "rcfg-grid";
    for (const it of g.items) {
      if (it.kind === "rgb") { grid.appendChild(rgbItem(it)); continue; }
      if (it.kind === "link") {             // odkaz ovladače (stránka firmwaru)
        const row = document.createElement("div");
        row.className = "rcfg-item";
        const sp = document.createElement("span");
        sp.textContent = it.label;
        const a = document.createElement("a");
        a.href = it.url; a.target = "_blank"; a.rel = "noopener";
        a.textContent = it.url.replace(/^https:\/\//, "");
        a.className = "rcfg-ro";
        row.append(sp, a);
        grid.appendChild(row);
        continue;
      }
      if (it.kind === "heading") {
        const hd = document.createElement("h5");
        hd.className = "rcfg-head";
        hd.textContent = it.label;
        grid.appendChild(hd);
        continue;
      }
      const row = document.createElement("label");
      row.className = "rcfg-item";
      const sp = document.createElement("span");
      sp.textContent = it.label;
      const vals = document.createElement("div");
      vals.className = "rcfg-vals";
      it.values.forEach((v) => vals.appendChild(settingInput(v)));
      row.append(sp, vals);
      grid.appendChild(row);
    }
    card.appendChild(grid);
  }
  g.groups.forEach((sg) => card.appendChild(settingsGroup(sg, true)));
  return card;
}
function renderSettings() {
  const msg = $("#rcfg-msg"), body = $("#rcfg-body");
  setRcfgPending(false);
  body.hidden = true;
  msg.hidden = false;
  if (!state.info) { msg.textContent = T("rcfg.need_image"); return; }
  const res = call("settings", state.lang);
  if (!res.ok) {
    msg.textContent = res.code === "unsupported" ? T("rcfg.unsupported")
      : res.code === "need_image" ? T("rcfg.need_image") : T("rcfg.read_err", { err: res.error || "?" });
    return;
  }
  msg.textContent = "";
  msg.hidden = true;
  const box = $("#rcfg-groups");
  box.innerHTML = "";
  if (res.groups.length < 3) res.groups.forEach((g) => state.rcfgOpen.add(g.label));   // málo skupin = rozbalené
  else if (!isMob() && !state.rcfgInit) state.rcfgOpen.add(res.groups[0].label);       // na počítači první
  state.rcfgInit = true;
  res.groups.forEach((g) => box.appendChild(settingsGroup(g, false)));
  body.hidden = false;
}
function onSettingChange(e) {
  const el = e.target;
  if (!el.dataset || el.dataset.id === undefined) return;
  const k = el.dataset.kind;
  let v = el.type === "checkbox" ? el.checked : el.value;
  if (k === "int") v = parseInt(v, 10);
  else if (k === "float") v = parseFloat(v);
  const res = call("set_setting", parseInt(el.dataset.id, 10), JSON.stringify(v));
  if (!res.ok) {
    toast(T("rcfg.invalid", { err: res.error || "?" }), true);
    if (res.value !== undefined && res.value !== null) {
      if (el.type === "checkbox") el.checked = !!res.value; else el.value = res.value;
    }
    return;
  }
  setRcfgPending(true);
}
function setRcfgPending(on) {
  state.rcfgPending = on;
  $("#rcfg-save").textContent = T("rcfg.save") + (on ? " •" : "");
  $(".rcfg-actions").classList.toggle("pending", on);
}
function applySettings(quiet) {
  const res = call("apply_settings");
  if (!res.ok) { toast(T("rcfg.save_err", { err: res.error || "?" }), true); return false; }
  setRcfgPending(false);
  state.dirty = true;
  renderTitle();
  if (!quiet) toast(T("rcfg.saved"), false, true);
  return true;
}
// neuložené změny nastavení rádia → do obrazu (odchod ze stránky, zápis do
// rádia, uložení obrazu), aby se tiše neztratily; false = uložení selhalo
function flushSettings() {
  const a = document.activeElement;            // rozepsané políčko v panelu
  if (a && a.closest("#panel")) a.blur();
  if (!state.rcfgPending || !state.info) return true;
  return applySettings(true);
}

// ---------- obraz ----------
function setInfo(res, msg) {
  if (!res.ok) { toast(T("web.error", { err: res.error || "?" }), true); return false; }
  state.info = res;
  state.dirty = false;
  state.group = "";
  grids.mem.sel = new Set();
  grids.mem.anchor = null;
  state.scrFeatures = null;       // volby editoru dočasného seznamu podle obrazu
  setRcfgPending(false);          // nastavení se vztahovalo k předchozímu obrazu
  $("#mem-empty").hidden = true;
  $("#mem-main").hidden = false;
  renderTable();
  showPage("mem");
  if (msg) toast(msg);
  return true;
}
async function openFile(file) {
  if (!file) return;
  if (!(await confirmLeave())) return;
  const data = new Uint8Array(await file.arrayBuffer());
  let res;
  try { res = call("open_image", file.name, data); } catch (e) { res = { ok: false, error: String(e) }; }
  $("#hide-empty").checked = true;
  if (setInfo(res)) {
    const used = usedCount();
    toast(T("act.loaded", { radio: `${res.features.vendor} ${res.features.model}`, n: used, file: file.name }));
  }
}
function saveImage() {
  if (!state.info) { toast(T("save.nothing"), true); return; }
  if (!flushSettings()) return;
  let bytes;
  try {
    const proxy = state.kw.save_image();
    bytes = proxy.toJs();
    proxy.destroy();
  } catch (e) { toast(T("save.error", { err: String(e) }), true); return; }
  const lower = state.info.name.toLowerCase();
  const name = lower.endsWith(".img") || lower.endsWith(".csv") ? state.info.name : state.info.name + ".img";
  if (ANDROID) {
    androidSaveFile(name, bytes).then((ok) => {
      if (!ok) return;
      state.dirty = false;
      renderTitle();
      toast(T("save.ok", { file: name }));
    });
    return;
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: name.toLowerCase().endsWith(".csv") ? "text/csv" : "application/octet-stream" }));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  state.dirty = false;
  renderTitle();
  toast(T("save.ok", { file: name }));
}

// ---------- tabulka pamětí ----------
const toneOf = (c) => (c.tmode === "TSQL" ? c.ctone : c.rtone);   // tón, který kanál opravdu používá
function toneText(c) {
  if (!c.tmode) return "";
  if (c.tmode === "Tone") return `Tone ${c.rtone}`;
  if (c.tmode === "TSQL") return `TSQL ${c.ctone}`;
  if (c.tmode === "DTCS") return `DCS ${String(c.dtcs).padStart(3, "0")}`;
  return c.tmode;
}
// popisky duplexu v rozbalovacím seznamu – prázdná hodnota nesmí vypadat jako „-“
const DUP_KEYS = { "": "dup.none", "+": "dup.plus", "-": "dup.minus", tx: "dup.tx", split: "dup.split", off: "dup.off" };
function dupLabel(v) { return DUP_KEYS[v] ? T(DUP_KEYS[v]) : String(v); }
// volby editoru: split se zadává jako „TX frekvence“ (uloží se +/− posun nebo split)
const DUP_ORDER = ["", "+", "-", "tx", "off"];
const TX_PREF = "kreeket.txentry";   // naposledy zvolený způsob zadání: "tx" / "ofs"
function dupOptions(f) {
  const d = f.duplexes.length ? f.duplexes : [""];
  const have = new Set(d);
  if (d.some((x) => x === "+" || x === "-" || x === "split")) have.add("tx");
  return DUP_ORDER.filter((x) => have.has(x)).concat(d.filter((x) => !DUP_ORDER.includes(x) && x !== "split"));
}
// 145.60000 → 145.600, 145.61250 → 145.6125
function shortMHz(hz) { return (hz / 1e6).toFixed(5).replace(/(\.\d{3}\d*?)0+$/, "$1"); }
function dupText(c) {
  if (c.duplex === "split") return mhz(c.offset);
  if (c.duplex === "off") return T("dup.off");
  return c.duplex || "";
}
// rozšířené sloupce: prázdný obraz je nemá, objeví se s prvním uloženým kanálem
function syncExtraCols() {
  const f = state.info.features;
  if (!f.extra_cols.length && state.info.channels.some((c) => c.extra && c.extra.length)) {
    f.extra_cols = JSON.parse(state.kw.extra_cols());
  }
  // přepínač je vidět vždy; když sloupce nejsou, řekne proč
  const has = f.extra_cols.length > 0;
  $("#show-extra").disabled = !has;
  $("#l-show-extra").classList.toggle("off", !has);
  let why = "";
  if (!has) {
    if (state.info.name.toLowerCase().endsWith(".csv") && !currentIdent()) why = T("web.extra_none_csv");
    else if (state.info.channels.every((c) => c.empty)) why = T("web.extra_after_first");
    else why = T("web.extra_none_model");
  }
  $("#extra-why").textContent = why;
}
function renderMemCount() {
  const n = usedCount();
  $("#mem-nav-n").textContent = state.info ? String(n) : "";
}
function renderTable() {
  syncExtraCols();
  renderMemCount();
  const tb = $("#mem-table tbody");
  const q = fold($("#mem-filter").value.trim()).replace(/(\d),(\d)/g, "$1.$2");
  const hide = $("#hide-empty").checked || q.length > 0;
  const rows = [];
  const xcols = showExtra() ? state.info.features.extra_cols : [];
  const zi = zonesInfo();
  $("#mem-zones").hidden = !zi.supported;
  const head = $("#mem-table thead tr");
  head.querySelectorAll("th.x").forEach((th) => th.remove());
  for (const x of (zi.supported ? [{ label: T("zone.col") }] : []).concat(xcols)) {
    const th = document.createElement("th");
    th.className = "x";
    th.textContent = x.short || x.label;
    th.title = x.label;
    if (xFirst()) head.insertBefore(th, head.children[3 + head.querySelectorAll("th.x").length]);
    else head.appendChild(th);
  }
  renderGroups();
  for (const c of state.info.channels) {
    if (c.empty && hide) continue;
    if (!inGroup(c)) continue;
    if (q && !fold(`${c.name} ${mhz(c.freq)} ${c.comment} ${(c.zones || []).join(" ")}`).includes(q)) continue;
    rows.push(memRow(c, xcols, zi.supported));
  }
  tb.innerHTML = rows.join("");
  trimSel(grids.mem);
  renderTitle();
  renderSel(grids.mem);
}
// jeden řádek tabulky pamětí i s dalšími sloupci (zóny, volby ovladače)
function memRow(c, xcols, hasZones) {
  if (!xcols) {
    xcols = showExtra() ? state.info.features.extra_cols : [];
    hasZones = zonesInfo().supported;
  }
  let extra;
  if (isMob()) extra = mobExtra(c, xcols);
  else {
    extra = (hasZones ? `<td class="x z">${esc((c.zones || []).join(", "))}</td>` : "") + xcols.map((x) => {
      const e = (c.extra || []).find((y) => y.name === x.name);
      const v = !e ? "" : e.kind === "bool" ? (e.value ? "✓" : "") : String(e.value);
      return `<td class="x">${esc(v)}</td>`;
    }).join("");
  }
  state.memRows = true;
  const html = chanRow(c, grids.mem.sel.has(c.number), xcols.length + (hasZones ? 1 : 0), c.comment, extra);
  state.memRows = false;
  return html;
}
// zaškrtávací pole v 1. sloupci = výběr řádků (jako na desktopu)
function rowChk(selected) { return `<input type="checkbox" class="rc" tabindex="-1"${selected ? " checked" : ""}>`; }
function chanRow(c, selected, nx, note, extra) {
  if (isMob()) return mobChan(c, selected, note, extra);
  const sc = (selected ? " sel" : "") + (isChanged(c) ? " chg" : "");
  if (c.empty) {
    return `<tr class="empty-row${sc}" data-n="${c.number}"><td class="n">${rowChk(selected)}<span class="nn">${c.number}</span></td><td colspan="${8 + nx}">—</td></tr>`;
  }
  const early = state.memRows && xFirst();
  return `<tr class="${sc.trim()}" data-n="${c.number}"><td class="n">${rowChk(selected)}<span class="nn">${c.number}</span></td><td>${esc(c.name)}</td>`
    + `<td class="freq">${mhz(c.freq)}</td>${early ? extra : ""}<td>${esc(dupText(c))}</td>`
    + `<td class="freq">${c.duplex && c.duplex !== "split" && c.duplex !== "off" ? mhz(c.offset) : ""}</td>`
    + `<td>${esc(c.mode)}</td><td>${esc(toneText(c))}</td><td>${esc(c.power)}</td>`
    + `<td class="note">${esc(note)}</td>${early ? "" : extra || ""}</tr>`;
}

// ---------- zóny ----------
function zonesInfo() {
  return state.info && state.kw ? JSON.parse(state.kw.zones_info()) : { supported: false, zones: [] };
}
function zoneRow(text, value, on) {
  const lab = document.createElement("label"), cb = document.createElement("input");
  cb.type = "checkbox"; cb.value = value; cb.checked = on;
  const sp = document.createElement("span");
  sp.textContent = text;
  lab.append(cb, sp);
  return lab;
}
function openZones() {
  const zi = zonesInfo();
  $("#zone-info").textContent = T("zone.info", { n: zi.max, len: zi.len });
  $("#zone-name").maxLength = zi.len;
  $("#zone-name").value = "";
  $("#zone-members").replaceChildren(...state.info.channels.filter((c) => !c.empty)
    .map((c) => zoneRow(`${c.number}  ${c.name}  ${mhz(c.freq)}`, String(c.number), false)));
  renderZones(zi.zones, 0);
  $("#zones-dlg").showModal();
}
function renderZones(zones, idx) {
  const l = $("#zone-list");
  state.zones = zones;
  l.replaceChildren(...zones.map((z, i) => new Option(`${z[0]}  (${z[1].length})`, String(i))));
  l.selectedIndex = Math.min(Math.max(idx, 0), zones.length - 1);
  renderZoneMembers();
}
function curZone() { return (state.zones || [])[$("#zone-list").selectedIndex]; }
function renderZoneMembers() {
  const z = curZone(), have = new Set(z ? z[1] : []);
  $("#zone-err").textContent = "";
  $("#zone-ren").disabled = $("#zone-del").disabled = !z;
  $("#zone-members-lbl").textContent = z ? T("zone.members", { name: z[0] }) : T("zone.none");
  $$("#zone-members input").forEach((cb) => { cb.disabled = !z; cb.checked = have.has(parseInt(cb.value, 10)); });
}
function zoneOp(op, name, arg, idx) {
  const res = call("zone_op", op, name, JSON.stringify(arg === undefined ? null : arg));
  if (!res.ok) { $("#zone-err").textContent = res.error; return; }
  state.dirty = true;
  if (op === "add" || op === "rename") $("#zone-name").value = "";
  renderZones(res.zones, idx === undefined ? res.zones.length - 1 : idx);
}
function closeZones() {
  state.info.channels = call("zones_info", true).channels;
  renderTable();
}

function showExtra() {
  return !!(state.info && state.info.features.extra_cols.length && $("#show-extra").checked);
}

// ---------- výběr řádků a kontextové menu (jako na desktopu) ----------
function visibleNums(g) { return $$(`${g.table} tbody tr`).map((tr) => parseInt(tr.dataset.n, 10)); }
function renderSel(g) {
  let shown = 0, on = 0;
  $$(`${g.table} tbody tr`).forEach((tr) => {
    const s = g.sel.has(parseInt(tr.dataset.n, 10));
    tr.classList.toggle("sel", s);
    const cb = tr.querySelector("input.rc");
    if (cb) cb.checked = s;
    shown++; if (s) on++;
  });
  const all = $(`${g.table} thead input.chk-all`);
  if (all) { all.checked = shown > 0 && on === shown; all.indeterminate = on > 0 && on < shown; }
  const n = g.sel.size;
  $(g.info).textContent = n ? T("ed.selected", { n }) : T("web.hint_rows");
  if (g === grids.scr) renderScrInsert();
  else refreshPanel();
  mobSel();
}
function selectRow(g, num, e) {
  if (e && e.shiftKey && g.anchor != null) {
    const vis = visibleNums(g);
    const a = vis.indexOf(g.anchor), b = vis.indexOf(num);
    if (a >= 0 && b >= 0) {
      if (!(e.ctrlKey || e.metaKey)) g.sel.clear();
      vis.slice(Math.min(a, b), Math.max(a, b) + 1).forEach((x) => g.sel.add(x));
    }
  } else if (e && (e.ctrlKey || e.metaKey)) {
    if (g.sel.has(num)) g.sel.delete(num); else g.sel.add(num);
    g.anchor = num;
  } else {
    g.sel = new Set([num]);
    g.anchor = num;
  }
  renderSel(g);
}
// řádky skryté filtrem nesmí zůstat vybrané (akce by je změnila neviditelně)
function trimSel(g) {
  const vis = new Set(visibleNums(g));
  for (const n of [...g.sel]) if (!vis.has(n)) g.sel.delete(n);
  if (g.anchor != null && !vis.has(g.anchor)) g.anchor = null;
}
function scrollToSel(g) {
  const first = $(`${g.table} tbody tr.sel`);
  if (first) first.scrollIntoView({ block: "nearest" });
}
async function memOp(op, delta) {
  const g = grids.mem;
  if (!g.sel.size) { toast(T("ed.need_sel"), true); return; }
  if (op === "delete_shift" && flagOn("kreeket.warn_delshift")) {
    const r = await ask(T("del.shift_title"), T("del.shift_confirm", { n: g.sel.size }), [
      { id: null, label: T("edit.cancel") },
      { id: "yes", label: T("del.shift_yes"), cls: "danger" },
    ], { check: T("common.dont_warn") });
    if (r !== "yes") return;
    if (ask.checked) localStorage.setItem("kreeket.warn_delshift", "0");
  }
  const nums = [...g.sel].sort((a, b) => a - b);
  const res = call("mem_op", op, JSON.stringify(nums), delta || 0);
  if (!res.ok) { toast(T("web.error", { err: res.error || "?" }), true); return; }
  state.info.channels = res.channels;
  g.sel = new Set(res.sel);
  g.anchor = res.sel.length ? res.sel[0] : null;
  state.dirty = true;
  renderTable();
  scrollToSel(g);
  if (op === "delete_shift" || op === "erase") toast(T("hist.removed") + ": " + numsText(nums), false, true);
}
function closeCtx() { const m = $("#ctx-menu"); if (m) m.hidden = true; $("#ctx-scrim").hidden = true; }
function ctxItems(g, clicked) {
  if (g === grids.scr) {
    return [
      ["ed.edit", () => openEditor(Math.min(...g.sel), "scr")],
      null,
      ["↑ ed.move_up", () => scrOp("move", -1)],
      ["↓ ed.move_down", () => scrOp("move", 1)],
      ["ed.delete", () => scrOp("delete")],
      null,
      ["ed.clear_sel", () => { g.sel.clear(); renderSel(g); }],
    ];
  }
  const n = scrTransfer().length;
  const nUsed = usedSel().length;
  return [
    ["ed.edit", () => openEditor(Math.min(...g.sel))],
    ...(nUsed > 1 ? [[T("bulk.menu", { n: nUsed }), openBulk, true]] : []),
    null,
    ["↑ ed.move_up", () => memOp("move", -1)],
    ["↓ ed.move_down", () => memOp("move", 1)],
    ["ed.insert", () => memOp("insert")],
    ["ed.delete_shift", () => memOp("delete_shift")],
    ["ed.erase", () => memOp("erase")],
    null,
    n ? [T("ctx.insert_here", { n }), () => insertFlow("scratch:" + JSON.stringify(scrTransferNums()), clicked), true]
      : [T("ctx.insert_here_empty"), null, true],
    ["web.to_scratch", () => addToScratch("mem")],
    null,
    ["ed.clear_sel", () => { g.sel.clear(); renderSel(g); }],
  ];
}
function openCtx(g, x, y, clicked) { showMenu(ctxItems(g, clicked), x, y); }
function showMenu(items, x, y) {
  const menu = $("#ctx-menu");
  menu.innerHTML = "";
  for (const it of items) {
    if (!it) { menu.appendChild(document.createElement("hr")); continue; }
    const [key, fn, literal] = it;
    const m = literal ? null : key.match(/^(\S) (.*)$/);
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = literal ? key : m ? `${m[1]}  ${T(m[2])}` : T(key);
    if (fn) b.addEventListener("click", () => { closeCtx(); fn(); });
    else b.disabled = true;
    menu.appendChild(b);
  }
  menu.hidden = false;
  $("#ctx-scrim").hidden = false;
  menu.scrollTop = 0;
  const r = menu.getBoundingClientRect();
  menu.style.left = Math.max(4, Math.min(x, window.innerWidth - r.width - 4)) + "px";
  menu.style.top = Math.max(4, Math.min(y, window.innerHeight - r.height - 4)) + "px";
  const first = menu.querySelector("button:not([disabled])");
  if (first && !isMob()) first.focus();
}

// ---------- obecný dialog s volbou (náhrada QMessageBox) ----------
// neuložené změny před zavřením obrazu: Uložit / Zahodit / Zrušit (jako desktop)
// – dřív tu byl confirm(), jehož OK změny naopak zahodilo
async function confirmLeave() {
  if (!state.dirty || !state.info) return true;
  const r = await ask(T("close.title"), T("close.text"), [
    { id: null, label: T("edit.cancel") },
    { id: "discard", label: T("close.discard"), cls: "danger" },
    { id: "save", label: T("close.save"), cls: "primary" },
  ]);
  if (r === "save") { saveImage(); return !state.dirty; }
  return r === "discard";
}
function ask(title, text, buttons, opts) {
  // buttons: [{id, label, cls}] – vrací id zvoleného, null = zrušeno (Esc);
  // opts.check = popisek zaškrtávátka (stav pak v ask.checked)
  opts = opts || {};
  return new Promise((resolve) => {
    const dlg = $("#ask-dlg");
    $("#ask-title").textContent = title;
    $("#ask-text").textContent = text;
    $("#ask-chk-row").hidden = !opts.check;
    $("#ask-chk").checked = false;
    $("#ask-chk-lbl").textContent = opts.check || "";
    ask.checked = false;
    dlg.addEventListener("close", () => { ask.checked = !!opts.check && $("#ask-chk").checked; }, { once: true });
    const box = $("#ask-btns");
    box.innerHTML = "";
    let result = null;
    for (const b of buttons) {
      const el = document.createElement("button");
      el.type = "button";
      el.textContent = b.label;
      if (b.cls) el.className = b.cls;
      el.dataset.id = b.id;
      el.addEventListener("click", () => { result = b.id; dlg.close(); });
      box.appendChild(el);
    }
    dlg.addEventListener("close", () => resolve(result), { once: true });
    dlg.showModal();
    const def = box.querySelector("button.primary") || box.querySelector("button");
    if (def) def.focus();
  });
}

// ---------- úprava kanálu ----------
function fillSelect(sel, values, labels) {
  sel.innerHTML = "";
  values.forEach((v, i) => sel.add(new Option(labels ? labels[i] : (v === "" ? "—" : String(v)), String(v))));
}
// nastaví hodnotu; když ji model nezná (např. výkon z bloku), přidá ji
function setSel(sel, value, label) {
  const v = String(value ?? "");
  if (![...sel.options].some((o) => o.value === v)) sel.add(new Option(label ? label(v) : (v === "" ? "—" : v), v));
  sel.value = v;
}
function scrFeatures() {
  if (!state.scrFeatures) state.scrFeatures = call("scratch_features");
  return state.scrFeatures;
}
function openEditor(number, target) {
  if (target !== "scr" && panelOn()) {         // na širokém okně se upravuje v panelu
    if (!grids.mem.sel.has(number)) selectRow(grids.mem, number);
    const f = $$("#panel input, #panel select").find((x) => x.offsetParent && !x.disabled);
    if (f) { f.focus(); if (f.select) f.select(); }
    return;
  }
  $("#edit-dlg").appendChild($("#edit-form"));
  if (!fillEditor(number, target)) return;
  $("#edit-dlg").showModal();
  if (isMob()) { document.activeElement.blur(); $("#edit-dlg").scrollTop = 0; }   // klávesnice až po klepnutí do pole
  else $("#f-name").focus();
}
function fillEditor(number, target) {
  const isScr = target === "scr";
  const f = isScr ? scrFeatures() : state.info.features;
  const c = isScr ? state.scr.find((x) => x.number === number) : state.info.channels.find((x) => x.number === number);
  if (!c) return false;
  state.editTarget = isScr ? "scr" : "mem";
  state.editing = number;
  $("#edit-title").textContent = T("edit.title", { n: number });
  $("#f-name").value = c.empty ? "" : c.name;
  if (isScr) $("#f-name").removeAttribute("maxlength"); else $("#f-name").maxLength = f.name_len;
  $("#f-freq").value = c.empty ? "" : mhz(c.freq);
  const dups = dupOptions(f);
  fillSelect($("#f-duplex"), dups, dups.map(dupLabel));
  let dup = c.empty ? "" : (c.duplex || ""), field = c.offset ? mhz(c.offset) : "";
  if (dup === "split") dup = "tx";
  else if ((dup === "+" || dup === "-") && c.offset && c.freq && localStorage.getItem(TX_PREF) === "tx") {
    field = mhz(c.freq + (dup === "+" ? c.offset : -c.offset));
    dup = "tx";
  }
  setSel($("#f-duplex"), dup, dupLabel);
  $("#f-offset").value = field;
  state.dupPrev = dup;
  fillSelect($("#f-mode"), f.modes);
  setSel($("#f-mode"), c.empty || !c.mode ? (f.modes.includes("FM") ? "FM" : f.modes[0]) : c.mode);
  fillSelect($("#f-tmode"), f.tmodes.includes("") ? f.tmodes : [""].concat(f.tmodes));
  setSel($("#f-tmode"), c.tmode || "");
  fillSelect($("#f-rtone"), f.tones);
  fillSelect($("#f-ctone"), f.tones);
  setSel($("#f-rtone"), String(c.empty || !c.rtone ? 88.5 : c.rtone));
  setSel($("#f-ctone"), String(c.empty || !c.ctone ? 88.5 : c.ctone));
  fillSelect($("#f-dtcs"), f.dtcs_codes, f.dtcs_codes.map((d) => String(d).padStart(3, "0")));
  setSel($("#f-dtcs"), String(c.empty || !c.dtcs ? 23 : c.dtcs));
  fillSelect($("#f-power"), isScr ? [""].concat(f.powers) : f.powers);
  $("#l-power").hidden = !f.powers.length;
  if (f.powers.length) setSel($("#f-power"), isScr ? (c.power || "") : (c.power || f.powers[0]));
  $("#l-comment").hidden = !(f.has_comment || isScr);
  $("#f-comment").value = c.comment || "";
  $("#f-clear").hidden = c.empty || isScr;
  renderExtraFields(c);
  const zi = isScr ? { zones: [] } : zonesInfo();
  $("#f-zones-box").hidden = !zi.zones.length;
  $("#f-zones").replaceChildren(...zi.zones.map((z) => zoneRow(z[0], z[0], (c.zones || []).includes(z[0]))));
  $("#edit-err").textContent = "";
  updateEditorVisibility();
  return true;
}
function updateEditorVisibility() {
  const dup = $("#f-duplex").value, tm = $("#f-tmode").value;
  $("#l-offset").hidden = !(dup === "+" || dup === "-" || dup === "tx" || dup === "split");
  $("#l-offset").querySelector("span").textContent = dup === "tx" || dup === "split" ? T("edit.txfreq") : T("edit.offset");
  updateDupHint();
  $("#l-rtone").hidden = !(tm === "Tone" || tm === "Cross");
  $("#l-ctone").hidden = !(tm === "TSQL" || tm === "Cross");
  $("#l-dtcs").hidden = !(tm === "DTCS" || tm === "Cross");
}
// pod posunem ukáže výslednou TX frekvenci, pod TX frekvencí výsledný posun
function updateDupHint() {
  const dup = $("#f-duplex").value, h = $("#f-dup-hint");
  const rx = parseMHz($("#f-freq").value), v = parseMHz($("#f-offset").value);
  let s = "";
  if (rx && v) {
    if (dup === "+" || dup === "-") s = T("dup.hint_tx", { f: shortMHz(rx + (dup === "+" ? v : -v)) });
    else if (dup === "tx") {
      const d = v - rx;
      s = d ? T("dup.hint_off", { o: (d > 0 ? "+" : "−") + shortMHz(Math.abs(d)) }) : T("dup.none");
    }
  }
  h.textContent = s;
  h.hidden = !s;
}
// přepnutí posun ↔ TX frekvence přepočítá hodnotu v políčku
function onDupChange() {
  const now = $("#f-duplex").value, prev = state.dupPrev;
  const rx = parseMHz($("#f-freq").value), v = parseMHz($("#f-offset").value);
  const pm = (x) => x === "+" || x === "-";
  if (rx && v) {
    if (pm(prev) && now === "tx") $("#f-offset").value = mhz(rx + (prev === "+" ? v : -v));
    else if (prev === "tx" && pm(now)) $("#f-offset").value = v === rx ? "" : mhz(Math.abs(v - rx));
  }
  state.dupPrev = now;
  updateEditorVisibility();
}
// hodnoty z formuláře; null = chybí nebo je špatně kmitočet
function editorSpec() {
  const freq = parseMHz($("#f-freq").value);
  if (!freq) return null;
  const dup = $("#f-duplex").value;
  let offset = 0;
  if (dup === "+" || dup === "-" || dup === "split" || dup === "tx") {
    offset = parseMHz($("#f-offset").value);
    if (!offset) return null;
  }
  return {
    number: state.editing, name: $("#f-name").value, freq, duplex: dup, offset,
    mode: $("#f-mode").value, tmode: $("#f-tmode").value,
    rtone: parseFloat($("#f-rtone").value), ctone: parseFloat($("#f-ctone").value),
    dtcs: parseInt($("#f-dtcs").value, 10), power: $("#f-power").value || "",
    comment: $("#f-comment").value,
    extra: collectExtra(),
    zones: $("#f-zones-box").hidden ? null : $$("#f-zones input:checked").map((x) => x.value),
    valid_duplexes: (state.editTarget === "scr" ? scrFeatures() : state.info.features).duplexes,
  };
}
function rememberTx(dup) {
  if (dup === "tx") localStorage.setItem(TX_PREF, "tx");
  else if (dup === "+" || dup === "-") localStorage.setItem(TX_PREF, "ofs");
}
function saveEditor(ev) {
  ev.preventDefault();
  if (inPanel()) { panelCommit(); return; }
  const spec = editorSpec();
  if (!spec) { $("#edit-err").textContent = T("ed.bad_freq"); return; }
  rememberTx(spec.duplex);
  let res;
  if (state.editTarget === "scr") {
    try { res = call("scratch_set", state.editing, JSON.stringify(spec)); } catch (e) { res = { ok: false, error: String(e) }; }
    if (!res.ok) { $("#edit-err").textContent = res.error || "?"; return; }
    setScratch(res.items);
    $("#edit-dlg").close();
    toast(T("ed.saved", { n: state.editing }));
    return;
  }
  try { res = call("set_channel", state.editing, JSON.stringify(spec)); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok) { $("#edit-err").textContent = res.error || "?"; return; }
  replaceChannel(res.channel);
  $("#edit-dlg").close();
  toast(T("ed.saved", { n: state.editing }), false, true);
}
// rozšířené volby kanálu (per-kanálové nastavení ovladače)
function renderExtraFields(c) {
  const box = $("#f-extra");
  box.innerHTML = "";
  const items = c.empty ? [] : (c.extra || []);
  // v panelu radši řekne, proč tu volby nejsou
  const why = !items.length && inPanel();
  $("#f-extra-box").hidden = !items.length && !why;
  if (why) {
    const p = document.createElement("p");
    p.className = "faint";
    p.textContent = T(c.empty && !state.info.name.toLowerCase().endsWith(".csv") ? "panel.extra_later" : "panel.extra_none");
    box.appendChild(p);
  }
  const cols = items.length && state.info ? state.info.features.extra_cols : [];
  items.forEach((e, i) => {
    const lab = document.createElement("label");
    const sp = document.createElement("span");
    const meta = cols.find((x) => x.name === e.name);
    sp.textContent = meta ? meta.label : e.label;
    lab.appendChild(sp);
    let inp;
    if (e.kind === "list") {
      inp = document.createElement("select");
      e.choices.forEach((o) => inp.add(new Option(o, o)));
      inp.value = String(e.value);
    } else if (e.kind === "bool") {
      inp = document.createElement("select");
      inp.add(new Option(T("common.no"), "0"));
      inp.add(new Option(T("common.yes"), "1"));
      inp.value = e.value ? "1" : "0";
    } else {
      inp = document.createElement("input");
      inp.autocomplete = "off";
      if (e.kind === "int" || e.kind === "float") {
        inp.type = "number";
        if (e.min != null) inp.min = e.min;
        if (e.max != null) inp.max = e.max;
        inp.step = e.kind === "int" ? "1" : "any";
      }
      inp.value = e.value;
    }
    inp.dataset.i = i;
    lab.appendChild(inp);
    box.appendChild(lab);
  });
  state.editExtra = items;
}
function collectExtra() {
  return (state.editExtra || []).map((e, i) => {
    const v = $(`#f-extra [data-i="${i}"]`).value;
    let value = v;
    if (e.kind === "bool") value = v === "1";
    else if (e.kind === "int") value = parseInt(v, 10);
    else if (e.kind === "float") value = parseFloat(v);
    return Object.assign({}, e, { value });
  });
}
function clearChannel() {
  const res = call("delete_channel", state.editing);
  if (!res.ok) { $("#edit-err").textContent = res.error || "?"; return; }
  replaceChannel(res.channel);
  $("#edit-dlg").close();
  toast(T("hist.removed") + ": " + state.editing, false, true);
}
function replaceChannel(ch) {
  const i = state.info.channels.findIndex((x) => x.number === ch.number);
  if (i >= 0) state.info.channels[i] = ch;
  state.dirty = true;
  renderTable();
}

// ---------- Upravit vybrané… (hromadná úprava pamětí) ----------
function usedSel() {
  if (!state.info) return [];
  const sel = grids.mem.sel;
  return state.info.channels.filter((c) => sel.has(c.number) && !c.empty);
}
function openBulk() {
  const chans = usedSel();
  if (!chans.length) { toast(T("ed.need_sel"), true); return; }
  if (panelOn()) { openEditor(chans[0].number); return; }
  bulkFields(chans, $("#bulk-rows"));
  $("#bulk-title").textContent = T("bulk.title", { n: chans.length });
  $("#bulk-err").textContent = "";
  $("#bulk-dlg").showModal();
}
// políčka hromadné úpravy; live = panel: bez zaškrtávání, změna platí hned
// a rozdílné hodnoty vybraných kanálů se ukážou jako „různé“
function bulkFields(chans, box, live) {
  const f = state.info.features, c0 = chans[0];
  box.innerHTML = "";
  const rows = [];
  const same = (get) => chans.every((c) => String(get(c)) === String(get(c0)));
  const sel = (opts, labels, cur) => {
    const s = document.createElement("select");
    opts.forEach((o, i) => s.add(new Option(labels ? labels[i] : (o === "" ? "—" : String(o)), String(o))));
    if (cur != null && opts.map(String).includes(String(cur))) s.value = String(cur);
    return s;
  };
  const row = (label, key, ctl, meta, get) => {
    const lab = document.createElement("label");
    if (live) {
      const sp = document.createElement("span");
      sp.textContent = label;
      lab.append(sp, ctl);
      box.append(lab);
      const zone = key.startsWith("zone_"), mixed = zone || !same(get);
      if (ctl.tagName === "SELECT") {
        if (mixed || ctl.selectedIndex < 0) {
          const o = new Option(zone ? "—" : T("panel.mixed"), MIXED, true, true);
          o.disabled = o.hidden = true;
          ctl.add(o, 0);
          ctl.value = MIXED;
        }
      } else if (mixed) { ctl.value = ""; ctl.placeholder = T("panel.mixed"); }
      ctl.dataset.k = key + (meta ? ":" + meta.name : "");
      const r = { key, ctl, meta };
      rows.push(r);
      ctl.addEventListener("change", () => { if (ctl.value !== "" || ctl.tagName === "SELECT") bulkSend([r]); });
      return;
    }
    lab.className = "chk";
    const cb = document.createElement("input");
    cb.type = "checkbox";
    const sp = document.createElement("span");
    sp.textContent = label;
    lab.append(cb, sp);
    ctl.disabled = true;
    cb.addEventListener("change", () => { ctl.disabled = !cb.checked; });
    box.append(lab, ctl);
    rows.push({ cb, key, ctl, meta });
  };
  if (f.powers.length) row(T("blk.col.power"), "power", sel(f.powers, null, c0.power), null, (c) => c.power);
  row(T("ch.col.mode"), "mode", sel(f.modes, null, c0.mode), null, (c) => c.mode);
  const tms = f.tmodes.includes("") ? f.tmodes : [""].concat(f.tmodes);
  row(T("web.tone_mode"), "tmode", sel(tms, null, c0.tmode || ""), null, (c) => c.tmode || "");
  row(T("ch.col.ctcss"), "rtone", sel(f.tones, null, toneOf(c0) || 88.5), null, (c) => toneOf(c) || 88.5);
  if (f.tmodes.includes("DTCS")) {
    row(T("web.dtcs"), "dtcs", sel(f.dtcs_codes, f.dtcs_codes.map((d) => String(d).padStart(3, "0")), c0.dtcs || 23), null, (c) => c.dtcs || 23);
  }
  const zn = zonesInfo().zones.map((z) => z[0]);
  if (zn.length) {
    row(T("zone.bulk_add"), "zone_add", sel(zn));
    row(T("zone.bulk_del"), "zone_del", sel(zn));
  }
  for (const x of f.extra_cols) {
    const e = (c0.extra || []).find((y) => y.name === x.name);
    const cur = e ? e.value : null;
    let ctl;
    if (x.kind === "list") ctl = sel(x.choices, null, cur);
    else if (x.kind === "bool") ctl = sel(["0", "1"], [T("common.no"), T("common.yes")], cur ? "1" : "0");
    else {
      ctl = document.createElement("input");
      ctl.autocomplete = "off";
      if (x.kind === "int" || x.kind === "float") {
        ctl.type = "number";
        if (x.min != null) ctl.min = x.min;
        if (x.max != null) ctl.max = x.max;
      }
      ctl.value = cur == null ? "" : cur;
    }
    row(x.label, "extra", ctl, x, (c) => ((c.extra || []).find((y) => y.name === x.name) || {}).value);
  }
  if (!live) state.bulkRows = rows;
}
const MIXED = "\u0001";
function applyBulk(ev) {
  ev.preventDefault();
  bulkSend((state.bulkRows || []).filter((r) => r.cb.checked));
}
function bulkSend(rows) {
  const changes = {}, extra = {};
  for (const r of rows) {
    const v = r.ctl.value;
    if (r.key === "extra") {
      const k = r.meta.kind;
      extra[r.meta.name] = k === "bool" ? v === "1" : k === "int" ? parseInt(v, 10) : k === "float" ? parseFloat(v) : v;
    } else if (r.key === "rtone") {
      changes.rtone = changes.ctone = parseFloat(v);
    } else if (r.key === "dtcs") {
      changes.dtcs = parseInt(v, 10);
    } else changes[r.key] = v;
  }
  if (Object.keys(extra).length) changes.extra = extra;
  if (!Object.keys(changes).length) { $("#bulk-err").textContent = T("bulk.nothing"); return; }
  const nums = usedSel().map((c) => c.number);
  let res;
  try { res = call("bulk_edit", JSON.stringify(nums), JSON.stringify(changes)); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok) {
    if ($("#bulk-dlg").open) $("#bulk-err").textContent = res.error || "?";
    else toast(res.error || "?", true);
    return;
  }
  state.info.channels = res.channels;
  grids.mem.sel = new Set(res.sel);
  state.dirty = true;
  $("#bulk-dlg").close();
  renderTable();
  if (res.warnings.length) {
    toast(T("bulk.done_warn", { n: res.done, w: res.warnings.length, first: res.warnings[0] }), true);
  } else toast(T("bulk.done", { n: res.done }), false, true);
}

// ---------- dočasný seznam ----------
function setScratch(items, sel) {
  state.scr = items;
  try { localStorage.setItem("kreeket.scratch", state.kw.scratch_export()); } catch (e) { toast(T("web.storage_full"), true); }
  const g = grids.scr;
  const n = items.length;
  g.sel = new Set((sel || [...g.sel]).filter((x) => x >= 1 && x <= n));
  if (g.anchor != null && g.anchor > n) g.anchor = null;
  renderScratch();
}
function scrQuery() {
  const q = $("#scr-filter").value.trim();
  return q.length >= 3 ? fold(q).replace(/(\d),(\d)/g, "$1.$2") : "";
}
// co přenést: nic označeno = vše, jinak označené (jako desktop)
function scrTransferNums() {
  const g = grids.scr;
  if (g.sel.size) return [...g.sel].sort((a, b) => a - b);
  // nic nevybráno: celý seznam, při filtru jen to, co je vidět
  return scrQuery() ? visibleNums(g) : [];
}
function scrTransfer() {
  const nums = scrTransferNums();
  return nums.length ? state.scr.filter((c) => nums.includes(c.number)) : state.scr;
}
function renderScratch() {
  const n = state.scr.length;
  $("#scr-nav-n").textContent = n ? String(n) : "";
  const q = scrQuery();
  const shown = q ? state.scr.filter((c) => fold(`${c.name} ${mhz(c.freq)} ${mhz(c.offset)} ${c.comment} ${c.place}`).includes(q)) : state.scr;
  $("#scr-table tbody").innerHTML = shown.map((c) => chanRow(c, grids.scr.sel.has(c.number), 0, c.comment || c.place)).join("");
  trimSel(grids.scr);
  $("#scr-count").textContent = q ? T("temp.count_filtered", { shown: shown.length, n }) : T("temp.count", { n });
  $("#scr-empty").hidden = n > 0;
  $("#scr-table").hidden = n === 0;
  renderScrPositions();
  renderSel(grids.scr);
  if (state.page === "scr") renderTitle();
}
function renderScrPositions() {
  const has = !!state.info;
  $("#scr-insert-row").hidden = !has;
  $("#scr-need-main").hidden = has;
  if (!has) return;
  const sel = $("#scr-pos");
  const keep = sel.value;
  const slots = call("slot_labels");
  sel.innerHTML = "";
  for (const sl of slots) {
    let label = `${sl.n} — ${sl.empty ? T("temp.pos_empty") : (sl.name || "—")}`;
    if (sl.freq) label += `  ·  ${sl.freq} MHz`;
    sel.add(new Option(label, String(sl.n)));
  }
  sel.value = keep && slots.some((x) => String(x.n) === keep) ? keep : String(state.kw.free_slot());
}
function renderScrInsert() {
  $("#scr-insert-lbl").textContent = T("temp.insert_n", { n: scrTransfer().length });
}
function scrOp(op, delta) {
  const g = grids.scr;
  if (op !== "clear" && !g.sel.size) { toast(T("ed.need_sel"), true); return; }
  const res = call("scratch_op", op, JSON.stringify([...g.sel]), delta || 0);
  g.anchor = res.sel.length ? res.sel[0] : null;
  setScratch(res.items, res.sel);
  scrollToSel(g);
}
async function scrClear() {
  if (!state.scr.length) return;
  const r = await ask(T("temp.clear_title"), T("temp.clear_confirm", { n: state.scr.length }),
    [{ id: "no", label: T("temp.cancel") }, { id: "yes", label: T("temp.clear_yes"), cls: "danger" }]);
  if (r === "yes") scrOp("clear");
}
// kam přidat do neprázdného seznamu (konec / začátek / nahradit)
async function askWhere() {
  if (!state.scr.length) return "end";
  return ask(T("temp.add_title"), T("temp.add_q", { n: state.scr.length }), [
    { id: null, label: T("temp.cancel") },
    { id: "replace", label: T("temp.add_replace") },
    { id: "start", label: T("temp.add_start") },
    { id: "end", label: T("temp.add_end"), cls: "primary" },
  ]);
}
async function addToScratch(kind, arg) {
  if (kind === "mem") {
    const used = state.info.channels.filter((c) => grids.mem.sel.has(c.number) && !c.empty).length;
    if (!used) { toast(T("ed.need_sel"), true); return; }
  }
  const where = await askWhere();
  if (!where) return;
  let res;
  if (kind === "mem") res = call("scratch_add_memories", JSON.stringify([...grids.mem.sel]), where);
  else if (kind === "block") res = call("scratch_add_block", arg.id, where, state.lang);
  else res = arg;      // už spočítaný import
  if (!res.ok) { toast(T("web.error", { err: res.error || "?" }), true); return; }
  grids.scr.sel.clear();
  setScratch(res.items);
  if (kind === "block") toast(T("blk.added", { n: res.added, name: arg.name }));
  else toast(T("web.to_scratch_ok", { n: res.added }));
}
async function scrImport(file) {
  if (!file) return;
  const where = await askWhere();
  if (!where) return;
  const data = new Uint8Array(await file.arrayBuffer());
  let res;
  try { res = call("scratch_import", file.name, data, where); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok) {
    toast(res.code === "empty" ? T("temp.import_empty") : T("temp.import_err", { err: res.error || "?" }), true);
    return;
  }
  grids.scr.sel.clear();
  setScratch(res.items);
  toast(T("temp.import_ok", { n: res.added, file: file.name }));
}
// vložení do pamětí od pozice – při kolizi se zeptá (posunout / přepsat / nic)
async function insertFlow(source, start) {
  const chk = call("insert_check", source, start, state.lang);
  if (!chk.ok) {
    toast(T(chk.code === "need_main" ? "temp.need_main" : chk.code === "empty" ? "temp.empty" : "temp.pos_invalid"), true);
    return false;
  }
  let mode = "overwrite";
  if (chk.occupied > 0 || chk.oob) {
    const text = chk.oob ? T("temp.conflict_oob", { pos: start, count: chk.count, hi: chk.hi })
      : T("temp.conflict_msg", { pos: start, count: chk.count, n: chk.occupied });
    mode = await ask(T("temp.conflict_title"), text, [
      { id: null, label: T("temp.opt_nothing") },
      { id: "overwrite", label: T("temp.opt_overwrite"), cls: "danger" },
      { id: "shift", label: T("temp.opt_shift"), cls: "primary" },
    ]);
    if (!mode) return false;
  }
  const res = call("insert_items", source, start, mode, state.lang);
  if (!res.ok) { toast(T("act.write_error", { err: res.error || "?" }), true); return false; }
  state.info.channels = res.channels;
  state.dirty = true;
  const g = grids.mem;
  g.sel = new Set(Array.from({ length: res.written }, (_, i) => start + i));
  g.anchor = start;
  renderTable();
  renderScrPositions();
  const msg = T("temp.inserted", { n: res.written, pos: start });
  toast(res.warnings.length ? msg + " " + res.warnings.slice(0, 3).join(" · ") : msg, res.warnings.length > 0, true);
  return true;
}

// ---------- nový obraz podle modelu ----------
async function ensureModels() {
  if (!state.models) state.models = JSON.parse(state.kw.models());
  if (!state.blankable) {
    try { state.blankable = new Set(await fetch(vurl("blankable.json")).then((r) => r.json())); } catch (e) { state.blankable = new Set(); }
  }
  renderModels();
}
// výběr modelu jako desktop: značky → modely; ✓ = jde začít bez rádia
function renderModels() {
  if (!state.models) return;
  renderRecent();
  const q = fold($("#model-search").value.trim());
  const blank = state.blankable || new Set();
  const nav = $("#model-nav"), legend = $("#model-legend"), box = $("#model-list");
  $("#model-back").textContent = "← " + T("radios.back");
  if (!q && !state.modelVendor) {
    const vendors = [...new Set(state.models.map((m) => m.vendor))].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }));
    nav.hidden = true;
    legend.hidden = true;
    $("#model-count").textContent = T("radios.brand_count", { n: vendors.length });
    box.className = "grid-list brands";
    box.innerHTML = vendors.map((v) => {
      const n = state.models.filter((m) => m.vendor === v).length;
      return `<button data-vendor="${esc(v)}">${esc(v)} <span class="faint">${n}</span></button>`;
    }).join("");
    return;
  }
  const list = state.models.filter((m) => (q ? fold(m.label).includes(q) : m.vendor === state.modelVendor));
  nav.hidden = !!q;
  $("#model-vendor").textContent = state.modelVendor || "";
  legend.hidden = !list.some((m) => blank.has(m.ident));
  $("#model-count").textContent = T("radios.count", { n: list.length });
  box.className = "grid-list";
  box.innerHTML = list.slice(0, 600).map((m) => {
    const ok = blank.has(m.ident);
    const tip = ok ? T("radios.blankable_hint", { label: m.label }) : m.label;
    return `<button data-ident="${esc(m.ident)}" title="${esc(tip)}"${ok ? ' class="can-blank"' : ""}>${esc(m.label)}${ok ? " <b>✓</b>" : ""}</button>`;
  }).join("");
}
async function newImage(ident) {
  if (!(await confirmLeave())) return;
  const m = state.models.find((x) => x.ident === ident);
  let res;
  try { res = call("new_image", ident); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok && res.code === "not_blankable") { toast(`${m ? m.label : ident}: ${T("web.not_blankable")}`, true); return; }
  if (setInfo(res)) {
    localStorage.setItem("kreeket.model", ident);
    rememberModel(ident);
    $("#hide-empty").checked = false;
    renderTable();
    toast(T("act.new_for_model", { model: m ? m.label : ident, n: res.channels.length }));
  }
}

async function newCsvList() {
  if (!(await confirmLeave())) return;
  const res = call("new_list");
  if (setInfo(res)) {
    $("#hide-empty").checked = false;
    renderTable();
    toast(T("act.new_created", { file: res.name }));
  }
}

// ---------- novinky (O programu) ----------
function renderWhatsNew() {
  if (!state.kw) return;
  const w = call("whatsnew");
  const box = $("#whatsnew");
  // Android: novinky desktopu (balíčky, „Aktualizovat a restartovat“) sem nepatří – odkaz na vydání pro Android
  if (window.androidAppVer) {
    const a = window.androidAppVer();
    box.className = "";
    box.innerHTML = `<p><a href="https://github.com/michalsiman/kreeket/releases/tag/${encodeURIComponent(a.tag)}" target="_blank" rel="noopener">${esc(T("about.whatsnew", { v: a.text }))}</a></p>`;
    return;
  }
  const head = `<h3>${esc(T("about.whatsnew", { v: w.version }))}</h3>`;
  // body changelogu jsou česky (jako na desktopu) – ostatním odkaz na poznámky k vydání
  if (state.lang === "cs" || state.lang === "sk") {
    box.className = "whatsnew";
    box.innerHTML = head + `<ul>${w.bullets.map((b) => `<li>${esc(b)}</li>`).join("")}</ul>`;
  } else {
    box.className = "";
    box.innerHTML = `<p><a href="https://github.com/michalsiman/kreeket/releases" target="_blank" rel="noopener">${esc(T("about.whatsnew", { v: w.version }))}</a></p>`;
  }
}

// ---------- knihovna bloků ----------
function ensureBlocks() {
  if (!state.blocksPromise) state.blocksPromise = loadBlocksOnce().finally(() => { if (!state.blocksLoaded) state.blocksPromise = null; });
  return state.blocksPromise;
}
async function loadBlocksOnce() {
  if (state.blocksLoaded) return;
  $("#blk-status").textContent = T("blk.updating");
  try {
    const r = await fetch(vurl("blocks.zip"));
    if (!r.ok) throw new Error("HTTP " + r.status);
    const data = new Uint8Array(await r.arrayBuffer());
    state.blockMeta = call("load_blocks", data);
    state.blocksLoaded = true;
    fillBlockFilters();
    renderBlocks();
  } catch (e) {
    $("#blk-status").textContent = T("blk.update_err", { err: String(e) });
  }
}
function fillBlockFilters() {
  const c = $("#blk-country"), k = $("#blk-cat");
  const cv = c.value, kv = k.value;
  c.innerHTML = ""; k.innerHTML = "";
  c.add(new Option(T("blk.country_all"), ""));
  let names;
  try { names = new Intl.DisplayNames([state.lang], { type: "region" }); } catch (e) { names = null; }
  state.blockMeta.countries
    .map((code) => [code, names ? (names.of(code) || code) : code])
    .sort((a, b) => a[1].localeCompare(b[1], state.lang))
    .forEach(([code, name]) => c.add(new Option(name, code)));
  k.add(new Option(T("blk.cat_all"), ""));
  state.blockMeta.categories.forEach((cat) => k.add(new Option(T("blk.cat." + cat), cat)));
  c.value = cv; k.value = kv;
}
function renderBlocks() {
  const res = call("search_blocks", $("#blk-search").value.trim(), $("#blk-country").value, $("#blk-cat").value, state.lang);
  $("#blk-list").innerHTML = res.length ? res.map((b) =>
    `<div class="item${b.id === state.blockSel ? " sel" : ""}" data-id="${esc(b.id)}"><div>${esc(b.name)}</div>`
    + `<div class="meta">${esc(T("blk.cat." + b.category))} · ${b.online ? esc(T("blk.online")) : esc(T("blk.n_channels", { n: b.n }))}`
    + ` · ${esc(ctryText(b.countries))}${b.local ? " · 📄" : ""}</div></div>`).join("")
    : `<p class="faint" style="padding:10px">${esc(T("blk.none_found"))}</p>`;
  renderBlockStatus();
}
// stav knihovny jako desktop: počet bloků, kdy aktualizováno, neplatné bloky
function renderBlockStatus() {
  const m = state.blockMeta;
  if (!m) return;
  let txt = m.n ? T("blk.status", { n: m.n, date: state.blocksDate || "—" }) : T("blk.status_none");
  if (m.errors) txt += "  ·  " + T("blk.invalid_some", { n: m.errors });
  $("#blk-status").textContent = txt;
}
const ctryText = (list) => list.map((c) => (c === "all" ? T("blk.all_countries") : c)).join(", ");
// „Aktualizovat bloky“: stáhne aktuální bloky z GitHubu (API strom + raw
// soubory – obojí prohlížeči dovoleno; zip z codeload ne)
async function updateBlocks() {
  const btn = $("#blk-update");
  btn.disabled = true;
  $("#blk-status").textContent = T("blk.updating");
  try {
    const repo = "michalsiman/kreeket-blocks";
    const tree = await fetch(`https://api.github.com/repos/${repo}/git/trees/main?recursive=1`).then((r) => {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
    const paths = tree.tree.filter((t) => t.type === "blob" && /^blocks\/.*\.json$/.test(t.path)
      && !t.path.split("/").pop().startsWith("_")).map((t) => t.path);
    const files = {};
    for (let i = 0; i < paths.length; i += 8) {
      await Promise.all(paths.slice(i, i + 8).map(async (p) => {
        const r = await fetch(`https://raw.githubusercontent.com/${repo}/main/${p}`, { cache: "no-store" });
        if (r.ok) files[p] = await r.text();
      }));
    }
    const res = call("load_block_texts", JSON.stringify(files));
    if (!res.ok) throw new Error(res.error || "?");
    state.blockMeta = res;
    state.blocksDate = new Date().toISOString().slice(0, 16).replace("T", " ");
    fillBlockFilters();
    renderBlocks();
    if (state.blockSel) showBlock(state.blockSel);
    toast(T("blk.updated", { n: res.n }));
  } catch (e) {
    $("#blk-status").textContent = T("blk.update_err", { err: String((e && e.message) || e) });
  } finally {
    btn.disabled = false;
  }
}
function showBlock(id) {
  state.blockSel = id;
  $$("#blk-list .item").forEach((el) => el.classList.toggle("sel", el.dataset.id === id));
  let b;
  try { b = call("block_detail", id, state.lang); } catch (e) {
    // blok po aktualizaci knihovny už není → jen zavřít detail
    state.blockSel = null;
    $("#blk-detail").innerHTML = "";
    return;
  }
  // sloupce jako desktop: Název, RX, TX (nebo „jen RX“), Mód, Tóny, Výkon, Místo, Poznámka
  const rows = b.channels.map((ch) => `<tr><td>${esc(ch.name)}</td><td class="freq">${mhz(ch.rx)}</td>`
    + `<td class="freq">${ch.rx_only ? esc(T("blk.rx_only")) : ch.tx ? mhz(ch.tx) : ""}</td><td>${esc(ch.mode)}</td>`
    + `<td>${esc(ch.tone)}</td><td>${esc(ch.power)}</td><td>${esc(ch.place)}</td>`
    + `<td class="note">${esc(ch.note)}</td></tr>`).join("");
  let insert;
  const liveOk = b.online && b.provider === "smoce-cz-repeaters" && call("online_supported");
  if (liveOk) insert = `<div class="insert-row"><button id="blk-online" class="primary">☰ ${esc(T("blk.add"))}</button></div>`;
  else if (b.online) insert = `<div class="insert-row faint">${esc(T("web.online_desktop"))}</div>`;
  else {
    insert = `<div class="insert-row"><button id="blk-to-scr" class="primary">☰ ${esc(T("blk.add"))}</button></div>`;
    if (!state.info) insert += `<div class="insert-row"><span class="faint">${esc(T("act.need_image"))}</span></div>`;
    else {
      const f = state.info.features;
      const start = state.kw.free_slot();
      insert += `<div class="insert-row"><span>${esc(T("temp.insert_n", { n: b.channels.length }))}</span>`
        + `<input id="blk-start" type="number" min="${f.lo}" max="${f.hi}" value="${start}">`
        + `<button id="blk-insert">${esc(T("temp.insert_btn"))}</button></div>`;
    }
  }
  $("#page-blocks").classList.add("detail");
  if (isMob()) $("#page-blocks").scrollTop = 0;
  $("#blk-detail").innerHTML = `<h2>${esc(b.name)}</h2>`
    + (b.description ? `<p>${esc(b.description)}</p>` : "")
    + `<div class="faint">${esc(T("blk.cat." + b.category))} · ${esc(ctryText(b.countries))}`
    + (b.author ? ` · ${esc(T("blk.author"))}: ${esc(b.author)}` : "")
    + (b.updated ? ` · ${esc(T("blk.updated_on"))}: ${esc(b.updated)}` : "") + `</div>`
    + insert
    + (isMob() ? (b.channels.length ? `<div class="m-list">${b.channels.map((ch, i) => mobRow({ n: i + 1, name: ch.name, freq: mhz(ch.rx),
      meta: [ch.mode, ch.rx_only ? T("blk.rx_only") : ch.tx && ch.tx !== ch.rx ? "TX " + mhz(ch.tx) : "", ch.tone, ch.power], note: [ch.place, ch.note].filter(Boolean).join(" · ") }))
      .map((x) => `<div>${x}</div>`).join("")}</div>` : "")
      : b.channels.length ? `<div class="table-wrap"><table><thead><tr><th>${esc(T("blk.col.name"))}</th>`
      + `<th class="num">${esc(T("blk.col.rx"))}</th><th class="num">${esc(T("blk.col.tx"))}</th>`
      + `<th>${esc(T("blk.col.mode"))}</th><th>${esc(T("blk.col.tone"))}</th><th>${esc(T("blk.col.power"))}</th>`
      + `<th>${esc(T("blk.col.place"))}</th><th>${esc(T("blk.col.note"))}</th></tr></thead><tbody>${rows}</tbody></table></div>` : "");
  const btn = $("#blk-insert");
  if (btn) btn.addEventListener("click", async () => {
    const start = parseInt($("#blk-start").value, 10);
    if (!Number.isInteger(start)) { toast(T("temp.pos_invalid"), true); return; }
    if (await insertFlow("block:" + id, start)) showBlock(id);
  });
  const add = $("#blk-to-scr");
  if (add) add.addEventListener("click", () => addToScratch("block", { id, name: b.name }));
  const live = $("#blk-online");
  if (live) live.addEventListener("click", async () => {
    const where = await askWhere();
    if (!where) return;
    live.disabled = true;
    toast(T("blk.online_fetching", { name: b.name }));
    let res;
    try {
      res = JSON.parse(await state.kw.scratch_add_online.callPromising(id, where, state.lang));
    } catch (e) { res = { ok: false, error: (e && e.message) || String(e) }; }
    live.disabled = false;
    if (!res.ok) {
      jsLogAdd("WARNING", [`scratch_add_online: ${res.code || ""} ${res.error || ""}`]);
      toast(T("blk.online_err", { name: b.name, err: res.error || "?" }), true);
      return;
    }
    grids.scr.sel.clear();
    setScratch(res.items);
    toast(T("blk.added", { n: res.added, name: b.name }));
  });
}
async function loadBlockFile(file) {
  if (!file) return;
  const data = new Uint8Array(await file.arrayBuffer());
  const res = call("load_block_file", file.name, data);
  if (!res.ok) { await ask(T("blk.file_title"), T("blk.file_err", { err: res.error }), [{ id: "ok", label: "OK", cls: "primary" }]); return; }
  if (state.page !== "blocks") showPage("blocks");
  if (!state.blocksLoaded) await ensureBlocks();
  $("#blk-search").value = ""; $("#blk-country").value = ""; $("#blk-cat").value = "";
  state.blockSel = res.id;
  renderBlocks();
  showBlock(res.id);
  toast(T("blk.file_ok", { name: res.name }));
}

// ---------- Log / diagnostika (jako desktop) ----------
async function logReport() {
  const info = [
    ["Prohlížeč", navigator.userAgent],
    ["Jazyk", `${state.lang} (${(navigator.languages || []).join(", ")})`],
    ["Web Serial", serialSupported() ? "ano" : "ne"],
    ["Web Bluetooth", navigator.bluetooth ? "ano" : "ne"],
  ];
  if (ANDROID) info.push(...androidInfo());
  if (serialSupported() && navigator.serial && navigator.serial.getPorts) {
    try {
      const ports = await navigator.serial.getPorts();
      info.push(["Povolené porty", String(ports.length)]);
      ports.forEach((p) => {
        const i = p.getInfo ? p.getInfo() : {};
        const hex = (n) => (n === undefined ? "?" : n.toString(16).padStart(4, "0"));
        info.push(["  - port", `${hex(i.usbVendorId)}:${hex(i.usbProductId)}`]);
      });
    } catch (e) { info.push(["Povolené porty", "?"]); }
  }
  return state.kw.log_report(JSON.stringify({ build: BUILD, info, js: jsLog }));
}
async function logCopy() {
  const txt = await logReport();
  try {
    await navigator.clipboard.writeText(txt);
    toast(T("about.log_copied", { n: txt.split("\n").length }));
  } catch (e) { toast(T("web.error", { err: String(e) }), true); }
}
async function logSave() {
  const txt = await logReport();
  if (ANDROID) { androidSaveFile(`kreeket-log-${new Date().toISOString().slice(0, 10)}.txt`, new TextEncoder().encode(txt)); return; }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([txt], { type: "text/plain" }));
  a.download = `kreeket-log-${new Date().toISOString().slice(0, 10)}.txt`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
async function logToggle(show) {
  const v = $("#log-view");
  v.hidden = show === undefined ? !v.hidden : !show;
  $("#log-show").textContent = T(v.hidden ? "about.log_show" : "about.log_hide");
  if (!v.hidden) v.textContent = await logReport();
}

// ---------- Nastavení (jako desktop) ----------
function flagOn(key) { return localStorage.getItem(key) !== "0"; }
async function renderSettingsPage() {
  if (!state.models) state.models = JSON.parse(state.kw.models());
  const last = localStorage.getItem("kreeket.model");
  $("#set-model").textContent = last ? modelLabel(last) : T("web.set_none");
  $("#set-model-forget").disabled = !last;
  $("#set-confirm-rw").checked = flagOn("kreeket.confirm_rw");
  $("#set-warn-del").checked = flagOn("kreeket.warn_delshift");
  let n = 0;
  if (serialSupported() && navigator.serial && navigator.serial.getPorts) {
    try { n = (await navigator.serial.getPorts()).length; } catch (e) { n = 0; }
    $("#set-ports").textContent = n ? String(n) : T("web.set_none");
  } else if (ANDROID) {
    n = localStorage.getItem("kreeket.port") ? 1 : 0;
    $("#set-ports").textContent = n ? String(n) : T("web.set_none");
  } else $("#set-ports").textContent = T("web.serial_need");
  $("#set-ports-forget").disabled = !n;
  if (ANDROID && window.androidUpdRender) androidUpdRender();   // aktualizace aplikace
}
async function forgetPorts() {
  try {
    if (navigator.serial) for (const p of await navigator.serial.getPorts()) { if (p.forget) await p.forget(); }
  } catch (e) { /* nic */ }
  localStorage.removeItem("kreeket.port");
  toast(T("web.ports_forgot"));
  renderSettingsPage();
}

// ---------- rádio přes kabel (Web Serial) ----------
// Model se nevybírá znovu, když je známý (otevřený obraz, „Nový obraz“,
// poslední čtení), a port se pamatuje – prohlížeč se ptá jen poprvé.
const rw = { mode: null, busy: false, ident: null, forcePick: false };
function usedCount() { return state.info ? state.info.channels.filter((c) => !c.empty).length + state.hist.others : 0; }
function modelLabel(ident) {
  const m = (state.models || []).find((x) => x.ident === ident);
  return m ? m.label : ident;
}
function currentIdent() {
  if (!state.info) return null;
  const f = state.info.features;
  const m = state.models.find((x) => x.vendor === f.vendor && x.model === f.model && x.variant === f.variant);
  // univerzální seznam (CSV) ani rádia v živém režimu nejsou model pro kabel
  return m && state.kw.radio_kind(m.ident) === "clone" ? m.ident : null;
}
function knownIdent() {
  const last = localStorage.getItem("kreeket.model");
  const ok = (id) => id && state.models.some((m) => m.ident === id);
  return currentIdent() || (ok(last) ? last : null);
}
// ---------- naposledy použité modely (3) i se způsobem připojení ----------
function recentModels() {
  let r;
  const raw = localStorage.getItem("kreeket.recent");
  try { r = JSON.parse(raw || "[]"); } catch (e) { r = []; }
  // první spuštění s touto funkcí: převzít naposledy použitý model
  if (raw === null && localStorage.getItem("kreeket.model"))
    r = [{ id: localStorage.getItem("kreeket.model"), via: localStorage.getItem("kreeket.via") }];
  const ok = (id) => (state.models || []).some((m) => m.ident === id);
  return (Array.isArray(r) ? r : []).filter((x) => x && ok(x.id)).slice(0, 3);
}
function recentVia(id) {
  const x = recentModels().find((r) => r.id === id);
  return x ? x.via || null : null;
}
function rememberModel(id, via) {
  if (!id) return;
  const old = recentModels();
  const prev = old.find((r) => r.id === id);
  const item = { id, via: via || (prev && prev.via) || null };
  localStorage.setItem("kreeket.recent", JSON.stringify([item, ...old.filter((r) => r.id !== id)].slice(0, 3)));
  renderRecent();
}
// řádek tlačítek „Naposledy použité:“ (stránka Nový obraz a dialog čtení)
function renderRecent() {
  const list = recentModels();
  const html = list.length ? `<div class="recent-head">${esc(T("radios.recent").replace(/\s*:\s*$/, ""))}</div>` + list.map((r) =>
    `<button type="button" class="recent-chip" data-ident="${esc(r.id)}"><span class="rc-name">${esc(modelLabel(r.id))}</span>` +
    (r.via ? `<span class="rc-via">${r.via === "ble" ? "ᛒ Bluetooth" : "🔌 " + esc(T("web.via_cable").replace(/\s*\(.*\)\s*$/, ""))}</span>` : "") +
    "</button>").join("") : "";
  ["#model-recent", "#rw-recent"].forEach((s) => { const el = $(s); if (el) { el.innerHTML = html; el.hidden = !list.length; } });
}
function fillRwModels() {
  const q = fold($("#rw-search").value.trim());
  const sel = $("#rw-model");
  const cur = sel.value || rw.ident;
  sel.innerHTML = "";
  state.models.filter((m) => !q || fold(m.label).includes(q)).slice(0, 800)
    .forEach((m) => sel.add(new Option(m.label, m.ident)));
  if (cur) sel.value = cur;
  if (!sel.value && sel.options.length === 1) sel.selectedIndex = 0;
  // model vybraný hledáním (bez kliknutí) → nabídnout i Bluetooth, umí-li ho
  if ($("#rw-dlg").open) syncVia();
}
function showModelPicker(show) {
  $("#rw-model-box").hidden = !show;
  $("#rw-model-line").hidden = show || !rw.ident;
  if (show) {
    renderRecent();
    $("#rw-search").value = "";
    $("#rw-model").value = "";
    fillRwModels();          // předvybere rw.ident (naposledy použitý model)
    const o = $("#rw-model").selectedOptions[0];
    if (o) o.scrollIntoView({ block: "center" });
    if (!isMob()) $("#rw-search").focus();
  }
}
function rwReset() {
  $("#rw-bar-box").hidden = true;
  $("#rw-bar").style.width = "0";
  $("#rw-status").textContent = "";
  $("#rw-err").textContent = "";
}
// Čekání na Bluetooth spojení (může trvat i půl minuty): pohyblivý pruh,
// co se právě děje, uplynulé sekundy a ujištění, že je to v pořádku.
function rwWait() {
  const t0 = Date.now();
  let key = "conn.ble_connecting";
  const show = () => { $("#rw-status").textContent = `${T(key)}  ${Math.floor((Date.now() - t0) / 1000)} s`; };
  $("#rw-bar-box").classList.add("busy");
  $("#rw-wait").textContent = T("ble.st_wait");
  show();
  const timer = setInterval(show, 1000);
  return {
    phase(p) { key = { retry: "ble.st_retry", talk: "ble.st_talk" }[p] || "conn.ble_connecting"; show(); },
    stop() { clearInterval(timer); $("#rw-bar-box").classList.remove("busy"); $("#rw-wait").textContent = ""; $("#rw-status").textContent = ""; },
  };
}
async function choosePort(forcePick) {
  if (ANDROID) return androidChoosePort(forcePick);
  const info = (p) => { try { return p.getInfo(); } catch (e) { return {}; } };
  let port = null;
  if (!forcePick && navigator.serial.getPorts) {
    const ports = await navigator.serial.getPorts();
    let want = null;
    try { want = JSON.parse(localStorage.getItem("kreeket.port") || "null"); } catch (e) { want = null; }
    if (want) port = ports.find((p) => info(p).usbVendorId === want.v && info(p).usbProductId === want.p) || null;
    if (!port && ports.length === 1) port = ports[0];
  }
  if (!port) port = await navigator.serial.requestPort();   // zrušení → výjimka
  const i = info(port);
  localStorage.setItem("kreeket.port", JSON.stringify({ v: i.usbVendorId, p: i.usbProductId }));
  return port;
}
// kabel nebo Bluetooth: BLE se nabízí jen modelům, které ho umí (HAS_BLE)
function rwIdent() {
  return rw.mode === "read" && !$("#rw-model-box").hidden ? $("#rw-model").value : rw.ident;
}
function rwVia() {
  const r = document.querySelector('input[name="rw-via"]:checked');
  return r ? r.value : "cable";
}
function syncVia() {
  const id = rwIdent();
  const ble = bleSupported() && !!id && state.kw.ble_capable(id);
  const cable = serialSupported();
  $("#rw-via").hidden = !(ble && cable);
  const cb = document.querySelector('input[name="rw-via"][value="cable"]');
  const bb = document.querySelector('input[name="rw-via"][value="ble"]');
  cb.disabled = !cable;
  bb.disabled = !ble;
  if (!cable && ble) bb.checked = true;
  if (!ble) cb.checked = true;
  // způsob připojení naposledy použitý s tímto modelem (jinak celkově poslední);
  // jen při změně modelu – ruční přepnutí kabel/Bluetooth se nepřebíjí
  if (id !== rw.viaFor) {
    rw.viaFor = id;
    const pref = recentVia(id) || localStorage.getItem("kreeket.via");
    if (ble && cable) (pref === "ble" ? bb : cb).checked = true;
  }
  const via = rwVia();
  $("#rw-hint").textContent = T(via === "ble" ? "web.ble_hint" : "web.pick_port");
  $("#rw-port").textContent = T(via === "ble" ? "web.other_ble" : "web.other_port");
}
function openRw(mode, opts) {
  // přenos ještě běží (dialog zavřený třeba gestem Zpět) → jen ho znovu ukázat
  if (rw.busy) { if (!$("#rw-dlg").open) $("#rw-dlg").showModal(); return null; }
  opts = opts || {};
  if (mode === "write" && !flushSettings()) return null;
  if (!serialSupported() && !bleSupported()) { toast(T("web.serial_need"), true); return null; }
  if (mode === "write" && !state.info) { toast(T("act.need_image"), true); return null; }
  if (!state.models) state.models = JSON.parse(state.kw.models());
  // zápis rozhoduje otevřený obraz (klonovací rádio), ne seznam modelů
  const kind = mode === "write" ? state.kw.image_kind() : "clone";
  if (kind !== "clone") {
    toast(T(kind === "csv" ? "web.write_csv" : "web.live_unsupported"), true);
    return null;
  }
  // i bez kanálů (jen nastavení) – dialog vždy ukáže potvrzení přepsání
  rw.mode = mode;
  const read = mode === "read";
  rw.ident = read ? knownIdent() : currentIdent();
  $("#rw-title").textContent = T(read ? "rw.read_title" : "rw.write_title");
  $("#rw-model-name").textContent = rw.ident ? modelLabel(rw.ident) : "";
  $("#rw-change").hidden = !read;
  // rovnou číst jen model otevřeného obrazu; naposledy použitý model (třeba
  // z minula) jen předvybrat – připojené rádio může být jiné
  const sure = read && currentIdent();
  showModelPicker(read && !sure);
  const n = usedCount();
  const confirmRead = read && state.dirty && n > 0 && flagOn("kreeket.confirm_rw");
  $("#rw-text").textContent = read ? (confirmRead ? T("rw.read_confirm", { n }) : "") : (n ? T("rw.write_confirm", { n }) : T("rw.write_confirm_empty"));
  $("#rw-go").textContent = T(read ? "conn.read" : "rw.write_yes");
  $("#rw-go").className = read ? "primary" : "danger";
  renderRwChanges(!read);
  rwReset();
  rw.viaFor = undefined;
  syncVia();
  $("#rw-dlg").showModal();
  // nic se nespouští samo: výběr portu prohlížeče až po kliknutí na „Načíst“
  // v dialogu (to je i gesto, které prohlížeč pro výběr portu chce)
  if (sure) $("#rw-go").focus();
  return null;
}
async function runRw(forcePick) {
  if (rw.busy) return;
  $("#rw-err").textContent = "";
  const read = rw.mode === "read";
  let ident = null;
  if (read) {
    ident = $("#rw-model-box").hidden ? rw.ident : $("#rw-model").value;
    if (!ident) { $("#rw-err").textContent = T("conn.need_model"); return; }
    if (state.kw.radio_kind(ident) !== "clone") { $("#rw-err").textContent = T("web.live_unsupported"); return; }
  }
  const viaBle = rwVia() === "ble";
  const id = read ? ident : rw.ident;
  if (viaBle && !(id && state.kw.ble_capable(id))) { $("#rw-err").textContent = T("web.ble_model"); return; }
  if (!viaBle && !serialSupported()) { $("#rw-err").textContent = T("web.ble_model"); return; }
  localStorage.setItem("kreeket.via", viaBle ? "ble" : "cable");
  let port;
  try {
    if (viaBle) {
      if (!state.bleDevice || forcePick === true) {
        if (state.bleDevice) { try { state.bleDevice.gatt.disconnect(); } catch (e) { /* nic */ } state.bleDevice._kreeketPairs = null; }
        state.bleDevice = await bleRequestDevice(); state.blePair = 0;
      }
    } else port = await choosePort(forcePick === true);
  } catch (e) {
    // zrušený výběr portu / zařízení je v pořádku; jiná chyba se musí ukázat
    if (!(e && e.name === "NotFoundError")) $("#rw-err").textContent = T("web.port_err", { err: String((e && e.message) || e) });
    return;
  }
  rw.busy = true;
  rw.aborted = false;
  ["#rw-go", "#rw-cancel", "#rw-change", "#rw-port"].forEach((s) => { $(s).disabled = true; });
  if (ANDROID) $("#rw-cancel").disabled = false;   // přerušení přenosu
  rwReset();
  $("#rw-bar-box").hidden = false;
  if (read) { rw.ident = ident; $("#rw-model-name").textContent = modelLabel(ident); showModelPicker(false); }
  let wait = viaBle ? rwWait() : null;
  const progress = (cur, max) => {
    if (wait) {
      if (!max) return;                  // ještě netečou data
      wait.stop();
      wait = null;
    }
    $("#rw-bar").style.width = (max ? Math.min(100, (cur * 100) / max) : 0) + "%";
    $("#rw-status").textContent = T(read ? "conn.read_progress" : "rw.write_progress", { cur, max });
  };
  progress(0, 0);
  let link;
  if (viaBle) { link = new BleLink(state.bleDevice); link.pairIdx = state.blePair || 0; link.onPhase = (p) => { if (wait) wait.phase(p); }; } else link = new SerialLink(port);
  let res;
  try {
    const out = read
      ? await state.kw.read_radio.callPromising(ident, link, progress, viaBle)
      : await state.kw.write_radio.callPromising(link, progress, viaBle);
    res = JSON.parse(out);
    if (res.hist) takeHist(res.hist);
    if (viaBle && read && res.ok) state.blePair = res.ble_pair || 0;
    // po zápisu se rádio restartuje → staré BLE spojení je mrtvé, příště znovu připojit
    if (viaBle && (!res.ok || !read)) link.dropOnClose = true;
  } catch (e) {
    res = { ok: false, error: String(e) };
    link.dropOnClose = true;
  } finally {
    if (wait) { wait.stop(); wait = null; }
    try { await link.close(); } catch (e) { /* nic */ }
    rw.busy = false;
    ["#rw-go", "#rw-cancel", "#rw-change", "#rw-port"].forEach((s) => { $(s).disabled = false; });
  }
  if (!res.ok) {
    $("#rw-err").textContent = rw.aborted ? T("web.rw_aborted") : res.code === "csv" ? T("web.write_csv") : res.code === "live" ? T("web.live_unsupported")
      : res.code === "no_ble" ? T("web.ble_model")
      : /BLE_PAIRING|Insufficient Auth|insufficient auth|NotPermitted|GATT_AUTH/i.test(res.error || "") ? T("ble.pair_needed")
      : viaBle && bleNoAnswer(res.error) ? `${T("ble.no_answer")} (${res.error})`
      : !read && /read-only|jen pro čtení|nepodporovan|unsupported|upload is disabled/i.test(res.error || "") ? T("rw.write_readonly")
      : T(read ? "conn.read_err" : "rw.write_err", { err: res.error || "?" });
    return;
  }
  $("#rw-dlg").close();
  rememberModel(read ? ident : rw.ident, viaBle ? "ble" : "cable");
  if (read) {
    localStorage.setItem("kreeket.model", ident);
    $("#hide-empty").checked = true;
    setInfo(res);
    const f = res.features;
    toast(T("conn.read_ok", { n: usedCount(), label: `${f.vendor} ${f.model}` }));
  } else {
    state.dirty = false;          // obsah je teď v rádiu
    renderTable();
    toast(T("rw.write_ok", { n: res.used }));
  }
}

// ---------- události ----------
function wire() {
  mobWire();
  histWire();
  $$("button.nav").forEach((b) => b.addEventListener("click", () => showPage(b.dataset.page)));
  $$(".set-tab").forEach((b) => b.addEventListener("click", () => showPage(b.dataset.tab)));
  $("#lang").addEventListener("change", (e) => setLangPref(e.target.value));
  $("#theme-sel").addEventListener("change", (e) => {
    localStorage.setItem("kreeket.theme", e.target.value);
    applyTheme(e.target.value);
  });
  const pick = () => $("#file-in").click();
  $("#open-btn").addEventListener("click", pick);
  $("#empty-open").addEventListener("click", pick);
  $("#empty-new").addEventListener("click", () => showPage("models"));
  $("#file-in").addEventListener("change", (e) => { openFile(e.target.files[0]); e.target.value = ""; });
  $("#save-btn").addEventListener("click", saveImage);
  $("#read-btn").addEventListener("click", () => openRw("read"));
  $("#empty-read").addEventListener("click", () => openRw("read"));
  $("#write-btn").addEventListener("click", () => openRw("write"));
  $("#rw-go").addEventListener("click", () => runRw());
  $$('input[name="rw-via"]').forEach((r) => r.addEventListener("change", syncVia));
  $("#rw-model").addEventListener("change", syncVia);
  $("#new-btn").addEventListener("click", () => showPage("models"));
  $("#blk-update").addEventListener("click", updateBlocks);
  $("#compat-close").addEventListener("click", () => {
    localStorage.setItem("kreeket.compat_closed", compatKind());
    renderCompat();
  });
  $("#log-copy").addEventListener("click", logCopy);
  $("#log-save").addEventListener("click", logSave);
  $("#log-show").addEventListener("click", () => logToggle());
  $("#log-clear").addEventListener("click", () => { state.kw.log_clear(); jsLog.length = 0; if (!$("#log-view").hidden) logToggle(true); });
  $("#log-debug").checked = localStorage.getItem("kreeket.debug") === "1";
  state.kw.log_debug($("#log-debug").checked);
  $("#log-debug").addEventListener("change", (e) => {
    localStorage.setItem("kreeket.debug", e.target.checked ? "1" : "0");
    state.kw.log_debug(e.target.checked);
  });
  $("#model-back").addEventListener("click", () => { state.modelVendor = null; renderModels(); });
  $("#model-list").addEventListener("click", (e) => {
    const v = e.target.closest("button[data-vendor]");
    if (v) { state.modelVendor = v.dataset.vendor; renderModels(); $("#page-models").scrollTop = 0; }
  });
  $("#set-model-forget").addEventListener("click", () => { localStorage.removeItem("kreeket.model"); renderSettingsPage(); });
  $("#set-ports-forget").addEventListener("click", forgetPorts);
  $("#set-confirm-rw").addEventListener("change", (e) => localStorage.setItem("kreeket.confirm_rw", e.target.checked ? "1" : "0"));
  $("#set-warn-del").addEventListener("change", (e) => localStorage.setItem("kreeket.warn_delshift", e.target.checked ? "1" : "0"));
  $("#rw-port").addEventListener("click", () => runRw(true));
  $("#rw-change").addEventListener("click", () => showModelPicker(true));
  $("#rw-cancel").addEventListener("click", () => {
    if (!rw.busy) { $("#rw-dlg").close(); return; }
    // Android: Zrušit přeruší běžící přenos (rádio nebo spojení neodpovídá)
    if (ANDROID && window.KreeketNative) { rw.aborted = true; window.KreeketNative.rwAbort(); $("#rw-cancel").disabled = true; }
  });
  $("#rw-dlg").addEventListener("cancel", (e) => { if (rw.busy) e.preventDefault(); });
  $("#rw-search").addEventListener("input", fillRwModels);
  $("#rw-recent").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-ident]");
    if (!b) return;
    $("#rw-search").value = "";
    fillRwModels();
    $("#rw-model").value = b.dataset.ident;
    const o = $("#rw-model").selectedOptions[0];
    if (o) o.scrollIntoView({ block: "center" });
    syncVia();
  });
  $("#model-recent").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-ident]");
    if (b) newImage(b.dataset.ident);
  });
  $("#rw-model").addEventListener("dblclick", () => runRw());
  $("#mem-filter").addEventListener("input", renderTable);
  $("#hide-empty").addEventListener("change", renderTable);
  // další sloupce: na počítači zapnuté, na mobilu (třetí řádek položek) až na přání
  $("#show-extra").checked = isMob() ? localStorage.getItem("kreeket.extra") === "1" : localStorage.getItem("kreeket.extra") !== "0";
  $("#show-extra").addEventListener("change", (e) => {
    localStorage.setItem("kreeket.extra", e.target.checked ? "1" : "0");
    renderTable();
  });
  $("#rcfg-groups").addEventListener("change", onSettingChange);
  $("#rcfg-save").addEventListener("click", applySettings);
  for (const [key, g] of Object.entries(grids)) {
    const tbody = $(`${g.table} tbody`);
    const target = key === "scr" ? "scr" : "mem";
    tbody.addEventListener("click", (e) => {
      const tr = e.target.closest("tr");
      if (!tr) return;
      if (isMob()) { mobTap(g, target, parseInt(tr.dataset.n, 10), !!e.target.closest(".mr-n")); return; }
      // zaškrtávací pole přidává/ubírá jako Ctrl+klik (Shift = rozsah)
      const box = e.target.matches("input.rc");
      selectRow(g, parseInt(tr.dataset.n, 10), box ? { ctrlKey: true, shiftKey: e.shiftKey } : e);
    });
    $(`${g.table} thead input.chk-all`).addEventListener("change", (e) => {
      g.sel = e.target.checked ? new Set(visibleNums(g)) : new Set();
      g.anchor = null;
      renderSel(g);
    });
    tbody.addEventListener("dblclick", (e) => {
      if (e.target.matches("input.rc") || isMob()) return;
      const tr = e.target.closest("tr");
      if (tr) openEditor(parseInt(tr.dataset.n, 10), target);
    });
    tbody.addEventListener("contextmenu", (e) => {
      const tr = e.target.closest("tr");
      if (!tr) return;
      e.preventDefault();
      const num = parseInt(tr.dataset.n, 10);
      if (isMob()) { mobHold(g, num); return; }
      if (!g.sel.has(num)) selectRow(g, num);   // klik mimo výběr → vyber jen ten řádek
      openCtx(g, e.clientX, e.clientY, num);
    });
  }
  document.addEventListener("mousedown", (e) => { if (!e.target.closest("#ctx-menu")) closeCtx(); });
  window.addEventListener("blur", closeCtx);
  ["#mem-wrap", "#scr-wrap"].forEach((w) => $(w).addEventListener("scroll", closeCtx));
  document.addEventListener("keydown", (e) => {
    if (!$("#ctx-menu").hidden) {
      if (e.key === "Escape") { closeCtx(); e.preventDefault(); }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const bs = $$("#ctx-menu button:not([disabled])");
        const i = bs.indexOf(document.activeElement);
        bs[(i + (e.key === "ArrowDown" ? 1 : bs.length - 1)) % bs.length].focus();
        e.preventDefault();
      }
      return;
    }
    // klávesy tabulek jen na jejich stránce a mimo pole a dialogy
    if (document.querySelector("dialog[open]")) return;
    if (histKey(e)) return;
    const g = state.page === "mem" && state.info ? grids.mem : state.page === "scr" ? grids.scr : null;
    if (!g) return;
    const tgt = e.target;
    if (tgt && tgt.closest && tgt.closest("input:not(.rc):not(.chk-all), select, textarea, button")) return;
    const isScr = g === grids.scr;
    const k = e.key;
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "a") {
      g.sel = new Set(visibleNums(g)); renderSel(g); e.preventDefault();
    } else if (k === "Delete") {
      if (isScr) scrOp("delete"); else memOp("delete_shift");
      e.preventDefault();
    } else if (k === "Enter" && g.sel.size) {
      if (!isScr && usedSel().length > 1) openBulk();
      else openEditor(Math.min(...g.sel), isScr ? "scr" : "mem");
      e.preventDefault();
    } else if (k === "Escape" && g.sel.size) {
      g.sel.clear(); renderSel(g);
    } else if (e.altKey && (k === "ArrowUp" || k === "ArrowDown")) {
      const d = k === "ArrowUp" ? -1 : 1;
      if (isScr) scrOp("move", d); else memOp("move", d);
      e.preventDefault();
    } else if ((k === "ArrowUp" || k === "ArrowDown") && !e.altKey) {
      const vis = visibleNums(g);
      if (!vis.length) return;
      const cur = vis.indexOf(g.anchor);
      const next = vis[Math.max(0, Math.min(vis.length - 1, cur < 0 ? 0 : cur + (k === "ArrowUp" ? -1 : 1)))];
      if (e.shiftKey) {
        g.sel.add(next); g.anchor = next; renderSel(g);
      } else selectRow(g, next);
      const tr = $(`${g.table} tbody tr[data-n="${next}"]`);
      if (tr) tr.scrollIntoView({ block: "nearest" });
      e.preventDefault();
    }
  });
  // dočasný seznam
  $("#scr-lib").addEventListener("click", () => showPage("blocks"));
  $("#blk-back").addEventListener("click", () => showPage("scr"));
  $("#scr-import").addEventListener("click", () => $("#scr-file").click());
  $("#scr-file").addEventListener("change", (e) => { scrImport(e.target.files[0]); e.target.value = ""; });
  $("#scr-filter").addEventListener("input", renderScratch);
  $("#scr-insert").addEventListener("click", () => {
    if (!state.scr.length) { toast(T("temp.empty"), true); return; }
    insertFlow("scratch:" + JSON.stringify(scrTransferNums()), parseInt($("#scr-pos").value, 10));
  });
  // lišta Pamětí – stejná tlačítka jako desktop
  $("#mem-edit").addEventListener("click", () => {
    const g = grids.mem;
    if (!g.sel.size) { toast(T("ed.need_sel"), true); return; }
    if (usedSel().length > 1) openBulk(); else openEditor(Math.min(...g.sel));
  });
  $("#mem-up").addEventListener("click", () => memOp("move", -1));
  $("#mem-down").addEventListener("click", () => memOp("move", 1));
  $("#mem-insert").addEventListener("click", () => memOp("insert"));
  $("#mem-delshift").addEventListener("click", () => memOp("delete_shift"));
  $("#mem-erase").addEventListener("click", () => memOp("erase"));
  $("#mem-clearsel").addEventListener("click", () => { grids.mem.sel.clear(); renderSel(grids.mem); });
  $("#scr-clearsel").addEventListener("click", () => { grids.scr.sel.clear(); renderSel(grids.scr); });
  $("#scr-edit").addEventListener("click", () => {
    const g = grids.scr;
    if (!g.sel.size) { toast(T("ed.need_sel"), true); return; }
    openEditor(Math.min(...g.sel), "scr");
  });
  $("#scr-up").addEventListener("click", () => scrOp("move", -1));
  $("#scr-down").addEventListener("click", () => scrOp("move", 1));
  $("#scr-del").addEventListener("click", () => scrOp("delete"));
  $("#scr-clear").addEventListener("click", scrClear);
  $("#new-csv").addEventListener("click", newCsvList);
  $("#blk-file-btn").addEventListener("click", () => $("#blk-file").click());
  $("#blk-file").addEventListener("change", (e) => { loadBlockFile(e.target.files[0]); e.target.value = ""; });
  $("#f-duplex").addEventListener("change", onDupChange);
  $("#f-freq").addEventListener("input", updateDupHint);
  $("#f-offset").addEventListener("input", updateDupHint);
  $("#f-tmode").addEventListener("change", updateEditorVisibility);
  $("#edit-form").addEventListener("submit", saveEditor);
  $("#f-cancel").addEventListener("click", () => $("#edit-dlg").close());
  $("#bulk-form").addEventListener("submit", applyBulk);
  $("#mem-zones").addEventListener("click", openZones);
  $("#zone-list").addEventListener("change", renderZoneMembers);
  $("#zone-add").addEventListener("click", () => zoneOp("add", $("#zone-name").value));
  $("#zone-name").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("#zone-add").click(); } });
  $("#zone-ren").addEventListener("click", () => zoneOp("rename", curZone()[0], $("#zone-name").value, $("#zone-list").selectedIndex));
  $("#zone-del").addEventListener("click", () => zoneOp("remove", curZone()[0], null, $("#zone-list").selectedIndex));
  $("#zone-members").addEventListener("change", (e) => {
    const top = $("#zone-members").scrollTop;
    zoneOp("assign", curZone()[0], [[parseInt(e.target.value, 10)], e.target.checked], $("#zone-list").selectedIndex);
    $("#zone-members").scrollTop = top;
  });
  $("#zone-close").addEventListener("click", () => $("#zones-dlg").close());
  $("#zones-dlg").addEventListener("close", closeZones);
  $("#bulk-cancel").addEventListener("click", () => $("#bulk-dlg").close());
  $("#f-clear").addEventListener("click", clearChannel);
  $("#model-search").addEventListener("input", renderModels);
  $("#model-list").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-ident]");
    if (b) newImage(b.dataset.ident);
  });
  ["#blk-search", "#blk-country", "#blk-cat"].forEach((s) =>
    $(s).addEventListener(s === "#blk-search" ? "input" : "change", () => state.blocksLoaded && renderBlocks()));
  $("#blk-list").addEventListener("click", (e) => {
    const it = e.target.closest(".item");
    if (it) showBlock(it.dataset.id);
  });
  // soubor přetažený do okna
  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    const f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (!f) return;
    if (f.name.toLowerCase().endsWith(".json")) { showPage("blocks"); loadBlockFile(f); }
    else if (state.page === "scr") scrImport(f);
    else openFile(f);
  });
  $("#new-ver-btn").addEventListener("click", async () => {
    if (!(await confirmLeave())) return;     // neuložené změny nejdřív
    state.dirty = false;
    location.reload();
  });
  window.addEventListener("focus", checkNewVersion);
  setInterval(checkNewVersion, 15 * 60 * 1000);
  // žádná chyba nesmí zapadnout („nic se nestalo“) – ukaž ji
  window.addEventListener("error", (e) => toast(T("web.error", { err: e.message || "?" }), true));
  window.addEventListener("unhandledrejection", (e) => toast(T("web.error", { err: String((e.reason && e.reason.message) || e.reason) }), true));
  window.addEventListener("beforeunload", (e) => { if (state.dirty) { e.preventDefault(); e.returnValue = ""; } });
}

boot().catch((e) => {
  console.error(e);
  progress(T("web.compat_fatal") + "  (" + e + ")", 100);
  $("#load-bar").style.background = "var(--err)";
});
