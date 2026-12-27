# KREEKET Web - test v prohlížeči (headless Chrome přes DevTools protokol)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING).
"""Otevře sestavený web v headless Chrome a projde hlavní funkce: start,
otevření obrazu, úprava kanálu, uložení a znovuotevření, knihovna bloků,
vložení bloku, nový obraz podle modelu, jazyky; hlídá chyby v konzoli.

    pip install websocket-client
    python web/test_web.py web/_site [složka_pro_snímky]
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else None

# vzorek bloku (pro „blok ze souboru“) z blocks.zip sestaveného webu
import zipfile  # noqa: E402
with zipfile.ZipFile(os.path.join(SITE, "blocks.zip")) as _z:
    _name = sorted(n for n in _z.namelist() if n.endswith(".json") and "/blocks/" in n)[0]
    BLOCK_JSON = _z.read(_name).decode("utf-8")
sys.path.insert(0, ROOT)
from chirp.okui import theme as _theme  # noqa: E402
NORD_BG = _theme.NORD["BG"]


def state_page(ev):
    return ev("state.page")
CHROME = os.environ.get("CHROME", "google-chrome")
if OUT:
    os.makedirs(OUT, exist_ok=True)
work = tempfile.mkdtemp(prefix="kreeket-webtest-")
site = os.path.join(work, "site")
shutil.copytree(SITE, site)
shutil.copy(os.path.join(ROOT, "tests", "images", "Baofeng_UV-5R.img"),
            os.path.join(site, "test.img"))
# obraz UV-5R Mini uložený s modelem „Open-UV5R-Mini“ (zóny)
with open(os.path.join(ROOT, "tests", "images", "Baofeng_UV-5R_Mini.img"), "rb") as _f:
    _raw = _f.read().split(b"\x00\xffchirp\xeeimg\x00\x01")[0]
with open(os.path.join(site, "test-open.img"), "wb") as _f:
    _f.write(_raw + b"\x00\xffchirp\xeeimg\x00\x01" + base64.b64encode(json.dumps({
        "rclass": "UV5RMiniOpen", "vendor": "Baofeng", "model": "UV-5R Mini",
        "variant": "Open-UV5R-Mini", "chirp_version": "daily-20260101"}).encode()))

srv = subprocess.Popen([sys.executable, "-m", "http.server", "8766", "--bind", "127.0.0.1"],
                       cwd=site, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
chrome = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
                           "--remote-debugging-port=9333", f"--user-data-dir={work}/prof",
                           "--window-size=1320,840", "about:blank"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
fails, logs = [], []
try:
    for _ in range(100):
        try:
            tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json/list"))
            page = [t for t in tabs if t["type"] == "page"][0]
            break
        except Exception:
            time.sleep(0.2)
    ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=120)
    seq = [0]

    def send(method, **params):
        seq[0] += 1
        mid = seq[0]
        ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})
            m = msg.get("method", "")
            if m == "Runtime.consoleAPICalled":
                txt = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"]["args"])
                logs.append(f"[{msg['params']['type']}] {txt}")
            elif m == "Runtime.exceptionThrown":
                logs.append("[exception] " + json.dumps(msg["params"]["exceptionDetails"])[:500])
            elif m == "Log.entryAdded":
                e = msg["params"]["entry"]
                logs.append(f"[{e['level']}] {e.get('text','')}")

    def ev(expr, await_promise=True):
        r = send("Runtime.evaluate", expression=expr, awaitPromise=await_promise, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(json.dumps(r["exceptionDetails"])[:800])
        return r["result"].get("value")

    def shot(name):
        if not OUT:
            return
        time.sleep(0.4)
        r = send("Page.captureScreenshot", format="png")
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(base64.b64decode(r["data"]))

    def check(cond, what):
        print(("OK   " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    send("Runtime.enable"); send("Log.enable"); send("Page.enable")
    send("Emulation.setDeviceMetricsOverride", width=1320, height=840, deviceScaleFactor=1, mobile=False)
    t0 = time.time()
    send("Page.navigate", url="http://127.0.0.1:8766/index.html")
    ready = False
    for _ in range(600):
        if ev("!!document.querySelector('#app') && !document.querySelector('#app').hidden", False):
            ready = True
            break
        time.sleep(0.1)
    check(ready, f"aplikace naběhla ({time.time() - t0:.1f} s)")
    if not ready:                       # syntaktická chyba v app.js apod.
        print("\n".join(logs[-15:]))
        raise SystemExit(1)
    shot("01-start.png")
    ev("setLang('cs')")
    # úpravy v okně; panel vpravo zkouší test_history_web.py
    ev("localStorage.setItem('kreeket.panel','0')")
    shot("02-start-cs.png")
    # otevřít obraz
    ev("""(async()=>{const b=await (await fetch('test.img')).arrayBuffer();
          await openFile(new File([b],'Baofeng_UV-5R.img'));})()""")
    n = ev("state.info ? state.info.channels.filter(c=>!c.empty).length : -1")
    check(n == 37, f"obraz otevřen, obsazeno {n}")
    shot("03-memories.png")
    # úprava kanálu
    ev("openEditor(0)")
    shot("04-edit.png")
    ev("""document.querySelector('#f-name').value='WEBTEST';
          document.querySelector('#f-freq').value='145,6';
          document.querySelector('#f-tmode').value='TSQL';
          document.querySelector('#f-tmode').dispatchEvent(new Event('change'));
          document.querySelector('#f-ctone').value='123';
          document.querySelector('#f-save').click();""")
    c0 = ev("state.info.channels[0]")
    check(c0["name"] == "WEBTEST" and c0["freq"] == 145600000 and c0["tmode"] == "TSQL"
          and abs(c0["ctone"] - 123.0) < 0.01, f"kanál upraven: {c0['name']} {c0['freq']} {c0['tmode']} {c0['ctone']}")
    # uložit a znovu otevřít
    ln = ev("""(()=>{const p=state.kw.save_image(); const b=p.toJs(); p.destroy();
             window.__saved=b; return b.length;})()""")
    check(ln == 6661, f"uloženo {ln} B")
    ev("""(async()=>{state.dirty=false; await openFile(new File([window.__saved],'re.img'));})()""")
    c0 = ev("state.info.channels[0]")
    check(c0["name"] == "WEBTEST" and c0["freq"] == 145600000, "uložený obraz po znovuotevření sedí")
    # výběr řádků a kontextové menu (skutečné události myši přes CDP)
    def click_row(num, button="left", count=1, modifiers=0, table="#mem-table"):
        r = ev(f"""(()=>{{const tr=document.querySelector('{table} tbody tr[data-n="{num}"]');
                 tr.scrollIntoView({{block:'center'}}); const b=tr.getBoundingClientRect();
                 return [b.left+60, b.top+b.height/2];}})()""")
        for typ in ("mousePressed", "mouseReleased"):
            send("Input.dispatchMouseEvent", type=typ, x=r[0], y=r[1], button=button,
                 clickCount=count, modifiers=modifiers)
        return r
    def names(lo, hi):
        return ev(f"state.info.channels.filter(c=>c.number>={lo}&&c.number<={hi}).map(c=>c.empty?'':c.name)")
    before = names(25, 31)
    click_row(26)
    click_row(28, modifiers=8)            # Shift = rozsah 26–28
    check(ev("[...grids.mem.sel].sort((a,b)=>a-b).join(',')") == "26,27,28", "výběr Shift+klik 26–28")
    click_row(27, button="right")
    check(not ev("document.querySelector('#ctx-menu').hidden") and ev("grids.mem.sel.size") == 3,
          "pravé tlačítko otevře menu a nechá výběr")
    shot("03b-context-menu.png")
    ev("$$('#ctx-menu button').find(b=>b.textContent.startsWith('↓')).click()")   # ↓ Dolů
    after = names(25, 31)
    check(after[1] == before[4] and after[2:5] == before[1:4] and ev("[...grids.mem.sel].join(',')") == "27,28,29",
          f"posun dolů: {after}")
    ev("memOp('move', -1)")
    check(names(25, 31) == before, "posun zpět nahoru")
    ev("grids.mem.sel=new Set([26]); memOp('insert')")
    check(names(26, 27) == ["", before[1]], "vložen prázdný řádek a zbytek posunut")
    ev("grids.mem.sel=new Set([26]); void memOp('delete_shift')")
    time.sleep(0.2)
    dlg = ev("[document.querySelector('#ask-dlg').open, !document.querySelector('#ask-chk-row').hidden]")
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='yes').click()")
    time.sleep(0.2)
    check(dlg == [True, True] and names(25, 31) == before,
          "smazat a posunout: dialog jako desktop (s „Příště neupozorňovat“), vrátí původní stav")
    ev("grids.mem.sel=new Set([30]); memOp('erase')")
    check(names(30, 31) == ["", before[6]], "vyprázdnit bez posunu")
    click_row(25, count=2)
    check(ev("document.querySelector('#edit-dlg').open && state.editing===25"), "dvojklik otevře úpravu")
    dups = ev("[...document.querySelector('#f-duplex').options].map(o=>[o.value,o.text])")
    check(dups and all(t not in ("—", "-", "") for _, t in dups)
          and dict(dups).get("", "").startswith("Simplex"),
          f"duplex: srozumitelné popisky bez samotné pomlčky {dups}")
    ev("""(()=>{const $=(s)=>document.querySelector(s); $('#f-freq').value='145.600';
        const d=$('#f-duplex'); d.value='-'; d.dispatchEvent(new Event('change'));
        $('#f-offset').value='0.6'; $('#f-offset').dispatchEvent(new Event('input'));})()""")
    h1 = ev("document.querySelector('#f-dup-hint').textContent")
    ev("""(()=>{const d=document.querySelector('#f-duplex'); d.value='tx'; d.dispatchEvent(new Event('change'));})()""")
    conv = ev("document.querySelector('#f-offset').value")
    lab = ev("document.querySelector('#l-offset span').textContent")
    ev("""(()=>{const o=document.querySelector('#f-offset'); o.value='144.4'; o.dispatchEvent(new Event('input'));})()""")
    h2 = ev("document.querySelector('#f-dup-hint').textContent")
    ev("document.querySelector('#f-save').click()")
    saved = ev("(()=>{const c=state.info.channels.find(x=>x.number===25); return [c.duplex,c.offset,localStorage.getItem('kreeket.txentry')]})()")
    check(h1 == "TX = 145.000 MHz" and conv == "145.00000" and lab.startswith("TX frekvence")
          and h2 == "posun −1.200 MHz" and saved == ["-", 1200000, "tx"],
          f"TX frekvence: přepočet, nápověda a uložení jako posun {[h1, conv, lab, h2, saved]}")
    openv = ev("(()=>{openEditor(25); return [document.querySelector('#f-duplex').value, document.querySelector('#f-offset').value]})()")
    check(openv == ["tx", "144.40000"], f"příště se otevře jako TX frekvence {openv}")
    ev("localStorage.removeItem('kreeket.txentry')")
    ev("document.querySelector('#edit-dlg').close()")
    # rozšířené sloupce
    check(not ev("document.querySelector('#show-extra').disabled"), "přepínač rozšířených sloupců je aktivní")
    check(ev("document.querySelector('#show-extra').checked"), "rozšířené sloupce jsou ve výchozím stavu zapnuté")
    ev("document.querySelector('#show-extra').checked=true; document.querySelector('#show-extra').dispatchEvent(new Event('change'))")
    xs = ev("$$('#mem-table thead th.x').map(t=>t.textContent)")
    check(len(xs) == 4 and xs[0] == "Přeskočit", f"rozšířené sloupce (první Scan skip): {xs}")
    # přepnutí jazyka přeloží i popisky dalších údajů, které dává jádro
    xl = ev("""(()=>{const x=()=>state.info.features.extra_cols.map(c=>c.label), r=[x()]; setLang('en'); r.push(x()); setLang('cs'); r.push(x()); return r;})()""")
    check("Přeskočit při skenování" in xl[0] and "Skip when scanning" in xl[1] and xl[2] == xl[0], f"jazyk: popisky dalších údajů {xl[0][:1]} → {xl[1][:1]}")
    ev("openEditor(25)")
    nx = ev("$$('#f-extra [data-i]').length")
    ev("""(()=>{const s=$$('#f-extra select').find(x=>[...x.options].some(o=>o.value==='Both'));
           s.value='Both'; document.querySelector('#f-save').click();})()""")
    pt = ev("state.info.channels.find(c=>c.number===25).extra.find(e=>e.name==='pttid').value")
    cell = ev("""(()=>{const tr=document.querySelector('#mem-table tbody tr[data-n="25"]');
               return [...tr.querySelectorAll('td.x')].map(t=>t.textContent).join('|');})()""")
    check(nx == 4 and pt == "Both" and "Both" in cell, f"rozšířená volba v editoru: PTT ID = {pt}, buňky {cell}")
    shot("03c-extra-cols.png")
    # Upravit vybrané… (hromadná úprava): výkon + Přeskočit u 26–28
    before_b = ev("state.info.channels.filter(c=>[26,27,28].includes(c.number)).map(c=>[c.name,c.freq,c.mode])")
    ev("grids.mem.sel=new Set([26,27,28]); renderSel(grids.mem); document.querySelector('#mem-edit').click()")
    bt = ev("[document.querySelector('#bulk-dlg').open, document.querySelector('#bulk-title').textContent, $$('#bulk-rows label.chk').length, $$('#bulk-rows select:disabled').length>0]")
    shot("03e-bulk.png")
    pw = ev("state.info.features.powers")
    cur_p = ev("state.info.channels.find(c=>c.number===26).power")
    pw = [x for x in pw if x != cur_p]          # pw[-1] = jiný výkon než teď
    ev(f"""(()=>{{const rows=state.bulkRows;
        const p=rows.find(r=>r.key==='power'); p.cb.checked=true; p.cb.dispatchEvent(new Event('change')); p.ctl.value={json.dumps(pw[-1])};
        const k=rows.find(r=>r.meta&&r.meta.name==='__skip'); k.cb.checked=true; k.cb.dispatchEvent(new Event('change')); k.ctl.value='1';
        document.querySelector('#bulk-apply').click();}})()""")
    after_b = ev("""state.info.channels.filter(c=>[26,27,28].includes(c.number)).map(c=>[c.power,
        c.extra.find(e=>e.name==='__skip').value, c.name, c.freq, c.mode])""")
    check(bt[0] and "3" in bt[1] and bt[2] >= 5 and bt[3]
          and not ev("document.querySelector('#bulk-dlg').open")
          and all(a[0] == pw[-1] and a[1] is True and a[2:] == b for a, b in zip(after_b, before_b)),
          f"Upravit vybrané: výkon a Přeskočit u 3 kanálů, zbytek beze změny {bt} {after_b}")
    ev("grids.mem.sel=new Set([26,27]); renderSel(grids.mem)")
    click_row(26, button="right")
    ctx = ev("$$('#ctx-menu button').map(b=>b.textContent)")
    ev("closeCtx()")
    check(any("Upravit vybrané" in x and "(2)" in x for x in ctx), f"kontextové menu nabízí Upravit vybrané {ctx[:3]}")
    # lišta tlačítek v Pamětech (jako desktop)
    ev("grids.mem.sel=new Set([26]); renderSel(grids.mem)")
    nm = ev("state.info.channels.find(c=>c.number===26).name")
    ev("document.querySelector('#mem-up').click()")
    moved = ev("state.info.channels.find(c=>c.number===25).name") == nm
    ev("document.querySelector('#mem-down').click()")
    back = ev("state.info.channels.find(c=>c.number===26).name") == nm
    ev("document.querySelector('#mem-clearsel').click()")
    check(moved and back and ev("grids.mem.sel.size") == 0, "lišta Pamětí: nahoru/dolů/zrušit výběr")
    tw = ev("document.querySelector('#mem-table thead th:nth-child(3)').offsetWidth")
    check(tw < 140, f"sloupce těsné podle obsahu (RX {tw}px)")
    # zaškrtávací pole v 1. sloupci (jako na desktopu)
    ev("grids.mem.sel.clear(); renderSel(grids.mem)")
    ev("$$('#mem-table tbody tr')[0].querySelector('input.rc').click()")
    ev("$$('#mem-table tbody tr')[2].querySelector('input.rc').click()")
    n2 = ev("grids.mem.sel.size")
    ev("$$('#mem-table tbody tr')[0].querySelector('input.rc').click()")
    n1 = ev("grids.mem.sel.size")
    chk = ev("$$('#mem-table tbody tr')[2].querySelector('input.rc').checked")
    check(n2 == 2 and n1 == 1 and chk, f"zaškrtávání řádků přidává/ubírá ({n2}, {n1})")
    ev("document.querySelector('#mem-table thead input.chk-all').click()")
    allv = ev("grids.mem.sel.size === $$('#mem-table tbody tr').length && grids.mem.sel.size > 1")
    ev("document.querySelector('#mem-table thead input.chk-all').click()")
    check(allv and ev("grids.mem.sel.size") == 0, "zaškrtnutí v záhlaví vybere/zruší všechny zobrazené")
    ev("$$('#mem-table tbody tr')[1].querySelector('input.rc').click()")
    shot("03d-checkboxes.png")
    ev("grids.mem.sel.clear(); renderSel(grids.mem)")
    # nastavení rádia
    ev("showPage('radio')")
    cards = ev("$$('#rcfg-groups .rcfg-card').length")
    nin = ev("$$('#rcfg-groups [data-id]').length")
    check(cards >= 4 and nin > 50, f"nastavení rádia: {cards} skupin, {nin} polí")
    shot("05-radio-settings.png")
    ev("""(()=>{const el=$$('#rcfg-groups input[type=number]')[0]; window.__rsLabel=el.closest('label').querySelector('span').textContent;
           el.value='5'; el.dispatchEvent(new Event('change',{bubbles:true}));
           document.querySelector('#rcfg-save').click();})()""")
    ev("renderSettings()")
    v = ev("$$('#rcfg-groups input[type=number]')[0].value")
    check(v == "5" and ev("state.dirty"), f"nastavení změněno a uloženo do obrazu: {ev('window.__rsLabel')} = {v}")
    ev("""(()=>{const el=$$('#rcfg-groups input[type=number]')[0]; el.value='99';
           el.dispatchEvent(new Event('change',{bubbles:true}));})()""")
    check(ev("$$('#rcfg-groups input[type=number]')[0].value") != "99", "neplatná hodnota se odmítne a vrátí")
    # neuložená změna nastavení se při odchodu ze stránky propíše do obrazu
    ev("""(()=>{const el=$$('#rcfg-groups input[type=number]')[0];
           el.value='6'; el.dispatchEvent(new Event('change',{bubbles:true}));})()""")
    ev("showPage('mem'); showPage('radio')")
    check(ev("$$('#rcfg-groups input[type=number]')[0].value") == "6" and not ev("state.rcfgPending"),
          "změna nastavení se při odchodu ze stránky uloží do obrazu i bez tlačítka")
    ev("showPage('mem')")
    # rádio přes kabel: emulátor UV-5R místo skutečného portu
    with open(os.path.join(ROOT, "web", "test_fake_uv5r.js"), encoding="utf-8") as f:
        ev(f.read() + "; window.FakeUV5RPort = FakeUV5RPort; true")
    check(ev("serialSupported() || typeof WebAssembly.Suspending === 'function'"), "JSPI k dispozici")
    ev("""(async()=>{const b=new Uint8Array(await (await fetch('test.img')).arrayBuffer());
          window.__fake = new FakeUV5RPort(b);
          window.__fake.getInfo = () => ({usbVendorId: 0x1a86, usbProductId: 0x7523});
          window.__granted = []; window.__picks = 0;
          localStorage.removeItem('kreeket.port');
          Object.defineProperty(navigator, 'serial', {configurable: true, value: {
            requestPort: async () => { window.__picks++; window.__granted = [window.__fake]; return window.__fake; },
            getPorts: async () => window.__granted}});
          state.dirty = false; })()""")
    # model je známý z otevřeného obrazu → „Načíst z rádia“ rovnou čte
    ev("openRw('read')")
    check(ev("document.querySelector('#rw-dlg').open") and ev("window.__fake.reads") == 0
          and ev("window.__picks") == 0 and ev("document.querySelector('#rw-model-box').hidden"),
          "Načíst z rádia: nejdřív dialog se známým modelem, port ani čtení se nespustí samy")
    t1 = time.time()
    ev("runRw()")
    n = ev("state.info ? state.info.channels.filter(c=>!c.empty).length : -1")
    reads = ev("window.__fake.reads")
    check(n == 37 and reads > 90, f"čtení z rádia kabelem bez výběru modelu: {n} kanálů, {reads} bloků, {time.time() - t1:.1f} s")
    check(not ev("document.querySelector('#rw-dlg').open"), "dialog čtení se sám zavřel")
    check(ev("window.__picks") == 1, "port vybrán jednou")
    ev("openEditor(5)")
    ev("""document.querySelector('#f-name').value='CABLE';
          document.querySelector('#f-freq').value='433.5';
          document.querySelector('#f-save').click();""")
    ev("openRw('write')")
    shot("04c-write-dialog.png")
    t1 = time.time()
    ev("runRw()")
    writes = ev("window.__fake.writes")
    check(writes > 50 and not ev("document.querySelector('#rw-dlg').open"),
          f"zápis do rádia kabelem: {writes} bloků, {time.time() - t1:.1f} s")
    ev("openRw('read'); runRw()")
    c5 = ev("state.info.channels.find(c=>c.number===5)")
    check(c5["name"] == "CABLE" and c5["freq"] == 433500000,
          f"po zápisu a novém čtení kanál 5 = {c5['name']} {c5['freq']}")
    check(ev("window.__picks") == 1, "zapamatovaný port – prohlížeč se znovu neptal")
    # chyba při výběru portu se ukáže (dřív „nic se nestalo“); zrušení zůstane tiché
    ev("""window.__origReq = navigator.serial.requestPort; window.__origGet = navigator.serial.getPorts;
          navigator.serial.getPorts = async () => [];
          navigator.serial.requestPort = async () => { throw new DOMException('Must be handling a user gesture', 'SecurityError'); };""")
    ev("openRw('write'); runRw()")
    err = ev("document.querySelector('#rw-err').textContent")
    ev("navigator.serial.requestPort = async () => { throw new DOMException('No port selected', 'NotFoundError'); }")
    ev("runRw()")
    err2 = ev("document.querySelector('#rw-err').textContent")
    ev("""navigator.serial.requestPort = window.__origReq; navigator.serial.getPorts = window.__origGet;
          document.querySelector('#rw-dlg').close()""")
    check("gesture" in err and err2 == "", f"chyba portu viditelná, zrušení tiché ({err!r}, {err2!r})")
    # bez obrazu, jen s naposledy použitým modelem → výběr s předvolbou, nic se nečte
    r0 = ev("window.__fake.reads")
    ev("localStorage.setItem('kreeket.model', currentIdent()); window.__saveInfo = state.info; state.info = null; openRw('read')")
    time.sleep(0.3)
    pre = ev("document.querySelector('#rw-model').value")
    check(not ev("document.querySelector('#rw-model-box').hidden") and pre == ev("localStorage.getItem('kreeket.model')")
          and ev("window.__fake.reads") == r0, f"bez obrazu: zeptá se na model (předvybrán {pre}), nečte hned")
    ev("document.querySelector('#rw-dlg').close(); state.info = window.__saveInfo")
    # bez obrazu a bez uloženého modelu → ukáže se výběr modelu
    ev("localStorage.removeItem('kreeket.model'); window.__saveInfo = state.info; state.info = null; openRw('read', {noAuto: true})")
    check(not ev("document.querySelector('#rw-model-box').hidden"), "bez známého modelu se nabídne výběr")
    shot("04b-read-pick.png")
    ev("document.querySelector('#rw-dlg').close(); state.info = window.__saveInfo")
    # bloky
    # menu jako na desktopu: Paměti, Rádio, Dočasný seznam…; knihovna bloků je v Dočasném seznamu
    navs = ev("$$('button.nav').map(b=>b.dataset.page)")
    check(navs == ["mem", "radio", "scr", "settings"], f"pořadí menu jako desktop: {navs}")
    # Nastavení programu dole v menu, O programu jako jeho záložka
    low = ev("""(()=>{const s=document.querySelector('button.nav[data-page=settings]').getBoundingClientRect();
      const r=document.querySelector('button.nav[data-page=scr]').getBoundingClientRect();
      return s.top - r.bottom;})()""")
    ev("showPage('settings'); document.querySelector('#page-settings .set-tab[data-tab=about]').click()")
    act = ev("[state.page, (document.querySelector('button.nav.active')||{}).dataset.page, "
             "(document.querySelector('#page-about .set-tab.active')||{}).dataset.tab]")
    check(low > 200 and act == ["about", "settings", "about"],
          f"Nastavení dole v menu (mezera {low} px), O programu je záložka Nastavení {act}")
    ev("document.querySelector('#page-about .set-tab[data-tab=settings]').click()")
    check(ev("state.page") == "settings", "záložka zpět na Nastavení")
    tops = ev("$$('#top .actions button:not(.m-only)').map(b=>b.id)")
    check(tops == ["new-btn", "open-btn", "save-btn", "read-btn", "write-btn"], f"horní lišta jako desktop: {tops}")
    vis = {}
    for pg in ("mem", "radio", "scr", "settings"):
        ev(f"showPage('{pg}')")
        vis[pg] = ev("!!document.querySelector('#write-btn').offsetParent")
    check(vis == {"mem": True, "radio": True, "scr": False, "settings": False},
          f"čtení/zápis rádia vidět v Pamětech i Rádiu, jinde ne: {vis}")
    ev("showPage('scr'); document.querySelector('#scr-lib').click()")
    act = ev("(document.querySelector('button.nav.active')||{}).dataset.page")
    check(ev("state.page") == "blocks" and act == "scr", f"knihovna bloků z Dočasného seznamu (aktivní: {act})")
    ev("document.querySelector('#blk-back').click()")
    check(ev("state.page") == "scr", "zpět z knihovny do Dočasného seznamu")
    ev("showPage('blocks')")
    for _ in range(200):
        if ev("state.blocksLoaded", False):
            break
        time.sleep(0.1)
    nb = ev("document.querySelectorAll('#blk-list .item').length")
    check(nb > 5, f"knihovna bloků: {nb} bloků")
    ev("showBlock('repeaters-cz-online')")
    online = ev("[!!document.querySelector('#blk-online'), document.querySelector('#blk-detail .insert-row').textContent.length > 10]")
    check(online == [False, True], f"online blok smoce: v prohlížeči jen odkaz na desktop/aplikaci {online}")
    ev("showBlock('pmr446')")
    shot("05-blocks.png")
    ev("document.querySelector('#blk-start').value='100'; document.querySelector('#blk-insert').click()")
    pm = ev("state.info.channels.filter(c=>c.number>=100&&c.number<116&&c.name.startsWith('PMR')).length")
    check(pm == 16, f"PMR446 vloženo do pamětí 100–115: {pm}")
    # --- dočasný seznam ---
    ev("localStorage.removeItem('kreeket.scratch'); setScratch(call('scratch_restore','[]').items)")
    ev("showBlock('pmr446'); document.querySelector('#blk-to-scr').click()")
    time.sleep(0.2)
    check(ev("state.scr.length") == 16 and len(ev("localStorage.getItem('kreeket.scratch')") or "") > 100,
          f"blok do dočasného seznamu: {ev('state.scr.length')} položek, uloženo v prohlížeči")
    ev("showPage('scr')")
    check(ev("document.querySelector('#scr-nav-n').textContent") == "16", "počet v menu u Dočasného seznamu")
    ev("document.querySelector('#scr-filter').value='PMR 1'; renderScratch()")
    nf = ev("$$('#scr-table tbody tr').length")
    ev("document.querySelector('#scr-filter').value='PM'; renderScratch()")
    n2 = ev("$$('#scr-table tbody tr').length")
    ev("document.querySelector('#scr-filter').value=''; renderScratch()")
    check(nf == 8 and n2 == 16, f"filtr dočasného seznamu od 3 znaků: 'PMR 1' → {nf}, 'PM' → {n2}")
    sn = lambda: ev("state.scr.map(c=>c.name)")
    b0 = sn()
    click_row(2, table="#scr-table")
    click_row(3, modifiers=8, table="#scr-table")
    click_row(3, button="right", table="#scr-table")
    items = ev("$$('#ctx-menu button').map(b=>b.textContent)")
    check(len(items) == 5 and not ev("document.querySelector('#ctx-menu').hidden"), f"menu dočasného seznamu: {items}")
    shot("10-scratch-ctx.png")
    ev("closeCtx(); document.querySelector('#scr-down').click()")
    a0 = sn()
    check(a0[1] == b0[3] and a0[2:4] == b0[1:3] and ev("[...grids.scr.sel].join(',')") == "3,4", f"posun v dočasném seznamu: {a0[:5]}")
    ev("document.querySelector('#scr-up').click()")
    check(sn() == b0, "posun zpět")
    ev("grids.scr.sel=new Set([1]); openEditor(1,'scr')")
    ev("""document.querySelector('#f-name').value='SCRTEST'; document.querySelector('#f-save').click();""")
    check(ev("state.scr[0].name") == "SCRTEST" and "SCRTEST" in ev("localStorage.getItem('kreeket.scratch')"),
          "úprava položky dočasného seznamu (i v uloženém stavu)")
    check("16" in ev("document.querySelector('#scr-insert-lbl').textContent") or
          "1" in ev("document.querySelector('#scr-insert-lbl').textContent"), "věta „vložit N“ podle výběru")
    # vložení do obsazeného místa → dotaz → posunout
    ev("grids.scr.sel.clear(); renderSel(grids.scr); document.querySelector('#scr-pos').value='100'; document.querySelector('#scr-insert').click()")
    time.sleep(0.2)
    asked = ev("document.querySelector('#ask-dlg').open && document.querySelector('#ask-text').textContent")
    shot("11-conflict.png")
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='shift').click()")
    time.sleep(0.3)
    c100, c116 = ev("[state.info.channels.find(c=>c.number===100).name, state.info.channels.find(c=>c.number===116).name]")
    check(bool(asked) and c100 == "SCRTEST" and c116.startswith("PMR"), f"kolize: dotaz a posun ({c100} na 100, {c116} na 116)")
    # z pamětí do dočasného seznamu (na začátek)
    ev("showPage('mem'); grids.mem.sel=new Set([25]); void addToScratch('mem')")
    time.sleep(0.2)
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='start').click()")
    time.sleep(0.2)
    nm25 = ev("state.info.channels.find(c=>c.number===25).name")
    check(ev("state.scr.length") == 17 and ev("state.scr[0].name") == nm25, f"paměť 25 ({nm25}) zkopírována na začátek dočasného seznamu")
    click_row(25, button="right")
    lab = ev("$$('#ctx-menu button').map(b=>b.textContent).find(t=>t.includes('17'))")
    check(bool(lab), f"menu pamětí: {lab}")
    ev("closeCtx()")
    # import seznamu kmitočtů
    ev("""void scrImport(new File(['145.500\\n433.500 TEST'], 'freq.txt'))""")
    time.sleep(0.3)
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='end').click()")
    time.sleep(0.3)
    check(ev("state.scr.length") == 19, f"import .txt do dočasného seznamu: {ev('state.scr.length')}")
    # oprava z revize: kopie prázdné paměti nesmí seznam vymazat (ani přes „nahradit“)
    n_before = ev("state.scr.length")
    empty_num = ev("state.info.channels.find(c=>c.empty).number")
    ev(f"showPage('mem'); grids.mem.sel=new Set([{empty_num}]); void addToScratch('mem')")
    time.sleep(0.2)
    check(not ev("document.querySelector('#ask-dlg').open") and ev("state.scr.length") == n_before,
          "kopie prázdné paměti: bez dotazu, dočasný seznam zůstal")
    # oprava z revize: „vložit sem“ vkládá od kliknutého řádku, ne od začátku výběru
    ev("grids.mem.sel=new Set([50,51,52]); renderSel(grids.mem); grids.scr.sel=new Set([1]); renderSel(grids.scr)")
    one = ev("state.scr[0].name")
    ev("openCtx(grids.mem, 200, 200, 52); $$('#ctx-menu button').find(b=>b.textContent.includes('(1)')).click()")
    time.sleep(0.2)
    if ev("document.querySelector('#ask-dlg').open"):
        ev("$$('#ask-btns button').find(b=>b.dataset.id==='overwrite').click()")
        time.sleep(0.2)
    got = ev("[state.info.channels.find(c=>c.number===50).name, state.info.channels.find(c=>c.number===52).name]")
    check(got[1] == one and got[0] != one, f"vložit sem = kliknutý řádek 52 ({got})")
    ev("grids.scr.sel.clear()")
    # oprava z revize: výběr skrytý filtrem se zruší
    ev("showPage('scr'); grids.scr.sel=new Set([5]); document.querySelector('#scr-filter').value='zzzzz'; renderScratch()")
    check(ev("grids.scr.sel.size") == 0, "řádek skrytý filtrem není vybraný")
    ev("document.querySelector('#scr-filter').value=''; renderScratch()")
    # Delete v dočasném seznamu a vymazání celého seznamu
    ev("showPage('scr'); grids.scr.sel=new Set([19]); document.dispatchEvent(new KeyboardEvent('keydown',{key:'Delete'}))")
    check(ev("state.scr.length") == 18, "klávesa Delete v dočasném seznamu")
    ev("void scrClear()")
    time.sleep(0.2)
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='yes').click()")
    time.sleep(0.2)
    check(ev("state.scr.length") == 0 and not ev("document.querySelector('#scr-empty').hidden"), "vymazání celého dočasného seznamu")
    # knihovna bloků jako desktop: stav, „jen RX“, Místo; Aktualizovat z GitHubu
    ev("showPage('blocks')")
    time.sleep(0.3)
    st = ev("document.querySelector('#blk-status').textContent")
    ev("showBlock('pmr446')")
    ths = ev("$$('#blk-detail th').map(t=>t.textContent)")
    check(st.startswith("Bloků:") and "Místo" in ths and len(ths) == 8, f"knihovna bloků: {st} | {ths}")
    ev(f"""window.__f = window.fetch; window.fetch = async (u) => {{
        if (String(u).includes('api.github.com')) return new Response(JSON.stringify({{tree:[
          {{type:'blob', path:'blocks/cz/test-novy.json'}}, {{type:'blob', path:'blocks/_template.json'}}]}}));
        if (String(u).includes('raw.githubusercontent.com')) return new Response({json.dumps(BLOCK_JSON.replace('"id": "', '"id": "gh-', 1))});
        return window.__f(u); }}""")
    ev("updateBlocks()")
    ev("window.fetch = window.__f")
    st2 = ev("document.querySelector('#blk-status').textContent")
    check(ev("state.blockMeta.n") == 1 and st2.startswith("Bloků: 1"), f"Aktualizovat bloky z GitHubu: {st2}")
    ev("state.blocksLoaded=false; state.blocksPromise=null; ensureBlocks()")
    # blok ze souboru
    ev(f"loadBlockFile(new File([{json.dumps(BLOCK_JSON)}], 'muj-blok.json'))")
    time.sleep(0.3)
    check(ev("$$('#blk-list .item .meta').some(m=>m.textContent.includes('📄'))") and state_page(ev) == "blocks",
          "blok ze souboru se načetl a je označený")
    # témata z desktopu
    ev("{const s=document.querySelector('#theme-sel'); s.value='nord'; s.dispatchEvent(new Event('change'))}")
    bg = ev("getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()")
    nth = ev("document.querySelector('#theme-sel').options.length")
    check(ev("document.documentElement.dataset.theme") == "nord" and bg.lower() == NORD_BG.lower() and nth == 11,
          f"téma Nord ({bg}), témat v nabídce: {nth}")
    shot("12-nord.png")
    ev("{const s=document.querySelector('#theme-sel'); s.value='auto'; s.dispatchEvent(new Event('change'))}")
    # novinky v O programu (česky)
    ev("setLang('cs'); showPage('about')")
    nb = ev("JSON.parse(state.kw.whatsnew()).bullets.length")
    nli = ev("$$('#whatsnew li').length")
    check(nb >= 1 and nli == nb, f"novinky v O programu ({nli} z {nb})")
    # univerzální seznam (CSV)
    ev("state.dirty=false; showPage('models'); document.querySelector('#new-csv').click()")
    nm = ev("state.info.name")
    head = ev("(()=>{const p=state.kw.save_image(); const b=p.toJs(); p.destroy(); return new TextDecoder().decode(b.slice(0,8));})()")
    check(nm.endswith(".csv") and head.startswith("Location"), f"univerzální seznam: {nm}, uloží se jako CSV ({head})")
    xs = ev("$$('#mem-table thead th.x').map(t=>t.textContent)")
    check(xs == ["Přeskočit"] and not ev("document.querySelector('#show-extra').disabled"),
          f"CSV seznam: rozšířený sloupec jen Scan skip ({xs})")
    check(not ev("document.querySelector('#hide-empty').checked") and ev("$$('#mem-table tbody tr').length") > 100,
          "nový CSV seznam ukazuje prázdné řádky k úpravě")
    ev("openRw('write')")
    check(not ev("document.querySelector('#rw-dlg').open") and "CSV" in ev("document.querySelector('#toast').textContent")
          and ev("currentIdent()") is None, "CSV seznam: zápis do rádia srozumitelně odmítnut, čtení nebere CSV jako model")
    # nový obraz podle modelu
    ev("showPage('models')")
    time.sleep(0.5)
    nbr = ev("$$('#model-list button[data-vendor]').length")
    ev("$$('#model-list button[data-vendor]').find(b=>b.dataset.vendor==='Alinco').click()")
    dj = ev("(()=>{const b=document.querySelector('#model-list button[data-ident=\"Alinco_DJ175\"]'); return b ? b.textContent : null})()")
    leg = not ev("document.querySelector('#model-legend').hidden")
    shot("06a-models-alinco.png")
    ev("document.querySelector('#model-back').click()")
    back = ev("$$('#model-list button[data-vendor]').length")
    check(nbr > 50 and dj and "✓" in dj and leg and back == nbr,
          f"výběr modelu jako desktop: {nbr} značek, {dj}, legenda ✓")
    ev("document.querySelector('#model-search').value='UV-K5'; renderModels()")
    shot("06-models.png")
    ident = ev("(state.models.find(m=>m.model==='UV-5R')||{}).ident")
    # nová verze webu: banner se ukáže, když se build na serveru liší
    ev("lastVerCheck=0; window.__fetch=window.fetch; window.fetch=async()=>new Response('<meta name=\"kreeket-build\" content=\"zzz\">')")
    ev("checkNewVersion()")
    nv = not ev("document.querySelector('#new-ver').hidden")
    ev("window.fetch=window.__fetch; document.querySelector('#new-ver').hidden=true")
    check(nv, "nová verze webu: nabídne Načíst znovu")
    # neuložené změny: Zrušit nechá obraz, Uložit stáhne soubor a pak teprve nový obraz
    before = ev("state.info.name")
    ev(f"state.dirty=true; void newImage({json.dumps(ident)})")
    time.sleep(0.2)
    btns = ev("$$('#ask-btns button').map(b=>b.dataset.id)")
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='null').click()")
    time.sleep(0.2)
    check(btns == ["null", "discard", "save"] and ev("state.info.name") == before and ev("state.dirty"),
          f"neuložené změny: dotaz Zrušit/Zahodit/Uložit, Zrušit nic nezavře ({btns})")
    ev(f"void newImage({json.dumps(ident)})")
    time.sleep(0.2)
    ev("window.__sv=0; window.__origSave=saveImage; saveImage=function(){window.__sv++; return window.__origSave();}")
    ev("$$('#ask-btns button').find(b=>b.dataset.id==='save').click()")
    time.sleep(0.5)
    sv = ev("window.__sv")
    ev("saveImage=window.__origSave")
    check(sv == 1 and ev("state.info.channels.length") == 128 and not ev("state.dirty"),
          "Uložit: obraz se nejdřív uložil, pak se otevřel nový")

    tot = ev("state.info.channels.length")
    check(tot == 128, f"nový prázdný obraz UV-5R: {tot} pamětí")
    check(ev("document.querySelector('#mem-nav-n').textContent") == "0", "menu Paměti: 0 obsazených")
    ev("window.__s = navigator.serial; if (!navigator.serial) Object.defineProperty(navigator, 'serial', {value: {}, configurable: true})")
    ev("document.querySelector('#write-btn').disabled=false; document.querySelector('#write-btn').click()")
    txt = ev("document.querySelector('#rw-text').textContent")
    check(ev("document.querySelector('#rw-dlg').open") and "jen nastavení" in txt,
          f"zápis bez pamětí (jen nastavení) jde, s potvrzením: {txt[:60]}")
    ev("document.querySelector('#rw-dlg').close()")
    ev("state.dirty=false; newImage('Alinco_DJ175')")
    time.sleep(0.3)
    nrow = ev("$$('#mem-table tbody tr').length")
    check(ev("state.info.channels.length") == 100 and nrow == 100, f"nový obraz Alinco DJ175: {nrow} řádků k úpravě")
    shot("06b-new-dj175.png")
    blec = ev("[state.kw.ble_capable('Baofeng_UV-5R_Mini'), state.kw.ble_capable('Baofeng_UV-5G_Mini'), state.kw.ble_capable('Baofeng_UV-17Pro')]")
    check(blec == [True, True, False], f"UV-5R Mini / UV-5G Mini nabízí Bluetooth {blec}")
    bp = ev("""(async()=>{const U=(x)=>`0000${x}-0000-1000-8000-00805f9b34fb`, mk=(u,p)=>({uuid:U(u),properties:p});
        const svc=(u,cs)=>({uuid:U(u),getCharacteristics:async()=>cs});
        const srv={getPrimaryServices:async()=>[
          svc('ffe0',[mk('ff31',{writeWithoutResponse:true}),mk('ffe1',{read:true,writeWithoutResponse:true,notify:true})]),
          svc('ff12',[mk('fff2',{write:true}),mk('fff3',{write:true,notify:true})])]};
        return (await bleCollectPairs(srv)).map(p=>p.rx.uuid.slice(4,8)+'/'+p.tx.uuid.slice(4,8));})()""")
    check(bp == ["fff2/fff3", "ffe1/ffe1", "ff31/ffe1"], f"BLE linky: K10 beze změny, u FFE0 nejdřív obousměrná FFE1 {bp}")
    # zóny (jen Open-UV5R-Mini): správa, sloupec, editor, hromadně, přesun kanálu
    noz = ev("document.querySelector('#mem-zones').hidden")
    ev("""(async()=>{state.dirty=false; const b=await (await fetch('test-open.img')).arrayBuffer();
          await openFile(new File([b],'mini-open.img'));})()""")
    var = ev("state.info.features.variant")
    ev("""(()=>{document.querySelector('#mem-zones').click();
        document.querySelector('#zone-name').value='Převaděče'; document.querySelector('#zone-add').click();
        document.querySelector('#zone-name').value='PMR'; document.querySelector('#zone-add').click();
        const m=document.querySelectorAll('#zone-members input')[2]; m.click();})()""")
    shot("06c-zones.png")
    z1 = ev("[document.querySelector('#zones-dlg').open, JSON.parse(state.kw.zones_info()).zones]")
    ev("document.querySelector('#zone-name').value='pmr'; document.querySelector('#zone-add').click()")
    dup = ev("document.querySelector('#zone-err').textContent")
    ev("document.querySelector('#zone-close').click()")
    time.sleep(0.2)
    col = ev("$$('#mem-table tbody tr td.z').map(x=>x.textContent)")
    check(noz and z1 == [True, [["Prevadece", []], ["PMR", [3]]]] and "pmr" in dup and var == "Open-UV5R-Mini"
          and col[:3] == ["", "", "PMR"] and not any(col[3:]),
          f"zóny: správa a sloupec {z1} {col[:3]} ({dup})")
    ev("openEditor(1)")
    shot("06d-zone-edit.png")
    ev("document.querySelector('#f-zones input').click(); document.querySelector('#f-save').click()")
    ev("grids.mem.sel=new Set([1,2]); renderSel(grids.mem); openBulk()")
    ev("""(()=>{const r=state.bulkRows.find(x=>x.key==='zone_add'); r.cb.checked=true; r.cb.dispatchEvent(new Event('change'));
        r.ctl.value='PMR'; document.querySelector('#bulk-apply').click();})()""")
    z2 = ev("JSON.parse(state.kw.zones_info()).zones")
    ev("grids.mem.sel=new Set([1]); renderSel(grids.mem); void memOp('delete_shift')")
    time.sleep(0.3)
    ev("$$('#ask-dlg[open] #ask-btns button').slice(-1).forEach(b=>b.click())")
    time.sleep(0.3)
    z3 = ev("JSON.parse(state.kw.zones_info()).zones")
    check(z2 == [["Prevadece", [1]], ["PMR", [1, 2, 3]]] and z3 == [["Prevadece", []], ["PMR", [1, 2]]],
          f"zóny: editor, hromadně, posun po smazání {z2} {z3}")
    ev("state.dirty=false; newImage('Quansheng_UV-K10_Pro_F4WAT')")
    why = ev("document.querySelector('#extra-why').textContent")
    check(ev("document.querySelector('#show-extra').disabled") and "kanál" in why,
          f"prázdný UV-K10 Pro: rozšířené sloupce zatím nejsou a řekne proč ({why})")
    ev("""(()=>{openEditor(5); document.querySelector('#f-name').value='TEST';
        document.querySelector('#f-freq').value='145.5000'; document.querySelector('#f-save').click();})()""")
    nxc = ev("$$('#mem-table th.x').length")
    # barva podsvícení v Nastavení rádia: paleta místo tří čísel
    ev("showPage('radio')")
    time.sleep(0.3)
    labels = ev("$$('.rcfg-item > span:first-child').map(s=>s.textContent)")
    nsw = ev("$$('.rgb-sw').length")
    ev("$$('.rgb-sw').find(b=>b.dataset.hex==='#ff8000').click()")
    vals = ev("$$('.rgb-nums')[0].textContent")
    prev = ev("getComputedStyle(document.querySelector('.rgb-preview')).backgroundColor")
    check(nsw == 12 and "Barva podsvícení" in labels and not any("Jas –" in x for x in labels)
          and vals == "100 / 50 / 0" and prev == "rgb(255, 128, 0)" and ev("state.rcfgPending"),
          f"barva podsvícení: paleta {nsw} barev, oranžová = {vals}")
    xs = ev("""(()=>{const box=document.querySelector('.rgb-box');
        const lbl=box.parentElement.querySelector(':scope > span');
        return [box.getBoundingClientRect().left, lbl.getBoundingClientRect().right];})()""")
    check(0 <= xs[0] - xs[1] <= 20, f"paleta hned za popiskem ({xs[0]:.0f} vs {xs[1]:.0f})")
    shot("05c-rgb.png")
    ev("applySettings(); showPage('mem')")
    check(not ev("document.querySelector('#show-extra').disabled") and nxc > 5 and not ev("document.querySelector('#extra-why').textContent"),
          f"po uložení 1. kanálu se rozšířené sloupce objeví ({nxc})")
    check(ev("document.querySelector('#mem-nav-n').textContent") == "1", "menu Paměti: 1 obsazená")
    # Nastavení (jako desktop)
    ev("showPage('settings')")
    time.sleep(0.3)
    heads = ev("$$('#page-settings h3').filter(h=>h.offsetParent!==null).map(h=>h.textContent)")  # aktualizace jen v Androidu
    check(len(heads) == 5 and ev("document.querySelector('#lang').options[0].value") == "auto"
          and ev("!!document.querySelector('#page-settings #theme-sel')"), f"Nastavení: {heads}")
    shot("13-settings.png")
    ev("{const s=document.querySelector('#lang'); s.value='de'; s.dispatchEvent(new Event('change'))}")
    de = ev("document.querySelector('#title').textContent")
    ev("{const s=document.querySelector('#lang'); s.value='auto'; s.dispatchEvent(new Event('change'))}")
    auto = [ev("localStorage.getItem('kreeket.lang')"), ev("document.querySelector('#lang').value")]
    ev("setLangPref('cs')")
    check(de.startswith("Einstellungen") and auto == ["auto", "auto"], f"jazyk z Nastavení: {de}, automaticky {auto}")
    # „Příště neupozorňovat“ u mazání → v Nastavení vypnuté, další mazání bez dotazu
    ev("showPage('mem'); grids.mem.sel=new Set([3]); void memOp('delete_shift')")
    time.sleep(0.2)
    ev("document.querySelector('#ask-chk').checked=true; $$('#ask-btns button').find(b=>b.dataset.id==='yes').click()")
    time.sleep(0.2)
    ev("showPage('settings')")
    time.sleep(0.2)
    warn = ev("document.querySelector('#set-warn-del').checked")
    ev("showPage('mem'); grids.mem.sel=new Set([3]); void memOp('delete_shift')")
    time.sleep(0.2)
    nodlg = not ev("document.querySelector('#ask-dlg').open")
    check(not warn and nodlg, "Příště neupozorňovat: vypne upozornění i v Nastavení")
    ev("localStorage.setItem('kreeket.warn_delshift','1')")
    # Nový obraz z horní lišty, Paměti zůstanou zvýrazněné
    ev("document.querySelector('#new-btn').click()")
    act = ev("(document.querySelector('button.nav.active')||{}).dataset.page")
    check(ev("state.page") == "models" and act == "mem", f"Nový obraz z lišty (aktivní: {act})")
    # O programu → Log / diagnostika (jako desktop)
    ev("showPage('about'); console.warn('test-varovani')")
    ev("logToggle(true)")
    time.sleep(0.5)
    rep = ev("document.querySelector('#log-view').textContent")
    check("Aplikace: KREEKET" in rep and "Pyodide" in rep and "Web Serial" in rep and "test-varovani" in rep
          and "KREEKET: log spuštěn" in rep, f"diagnostika v O programu ({len(rep)} znaků)")
    shot("14-about-log.png")
    ev("logToggle(false)")
    # jazyky a téma
    ev("showPage('mem'); setLang('hi')")
    shot("07-hindi.png")
    ev("setLang('ru'); showPage('about')")
    shot("08-about-ru.png")
    ev("document.documentElement.dataset.theme='light'; setLang('en'); showPage('blocks'); showBlock('pmr446')")
    shot("09-light-blocks.png")
    # Bluetooth (pokusně): volba v dialogu jen u modelu s BLE; BleLink nad
    # podvrženým GATT – pořadí linek jako desktop, zápis/notifikace, zkoušení linek
    ev("""window.__fakeBle = (() => {
      const mk = (uuid, props, echo) => { const ch = {uuid, properties: props, _l: [],
        addEventListener(t, f) { this._l.push(f); }, removeEventListener(t, f) { this._l = this._l.filter(x => x !== f); },
        async startNotifications() {}, async stopNotifications() {} };
        return ch; };
      const notifyA = mk('0000fff3-0000-1000-8000-00805f9b34fb', {notify: true});
      const writeA = mk('0000fff2-0000-1000-8000-00805f9b34fb', {write: true, read: true});
      const notifyB = mk('b-notify', {notify: true});
      const writeB = mk('b-write', {writeWithoutResponse: true});
      const writes = [];
      const echo = (w, n) => async (data) => { writes.push([w.uuid, data.length]);
        const buf = new Uint8Array(data).buffer; n._l.forEach(f => f({target: {value: new DataView(buf)}})); };
      writeA.writeValueWithResponse = echo(writeA, notifyA);
      writeB.writeValueWithoutResponse = echo(writeB, notifyB);
      const svc = (uuid, chars) => ({uuid, async getCharacteristics() { return chars; }});
      const server = {connected: true, async getPrimaryServices() { return [
        svc('0000abcd-0000-1000-8000-00805f9b34fb', [writeB, notifyB]),
        svc('0000ff12-0000-1000-8000-00805f9b34fb', [writeA, notifyA, mk('x', {read: true})])]; }};
      return {writes, device: {name: 'K10 test', gatt: {connected: true, connect: async () => server, disconnect() {}, ...server}}};
    })()""")
    ble = ev("""(async () => {
      const link = new BleLink(__fakeBle.device);
      await link.open();
      const order = link.pairs.map(p => p.service.slice(4, 8));
      await link.write(new Uint8Array([1, 2, 3]));
      const got = Array.from(await link.read(3, 200));
      await link.usePair(1);
      await link.write(new Uint8Array(300));
      const got2 = (await link.read(300, 200)).length;
      await link.close();
      return [order, got, got2, __fakeBle.writes];
    })()""")
    check(ble[0] == ["ff12", "abcd"] and ble[1] == [1, 2, 3] and ble[2] == 300
          and ble[3] == [["0000fff2-0000-1000-8000-00805f9b34fb", 3], ["b-write", 244], ["b-write", 56]],
          f"BLE linka: pořadí služeb, zápis po 244 B, notifikace {ble[0]} {ble[3]}")
    tried = ev("""(async () => {
      const link = new BleLink(__fakeBle.device);
      const out = JSON.parse(await state.kw.read_radio.callPromising('Quansheng_UV-K10_Pro_F4WAT', link, () => {}, true));
      return [out.ok, link.pairIdx, (out.error || '').slice(0, 60)];
    })()""")
    check(tried[0] is False and tried[1] == 1, f"BLE čtení zkouší všechny linky jako desktop {tried}")
    keep = ev("""(async () => {
      // spojení po přenosu zůstává (zápis po čtení ho převezme bez connect())
      const d = __fakeBle.device; let n = 0; const c0 = d.gatt.connect;
      d.gatt.connect = async () => { n++; return c0(); };
      const a = new BleLink(d); await a.open(); await a.close();
      const b = new BleLink(d); await b.open(); await b.close();
      d.gatt.connect = c0;
      // visící connect() na Androidu → časový limit, nový pokus, pak chyba
      let disc = 0, conn = 0;
      const hang = {name: 'hang', gatt: {connected: false, connect: () => { conn++; return new Promise(() => {}); }, disconnect() { disc++; }}};
      BleLink.connectTimeout = 200;
      let err = '';
      try { await new BleLink(hang).open(); } catch (e) { err = e.message; }
      BleLink.connectTimeout = 12000;
      return [n, conn, disc, err];
    })()""")
    check(keep[0] == 0 and keep[1] == 2 and keep[2] == 2 and "timeout" in keep[3],
          f"BLE: spojení se mezi čtením a zápisem drží, visící připojení skončí chybou {keep}")
    wt = ev("""(async()=>{const log=[]; let sig;
        const d={name:'w', addEventListener:(n,f)=>setTimeout(f,5), watchAdvertisements:async(o)=>{sig=o.signal; log.push('watch');},
          gatt:{connected:false, disconnect(){}, connect:async()=>{log.push('connect '+sig.aborted); throw new Error('x');}}};
        BleLink.connectTimeout=200; try { await new BleLink(d).open(); } catch (e) { log.push(e.message); }
        BleLink.connectTimeout=12000; log.push(sig.aborted); return log;})()""")
    check(wt == ["watch", "connect false", "connect false", "x", True], f"BLE: připojení za běžícího hledání, pak konec hledání {wt}")
    ro = ev("""(async()=>{const l={open: async()=>{throw new Error('BLE: connect timeout')}, close: async()=>{}};
        return JSON.parse(await state.kw.read_radio.callPromising('Baofeng_UV-5R_Mini_Open-UV5R-Mini', l, ()=>{}, true));})()""")
    check(ro.get("ok") is False and ro.get("error") == "Error: BLE: connect timeout", f"BLE: chyba spojení bez výpisu zásobníku {ro}")
    na = ev("[bleNoAnswer('Error: BLE: connect timeout'), bleNoAnswer('NetworkError: Connection attempt failed.'), bleNoAnswer('Radio did not respond'), !!T('ble.no_answer') && T('ble.no_answer') !== 'ble.no_answer']")
    check(na == [True, True, False, True], f"BLE: rada při nenavázaném spojení {na}")
    ev("Object.defineProperty(navigator, 'bluetooth', {value: {}, configurable: true}); localStorage.setItem('kreeket.model', 'Quansheng_UV-K10_Pro_F4WAT'); state.dirty=false; openRw('read')")
    time.sleep(0.3)
    via = ev("[!document.querySelector('#rw-via').hidden, document.querySelector('#rw-hint').textContent.slice(0, 20)]")
    ev("document.querySelector('input[name=rw-via][value=ble]').click()")
    hint = ev("document.querySelector('#rw-hint').textContent")
    shot("15-rw-ble.png")
    # čekání na spojení: pohyblivý pruh, sekundy, co se děje, uklidnění; po chybě uklidit
    ev("""(()=>{ BleLink.connectTimeout = 1300; window.__bleKeep = state.bleDevice;
        state.bleDevice = {name: 'pomalé', gatt: {connected: false, connect: () => new Promise(() => {}), disconnect() {}}};
        document.querySelector('#rw-go').click(); })()""")
    snap = """[document.querySelector('#rw-status').textContent, document.querySelector('#rw-wait').textContent,
        document.querySelector('#rw-bar-box').classList.contains('busy'), document.querySelector('#rw-err').textContent]"""
    time.sleep(1.1)
    w1 = ev(snap)
    shot("15b-rw-ble-wait.png")
    time.sleep(1.4)
    w2 = ev(snap)
    for _ in range(30):
        if not ev("rw.busy"):
            break
        time.sleep(0.2)
    w3 = ev(snap)
    msg = ev("[T('conn.ble_connecting'), T('ble.st_retry'), T('ble.st_talk'), T('ble.st_wait'), T('ble.no_answer')]")
    check(w1[0].startswith(msg[0]) and w1[0].endswith("1 s") and w1[1] == msg[3] and w1[2]
          and w2[0].startswith(msg[1]) and w2[2] and w3[:3] == ["", "", False] and w3[3].startswith(msg[4]),
          f"BLE: průběh čekání na spojení {w1[:1]} → {w2[:1]} → {w3}")
    ph = ev("""(async()=>{const l=new BleLink(__fakeBle.device), log=[]; l.onPhase=(p)=>log.push(p); await l.open(); await l.close();
        const d={name:'n', gatt:{connected:false, connect:async()=>__fakeBle.device.gatt, disconnect(){}}};
        const k=new BleLink(d); k.onPhase=(p)=>log.push(p); await k.open(); await k.close();
        BleLink.connectTimeout=12000; state.bleDevice=window.__bleKeep;
        const w=rwWait(); w.phase('talk'); log.push(document.querySelector('#rw-status').textContent.startsWith(T('ble.st_talk'))); w.stop();
        document.querySelector('#rw-err').textContent=''; return log;})()""")
    check(ph == ["talk", "connect", "talk", True], f"BLE: fáze spojení {ph}")
    ev("document.querySelector('#rw-dlg').close(); localStorage.removeItem('kreeket.via')")
    check(via[0] and "Bluetooth" in hint, f"dialog čtení: volba kabel / Bluetooth u UV-K10 Pro ({hint[:40]}…)")
    # nekompatibilní prohlížeč (Firefox/Safari: bez kabelu i Bluetooth)
    ev("window.__sd = Object.getOwnPropertyDescriptor(Navigator.prototype, 'serial');"
       "Object.defineProperty(navigator, 'serial', {value: undefined, configurable: true});"
       "Object.defineProperty(navigator, 'bluetooth', {value: undefined, configurable: true});"
       "localStorage.removeItem('kreeket.compat_closed'); setLang('cs'); renderCompat()")
    cm = ev("[!document.querySelector('#compat').hidden, document.querySelector('#compat-msg').textContent]")
    shot("16-compat.png")
    ev("document.querySelector('#compat-close').click()")
    closed = ev("document.querySelector('#compat').hidden && localStorage.getItem('kreeket.compat_closed')")
    ev("delete navigator.serial; delete navigator.bluetooth; renderCompat()")
    check(cm[0] and "neumí připojit rádio" in cm[1] and closed == "radio" and ev("document.querySelector('#compat').hidden"),
          f"nekompatibilní prohlížeč: upozornění a zavření ({cm[1][:50]}…)")
    # texty zalomené uprostřed slov: víc řádků než slov, nebo prvek mimo displej
    ev("""window.squeezed = () => $$('body *').filter(e => e.offsetWidth && !e.closest('svg,select,textarea,pre,#log-view') && [...e.childNodes].some(n => n.nodeType===3 && n.data.trim().length>3)).filter(e => {
        const r=document.createRange(); r.selectNodeContents(e); const tops=new Set([...r.getClientRects()].map(q=>Math.round(q.top/6)));
        const words=e.textContent.trim().split(/[\\s\\-\\/–·]+/).length, b=e.getBoundingClientRect(); return tops.size > words+1 || b.right > innerWidth+1 && !e.closest('.table-wrap,.chips,.toolbar,.recent-row'); })
        .map(e => (e.id||e.className||e.tagName)+' „'+e.textContent.trim().slice(0,24)+'“ '+Math.round(e.getBoundingClientRect().width)+' px')""")
    # mobil (úzký displej): menu dole, nic nepřetéká do šířky
    send("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=2, mobile=True)
    ev("document.documentElement.dataset.theme='light'; setLang('cs'); grids.mem.sel.clear(); showPage('mem')")
    time.sleep(0.4)
    geo = ev("""(()=>{const n=document.querySelector('#side').getBoundingClientRect();
        const t=document.querySelector('#top');
        return [Math.round(n.top), Math.round(n.height), document.documentElement.scrollWidth,
                t.scrollWidth, $$('#side button.nav').filter(b=>b.offsetWidth>0).length,
                document.querySelector('#new-btn').title];})()""")
    check(geo[0] > 760 and geo[1] < 80 and geo[2] <= 390 and geo[3] <= 390 and geo[4] == 4 and geo[5],
          f"mobil: menu dole, nic nepřetéká {geo}")
    nws = ev("$$('#side button.nav').map(b=>Math.round(b.getBoundingClientRect().width))")
    check(len(nws) == 4 and max(nws) - min(nws) <= 2 and ev("$$('#side button.nav').pop().dataset.page") == "settings",
          f"mobil: 4 stejně široká tlačítka, Nastavení poslední {nws}")
    shot("20-mobile-mem.png")
    # úvodní obrazovka na mobilu: tři tlačítka pod sebou, stejně široká
    ev("window.__mm=[document.querySelector('#mem-main').hidden, document.querySelector('#mem-empty').hidden];"
       "document.querySelector('#mem-main').hidden=true; document.querySelector('#mem-empty').hidden=false")
    eb = ev("""['#empty-open','#empty-new','#empty-read'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();
        return [Math.round(r.left), Math.round(r.width), Math.round(r.top)];})""")
    shot("21-mobile-empty.png")
    ev("document.querySelector('#mem-main').hidden=__mm[0]; document.querySelector('#mem-empty').hidden=__mm[1]")
    check(len({x[0] for x in eb}) == 1 and len({x[1] for x in eb}) == 1 and eb[2][2] < eb[0][2] < eb[1][2],
          f"mobil: úvodní tlačítka pod sebou {eb}")
    # stránka Nový obraz na mobilu: dlouhé tlačítko CSV nepřetéká
    ev("showPage('models')")
    time.sleep(0.3)
    csv = ev("[Math.round(document.querySelector('#new-csv').getBoundingClientRect().right), document.documentElement.scrollWidth]")
    check(csv[0] <= 390 and csv[1] <= 390, f"mobil: tlačítko CSV nepřetéká {csv}")
    # naposledy použité modely (3) i s kabel / Bluetooth
    uvk = "Quansheng_UV-K10_Pro_F4WAT"
    rec = ev(f"""(()=>{{localStorage.removeItem('kreeket.recent'); localStorage.removeItem('kreeket.model');
        const ids = state.models.map(m=>m.ident).filter(i=>i!=='{uvk}').slice(0,3);
        rememberModel('{uvk}', 'ble'); ids.slice(0,2).forEach(i=>rememberModel(i,'cable'));
        renderModels();
        const chips = [...document.querySelectorAll('#model-recent button')].map(b=>b.dataset.ident);
        return [chips.length, chips[2], recentVia('{uvk}'), !document.querySelector('#model-recent').hidden];}})()""")
    check(rec[0] == 3 and rec[1] == uvk and rec[2] == "ble" and rec[3], f"naposledy použité modely na stránce Nový obraz {rec}")
    shot("23-mobile-models.png")
    rv = ev(f"""(()=>{{Object.defineProperty(navigator, 'bluetooth', {{value: {{}}, configurable: true}}); state.dirty=false; const keep=state.info; state.info=null; openRw('read'); showModelPicker(true);
        document.querySelector('input[name=rw-via][value=cable]').checked=true;
        [...document.querySelectorAll('#rw-recent button')].find(b=>b.dataset.ident==='{uvk}').click();
        const r=[document.querySelector('#rw-model').value, rwVia(), document.querySelectorAll('#rw-recent button').length];
        document.querySelector('input[name=rw-via][value=cable]').click(); r.push(rwVia());
        document.querySelector('#rw-dlg').close(); state.info=keep; delete navigator.bluetooth; return r;}})()""")
    check(rv == [uvk, "ble", 3, "cable"], f"dialog čtení: poslední model jedním klikem, i s Bluetooth; ruční přepnutí platí {rv}")
    ev("showPage('mem')"); time.sleep(0.3)
    tb = ev("""(()=>{const f=document.querySelector('#mem-filter').getBoundingClientRect();
        const a=document.querySelector('#hide-empty').closest('label').getBoundingClientRect();
        const b=document.querySelector('#l-show-extra').getBoundingClientRect();
        return [Math.round(innerWidth - f.width), Math.round(Math.abs(a.top - b.top)), Math.round(b.right)];})()""")
    check(tb[0] <= 30 and tb[1] <= 2 and tb[2] <= 390, f"mobil: filtr přes celou šířku, přepínače na jednom řádku {tb}")
    # seznam: dvouřádkové položky bez vodorovného posuvu; klepnutí = úprava,
    # podržení nebo klepnutí na číslo = výběr s lištou dole místo menu
    rows = ev("""(()=>{const t=$$('#mem-table tbody tr'), p=document.querySelector('#page-mem');
        return [t.length, t.every(r=>r.querySelectorAll('td').length===1), p.scrollWidth<=p.clientWidth, $$('.toolbar.d-only').every(e=>e.offsetWidth===0)];})()""")
    check(rows[0] > 0 and all(rows[1:]), f"mobil: kanály jako položky, bez staré lišty tlačítek {rows}")
    tap = ev("""(()=>{const r=[], sel=()=>[grids.mem.sel.size, !document.querySelector('#m-selbar').hidden, document.querySelector('#side').offsetHeight>0];
        document.querySelector('#hide-empty').checked=false; renderTable();
        const t=$$('#mem-table tbody tr'), dlg=document.querySelector('#edit-dlg');
        t[0].querySelector('.mr').click(); r.push(dlg.open, sel()); dlg.close();
        t[0].dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true})); r.push(sel());
        t[1].querySelector('.mr').click(); r.push(dlg.open, sel());
        document.querySelector('#m-sel-more').click();
        r.push([!document.querySelector('#ctx-menu').hidden, $$('#ctx-menu button').length, document.querySelector('#ctx-menu').getBoundingClientRect().right<=390]);
        return r;})()""")
    shot("24-mobile-select.png")
    tap2 = ev("""(()=>{const r=[]; document.querySelector('#ctx-scrim').click(); r.push(document.querySelector('#ctx-menu').hidden);
        r.push(mobBack(), grids.mem.sel.size, document.querySelector('#m-selbar').hidden);
        $$('#mem-table tbody tr')[1].querySelector('.mr-n').click(); r.push(grids.mem.sel.size); mobBack();
        document.querySelector('#m-fab').click(); r.push(document.querySelector('#edit-dlg').open, state.info.channels.find(c=>c.number===state.editing).empty);
        document.querySelector('#edit-dlg').close(); return r;})()""")
    check(tap[0] is True and tap[1] == [0, False, True] and tap[2] == [1, True, False] and tap[3] is False and tap[4] == [2, True, False]
          and tap[5][0] and tap[5][1] >= 5 and tap[5][2], f"mobil: klepnutí = úprava, podržení = výběr, nabídka dole {tap}")
    check(tap2 == [True, True, 0, True, 1, True, True], f"mobil: Zpět zruší výběr, číslo vybírá, + otevře volnou paměť {tap2}")
    lb = ev("""['#read-btn','#write-btn'].map(s=>{const b=document.querySelector(s); return [b.textContent.trim(), b.scrollWidth<=b.clientWidth, b.offsetHeight>=44];})""")
    check([x[0] for x in lb] == ["Načíst z rádia", "Zapsat do rádia"] and all(x[1] and x[2] for x in lb), f"mobil: čtení a zápis celým popiskem {lb}")
    mm = ev("""(()=>{document.querySelector('#m-more').click(); const t=$$('#ctx-menu button').map(b=>b.textContent); closeCtx(); return t;})()""")
    check("Nový obraz" in mm and "Otevřít obraz (.img)" in mm and "Vybrat vše" in mm, f"mobil: nabídka ⋮ {mm}")
    # knihovna bloků: seznam → detail → zpět
    ev("showPage('blocks'); ensureBlocks()"); time.sleep(0.2)
    bk = ev("""(()=>{const v=()=>[document.querySelector('.col-list').offsetHeight>0, document.querySelector('.col-detail').offsetHeight>0], r=[v()];
        $$('#blk-list .item')[0].click(); r.push(v(), mobBack()); r.push(v(), mobBack(), state.page); return r;})()""")
    check(bk == [[True, False], [False, True], True, [True, False], True, "scr"], f"mobil: knihovna bloků seznam → detail → zpět {bk}")
    ev("showPage('scr')"); shot("21-mobile-scr.png")
    ev("showPage('settings')"); shot("22-mobile-settings.png")
    ev("showPage('radio')"); time.sleep(0.3)
    rg = ev("""(()=>{const p=document.querySelector('#page-radio');
        const shut=$$('.rcfg-card').filter(c=>c.classList.contains('open')).length;
        $$('.rcfg-card:not(.open) > h3').forEach(h=>h.click()); setRcfgPending(true);
        p.scrollTop=p.scrollHeight/2;
        const a=document.querySelector('.rcfg-actions').getBoundingClientRect();
        const sw=$$('.rgb-sw').map(b=>b.getBoundingClientRect().right);
        return [$$('#rcfg-groups .rcfg-card').length, p.scrollWidth - p.clientWidth,
                Math.round(p.getBoundingClientRect().bottom - a.bottom), Math.max(0, ...sw), $$('.rcfg-card').length>2 ? shut : 0];})()""")
    check(rg[0] > 0 and rg[1] <= 0 and abs(rg[2]) <= 1 and rg[3] <= 390 and rg[4] == 0,
          f"mobil: Nastavení rádia se vejde, lišta Uložit dole bez mezery, paleta se zalomí {rg}")
    shot("22b-mobile-radio.png")
    ev("setRcfgPending(false)")
    ob = ev("[getComputedStyle(document.documentElement).overscrollBehaviorY, getComputedStyle(document.body).overscrollBehaviorY, getComputedStyle(document.querySelector('#page-radio')).overscrollBehaviorY]")
    check(ob == ["none", "none", "contain"], f"mobil: tažení dolů stránku znovu nenačte {ob}")
    ev("showPage('mem'); openEditor(1)")
    time.sleep(0.3)
    dw = ev("document.querySelector('#edit-dlg').getBoundingClientRect().width")
    check(dw <= 390, f"mobil: dialog úpravy se vejde ({dw:.0f} px)")
    shot("23-mobile-edit.png")
    ev("document.querySelector('#edit-dlg').close()")
    # dlouhý název modelu a verze v Nastavení, i s větším písmem telefonu (= užší displej)
    for wd in (412, 300):
        send("Emulation.setDeviceMetricsOverride", width=wd, height=844, deviceScaleFactor=2, mobile=True)
        for lg in ("cs", "de", "ru"):
            bad = ev("""(()=>{setLang('%s'); const out=[];
                for (const pg of ['settings','about','radio','scr','models','blocks','mem']) { showPage(pg);
                  if (pg==='settings') { $('#set-upd').hidden=false; $('#set-upd-new').hidden=false; $('#set-model').textContent='Baofeng UV-5R Mini (Open-UV5R-Mini)';
                    $('#set-model-forget').disabled=false; $('#set-ports-forget').disabled=false; $('#set-upd-ver').textContent='0.2.0-beta.99 (6868)'; $('#set-upd-new-txt').textContent=T('upd.about_new',{v:'0.2.0-beta.99 (6868)'}); }
                  out.push(...squeezed().map(x=>pg+': '+x)); const p=$('#page-'+pg); if (p && p.scrollWidth>p.clientWidth+1) out.push(pg+' přetéká '+(p.scrollWidth-p.clientWidth)); }
                return out;})()""" % lg)
            check(not bad, f"mobil {wd} px, {lg}: žádný text smáčknutý do sloupce {bad[:6]}")
        ev("setLang('cs'); showPage('settings'); $('#set-model').textContent='Baofeng UV-5R Mini (Open-UV5R-Mini)'; $('#set-model-forget').disabled=false")
        shot(f"23b-mobile-settings-{wd}.png")
    ev("$('#set-upd').hidden=true; $('#set-upd-new').hidden=true; showPage('mem')")
    send("Emulation.setDeviceMetricsOverride", width=1320, height=840, deviceScaleFactor=1, mobile=False)
    time.sleep(0.3)
    dk = ev("""(()=>{showPage('mem'); return [$$('.m-only').every(m=>m.offsetWidth===0), $$('.actions span[data-t]').every(m=>m.offsetWidth>0),
        document.querySelector('#mem-table thead').offsetHeight>0, $$('.toolbar.d-only button').some(b=>b.offsetWidth>0),
        !document.querySelector('#mem-table .mr')];})()""")
    # společný vzhled i na počítači: lišta výběru na jednom řádku, skupiny nastavení se rozbalují
    lk = ev("""(()=>{const a=document.querySelector('#mem-main .act'), h0=a.offsetHeight, r=[!a.classList.contains('on')];
        grids.mem.sel=new Set([1]); renderSel(grids.mem); r.push(a.classList.contains('on'), a.offsetHeight===h0, h0<60, document.querySelector('#mem-clearsel').offsetWidth>0);
        grids.mem.sel.clear(); renderSel(grids.mem); const pg=document.querySelector('#page-mem'); r.push(document.querySelector('#mem-clearsel').offsetWidth===0, document.documentElement.scrollWidth<=innerWidth, pg.scrollWidth<=pg.clientWidth);
        showPage('radio'); const c=$$('.rcfg-card').find(x=>!x.classList.contains('open')); if (c) { c.querySelector('h3').click(); r.push(c.classList.contains('open') && c.querySelector('.rcfg-item').offsetHeight>0); }
        showPage('mem'); return r;})()""")
    shot("25-desktop-look.png")
    check(all(lk), f"desktop: lišta výběru a rozbalování skupin {lk}")
    check(all(dk), f"desktop: po rozšíření okna zpět tabulka, lišta a plné popisky, nic mobilního {dk}")
    errs = [l for l in logs if l.startswith(("[error]", "[exception]"))]
    check(not errs, "žádné chyby v konzoli")
    # prohlížeč, který aplikaci vůbec nespustí (bez WebAssembly) → jasná hláška
    send("Page.addScriptToEvaluateOnNewDocument", source="delete window.WebAssembly; Object.defineProperty(navigator, 'language', {get: () => 'en-US'}); Object.defineProperty(navigator, 'languages', {get: () => ['en-US']}); localStorage.removeItem('kreeket.lang')")
    send("Page.reload")
    time.sleep(1)
    for _ in range(40):                 # na zatíženém počítači to trvá déle
        fat = ev("(()=>{const m=document.querySelector('#load-msg'); return m ? [m.className, m.textContent] : ['', ''];})()")
        if fat[0] == "fatal":
            break
        time.sleep(0.25)
    shot("99-fatal.png")
    check(fat[0] == "fatal" and fat[1].startswith("This browser can't run"), f"nekompatibilní prohlížeč: {fat[1]}")
finally:
    try:
        ws.close()
    except Exception:
        pass
    chrome.terminate(); srv.terminate()
    chrome.wait(); srv.wait()
    shutil.rmtree(work, ignore_errors=True)
print("\n".join(logs[-30:]))
print("VÝSLEDEK:", "OK" if not fails else f"{len(fails)} CHYB")
sys.exit(1 if fails else 0)
