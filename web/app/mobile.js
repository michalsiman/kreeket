// KREEKET – chování mobilního rozložení (Android aplikace i web na telefonu)
// Copyright (C) 2026 OK1SIM – GPLv3
// Seznam kanálů jako dvouřádkové položky: klepnutí = úprava, podržení nebo
// klepnutí na číslo = výběr (lišta akcí dole). Vzhled je v mobile.css.
"use strict";
const mobMq = matchMedia("(max-width: 760px)");
const isMob = () => mobMq.matches;
const icon = (id) => `<svg class="i" aria-hidden="true"><use href="#i-${id}"/></svg>`;

// položka seznamu: číslo, název a kmitočet, pod tím mód, posun, tón, výkon…
function mobRow(o) {
  if (o.empty) return `<div class="mr none"><span class="mr-n"><b>${o.n}</b>${icon("check")}</span><span>${esc(T("temp.pos_empty"))}</span></div>`;
  const meta = o.meta.filter(Boolean).map(esc).join(" · ");
  const zones = (o.zones || []).map((z) => `<span class="mr-z">${esc(z)}</span>`).join("");
  return `<div class="mr"><span class="mr-n"><b>${o.n}</b>${icon("check")}</span><div class="mr-b">`
    + (o.name ? `<div class="mr-1"><b>${esc(o.name)}</b><span class="fq">${esc(o.freq)}</span></div>`
      : `<div class="mr-1"><b class="fq">${esc(o.freq)}</b></div>`)
    + `<div class="mr-2">${meta}${zones}</div>`
    // poznámka má vlastní řádek, ať se neláme uprostřed
    + `${o.note ? `<div class="mr-2 nt">${esc(o.note)}</div>` : ""}${o.extra ? `<div class="mr-3">${esc(o.extra)}</div>` : ""}</div></div>`;
}
function mobChan(c, selected, note, extra) {
  const off = c.duplex && c.duplex !== "split" && c.duplex !== "off" && c.offset ? c.duplex + shortMHz(c.offset) : (c.duplex === "split" ? "TX " : "") + dupText(c);
  return `<tr class="${selected ? "sel" : ""}${isChanged(c) ? " chg" : ""}" data-n="${c.number}"><td>`
    + mobRow({ n: c.number, empty: c.empty, name: c.name, freq: mhz(c.freq), zones: c.zones, extra, note,
      meta: c.empty ? [] : [c.mode, off, toneText(c), c.power] }) + "</td></tr>";
}
// volby ovladače na třetím řádku; vypnuté se neukazují
function mobExtra(c, cols) {
  return cols.map((x) => {
    const e = (c.extra || []).find((y) => y.name === x.name);
    if (!e || e.value === false || e.value === "" || e.value === "—" || e.value === "Off" || e.value === "AUTO") return "";
    return e.kind === "bool" ? (x.short || x.label) : `${x.short || x.label} ${e.value}`;
  }).filter(Boolean).join(" · ");
}

// ---------- výběr ----------
const mobGrid = () => (state.page === "mem" && state.info ? grids.mem : state.page === "scr" ? grids.scr : null);
function mobTap(g, target, num, onNum) {
  if (g.sel.size || onNum) {
    if (g.sel.has(num)) g.sel.delete(num); else g.sel.add(num);
    g.anchor = num;
    renderSel(g);
  } else openEditor(num, target);
}
function mobHold(g, num) { g.sel.add(num); g.anchor = num; renderSel(g); }
function mobSel() {
  const g = mobGrid();
  const n = isMob() && g ? g.sel.size : 0;
  $("#app").classList.toggle("selecting", n > 0);
  $("#m-selbar").hidden = !n;
  $("#m-sel-n").textContent = String(n);
  $("#m-fab").hidden = !(state.page === "mem" && state.info) || n > 0;
  $("#page-mem").classList.toggle("has-fab", !$("#m-fab").hidden);
  $("#page-scr").classList.toggle("none", !state.scr.length);
  // počítač: lišta úprav se při výběru podbarví
  if (g) $(g.info).closest(".act").classList.toggle("on", g.sel.size > 0);
}
function mobSelAll() { const g = mobGrid(); g.sel = new Set(visibleNums(g)); renderSel(g); }

