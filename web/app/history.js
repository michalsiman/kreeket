// KREEKET – Zpět / Znovu, přehled změn, skupiny a panel úprav
// Copyright (C) 2026 OK1SIM – GPLv3
// Historii a rozdíly počítá chirp/okui/history.py (společné s počítačovou
// verzí); tady je jen zobrazení. Panel vpravo je jen na širokém okně.
"use strict";
const panelMq = matchMedia("(min-width: 1240px)");
const isChanged = (c) => !!state.memRows && state.hist.set.has(c.number);   // ne v dočasném seznamu

function takeHist(h) {
  state.hist = Object.assign({ set: new Set(h.changed) }, h);
  const b = $("#toast button");                // Zpět v hlášce patřilo starší změně
  if (b) b.remove();
}
function renderHist() {
  const h = state.hist, on = state.page === "mem" || state.page === "radio";
  $("#mem-undo").disabled = !h.undo;
  $("#mem-redo").disabled = !h.redo;
  $("#chg-btn").hidden = !(state.info && h.on && on);
  $("#top").classList.toggle("has-chg", !$("#chg-btn").hidden);
  $("#chg-btn").textContent = T("hist.title") + (h.changed.length ? ` (${h.changed.length})` : "");
}
function numsText(nums) {
  const runs = [];
  for (const n of nums) {
    const last = runs[runs.length - 1];
    if (last && last[1] === n - 1) last[1] = n; else runs.push([n, n]);
  }
  return runs.map(([a, b]) => (a === b ? a : `${a}–${b}`)).join(", ");
}

// ---------- Zpět / Znovu ----------
function historyStep(delta) {
  if (!state.info || (state.page !== "mem" && state.page !== "radio")) return;
  if (!flushSettings()) return;                // rozdělané nastavení je taky krok
  const before = state.hist.part;
  const res = call("history_step", delta);
  if (!res.ok) return;
  if (res.hist.part !== before) grids.mem.sel = new Set();   // úprava byla v jiné části
  state.info = res;
  state.dirty = true;
  if (state.page === "radio") renderSettings();
  renderTable();
  toast(T(delta < 0 ? "hist.undone" : "hist.redone"));
}
function histKey(e) {
  const k = e.key.toLowerCase();
  if (!(e.ctrlKey || e.metaKey) || e.altKey || (k !== "z" && k !== "y")) return false;
  const t = e.target;                          // v textovém poli vrací psaní prohlížeč
  if (t && t.closest && t.closest("textarea, input:not([type=checkbox]):not([type=radio])")) return false;
  historyStep(k === "y" || e.shiftKey ? 1 : -1);
  e.preventDefault();
  return true;
}

// ---------- přehled změn ----------
function changesHtml() {
  const res = call("changes");
  const base = { radio: "hist.radio", new: "hist.base_new" }[res.kind] || "hist.file";
  const rows = res.rows.map((r) => `<div class="chg-row ${r.kind}">`
    + (r.num || r.name ? `<div><b class="n">${esc(r.num)}</b> <b>${esc(r.name)}</b></div>` : "")
    + `<div>${esc(r.text)}</div></div>`).join("");
  return `<p class="faint">${esc(T(base))}</p><div class="chg-list">${rows || esc(T("hist.none"))}`
    + (res.more ? `<div class="chg-row">${esc(T("hist.more", { n: res.more }))}</div>` : "") + "</div>";
}
function openChanges() {
  if (!state.info || !flushSettings()) return;
  $("#chg-body").innerHTML = changesHtml();
  $("#chg-dlg").showModal();
}
function renderRwChanges(show) {
  const box = $("#rw-changes");
  box.hidden = !show;
  box.innerHTML = show ? `<h4>${esc(T("hist.title"))}</h4>${changesHtml()}<p class="faint">${esc(T("hist.whole"))}</p>` : "";
}

