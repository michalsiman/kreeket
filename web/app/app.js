// KREEKET Web – rozhraní nad jádrem CHIRP v Pyodide
// Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING). Fork projektu CHIRP.
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
// otisk buildu (doplní web/build.py) – nové soubory po každém nasazení
const BUILD = (document.querySelector('meta[name="kreeket-build"]') || {}).content || "dev";
const vurl = (name) => `${name}?v=${BUILD}`;

const state = {
  py: null, kw: null, lang: "en", S: {}, info: null, dirty: false,
  page: "mem", models: null, blocksLoaded: false, blockSel: null, editing: null,
  sel: new Set(), anchor: null,
};

// ---------- texty ----------
function T(key, params) {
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
  $$("[data-t-ph]").forEach((el) => { el.placeholder = T(el.dataset.tPh); });
  $$("[data-t-title]").forEach((el) => { el.title = T(el.dataset.tTitle); });
}
function setLang(code) {
  state.lang = code;
  state.S = JSON.parse(state.kw.strings(code));
  localStorage.setItem("kreeket.lang", code);
  $("#lang").value = code;
  applyTexts();
  renderThemeBtn();
  renderTitle();
  if (state.info) renderTable();
  if (state.blocksLoaded) { fillBlockFilters(); renderBlocks(); if (state.blockSel) showBlock(state.blockSel); }
}

function renderThemeBtn() {
  const light = document.documentElement.dataset.theme === "light";
  $("#theme-btn").textContent = `${T("settings.theme")}: ${T(light ? "settings.theme_light" : "settings.theme_dark")}`;
}

// ---------- drobnosti ----------
let toastTimer = null;
function toast(msg, isError) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.toggle("error", !!isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), isError ? 7000 : 3500);
}
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const mhz = (hz) => (hz ? (hz / 1e6).toFixed(5) : "");
function parseMHz(text) {
  const v = parseFloat(String(text).trim().replace(",", "."));
  if (!isFinite(v) || v <= 0) return null;
  return Math.round(v * 1e6);
}
function fold(s) { return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase(); }
function call(fn, ...args) { return JSON.parse(state.kw[fn](...args)); }

// ---------- načtení ----------
function progress(msg, pct) { $("#load-msg").textContent = msg; $("#load-bar").style.width = pct + "%"; }

async function boot() {
  const theme = localStorage.getItem("kreeket.theme")
    || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  document.documentElement.dataset.theme = theme;
  const navLang = (navigator.language || "en").slice(0, 2);
  state.lang = WEB_STRINGS["web.loading"][navLang] ? navLang : "en";
  progress(T("web.loading"), 10);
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
  const init = JSON.parse(state.kw.init());
  progress(T("web.drivers"), 95);

  // jazyky
  const sel = $("#lang");
  init.langs.forEach(([code, name]) => sel.add(new Option(name, code)));
  const saved = localStorage.getItem("kreeket.lang");
  const lang = saved && init.langs.some((l) => l[0] === saved)
    ? saved : state.kw.system_lang(JSON.stringify(navigator.languages || [navigator.language]));
  sel.value = lang;
  setLang(lang);

  try {
    const v = await fetch(vurl("version.json")).then((r) => r.json());
    $("#ver").textContent = v.version || "";
    $("#build-info").textContent = `web build ${v.commit || ""} · ${v.built || ""} · ${init.drivers} drivers`;
  } catch (e) { /* lokální vývoj bez version.json */ }

  wire();
  $("#loader").hidden = true;
  $("#app").hidden = false;
  showPage("mem");
}