// ---------- horní lišta ----------
function mobTitle() {
  const p = state.page, f = state.info && state.info.features;
  const onImage = p === "mem" || p === "radio";
  $("#subtitle").innerHTML = onImage && f
    ? `<span>${esc(`${f.vendor} ${f.model}`.trim())}</span>`
      + (state.dirty ? `<span> · </span><span class="unsaved">${esc(T("app.unsaved"))}</span>` : "") : "";
  $("#save-btn").classList.toggle("unsaved", !!state.dirty);
  $("#top").classList.toggle("no-image", !state.info);
  $("#top").classList.toggle("no-sub", !(onImage && f));
  $("#top").classList.toggle("on-models", p === "models");
  $("#m-back").hidden = !(p === "blocks" || p === "models");
  $("#m-more").hidden = !mobMenu().length;
}
function mobMenu() {
  if (state.page === "mem" || state.page === "radio") {
    return [
      ["web.new_nav", () => showPage("models")],
      ["app.open_image", () => $("#file-in").click()],
      ["app.save_image", state.info ? saveImage : null],
      ...(state.hist.undo || state.hist.redo || state.hist.on ? [null,
        ["hist.undo", state.hist.undo ? () => historyStep(-1) : null],
        ["hist.redo", state.hist.redo ? () => historyStep(1) : null],
        ["hist.title", state.hist.on ? openChanges : null]] : []),
      ...(state.page === "mem" && state.info ? [null, ["web.m_selall", mobSelAll],
        ...(zonesInfo().supported ? [["zone.btn", openZones]] : [])] : []),
    ];
  }
  if (state.page === "scr" && state.scr.length) return [["web.m_selall", mobSelAll], null, ["temp.clear", scrClear]];
  if (state.page === "blocks") return [["blk.update", updateBlocks], ["blk.from_file", () => $("#blk-file").click()]];
  return [];
}
// Zpět o úroveň výš; false = není kam (řeší volající)
function mobBack() {
  const g = mobGrid();
  if (isMob() && g && g.sel.size) { g.sel.clear(); renderSel(g); return true; }
  if (state.page === "blocks") {
    const pg = $("#page-blocks");
    if (isMob() && pg.classList.contains("detail")) { pg.classList.remove("detail"); return true; }
    showPage("scr");
    return true;
  }
  if (state.page === "models" && state.modelVendor) { state.modelVendor = null; $("#model-search").value = ""; renderModels(); return true; }
  if (state.page === "models") { showPage("mem"); return true; }
  return false;
}
function mobWire() {
  $("#m-back").addEventListener("click", mobBack);
  $("#m-more").addEventListener("click", () => showMenu(mobMenu(), 0, 0));
  $("#ctx-scrim").addEventListener("click", closeCtx);
  $("#m-fab").addEventListener("click", () => {
    const n = state.kw.free_slot();
    if (state.info.channels.some((c) => c.number === n && c.empty)) openEditor(n);
    else toast(T("web.m_full"), true);
  });
  const act = (mem, scr) => () => (state.page === "scr" ? scr : mem)();
  $("#m-sel-x").addEventListener("click", mobBack);
  $("#m-sel-edit").addEventListener("click", act(() => $("#mem-edit").click(), () => $("#scr-edit").click()));
  $("#m-sel-up").addEventListener("click", act(() => memOp("move", -1), () => scrOp("move", -1)));
  $("#m-sel-down").addEventListener("click", act(() => memOp("move", 1), () => scrOp("move", 1)));
  $("#m-sel-del").addEventListener("click", act(() => memOp("erase"), () => scrOp("delete")));
  $("#m-sel-more").addEventListener("click", () => { 
    const g = mobGrid();
    // co už je na liště (Upravit, posun, vyprázdnit, zrušit), se v nabídce neopakuje
    const bar = /(ed\.(edit|move_up|move_down|erase|delete|clear_sel))$/;
    const items = ctxItems(g, Math.min(...g.sel)).filter((it) => it && !(typeof it[0] === "string" && !it[2] && bar.test(it[0])) && it[1] !== openBulk);
    showMenu([["web.m_selall", mobSelAll], ...items], 0, 0);
  });
  $("#rcfg-groups").addEventListener("click", (e) => {
    const h = e.target.closest(".rcfg-card > h3");
    if (!h) return;
    const open = h.parentElement.classList.toggle("open");
    if (open) state.rcfgOpen.add(h.textContent); else state.rcfgOpen.delete(h.textContent);
  });
  $("#rcfg-groups").addEventListener("keydown", (e) => {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches(".rcfg-card > h3")) { e.preventDefault(); e.target.click(); }
  });
  // otočení / rozdělená obrazovka: přepnout rozložení
  mobMq.addEventListener("change", () => {
    if (state.info) renderTable();
    renderScratch();
    showPage(state.page);
  });
}
