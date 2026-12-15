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
CHROME = os.environ.get("CHROME", "google-chrome")
if OUT:
    os.makedirs(OUT, exist_ok=True)
work = tempfile.mkdtemp(prefix="kreeket-webtest-")
site = os.path.join(work, "site")
shutil.copytree(SITE, site)
shutil.copy(os.path.join(ROOT, "tests", "images", "Baofeng_UV-5R.img"),
            os.path.join(site, "test.img"))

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
    shot("01-start.png")
    ev("setLang('cs')")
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
    check(ln == 6657, f"uloženo {ln} B")
    ev("""(async()=>{state.dirty=false; await openFile(new File([window.__saved],'re.img'));})()""")
    c0 = ev("state.info.channels[0]")
    check(c0["name"] == "WEBTEST" and c0["freq"] == 145600000, "uložený obraz po znovuotevření sedí")
    # výběr řádků a kontextové menu (skutečné události myši přes CDP)
    def click_row(num, button="left", count=1, modifiers=0):
        r = ev(f"""(()=>{{const tr=document.querySelector('#mem-table tbody tr[data-n="{num}"]');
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
    check(ev("[...state.sel].sort((a,b)=>a-b).join(',')") == "26,27,28", "výběr Shift+klik 26–28")
    click_row(27, button="right")
    check(not ev("document.querySelector('#ctx-menu').hidden") and ev("state.sel.size") == 3,
          "pravé tlačítko otevře menu a nechá výběr")
    shot("03b-context-menu.png")
    ev("$$('#ctx-menu button')[2].click()")   # ↓ Dolů
    after = names(25, 31)
    check(after[1] == before[4] and after[2:5] == before[1:4] and ev("[...state.sel].join(',')") == "27,28,29",
          f"posun dolů: {after}")
    ev("memOp('move', -1)")
    check(names(25, 31) == before, "posun zpět nahoru")
    ev("state.sel=new Set([26]); memOp('insert')")
    check(names(26, 27) == ["", before[1]], "vložen prázdný řádek a zbytek posunut")
    ev("window.confirm=()=>true; state.sel=new Set([26]); memOp('delete_shift')")
    check(names(25, 31) == before, "smazat a posunout vrátí původní stav")
    ev("state.sel=new Set([30]); memOp('erase')")
    check(names(30, 31) == ["", before[6]], "vyprázdnit bez posunu")
    click_row(25, count=2)
    check(ev("document.querySelector('#edit-dlg').open && state.editing===25"), "dvojklik otevře úpravu")
    ev("document.querySelector('#edit-dlg').close()")
    # rozšířené sloupce
    check(not ev("document.querySelector('#l-show-extra').hidden"), "přepínač rozšířených sloupců je vidět")
    ev("document.querySelector('#show-extra').checked=true; document.querySelector('#show-extra').dispatchEvent(new Event('change'))")
    xs = ev("$$('#mem-table thead th.x').map(t=>t.textContent)")
    check(len(xs) == 3, f"rozšířené sloupce: {xs}")
    ev("openEditor(25)")
    nx = ev("$$('#f-extra [data-i]').length")
    ev("""(()=>{const s=$$('#f-extra select').find(x=>[...x.options].some(o=>o.value==='Both'));
           s.value='Both'; document.querySelector('#f-save').click();})()""")
    pt = ev("state.info.channels.find(c=>c.number===25).extra.find(e=>e.name==='pttid').value")
    cell = ev("""(()=>{const tr=document.querySelector('#mem-table tbody tr[data-n="25"]');
               return [...tr.querySelectorAll('td.x')].map(t=>t.textContent).join('|');})()""")
    check(nx == 3 and pt == "Both" and "Both" in cell, f"rozšířená volba v editoru: PTT ID = {pt}, buňky {cell}")
    shot("03c-extra-cols.png")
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
    ev("window.confirm=()=>false; showPage('mem')")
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
    t1 = time.time()
    ev("openRw('read')")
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
    ev("openRw('read')")
    c5 = ev("state.info.channels.find(c=>c.number===5)")
    check(c5["name"] == "CABLE" and c5["freq"] == 433500000,
          f"po zápisu a novém čtení kanál 5 = {c5['name']} {c5['freq']}")
    check(ev("window.__picks") == 1, "zapamatovaný port – prohlížeč se znovu neptal")
    # bez obrazu a bez uloženého modelu → ukáže se výběr modelu
    ev("localStorage.removeItem('kreeket.model'); window.__saveInfo = state.info; state.info = null; openRw('read', {noAuto: true})")
    check(not ev("document.querySelector('#rw-model-box').hidden"), "bez známého modelu se nabídne výběr")
    shot("04b-read-pick.png")
    ev("document.querySelector('#rw-dlg').close(); state.info = window.__saveInfo")
    # bloky
    ev("showPage('blocks')")
    for _ in range(200):
        if ev("state.blocksLoaded", False):
            break
        time.sleep(0.1)
    nb = ev("document.querySelectorAll('#blk-list .item').length")
    check(nb > 5, f"knihovna bloků: {nb} bloků")
    ev("showBlock('pmr446')")
    shot("05-blocks.png")
    ev("document.querySelector('#blk-start').value='100'; document.querySelector('#blk-insert').click()")
    pm = ev("state.info.channels.filter(c=>c.number>=100&&c.number<116&&c.name.startsWith('PMR')).length")
    check(pm == 16, f"PMR446 vloženo do pamětí 100–115: {pm}")
    # nový obraz podle modelu
    ev("showPage('models')")
    ev("document.querySelector('#model-search').value='UV-K5'; renderModels()")
    shot("06-models.png")
    ident = ev("(state.models.find(m=>m.model==='UV-5R')||{}).ident")
    ev(f"state.dirty=false; newImage({json.dumps(ident)})")
    tot = ev("state.info.channels.length")
    check(tot == 128, f"nový prázdný obraz UV-5R: {tot} pamětí")
    # jazyky a téma
    ev("showPage('mem'); setLang('hi')")
    shot("07-hindi.png")
    ev("setLang('ru'); showPage('about')")
    shot("08-about-ru.png")
    ev("document.documentElement.dataset.theme='light'; setLang('en'); showPage('blocks'); showBlock('pmr446')")
    shot("09-light-blocks.png")
    errs = [l for l in logs if l.startswith(("[error]", "[exception]"))]
    check(not errs, "žádné chyby v konzoli")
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