// ---------- navigace ----------
function showPage(p) {
  if (state.page === "radio" && p !== "radio" && state.rcfgPending) {
    if (confirm(T("web.rcfg_pending"))) applySettings(); else state.rcfgPending = false;
  }
  state.page = p;
  $$(".page").forEach((el) => { el.hidden = el.id !== "page-" + p; });
  $$("button.nav").forEach((b) => b.classList.toggle("active", b.dataset.page === p));
  if (p === "blocks") ensureBlocks();
  if (p === "models") ensureModels();
  if (p === "radio") renderSettings();
  renderTitle();
}
function renderTitle() {
  let t;
  if (state.page === "mem") {
    if (state.info) {
      const f = state.info.features;
      const used = state.info.channels.filter((c) => !c.empty).length;
      t = T("ch.title", { radio: `${f.vendor} ${f.model}`, n: used });
    } else t = T("nav.channels");
  } else if (state.page === "blocks") t = T("blk.title");
  else if (state.page === "models") t = T("web.new_nav");
  else if (state.page === "radio") t = T("nav.radio_cfg") + (state.info ? ` – ${state.info.features.vendor} ${state.info.features.model}` : "");
  else t = T("nav.about");
  $("#title").textContent = t + (state.dirty ? " •" : "");
  $("#save-btn").disabled = !state.info;
  $("#write-btn").disabled = !state.info;
}

