#!/usr/bin/env python3
# KREEKET pro Android – snímky telefonu pro Google Play (cs-CZ, en-US)
# Copyright (C) 2026 OK1SIM – GPLv3 (viz COPYING).
"""Projde ladicí aplikaci v emulátoru (Chrome DevTools přes adb) a uloží
snímky 1080×1920 do fastlane/metadata/android/*/images/phoneScreenshots.
Potřebuje websocket-client a běžící emulátor s nainstalovanou aplikací."""
import io
import json
import os
import subprocess
import sys
import time
import urllib.request

import websocket
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from test_android import ADB, PKG, open_mini_image  # noqa: E402

META = os.path.join(os.path.dirname(HERE), "fastlane", "metadata", "android")
PORT = 9445


def adb(*a, raw=False):
    r = subprocess.run([ADB, *a], capture_output=True)
    return r.stdout if raw else r.stdout.decode(errors="replace")


def main() -> None:
    adb("shell", "wm", "size", "1080x1920")
    adb("shell", "settings", "put", "global", "sysui_demo_allowed", "1")
    demo = ["shell", "am", "broadcast", "-a", "com.android.systemui.demo", "-e", "command"]
    adb(*demo, "enter")
    adb(*demo, "clock", "-e", "hhmm", "1200")
    adb(*demo, "battery", "-e", "level", "100", "-e", "plugged", "false")
    adb(*demo, "notifications", "-e", "visible", "false")
    adb(*demo, "status", "-e", "location", "hide")
    try:
        run()
    finally:
        adb(*demo, "exit")
        adb("shell", "wm", "size", "reset")


def run() -> None:
    adb("shell", "am", "force-stop", PKG)
    adb("shell", "am", "start", "-n", f"{PKG}/.MainActivity")
    time.sleep(3)
    pid = adb("shell", "pidof", PKG).strip()
    adb("forward", f"tcp:{PORT}", f"localabstract:webview_devtools_remote_{pid}")
    pages = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
    ws = websocket.create_connection(next(p for p in pages if "index.html" in p["url"])["webSocketDebuggerUrl"],
                                     timeout=60, suppress_origin=True)
    seq = [0]

    def ev(expr):
        seq[0] += 1
        ws.send(json.dumps({"id": seq[0], "method": "Runtime.evaluate", "params": {
            "expression": expr, "awaitPromise": True, "returnByValue": True}}))
        while True:
            m = json.loads(ws.recv())
            if m.get("id") == seq[0]:
                if "exceptionDetails" in m["result"]:
                    raise RuntimeError(json.dumps(m["result"]["exceptionDetails"])[:500])
                return m["result"]["result"].get("value")

    while not ev("!document.querySelector('#app').hidden"):
        time.sleep(0.2)
    # data aplikace se nemažou, jen naposledy použité modely ať jsou ukázkové
    ev("""['kreeket.recent','kreeket.model','kreeket.via'].forEach(k=>localStorage.removeItem(k))""")
    for loc, lang in (("cs-CZ", "cs"), ("en-US", "en")):
        out = os.path.join(META, loc, "images", "phoneScreenshots")
        os.makedirs(out, exist_ok=True)

        def shot(n):
            ev("document.querySelector('#toast').classList.remove('show')")
            time.sleep(0.8)
            # Play chce PNG bez průhlednosti
            Image.open(io.BytesIO(adb("exec-out", "screencap", "-p", raw=True))).convert("RGB").save(
                os.path.join(out, f"{n}.png"), optimize=True)

        # ukázkový seznam: PMR a simplexní kanály z knihovny bloků, dvě zóny
        ev(f"""(async()=>{{setLang('{lang}'); document.documentElement.dataset.theme='dark';
            const s=atob('{open_mini_image()}'); const u=new Uint8Array(s.length);
            for (let i=0;i<s.length;i++) u[i]=s.charCodeAt(i);
            await openFile(new File([u],'uv5r-mini.img')); await ensureBlocks();
            grids.mem.sel=new Set(visibleNums(grids.mem)); await call('mem_op','erase',JSON.stringify([...grids.mem.sel]),0);
            grids.mem.sel.clear(); askWhere=async()=>'end'; setScratch(call('scratch_restore','[]').items);
            await addToScratch('block',{{id:'pmr446',name:''}});}})()""")
        ev("""(()=>{const r=call('insert_items','block:pmr446',1,'overwrite',state.lang); if (r.channels) state.info.channels=r.channels;
            for (const [n,z] of [['PMR',[1,2,3,4,5]],[state.lang==='cs'?'Hory':'Hiking',[2,3]]]) { zoneOp('add',n); zoneOp('assign',n,[z,true],(state.zones||[]).length-1); }
            closeZones(); state.dirty=false; document.querySelector('#hide-empty').checked=true; renderTable(); showPage('mem');})()""")
        # hotový seznam znovu otevřít jako soubor → pak dvě úpravy = proužky a Přehled změn
        ev("""(async()=>{const x=state.kw.save_image(); const b=x.toJs ? x.toJs() : x;
            await openFile(new File([b],'uv5r-mini.img')); document.querySelector('#hide-empty').checked=true; renderTable();
            for (const [n,name] of (state.lang==='cs'?[[2,'Chata'],[3,'Tabor']]:[[2,'Cabin'],[3,'Camp']])) {
              openEditor(n); document.querySelector('#f-name').value=name; document.querySelector('#f-save').click(); } })()""")
        shot(1)
        ev("mobHold(grids.mem,2); mobHold(grids.mem,3); mobHold(grids.mem,4)")
        shot(2)
        ev("mobBack(); openEditor(2)")
        shot(3)
        ev("document.querySelector('#edit-dlg').close(); showPage('blocks')")
        shot(4)
        ev("""(()=>{showPage('radio'); document.querySelector('.rcfg-card > h3').click();})()""")
        shot(5)
        ev("showPage('mem'); openRw('read'); document.querySelector('input[name=rw-via][value=ble]').click()")
        shot(6)
        ev("document.querySelector('#rw-dlg').close(); document.documentElement.dataset.theme='light'; showPage('mem')")
        shot(7)
        ev("state.dirty=false; state.rcfgOpen.clear()")
        print(loc, "→", out)


if __name__ == "__main__":
    main()
