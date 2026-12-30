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


def open_mini_image() -> str:
    """Obraz UV-5R Mini uložený s modelem Open-UV5R-Mini, base64."""
    with open(os.path.join(ROOT, "tests", "images", "Baofeng_UV-5R_Mini.img"), "rb") as f:
        data = f.read()
    sep = b"\x00\xffchirp\xeeimg\x00\x01"
    body = data.split(sep)[0]
    info = {"rclass": "UV5RMiniOpen", "vendor": "Baofeng", "model": "UV-5R Mini",
            "variant": "Open-UV5R-Mini", "chirp_version": "daily-20260101"}
    return base64.b64encode(body + sep + base64.b64encode(json.dumps(info).encode())).decode()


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
    # Zpět / Znovu a přehled změn (nativní Python, ne Pyodide)
    hu = ev("""(()=>{const was=()=>state.info.channels.find(c=>c.number===5).name;
        const txt=changesHtml(), btn=!!$('#toast button'); historyStep(-1); const a=was();
        historyStep(1); return [btn, txt.includes('ANDROID'), a, was(), $('#panel').offsetParent===null];})()""")
    check(hu[0] and hu[1] and hu[2] != "ANDROID" and hu[3] == "ANDROID" and hu[4], f"Zpět, Znovu a přehled změn {hu}")
    # podržení prstu na řádku → kontextové menu (dotykový telefon)
    ev("document.querySelector('#hide-empty').checked=true; renderTable && renderTable()")
    r = ev("(()=>{const b=document.querySelector('#mem-table tbody tr').getBoundingClientRect(); return [Math.min(b.x+60, innerWidth-10), b.y+b.height/2];})()")
    send("Input.synthesizeTapGesture", x=r[0], y=r[1], duration=1200, tapCount=1, gestureSourceType="touch")
    time.sleep(0.5)
    hold = ev("[grids.mem.sel.size, !document.querySelector('#m-selbar').hidden, document.querySelector('#edit-dlg').open]")
    shot("a02c-select.png")
    ev("document.querySelector('#m-sel-more').click()")
    menu = ev("!document.querySelector('#ctx-menu').hidden && document.querySelectorAll('#ctx-menu button').length")
    check(hold == [1, True, False] and bool(menu), f"podržení prstu vybere kanál, lišta dole a nabídka ({menu} položek) {hold}")
    shot("a02b-ctx.png")
    bk = ev("[androidBack(), document.querySelector('#ctx-menu').hidden, grids.mem.sel.size, androidBack(), grids.mem.sel.size]")
    check(bk == [True, True, 1, True, 0], f"Zpět: zavře nabídku, pak zruší výběr {bk}")
    send("Input.synthesizeTapGesture", x=r[0] + 60, y=r[1], duration=60, tapCount=1, gestureSourceType="touch")
    time.sleep(0.5)
    check(ev("document.querySelector('#edit-dlg').open"), "klepnutí na kanál otevře úpravu")
    shot("a02d-edit.png")
    ev("androidBack()")
    size = ev("state.kw.save_image().toJs().length")
    check(size and size > 4000, f"uložení obrazu vrací bajty ({size} B)")
    # poznámka kanálu má na telefonu vlastní řádek
    ev("showPage('mem')")
    nt = ev("""(()=>{const c=state.info.channels.find(c=>!c.empty), was=c.comment; c.comment='70 cm FM simplex (IARU R1)'; renderTable();
      const e=document.querySelector(`#mem-table tr[data-n="${c.number}"] .nt`);
      const r=e ? [e.textContent, e.scrollWidth <= e.clientWidth, e.offsetHeight < 24] : null;
      c.comment=was; renderTable(); return r;})()""")
    check(nt == ["70 cm FM simplex (IARU R1)", True, True], f"poznámka kanálu na jednom vlastním řádku {nt}")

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
    # převaděče ze smoce: v aplikaci se stahují živě (na webu brání CORS)
    ev("showBlock('repeaters-cz-online')")
    has = ev("!!document.querySelector('#blk-online')")
    check(has, "online blok převaděčů ze smoce má tlačítko pro přidání")
    if has:
        ev("window.__scrBefore = state.scr.length; askWhere = async () => 'end';"
           "document.querySelector('#blk-online').click()")
        added = 0
        for _ in range(450):
            added = ev("state.scr.length - window.__scrBefore") or 0
            if added:
                break
            time.sleep(0.1)
        check(added > 100, f"převaděče ze smoce staženy do dočasného seznamu: {added}")
        shot("a04b-smoce.png")
        ev("setScratch(call('scratch_restore','[]').items)")
    ev("showPage('scr')")
    shot("a05-scr.png")
    # spodní lišta: dlouhý popisek se neusekne (ne „Dočasný s…“)
    nav = ev("""(()=>{const s=document.querySelector('button.nav[data-page=scr] > span:nth-child(2)');
      const r=document.createRange(); r.selectNodeContents(s); const lines=r.getClientRects().length;
      return [s.scrollHeight <= s.clientHeight + 1 && s.scrollWidth <= s.clientWidth + 1, lines];})()""")
    check(nav[0] and nav[1] <= 2, f"spodní lišta: popisek Dočasný seznam celý {nav}")
    # nadpis stránky se neuřízne
    hd = ev("(()=>{const h=document.querySelector('#title'); return [h.textContent, h.scrollWidth <= h.clientWidth];})()")
    check(hd[0] and hd[1], f"nadpis Dočasného seznamu celý {hd}")
    # rozbalovací seznamy: šipka dál od okraje, zvolený text celý
    sl = ev("""(()=>{const bad=[]; let n=0; for (const p of ['blocks','settings']) { showPage(p); $('#page-blocks').classList.remove('detail');
      for (const s of $$('#page-'+p+' select')) { if (!s.offsetParent) continue; n++;
        if (!/100% - 1[24]px/.test(getComputedStyle(s).backgroundPosition) || !selFits(s)) bad.push(s.id); } }
      return [n, bad];})()""")
    check(sl[0] >= 4 and not sl[1], f"rozbalovací seznamy: šipka i text {sl}")
    shot("a05b-set.png")
    ev("showPage('blocks')")
    shot("a05c-blocks.png")

    # O programu: štítek aplikace pro Android, jen číslo verze, novinky jen odkazem na vydání pro Android
    ev("showPage('about')")
    ab = ev("""[document.querySelector('#page-about .badge').textContent, document.querySelector('#ver').textContent,
      (document.querySelector('#whatsnew a')||{}).href || '', document.querySelectorAll('#whatsnew li').length]""")
    check(ab[0] == "Aplikace pro Android" and ab[1] == json.loads(ev("KreeketNative.appVersion()"))["name"] and "/releases/tag/android-v" in ab[2] and ab[3] == 0,
          f"O programu: Android štítek, verze a novinky {ab}")
    shot("a05b-about.png")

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

    # zóny kanálů (jen Open-UV5R-Mini): přidat, zařadit, sloupec, uložení v obrazu
    img = open_mini_image()
    ev(f"""(async()=>{{const s=atob('{img}'); const u=new Uint8Array(s.length);
        for (let i=0;i<s.length;i++) u[i]=s.charCodeAt(i);
        await openFile(new File([u],'open-mini.img'));}})()""")
    ev("""(()=>{document.querySelector('#mem-zones').click();
        document.querySelector('#zone-name').value='PMR'; document.querySelector('#zone-add').click();
        document.querySelectorAll('#zone-members input')[2].click();})()""")
    shot("a20-zones.png")
    z = ev("[document.querySelector('#zones-dlg').open, JSON.parse(state.kw.zones_info()).zones]")
    ev("document.querySelector('#zone-close').click()")
    time.sleep(0.4)                      # tabulka se překreslí až po zavření okna
    n = ev("state.info.channels.filter(c=>(c.zones||[]).includes('PMR')).length")
    check(z[0] and len(z[1]) == 1 and "PMR" in str(z[1]) and n == 1, f"zóny kanálů: {z} {n}")

    # Open-UV5R-Mini: vlastní model vedle původního, oba přes Bluetooth
    om = ev("""(()=>{const o=state.models.find(m=>m.ident==='Baofeng_UV-5R_Mini_Open-UV5R-Mini');
      const s=state.models.find(m=>m.ident==='Baofeng_UV-5R_Mini');
      return [o&&o.label, s&&s.label, !!state.kw.ble_capable('Baofeng_UV-5R_Mini_Open-UV5R-Mini')];})()""")
    check(om == ["Baofeng UV-5R Mini (Open-UV5R-Mini)", "Baofeng UV-5R Mini", True],
          f"model Baofeng UV-5R Mini (Open-UV5R-Mini) vedle původního, s Bluetooth {om}")
    # UV-K10 Pro s F4HWN Fusion: vlastní model, jen kabel, nastavení se sestaví
    km = ev("""(()=>{const id='Quansheng_UV-K10_Pro_F4HWN_Fusion';
      const o=state.models.find(m=>m.ident===id);
      return [o&&o.label, !!state.kw.ble_capable(id)];})()""")
    check(km == ["Quansheng UV-K10 Pro (F4HWN Fusion)", False],
          f"model Quansheng UV-K10 Pro (F4HWN Fusion), jen kabel {km}")

    # model vybraný hledáním → nabídne i Bluetooth (UV-K10 Pro)
    ev("state.dirty=false; state.info=null; openRw('read'); showModelPicker(true)")
    ev("(()=>{const i=document.querySelector('#rw-search'); i.value='k10 pro (f4wat'; i.dispatchEvent(new Event('input'));})()")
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

    # rádio s pamětí na dvě části: záložky Left / Right
    with open(os.path.join(ROOT, "tests", "images", "Yaesu_FT-8800.img"), "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    pt = ev(f"""(async()=>{{const s=atob('{b64}'); const u=new Uint8Array(s.length);
        for (let i=0;i<s.length;i++) u[i]=s.charCodeAt(i);
        state.dirty=false; await openFile(new File([u],'ft.img')); showPage('mem');
        const tabs=()=>$$('#groups .grp').map(b=>b.textContent.trim()+(b.classList.contains('on')?'*':'')).join('|');
        const a=tabs(); $('#groups .grp:nth-child(2)').click(); return [a, tabs(), usedCount()];}})()""")
    check(pt == ["Left 34*|Right 36", "Left 34|Right 36*", 70], f"části paměti {pt}")
    shot("a30-parts.png")

    test_updates(ev, check, shot)

    errs = [x for x in logs if x.startswith(("[error]", "[exception]")) and "kontrola aktualizací" not in x]
    check(not errs, "žádné chyby v konzoli" + ("" if not errs else ": " + " | ".join(errs[:3])))
    print("VÝSLEDEK:", "OK" if not fails else f"{len(fails)} CHYB")
    raise SystemExit(1 if fails else 0)


def _fake_github(files, releases):
    """Lokální „GitHub“: /releases + soubory; telefon ho vidí přes adb reverse."""
    import http.server
    import threading

    hits = []

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            path = self.path.split("?")[0]
            hits.append(path)
            body = json.dumps(releases).encode() if path.endswith("/releases") else files.get(path)
            if body is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    srv.hits = hits
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_updates(ev, check, shot):
    """Aktualizace aplikace: Nastavení, kontrola, beta, chyby; s UPD_APK i instalace."""
    import hashlib
    ver = ev("JSON.parse(KreeketNative.appVersion())")
    if not ver.get("updates"):
        # varianta play: aktualizuje Google Play – sekce skrytá, žádná kontrola
        ev("showPage('settings')")
        time.sleep(0.3)
        check(ev("document.querySelector('#set-upd').hidden"), "varianta play: bez vlastních aktualizací")
        return
    ev("localStorage.removeItem('kreeket.upd_beta'); localStorage.removeItem('kreeket.upd_auto'); showPage('settings')")
    time.sleep(0.3)
    st = ev("""[!document.querySelector('#set-upd').hidden, document.querySelector('#set-upd-ver').textContent,
        document.querySelector('#set-upd-auto').checked, document.querySelector('#set-upd-beta').checked]""")
    check(st[0] and st[1] == ver["name"] and st[2] and st[3] == ("-" in ver["name"]),
          f"Nastavení → Aktualizace aplikace: verze, auto zapnuto, beta podle verze {st}")
    shot("a07-upd-settings.png")

    new_apk = os.environ.get("UPD_APK")
    new_code = int(os.environ.get("UPD_CODE", "999999"))
    apk = open(new_apk, "rb").read() if new_apk else b"not an apk"
    files = {"/dl/new.apk": apk, "/dl/new.apk.sha256": (hashlib.sha256(apk).hexdigest() + "  new.apk\n").encode()}
    releases = [
        {"tag_name": "v9.9.9", "prerelease": False, "draft": False, "assets": []},   # desktop – přeskočit
        {"tag_name": f"android-v0.2.0-beta.1.{new_code}", "prerelease": True, "draft": False,
         "body": "**Test** aktualizace", "html_url": "https://example.invalid/r",
         "published_at": "2026-12-17T08:00:00Z", "assets": []},
    ]
    srv = _fake_github(files, releases)
    port = srv.server_port
    adb("reverse", f"tcp:{port}", f"tcp:{port}")
    base = f"http://127.0.0.1:{port}"
    releases[1]["assets"] = [
        {"name": "KREEKET-0.2.0-beta.1-android.apk", "size": len(apk), "browser_download_url": base + "/dl/new.apk"},
        {"name": "KREEKET-0.2.0-beta.1-android.apk.sha256", "size": 80, "browser_download_url": base + "/dl/new.apk.sha256"},
    ]
    try:
        ev(f"localStorage.setItem('kreeket.updapi', '{base}/repos/x/releases')")
        # beta vypnuto → beta vydání se nenabídne
        ev("(()=>{const c=document.querySelector('#set-upd-beta'); c.checked=false; c.dispatchEvent(new Event('change'));})()")
        time.sleep(2)
        no = ev("[document.querySelector('#upd-dlg').open, document.querySelector('#toast').textContent]")
        check(not no[0], f"bez beta verzí se beta vydání nenabízí {no}")
        # beta zapnuto → dialog s novou verzí
        ev("(()=>{const c=document.querySelector('#set-upd-beta'); c.checked=true; c.dispatchEvent(new Event('change'));})()")
        for _ in range(40):
            if ev("document.querySelector('#upd-dlg').open", False):
                break
            time.sleep(0.1)
        d = ev("[document.querySelector('#upd-dlg').open, document.querySelector('#upd-versions').textContent, document.querySelector('#upd-notes').textContent]")
        check(d[0] and "0.2.0-beta.1" in d[1].split("→")[-1] and ver["name"] in d[1] and str(new_code) not in d[1] and d[2] == "Test aktualizace", f"nalezena nová verze, dialog {d[1]!r}")
        shot("a08-upd-dlg.png")

        def run_install(wait=60):
            ev("state.dirty=false; document.querySelector('#upd-err').textContent=''; document.querySelector('#upd-status').textContent=''; document.querySelector('#upd-go').click()")
            for _ in range(wait * 10):
                e = ev("document.querySelector('#upd-err').textContent", False)
                s = ev("document.querySelector('#upd-status').textContent", False)
                if e or "Android" in s:
                    return e, s
                time.sleep(0.1)
            return "", ev("document.querySelector('#upd-status').textContent", False)

        # podvržený otisk → zrušeno
        good_sha = files["/dl/new.apk.sha256"]
        files["/dl/new.apk.sha256"] = b"0" * 64 + b"\n"
        e, _ = run_install()
        check("nesouhlasí" in e, f"špatný SHA-256: {e!r}")
        files["/dl/new.apk.sha256"] = good_sha
        if not new_apk:
            e, _ = run_install()
            check("poškozený" in e or "podezřelý" in e, f"neplatný balíček: {e!r}")
            return
        # balíček podepsaný jiným klíčem (např. vydání z GitHubu proti ladicímu APK)
        foreign = os.environ.get("FOREIGN_APK")
        if foreign:
            fa = open(foreign, "rb").read()
            files["/dl/new.apk"], files["/dl/new.apk.sha256"] = fa, (hashlib.sha256(fa).hexdigest() + "\n").encode()
            e, _ = run_install()
            check("jiným klíčem" in e, f"cizí podpis: {e!r}")
            files["/dl/new.apk"], files["/dl/new.apk.sha256"] = apk, good_sha
        # skutečná instalace (KREEKET musí smět instalovat aplikace)
        adb("shell", "appops", "set", PKG, "REQUEST_INSTALL_PACKAGES", "allow")
        e, s = run_install(120)
        check(not e, f"stažení a ověření bez chyby, stav {s!r} {e!r}")
        shot("a09-upd-install.png")
        # instalátor se otevřel hned napoprvé; po jeho zavření jde instalace zopakovat bez stahování
        def installer_up():
            top = adb("shell", "dumpsys activity activities | grep -m1 -i topResumedActivity", check=False)
            return "packageinstaller" in top.lower(), top.strip()
        for _ in range(50):
            up = installer_up()
            if up[0]:
                break
            time.sleep(0.2)
        check(up[0], f"systémový instalátor otevřen napoprvé {up[1]}")
        adb("shell", "input", "keyevent", "4")
        time.sleep(2)
        again = ev("[document.querySelector('#upd-dlg').open, document.querySelector('#upd-go').disabled, document.querySelector('#upd-err').textContent]")
        check(again == [True, False, ""], f"po zavření instalátoru jde aktualizace zopakovat {again}")
        n = srv.hits.count("/dl/new.apk")
        e, s = run_install(60)
        check(not e and srv.hits.count("/dl/new.apk") == n, f"druhý pokus bez nového stahování {s!r} {e!r}")
        # systémové potvrzení instalace (pokud ho Android chce) – tlačítko Aktualizovat/Update
        import re
        for _ in range(60):
            out = adb("shell", f"dumpsys package {PKG} | grep versionCode", check=False)
            if f"versionCode={new_code}" in out:
                break
            adb("shell", "uiautomator", "dump", "/sdcard/kreeket-ui.xml", check=False)
            dump = adb("shell", "cat", "/sdcard/kreeket-ui.xml", check=False)
            # Play Protect (neznámá aplikace): Více podrobností → Instalovat bez kontroly
            m = re.search(r'text="[^"]*Install without scanning"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', dump)
            if m:
                adb("shell", "input", "tap", str((int(m.group(1)) + int(m.group(3))) // 2), str(int(m.group(4)) - 25), check=False)
                time.sleep(1)
                continue
            m = re.search(r'text="(More details|Update|Aktualizovat|Install|Instalovat)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', dump)
            if m:
                x = (int(m.group(2)) + int(m.group(4))) // 2
                y = (int(m.group(3)) + int(m.group(5))) // 2
                adb("shell", "input", "tap", str(x), str(y), check=False)
            time.sleep(1)
        out = adb("shell", f"dumpsys package {PKG} | grep versionCode", check=False)
        check(f"versionCode={new_code}" in out, f"nová verze nainstalována: {out.strip()}")
    finally:
        adb("reverse", "--remove", f"tcp:{port}", check=False)
        srv.shutdown()


if __name__ == "__main__":
    main()