// ---------- nastavení rádia ----------
function settingInput(v) {
  let el;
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
function settingsGroup(g, sub) {
  const card = document.createElement(sub ? "div" : "section");
  if (!sub) card.className = "rcfg-card";
  const h = document.createElement(sub ? "h4" : "h3");
  h.textContent = g.label;
  card.appendChild(h);
  if (g.items.length) {
    const grid = document.createElement("div");
    grid.className = "rcfg-grid";
    for (const it of g.items) {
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
  state.rcfgPending = false;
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
  state.rcfgPending = true;
  $("#rcfg-save").textContent = T("rcfg.save") + " •";
}
function applySettings() {
  const res = call("apply_settings");
  if (!res.ok) { toast(T("rcfg.save_err", { err: res.error || "?" }), true); return false; }
  state.rcfgPending = false;
  $("#rcfg-save").textContent = T("rcfg.save");
  state.dirty = true;
  renderTitle();
  toast(T("rcfg.saved"));
  return true;
}

// ---------- obraz ----------
function setInfo(res, msg) {
  if (!res.ok) { toast(T("web.error", { err: res.error || "?" }), true); return false; }
  state.info = res;
  state.dirty = false;
  state.sel = new Set();
  state.anchor = null;
  state.rcfgPending = false;      // nastavení se vztahovalo k předchozímu obrazu
  $("#l-show-extra").hidden = !res.features.extra_cols.length;
  $("#mem-empty").hidden = true;
  $("#mem-main").hidden = false;
  renderTable();
  showPage("mem");
  if (msg) toast(msg);
  return true;
}
async function openFile(file) {
  if (!file) return;
  if (state.dirty && !confirm(T("close.text"))) return;
  const data = new Uint8Array(await file.arrayBuffer());
  let res;
  try { res = call("open_image", file.name, data); } catch (e) { res = { ok: false, error: String(e) }; }
  $("#hide-empty").checked = true;
  if (setInfo(res)) {
    const used = res.channels.filter((c) => !c.empty).length;
    toast(T("act.loaded", { radio: `${res.features.vendor} ${res.features.model}`, n: used, file: file.name }));
  }
}
function saveImage() {
  if (!state.info) { toast(T("save.nothing"), true); return; }
  let bytes;
  try {
    const proxy = state.kw.save_image();
    bytes = proxy.toJs();
    proxy.destroy();
  } catch (e) { toast(T("save.error", { err: String(e) }), true); return; }
  const name = state.info.name.toLowerCase().endsWith(".img") ? state.info.name : state.info.name + ".img";
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" }));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  state.dirty = false;
  renderTitle();
  toast(T("save.ok", { file: name }));
}

// ---------- tabulka pamětí ----------
function toneText(c) {
  if (!c.tmode) return "";
  if (c.tmode === "Tone") return `Tone ${c.rtone}`;
  if (c.tmode === "TSQL") return `TSQL ${c.ctone}`;
  if (c.tmode === "DTCS") return `DCS ${String(c.dtcs).padStart(3, "0")}`;
  return c.tmode;
}
function dupText(c) {
  if (c.duplex === "split") return mhz(c.offset);
  if (c.duplex === "off") return "TX off";
  return c.duplex || "";
}
function renderTable() {
  const tb = $("#mem-table tbody");
  const q = fold($("#mem-filter").value.trim()).replace(/(\d),(\d)/g, "$1.$2");
  const hide = $("#hide-empty").checked || q.length > 0;
  const rows = [];
  const xcols = showExtra() ? state.info.features.extra_cols : [];
  const head = $("#mem-table thead tr");
  head.querySelectorAll("th.x").forEach((th) => th.remove());
  for (const x of xcols) {
    const th = document.createElement("th");
    th.className = "x";
    th.textContent = x.label;
    th.title = x.label;
    head.appendChild(th);
  }
  const xcells = (c) => xcols.map((x) => {
    const e = (c.extra || []).find((y) => y.name === x.name);
    const v = !e ? "" : e.kind === "bool" ? (e.value ? "✓" : "") : String(e.value);
    return `<td class="x">${esc(v)}</td>`;
  }).join("");
  for (const c of state.info.channels) {
    if (c.empty && hide) continue;
    if (q && !fold(`${c.name} ${mhz(c.freq)} ${c.comment}`).includes(q)) continue;
    const sc = state.sel.has(c.number) ? " sel" : "";
    if (c.empty) {
      rows.push(`<tr class="empty-row${sc}" data-n="${c.number}"><td class="n">${c.number}</td><td colspan="${8 + xcols.length}">—</td></tr>`);
      continue;
    }
    rows.push(`<tr class="${sc.trim()}" data-n="${c.number}"><td class="n">${c.number}</td><td>${esc(c.name)}</td>`
      + `<td class="freq">${mhz(c.freq)}</td><td>${esc(dupText(c))}</td>`
      + `<td class="freq">${c.duplex && c.duplex !== "split" && c.duplex !== "off" ? mhz(c.offset) : ""}</td>`
      + `<td>${esc(c.mode)}</td><td>${esc(toneText(c))}</td><td>${esc(c.power)}</td>`
      + `<td class="note">${esc(c.comment)}</td>${xcells(c)}</tr>`);
  }
  tb.innerHTML = rows.join("");
  renderTitle();
  renderSel();
}

function showExtra() {
  return !!(state.info && state.info.features.extra_cols.length && $("#show-extra").checked);
}

// ---------- výběr řádků a kontextové menu (jako na desktopu) ----------
function visibleNums() { return $$("#mem-table tbody tr").map((tr) => parseInt(tr.dataset.n, 10)); }
function renderSel() {
  $$("#mem-table tbody tr").forEach((tr) => tr.classList.toggle("sel", state.sel.has(parseInt(tr.dataset.n, 10))));
  const n = state.sel.size;
  $("#sel-info").textContent = n ? T("ed.selected", { n }) : T("web.hint_rows");
}
function selectRow(num, e) {
  if (e && e.shiftKey && state.anchor != null) {
    const vis = visibleNums();
    const a = vis.indexOf(state.anchor), b = vis.indexOf(num);
    if (a >= 0 && b >= 0) {
      if (!(e.ctrlKey || e.metaKey)) state.sel.clear();
      vis.slice(Math.min(a, b), Math.max(a, b) + 1).forEach((x) => state.sel.add(x));
    }
  } else if (e && (e.ctrlKey || e.metaKey)) {
    if (state.sel.has(num)) state.sel.delete(num); else state.sel.add(num);
    state.anchor = num;
  } else {
    state.sel = new Set([num]);
    state.anchor = num;
  }
  renderSel();
}
function memOp(op, delta) {
  if (!state.sel.size) { toast(T("ed.need_sel"), true); return; }
  if (op === "delete_shift" && !confirm(T("del.shift_confirm", { n: state.sel.size }))) return;
  const res = call("mem_op", op, JSON.stringify([...state.sel]), delta || 0);
  if (!res.ok) { toast(T("web.error", { err: res.error || "?" }), true); return; }
  state.info.channels = res.channels;
  state.sel = new Set(res.sel);
  state.anchor = res.sel.length ? res.sel[0] : null;
  state.dirty = true;
  renderTable();
  const first = $("#mem-table tbody tr.sel");
  if (first) first.scrollIntoView({ block: "nearest" });
}
function closeCtx() { $("#ctx-menu").hidden = true; }
function openCtx(x, y) {
  const menu = $("#ctx-menu");
  const items = [
    ["ed.edit", () => openEditor(Math.min(...state.sel))],
    null,
    ["↑ ed.move_up", () => memOp("move", -1)],
    ["↓ ed.move_down", () => memOp("move", 1)],
    ["ed.insert", () => memOp("insert")],
    ["ed.delete_shift", () => memOp("delete_shift")],
    ["ed.erase", () => memOp("erase")],
    null,
    ["ed.clear_sel", () => { state.sel.clear(); renderSel(); }],
  ];
  menu.innerHTML = "";
  for (const it of items) {
    if (!it) { menu.appendChild(document.createElement("hr")); continue; }
    const [key, fn] = it;
    const m = key.match(/^(\S) (.*)$/);
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = m ? `${m[1]}  ${T(m[2])}` : T(key);
    b.addEventListener("click", () => { closeCtx(); fn(); });
    menu.appendChild(b);
  }
  menu.hidden = false;
  const r = menu.getBoundingClientRect();
  menu.style.left = Math.min(x, window.innerWidth - r.width - 4) + "px";
  menu.style.top = Math.min(y, window.innerHeight - r.height - 4) + "px";
  menu.querySelector("button").focus();
}

// ---------- úprava kanálu ----------
function fillSelect(sel, values, labels) {
  sel.innerHTML = "";
  values.forEach((v, i) => sel.add(new Option(labels ? labels[i] : (v === "" ? "—" : String(v)), String(v))));
}
function openEditor(number) {
  const f = state.info.features;
  const c = state.info.channels.find((x) => x.number === number);
  state.editing = number;
  $("#edit-title").textContent = T("edit.title", { n: number });
  $("#f-name").value = c.empty ? "" : c.name;
  $("#f-name").maxLength = f.name_len;
  $("#f-freq").value = c.empty ? "" : mhz(c.freq);
  fillSelect($("#f-duplex"), f.duplexes.length ? f.duplexes : [""]);
  $("#f-duplex").value = c.empty ? "" : (c.duplex || "");
  $("#f-offset").value = c.offset ? mhz(c.offset) : "";
  fillSelect($("#f-mode"), f.modes);
  $("#f-mode").value = c.empty ? (f.modes.includes("FM") ? "FM" : f.modes[0]) : c.mode;
  fillSelect($("#f-tmode"), f.tmodes.includes("") ? f.tmodes : [""].concat(f.tmodes));
  $("#f-tmode").value = c.tmode || "";
  fillSelect($("#f-rtone"), f.tones);
  fillSelect($("#f-ctone"), f.tones);
  $("#f-rtone").value = String(c.empty ? 88.5 : c.rtone);
  $("#f-ctone").value = String(c.empty ? 88.5 : c.ctone);
  fillSelect($("#f-dtcs"), f.dtcs_codes, f.dtcs_codes.map((d) => String(d).padStart(3, "0")));
  $("#f-dtcs").value = String(c.empty ? 23 : c.dtcs);
  fillSelect($("#f-power"), f.powers);
  $("#l-power").hidden = !f.powers.length;
  if (f.powers.length) $("#f-power").value = c.power || f.powers[0];
  $("#l-comment").hidden = !f.has_comment;
  $("#f-comment").value = c.comment || "";
  $("#f-clear").hidden = c.empty;
  renderExtraFields(c);
  $("#edit-err").textContent = "";
  updateEditorVisibility();
  $("#edit-dlg").showModal();
  $("#f-name").focus();
}
function updateEditorVisibility() {
  const dup = $("#f-duplex").value, tm = $("#f-tmode").value;
  $("#l-offset").hidden = !(dup === "+" || dup === "-" || dup === "split");
  $("#l-offset").querySelector("span").textContent = dup === "split" ? T("blk.col.tx") : T("edit.offset");
  $("#l-rtone").hidden = !(tm === "Tone" || tm === "Cross");
  $("#l-ctone").hidden = !(tm === "TSQL" || tm === "Cross");
  $("#l-dtcs").hidden = !(tm === "DTCS" || tm === "Cross");
}
function saveEditor(ev) {
  ev.preventDefault();
  const freq = parseMHz($("#f-freq").value);
  if (!freq) { $("#edit-err").textContent = T("ed.bad_freq"); return; }
  const dup = $("#f-duplex").value;
  let offset = 0;
  if (dup === "+" || dup === "-" || dup === "split") {
    offset = parseMHz($("#f-offset").value);
    if (!offset) { $("#edit-err").textContent = T("ed.bad_freq"); return; }
  }
  const spec = {
    number: state.editing, name: $("#f-name").value, freq, duplex: dup, offset,
    mode: $("#f-mode").value, tmode: $("#f-tmode").value,
    rtone: parseFloat($("#f-rtone").value), ctone: parseFloat($("#f-ctone").value),
    dtcs: parseInt($("#f-dtcs").value, 10), power: $("#f-power").value || "",
    comment: $("#f-comment").value,
    extra: collectExtra(),
  };
  let res;
  try { res = call("set_channel", state.editing, JSON.stringify(spec)); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok) { $("#edit-err").textContent = res.error || "?"; return; }
  replaceChannel(res.channel);
  $("#edit-dlg").close();
  toast(T("ed.saved", { n: state.editing }));
}
// rozšířené volby kanálu (per-kanálové nastavení ovladače)
function renderExtraFields(c) {
  const box = $("#f-extra");
  box.innerHTML = "";
  const items = c.empty ? [] : (c.extra || []);
  $("#f-extra-box").hidden = !items.length;
  const cols = state.info.features.extra_cols;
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
}
function replaceChannel(ch) {
  const i = state.info.channels.findIndex((x) => x.number === ch.number);
  if (i >= 0) state.info.channels[i] = ch;
  state.dirty = true;
  renderTable();
}

// ---------- nový obraz podle modelu ----------
function ensureModels() {
  if (state.models) return;
  state.models = JSON.parse(state.kw.models());
  renderModels();
}
function renderModels() {
  const q = fold($("#model-search").value.trim());
  const list = state.models.filter((m) => !q || fold(m.label).includes(q));
  $("#model-count").textContent = T("radios.count", { n: list.length });
  $("#model-list").innerHTML = list.slice(0, 600).map((m) =>
    `<button data-ident="${esc(m.ident)}" title="${esc(m.label)}">${esc(m.label)}</button>`).join("");
}
function newImage(ident) {
  if (state.dirty && !confirm(T("close.text"))) return;
  const m = state.models.find((x) => x.ident === ident);
  let res;
  try { res = call("new_image", ident); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok && res.code === "not_blankable") { toast(`${m ? m.label : ident}: ${T("web.not_blankable")}`, true); return; }
  if (setInfo(res)) {
    localStorage.setItem("kreeket.model", ident);
    $("#hide-empty").checked = false;
    renderTable();
    toast(T("act.new_for_model", { model: m ? m.label : ident, n: res.channels.length }));
  }
}

// ---------- knihovna bloků ----------
async function ensureBlocks() {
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
    + ` · ${esc(b.countries.join(", "))}</div></div>`).join("")
    : `<p class="faint" style="padding:10px">${esc(T("blk.none_found"))}</p>`;
  $("#blk-status").textContent = T("blk.updated", { n: state.blockMeta ? state.blockMeta.n : 0 });
}
function showBlock(id) {
  state.blockSel = id;
  $$("#blk-list .item").forEach((el) => el.classList.toggle("sel", el.dataset.id === id));
  const b = call("block_detail", id, state.lang);
  const rows = b.channels.map((ch) => `<tr><td>${esc(ch.name)}</td><td class="freq">${mhz(ch.rx)}</td>`
    + `<td class="freq">${ch.tx ? mhz(ch.tx) : ""}</td><td>${esc(ch.mode)}</td><td>${esc(ch.power)}</td>`
    + `<td>${esc(ch.tone)}</td><td class="note">${esc(ch.note || ch.place)}</td></tr>`).join("");
  let insert;
  if (b.online) insert = `<div class="insert-row faint">${esc(T("web.online_desktop"))}</div>`;
  else if (!state.info) insert = `<div class="insert-row"><span class="faint">${esc(T("act.need_image"))}</span></div>`;
  else {
    const f = state.info.features;
    const start = state.kw.free_slot();
    insert = `<div class="insert-row"><span>${esc(T("temp.insert_n", { n: b.channels.length }))}</span>`
      + `<input id="blk-start" type="number" min="${f.lo}" max="${f.hi}" value="${start}">`
      + `<button id="blk-insert" class="primary">${esc(T("temp.insert_btn"))}</button></div>`;
  }
  $("#blk-detail").innerHTML = `<h2>${esc(b.name)}</h2>`
    + (b.description ? `<p>${esc(b.description)}</p>` : "")
    + `<div class="faint">${esc(T("blk.cat." + b.category))} · ${esc(b.countries.join(", "))}`
    + (b.author ? ` · ${esc(T("blk.author"))}: ${esc(b.author)}` : "")
    + (b.updated ? ` · ${esc(T("blk.updated_on"))}: ${esc(b.updated)}` : "") + `</div>`
    + insert
    + (b.channels.length ? `<div class="table-wrap"><table><thead><tr><th>${esc(T("blk.col.name"))}</th>`
      + `<th class="num">${esc(T("blk.col.rx"))}</th><th class="num">${esc(T("blk.col.tx"))}</th>`
      + `<th>${esc(T("blk.col.mode"))}</th><th>${esc(T("blk.col.power"))}</th><th>${esc(T("blk.col.tone"))}</th>`
      + `<th>${esc(T("blk.col.note"))}</th></tr></thead><tbody>${rows}</tbody></table></div>` : "");
  const btn = $("#blk-insert");
  if (btn) btn.addEventListener("click", () => {
    const start = parseInt($("#blk-start").value, 10);
    const res = call("place_block", id, start, state.lang);
    if (!res.ok) { toast(T("web.error", { err: res.error }), true); return; }
    state.info = call("channels");
    state.dirty = true;
    renderTable();
    const msg = T("web.inserted", { n: res.written, start });
    toast(res.warnings.length ? msg + " " + res.warnings.slice(0, 3).join(" · ") : msg, res.warnings.length > 0);
    showBlock(id);
  });
}

// ---------- rádio přes kabel (Web Serial) ----------
// Model se nevybírá znovu, když je známý (otevřený obraz, „Nový obraz“,
// poslední čtení), a port se pamatuje – prohlížeč se ptá jen poprvé.
const rw = { mode: null, busy: false, ident: null, forcePick: false };
function usedCount() { return state.info ? state.info.channels.filter((c) => !c.empty).length : 0; }
function modelLabel(ident) {
  const m = (state.models || []).find((x) => x.ident === ident);
  return m ? m.label : ident;
}
function currentIdent() {
  if (!state.info) return null;
  const f = state.info.features;
  const m = state.models.find((x) => x.vendor === f.vendor && x.model === f.model && x.variant === f.variant);
  return m ? m.ident : null;
}
function knownIdent() {
  const last = localStorage.getItem("kreeket.model");
  const ok = (id) => id && state.models.some((m) => m.ident === id);
  return currentIdent() || (ok(last) ? last : null);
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
}
function showModelPicker(show) {
  $("#rw-model-box").hidden = !show;
  $("#rw-model-line").hidden = show || !rw.ident;
  if (show) { $("#rw-search").value = ""; $("#rw-model").value = ""; fillRwModels(); $("#rw-search").focus(); }
}
function rwReset() {
  $("#rw-bar-box").hidden = true;
  $("#rw-bar").style.width = "0";
  $("#rw-status").textContent = "";
  $("#rw-err").textContent = "";
}
async function choosePort(forcePick) {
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
function openRw(mode, opts) {
  opts = opts || {};
  if (!serialSupported()) { toast(T("web.serial_need"), true); return null; }
  if (mode === "write" && !state.info) { toast(T("act.need_image"), true); return null; }
  if (!state.models) state.models = JSON.parse(state.kw.models());
  rw.mode = mode;
  const read = mode === "read";
  rw.ident = read ? knownIdent() : currentIdent();
  $("#rw-title").textContent = T(read ? "rw.read_title" : "rw.write_title");
  $("#rw-model-name").textContent = rw.ident ? modelLabel(rw.ident) : "";
  $("#rw-change").hidden = !read;
  showModelPicker(read && !rw.ident);
  const n = usedCount();
  const confirmRead = read && state.dirty && n > 0;
  $("#rw-text").textContent = read ? (confirmRead ? T("rw.read_confirm", { n }) : "") : T("rw.write_confirm", { n });
  $("#rw-go").textContent = T(read ? "conn.read" : "rw.write_yes");
  $("#rw-go").className = read ? "primary" : "danger";
  rwReset();
  $("#rw-dlg").showModal();
  // známý model a nic neuloženého → rovnou číst (klik na „Načíst z rádia“
  // je zároveň gesto, které prohlížeč chce pro výběr portu)
  if (read && rw.ident && !confirmRead && !opts.noAuto) return runRw();
  return null;
}
async function runRw(forcePick) {
  if (rw.busy) return;
  const read = rw.mode === "read";
  let ident = null;
  if (read) {
    ident = $("#rw-model-box").hidden ? rw.ident : $("#rw-model").value;
    if (!ident) { $("#rw-err").textContent = T("conn.need_model"); return; }
    if (state.kw.radio_kind(ident) !== "clone") { $("#rw-err").textContent = T("web.live_unsupported"); return; }
  }
  let port;
  try { port = await choosePort(forcePick === true); } catch (e) { return; }  // výběr portu zrušen
  rw.busy = true;
  ["#rw-go", "#rw-cancel", "#rw-change", "#rw-port"].forEach((s) => { $(s).disabled = true; });
  rwReset();
  $("#rw-bar-box").hidden = false;
  if (read) { rw.ident = ident; $("#rw-model-name").textContent = modelLabel(ident); showModelPicker(false); }
  const progress = (cur, max) => {
    $("#rw-bar").style.width = (max ? Math.min(100, (cur * 100) / max) : 0) + "%";
    $("#rw-status").textContent = T(read ? "conn.read_progress" : "rw.write_progress", { cur, max });
  };
  progress(0, 0);
  const link = new SerialLink(port);
  let res;
  try {
    const out = read
      ? await state.kw.read_radio.callPromising(ident, link, progress)
      : await state.kw.write_radio.callPromising(link, progress);
    res = JSON.parse(out);
  } catch (e) {
    res = { ok: false, error: String(e) };
  } finally {
    try { await link.close(); } catch (e) { /* nic */ }
    rw.busy = false;
    ["#rw-go", "#rw-cancel", "#rw-change", "#rw-port"].forEach((s) => { $(s).disabled = false; });
  }
  if (!res.ok) {
    $("#rw-err").textContent = res.code === "live" ? T("web.live_unsupported")
      : T(read ? "conn.read_err" : "rw.write_err", { err: res.error || "?" });
    return;
  }
  $("#rw-dlg").close();
  if (read) {
    localStorage.setItem("kreeket.model", ident);
    $("#hide-empty").checked = true;
    setInfo(res);
    const f = res.features;
    toast(T("conn.read_ok", { n: usedCount(), label: `${f.vendor} ${f.model}` }));
  } else {
    state.dirty = false;          // obsah je teď v rádiu
    renderTitle();
    toast(T("rw.write_ok", { n: res.used }));
  }
}

// ---------- události ----------
function wire() {
  $$("button.nav").forEach((b) => b.addEventListener("click", () => showPage(b.dataset.page)));
  $("#lang").addEventListener("change", (e) => setLang(e.target.value));
  $("#theme-btn").addEventListener("click", () => {
    const t = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = t;
    localStorage.setItem("kreeket.theme", t);
    renderThemeBtn();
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
  $("#rw-port").addEventListener("click", () => runRw(true));
  $("#rw-change").addEventListener("click", () => showModelPicker(true));
  $("#rw-cancel").addEventListener("click", () => { if (!rw.busy) $("#rw-dlg").close(); });
  $("#rw-dlg").addEventListener("cancel", (e) => { if (rw.busy) e.preventDefault(); });
  $("#rw-search").addEventListener("input", fillRwModels);
  $("#rw-model").addEventListener("dblclick", () => runRw());
  $("#mem-filter").addEventListener("input", renderTable);
  $("#hide-empty").addEventListener("change", renderTable);
  $("#show-extra").checked = localStorage.getItem("kreeket.extra") === "1";
  $("#show-extra").addEventListener("change", (e) => {
    localStorage.setItem("kreeket.extra", e.target.checked ? "1" : "0");
    renderTable();
  });
  $("#rcfg-groups").addEventListener("change", onSettingChange);
  $("#rcfg-save").addEventListener("click", applySettings);
  const tbody = $("#mem-table tbody");
  tbody.addEventListener("click", (e) => {
    const tr = e.target.closest("tr");
    if (tr) selectRow(parseInt(tr.dataset.n, 10), e);
  });
  tbody.addEventListener("dblclick", (e) => {
    const tr = e.target.closest("tr");
    if (tr) openEditor(parseInt(tr.dataset.n, 10));
  });
  tbody.addEventListener("contextmenu", (e) => {
    const tr = e.target.closest("tr");
    if (!tr) return;
    e.preventDefault();
    const num = parseInt(tr.dataset.n, 10);
    if (!state.sel.has(num)) selectRow(num);   // klik mimo výběr → vyber jen ten řádek
    openCtx(e.clientX, e.clientY);
  });
  document.addEventListener("mousedown", (e) => { if (!e.target.closest("#ctx-menu")) closeCtx(); });
  window.addEventListener("blur", closeCtx);
  $(".table-wrap").addEventListener("scroll", closeCtx);
  document.addEventListener("keydown", (e) => {
    if (!$("#ctx-menu").hidden) {
      if (e.key === "Escape") { closeCtx(); e.preventDefault(); }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const bs = $$("#ctx-menu button");
        const i = bs.indexOf(document.activeElement);
        bs[(i + (e.key === "ArrowDown" ? 1 : bs.length - 1)) % bs.length].focus();
        e.preventDefault();
      }
      return;
    }
    // klávesy tabulky jen na stránce pamětí a mimo pole a dialogy
    if (document.querySelector("dialog[open]") || state.page !== "mem" || !state.info) return;
    if (e.target.closest("input, select, textarea")) return;
    const k = e.key;
    if ((e.ctrlKey || e.metaKey) && k.toLowerCase() === "a") {
      state.sel = new Set(visibleNums()); renderSel(); e.preventDefault();
    } else if (k === "Delete") {
      memOp("delete_shift"); e.preventDefault();
    } else if (k === "Enter" && state.sel.size) {
      openEditor(Math.min(...state.sel)); e.preventDefault();
    } else if (k === "Escape" && state.sel.size) {
      state.sel.clear(); renderSel();
    } else if (e.altKey && (k === "ArrowUp" || k === "ArrowDown")) {
      memOp("move", k === "ArrowUp" ? -1 : 1); e.preventDefault();
    } else if ((k === "ArrowUp" || k === "ArrowDown") && !e.altKey) {
      const vis = visibleNums();
      if (!vis.length) return;
      const cur = vis.indexOf(state.anchor);
      const next = vis[Math.max(0, Math.min(vis.length - 1, cur < 0 ? 0 : cur + (k === "ArrowUp" ? -1 : 1)))];
      if (e.shiftKey) {
        state.sel.add(next); state.anchor = next; renderSel();
      } else selectRow(next);
      const tr = $(`#mem-table tbody tr[data-n="${next}"]`);
      if (tr) tr.scrollIntoView({ block: "nearest" });
      e.preventDefault();
    }
  });
  $("#f-duplex").addEventListener("change", updateEditorVisibility);
  $("#f-tmode").addEventListener("change", updateEditorVisibility);
  $("#edit-form").addEventListener("submit", saveEditor);
  $("#f-cancel").addEventListener("click", () => $("#edit-dlg").close());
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
    if (f) openFile(f);
  });
  window.addEventListener("beforeunload", (e) => { if (state.dirty) { e.preventDefault(); e.returnValue = ""; } });
}

boot().catch((e) => {
  console.error(e);
  progress("Error: " + e, 100);
  $("#load-bar").style.background = "var(--err)";
});
