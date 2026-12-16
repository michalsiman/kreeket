#!/usr/bin/env python3
# KREEKET pro Android – automatický test v emulátoru / telefonu
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
"""Spustí nainstalovanou ladicí aplikaci, připojí se k jejímu WebView přes
adb (Chrome DevTools Protocol) a projde hlavní funkce: start nativního
Pythonu, obraz, úpravy, prázdný obraz, nastavení rádia, bloky, dočasný
seznam, diagnostiku, Zpět a výběr kabelu bez připojeného rádia.

Použití: ``python3 android/test_android.py [výstupní_složka_pro_snímky]``
(potřebuje websocket-client a ADB=cesta k adb, jinak ~/Android/Sdk/...).
"""

import base64
import json
import os
import subprocess
import sys
import time
import urllib.request

import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADB = os.environ.get("ADB") or os.path.expanduser("~/Android/Sdk/platform-tools/adb")
PKG = "cz.ok1sim.kreeket"
OUT = sys.argv[1] if len(sys.argv) > 1 else None
PORT = 9444


def adb(*a, check=True):
    return subprocess.run([ADB, *a], capture_output=True, text=True, check=check).stdout


def main() -> None:
    fails = []
    logs = []
    if OUT:
        os.makedirs(OUT, exist_ok=True)
    adb("shell", "am", "force-stop", PKG)
    t0 = time.time()
    adb("shell", "am", "start", "-n", f"{PKG}/.MainActivity")
    pid = ""
    for _ in range(50):
        pid = adb("shell", "pidof", PKG, check=False).strip()
        if pid:
            break
        time.sleep(0.1)
    adb("forward", "--remove-all", check=False)
    adb("forward", f"tcp:{PORT}", f"localabstract:webview_devtools_remote_{pid}")
    page = None
    for _ in range(100):
        try:
            pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
            page = next(p for p in pages if "index.html" in p.get("url", ""))
            break
        except Exception:
            time.sleep(0.1)
    ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=60, suppress_origin=True)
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
            if msg.get("method") == "Runtime.consoleAPICalled":
                txt = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"]["args"])
                logs.append(f"[{msg['params']['type']}] {txt}")
            elif msg.get("method") == "Runtime.exceptionThrown":
                logs.append("[exception] " + json.dumps(msg["params"]["exceptionDetails"])[:400])

    def ev(expr, await_promise=True):
        r = send("Runtime.evaluate", expression=expr, awaitPromise=await_promise, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(json.dumps(r["exceptionDetails"])[:600])
        return r["result"].get("value")

    def shot(name):
        if OUT:
            time.sleep(0.4)
            r = send("Page.captureScreenshot", format="png")
            with open(os.path.join(OUT, name), "wb") as f:
                f.write(base64.b64decode(r["data"]))

    def check(cond, what):
        print(("OK   " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    send("Runtime.enable")
    ready = False
    for _ in range(300):
        if ev("!!document.querySelector('#app') && !document.querySelector('#app').hidden", False):
            ready = True
            break
        time.sleep(0.05)
    check(ready, f"aplikace naběhla ({time.time() - t0:.1f} s od spuštění)")
    if not ready:
        print("\n".join(logs[-15:]))
        raise SystemExit(1)
    check(ev("ANDROID && typeof loadPyodide === 'undefined'"), "nativní Python místo Pyodide")
    # nová instalace: jazyk podle systému a ve výběru „Automaticky“
    lang0 = ev("[localStorage.getItem('kreeket.lang'), document.querySelector('#lang').value]")
    check(lang0[0] is None and lang0[1] == "auto", f"jazyk po instalaci: Automaticky {lang0}")
    ev("setLang('cs')")
    info = ev("JSON.parse(state.kw.init())")
    check(info["drivers"] > 250, f"ovladače načteny: {info['drivers']}")
    shot("a01-start.png")

    # obraz z testovacích dat
    with open(os.path.join(ROOT, "tests", "images", "Baofeng_UV-5R.img"), "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    ev(f"""(async()=>{{const s=atob('{b64}'); const u=new Uint8Array(s.length);
        for (let i=0;i<s.length;i++) u[i]=s.charCodeAt(i);
        await openFile(new File([u],'Baofeng_UV-5R.img'));}})()""")
    n = ev("state.info ? state.info.channels.filter(c=>!c.empty).length : -1")
    check(n == 37, f"obraz otevřen, obsazeno {n}")
    shot("a02-mem.png")
    ev("""(()=>{openEditor(5); document.querySelector('#f-name').value='ANDROID';
        document.querySelector('#f-freq').value='145.5000'; document.querySelector('#f-save').click();})()""")
    ch = ev("state.info.channels.find(c=>c.number===5)")
    check(ch and ch["name"] == "ANDROID" and ch["freq"] == 145500000, f"úprava kanálu {ch and ch['name']}")
    # podržení prstu na řádku → kontextové menu (dotykový telefon)
    ev("document.querySelector('#hide-empty').checked=true; renderTable && renderTable()")
    r = ev("(()=>{const b=document.querySelector('#mem-table tbody tr').getBoundingClientRect(); return [Math.min(b.x+60, innerWidth-10), b.y+b.height/2];})()")
    send("Input.synthesizeTapGesture", x=r[0], y=r[1], duration=1200, tapCount=1, gestureSourceType="touch")
    time.sleep(0.5)
    menu = ev("!document.querySelector('#ctx-menu').hidden && document.querySelector('#ctx-menu').children.length")
    hint = ev("T('web.hint_rows')")
    check(bool(menu) and "podržení" in hint, f"podržení prstu otevře menu ({menu} položek), nápověda pro dotyk")
    shot("a02b-ctx.png")
    ev("closeCtx()")
    size = ev("state.kw.save_image().toJs().length")
    check(size and size > 4000, f"uložení obrazu vrací bajty ({size} B)")

    # prázdný obraz UV-K10 Pro a jeho nastavení (paleta barev)
    ev("state.dirty=false; showPage('models')")
    time.sleep(0.3)
    ev("""(()=>{const r=JSON.parse(state.kw.new_image('Quansheng_UV-K10_Pro_F4WAT')); setInfo(r);
        showPage('radio');})()""")
    time.sleep(0.5)
    nsw = ev("$$('.rgb-sw').length")
    cards = ev("$$('#rcfg-groups .rcfg-card').length")
    check(nsw == 12 and cards > 3, f"nastavení rádia: {cards} skupin, paleta {nsw} barev")
    shot("a03-radio.png")

    # knihovna bloků a dočasný seznam
    ev("showPage('blocks')")
    for _ in range(40):
        if ev("$$('#blk-list .item, #blk-list > *').length", False):
            break
        time.sleep(0.1)
    nb = ev("$$('#blk-list > *').length")
    check(nb > 5, f"knihovna bloků: {nb} položek")
    shot("a04-blocks.png")
    ev("showPage('scr')")
    shot("a05-scr.png")

    # diagnostika obsahuje údaje o Androidu
    rep = ev("logReport()")
    check("Android" in rep and "Zařízení" in rep, "diagnostika: verze Androidu a zařízení")

    # Zpět zavře dialog, pak vrátí na Paměti
    ev("showPage('mem'); openEditor(1)")
    back1 = ev("androidBack()")
    open_after = ev("!!document.querySelector('dialog[open]')")
    ev("showPage('about')")
    back2 = ev("androidBack()")
    check(back1 and not open_after and back2 and ev("state.page") == "mem", "Zpět: zavře dialog, pak Paměti")

    # model vybraný hledáním → nabídne i Bluetooth (UV-K10 Pro)
    ev("state.dirty=false; state.info=null; openRw('read'); showModelPicker(true)")
    ev("(()=>{const i=document.querySelector('#rw-search'); i.value='uv-k10'; i.dispatchEvent(new Event('input'));})()")
    time.sleep(0.2)
    via = ev("[document.querySelector('#rw-model').value, !document.querySelector('#rw-via').hidden, !!KreeketNative.hasBle(), document.querySelector('#rw-hint').textContent.slice(0, 30)]")
    check(via[0] == "Quansheng_UV-K10_Pro_F4WAT" and (via[1] or not via[2]) and "Prohlížeč" not in via[3],
          f"čtení: hledání vybere model a nabídne Bluetooth {via}")
    shot("a06-rw.png")
    # běžící přenos: Zpět dialog nezavře, znovuotevření ho jen ukáže
    busy = ev("""(()=>{rw.busy=true; androidBack(); const a=document.querySelector('#rw-dlg').open;
        document.querySelector('#rw-dlg').close(); openRw('read'); const b=document.querySelector('#rw-dlg').open;
        rw.busy=false; return [a, b];})()""")
    check(busy == [True, True], f"běžící přenos: Zpět dialog nezavře, lze ho znovu ukázat {busy}")
    ev("document.querySelector('#rw-dlg').close()")

    # čtení přes kabel bez připojeného kabelu → srozumitelná chyba
    err = ev("""(async()=>{try{await androidChoosePort(false); return 'bez chyby';}
        catch(e){return e.message;}})()""")
    check("port" in err.lower() or "nenalezen" in err.lower(), f"bez kabelu: {err}")

    errs = [x for x in logs if x.startswith(("[error]", "[exception]"))]
    check(not errs, "žádné chyby v konzoli" + ("" if not errs else ": " + " | ".join(errs[:3])))
    print("VÝSLEDEK:", "OK" if not fails else f"{len(fails)} CHYB")
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