// ---------- skupiny (zóny, scan-listy) ----------
const SCAN = ["scanlists", "scanlist", "scan_list"];
function inGroup(c) {
  const g = state.group;
  if (!g) return true;
  if (c.empty) return false;
  if (g.startsWith("z:")) return (c.zones || []).includes(g.slice(2));
  const e = (c.extra || []).find((x) => SCAN.includes(x.name) && x.kind === "list");
  return !!e && String(e.value) === g.slice(2);
}
// část paměti (Left / Right, VHF / UHF…): každá má vlastní číslování i pásma
function selectPart(i) {
  if (i === state.hist.part) return;
  const a = document.activeElement;            // rozepsané políčko patří staré části
  if (a && a.closest("#panel")) a.blur();
  const res = call("select_part", i);
  if (!res.ok) return;
  state.info = res;
  state.group = "";
  grids.mem.sel = new Set();
  grids.mem.anchor = null;
  state.scrFeatures = null;
  renderTable();
}
function renderGroups() {
  const items = state.hist.groups, box = $("#groups"), parts = state.hist.parts;
  if (state.group && !items.some((g) => g[0] === state.group)) state.group = "";
  const used = state.info.channels.filter((c) => !c.empty).length;
  const all = [...parts, ...(items.length || !parts.length ? [["", T("grp.all"), used], ...items] : [])];
  const isOn = (key) => (key.startsWith("p:") ? key === `p:${state.hist.part}` : key === state.group);
  const sig = JSON.stringify([all, state.group, state.hist.part]);
  const show = items.length > 0 || parts.length > 0;
  box.hidden = !show;
  $("#mem-main").classList.toggle("has-groups", show);
  if (sig === state.groupSig) return;          // jinak by se ztratil právě probíhající klik
  state.groupSig = sig;
  box.replaceChildren(...all.map(([key, name, n]) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "grp" + (isOn(key) ? " on" : "");
    b.innerHTML = `${esc(name)} <span>${n}</span>`;
    b.addEventListener("click", () => {
      if (key.startsWith("p:")) { selectPart(+key.slice(2)); return; }
      state.group = key;
      renderTable();
    });
    return b;
  }));
}

// ---------- panel úprav ----------
const panelPref = () => localStorage.getItem("kreeket.panel") !== "0";
function panelOn() { return panelMq.matches && !isMob() && panelPref() && !!state.info && state.page === "mem"; }
// vejde se zvolený text do rozbalovacího seznamu? (scrollWidth to u něj neukáže)
let fitCtx = null;
function selFits(s) {
  const cs = getComputedStyle(s), o = s.selectedOptions[0];
  fitCtx = fitCtx || document.createElement("canvas").getContext("2d");
  fitCtx.font = cs.font;
  return !o || fitCtx.measureText(o.textContent).width <= s.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
}
// název, frekvence a zvolené hodnoty se v panelu nesmí uříznout → dlouhý text pod popisek
function fitNames() {
  for (const el of [$("#f-name"), $("#f-freq")]) {
    const l = el.closest("label");
    l.classList.remove("long");
    if (inPanel() && el.scrollWidth > el.clientWidth) l.classList.add("long");
  }
  for (const el of $$("#edit-form .form label > select, #panel-bulk label > select")) {
    const l = el.closest("label");
    l.classList.remove("long");
    if (el.offsetParent && el.closest("#panel") && !selFits(el)) l.classList.add("long");
  }
}
// vedle panelu se další sloupce nevejdou → jsou hned za frekvencí, ne mimo obraz
const xFirst = () => panelOn() && window.innerWidth < 1800;
function inPanel() { return $("#edit-form").parentElement.id === "panel-form"; }
function refreshPanel(force) {
  const on = panelOn();
  $("#l-panel").hidden = !panelMq.matches;
  $("#show-panel").checked = panelPref();
  $("#panel").hidden = !on;
  $("#mem-main").classList.toggle("with-panel", on);
  if (!on) { state.panelSig = null; return; }
  const sel = grids.mem.sel;
  let chans = state.info.channels.filter((c) => sel.has(c.number));
  if (chans.length > 1) { const used = chans.filter((c) => !c.empty); chans = used.length ? used : chans.slice(0, 1); }
  const sig = JSON.stringify([state.lang, chans, zonesInfo().zones.map((z) => z[0])]);
  if (!force && sig === state.panelSig && (chans.length !== 1 || inPanel())) return;
  state.panelSig = sig;
  const a = document.activeElement;            // po obnovení se vrátí kurzor
  const key = a && a.closest("#panel") ? (a.id ? "#" + a.id : a.dataset.k ? `#panel-bulk [data-k="${CSS.escape(a.dataset.k)}"]` : a.dataset.i !== undefined ? `#f-extra [data-i="${a.dataset.i}"]` : null) : null;
  const same = state.panelNums === chans.map((c) => c.number).join();
  state.panelNums = chans.map((c) => c.number).join();
  $("#panel-err").textContent = "";
  $("#panel-form").hidden = chans.length !== 1;
  $("#panel-bulk").hidden = chans.length < 2;
  $("#panel-note").textContent = T(chans.length ? "panel.live" : "panel.none");
  if (chans.length === 1) {
    $("#panel-title").textContent = T("edit.title", { n: chans[0].number });
    $("#panel-form").appendChild($("#edit-form"));
    fillEditor(chans[0].number);
    fitNames();
    state.panelLast = JSON.stringify(editorSpec());
  } else if (chans.length) {
    $("#panel-title").textContent = T("bulk.title", { n: chans.length });
    bulkFields(chans, $("#panel-bulk"), true);
    fitNames();
  } else $("#panel-title").textContent = T("panel.show");
  if (key && same) { const el = $(key); if (el && el !== document.activeElement) el.focus(); }
  if (!same) $("#panel").scrollTop = 0;
}
// změna v panelu platí hned (událost change = výběr nebo opuštění políčka)
function panelCommit() {
  const c = state.info.channels.find((x) => x.number === state.editing);
  if (!c) return;
  const spec = editorSpec(), err = $("#panel-err");
  if (!spec) {
    // posun se teprve bude psát, nebo prázdná paměť ještě nemá kmitočet
    const later = parseMHz($("#f-freq").value) ? !$("#f-offset").value.trim() : c.empty && !$("#f-freq").value.trim();
    err.textContent = later ? "" : T("ed.bad_freq");
    return;
  }
  err.textContent = "";
  if (JSON.stringify(spec) === state.panelLast) return;
  let res;
  try { res = call("set_channel", state.editing, JSON.stringify(spec)); } catch (e) { res = { ok: false, error: String(e) }; }
  if (!res.ok) { err.textContent = res.error || "?"; return; }
  rememberTx(spec.duplex);
  state.panelLast = JSON.stringify(spec);
  swapRow(res.channel);
  toast(T("ed.saved", { n: res.channel.number }));
}
// vymění jen jeden řádek: celá nová tabulka by spolkla klik na jiný kanál,
// kterým se políčko v panelu právě opouští
function swapRow(ch) {
  const i = state.info.channels.findIndex((x) => x.number === ch.number);
  state.info.channels[i] = ch;
  state.dirty = true;
  const tr = $(`#mem-table tbody tr[data-n="${ch.number}"]`);
  const hadExtra = state.info.features.extra_cols.length > 0;
  if (!tr || !hadExtra || !inGroup(ch)) { setTimeout(renderTable, 0); return; }
  const tmp = document.createElement("tbody");
  tmp.innerHTML = memRow(ch);
  tr.replaceWith(tmp.firstElementChild);
  renderMemCount();
  renderGroups();
  renderTitle();
  setTimeout(() => renderSel(grids.mem), 0);
}

function histWire() {
  $("#mem-undo").addEventListener("click", () => historyStep(-1));
  $("#mem-redo").addEventListener("click", () => historyStep(1));
  $("#chg-btn").addEventListener("click", openChanges);
  $("#chg-close").addEventListener("click", () => $("#chg-dlg").close());
  $("#show-panel").addEventListener("change", (e) => {
    localStorage.setItem("kreeket.panel", e.target.checked ? "1" : "0");
    if (state.info) renderTable();
  });
  for (const mq of [panelMq, matchMedia("(min-width: 1800px)")]) {
    mq.addEventListener("change", () => { if (state.info) renderTable(); });
  }
  for (const i of ["#f-name", "#f-freq"]) $(i).addEventListener("input", fitNames);
  $("#edit-form").addEventListener("change", () => { if (inPanel()) { fitNames(); panelCommit(); } });
}
