# KREEKET Web – Zpět/Znovu, přehled změn, skupiny a panel úprav v prohlížeči.
#   python web/test_history_web.py web/_site [složka na snímky] [téma]
# Copyright (C) 2026 OK1SIM – GPLv3. Pomocné okolí stejné jako test_web.py,
# jen na jiných portech, aby šly oba testy pustit najednou.
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

SITE, OUT = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
THEME = sys.argv[3] if len(sys.argv) > 3 else "dark"
def _free_port():
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0))
        return k.getsockname()[1]


P1, P2 = _free_port(), _free_port()      # vlastní porty: světlý a tmavý běh současně
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if OUT:
    os.makedirs(OUT, exist_ok=True)
tmp = tempfile.mkdtemp(prefix="khist-")
site = os.path.join(tmp, "site")
shutil.copytree(SITE, site)
# obraz UV-5R Mini označený jako open firmware = umí zóny
MAGIC = b"\x00\xffchirp\xeeimg\x00\x01"
raw = open(os.path.join(ROOT, "tests/images/Baofeng_UV-5R_Mini.img"), "rb").read().split(MAGIC)[0]
meta = {"rclass": "UV5RMiniOpen", "vendor": "Baofeng", "model": "UV-5R Mini",
        "variant": "Open-UV5R-Mini", "chirp_version": "daily-20260101"}
with open(os.path.join(site, "o.img"), "wb") as f:
    f.write(raw + MAGIC + base64.b64encode(json.dumps(meta).encode()))
shutil.copy(os.path.join(ROOT, "tests/images/Yaesu_FT-8800.img"), os.path.join(site, "p.img"))
srv = subprocess.Popen([sys.executable, "-m", "http.server", str(P1), "--bind", "127.0.0.1"],
                       cwd=site, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
chrome = subprocess.Popen(
    ["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run",
     f"--remote-debugging-port={P2}", f"--user-data-dir={tmp}/p", "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
fails, errors = [], []
try:
    for _ in range(100):
        try:
            tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{P2}/json/list"))
            page = [t for t in tabs if t["type"] == "page"][0]
            break
        except Exception:
            time.sleep(0.2)
    ws = websocket.create_connection(page["webSocketDebuggerUrl"], timeout=60)
    seq = [0]

    def send(method, **params):
        seq[0] += 1
        ws.send(json.dumps({"id": seq[0], "method": method, "params": params}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == seq[0]:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})
            if msg.get("method") == "Runtime.exceptionThrown":
                errors.append(json.dumps(msg["params"]["exceptionDetails"])[:500])

    def ev(expr):
        r = send("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(expr[:80] + json.dumps(r["exceptionDetails"])[:600])
        return r["result"].get("value")

    def shot(name):
        if OUT:
            time.sleep(0.4)
            with open(os.path.join(OUT, name + ".png"), "wb") as f:
                f.write(base64.b64decode(send("Page.captureScreenshot", format="png")["data"]))

    def check(cond, what):
        print(("OK   " if cond else "FAIL ") + what)
        if not cond:
            fails.append(what)

    def click(sel):
        """Opravdový klik myší doprostřed prvku (vyvolá i opuštění políčka)."""
        x, y = ev(f"""(()=>{{const e=document.querySelector({json.dumps(sel)});
            e.scrollIntoView({{block:'nearest'}}); const b=e.getBoundingClientRect();
            return [b.left+Math.min(60,b.width/2), b.top+b.height/2];}})()""")
        for typ in ("mousePressed", "mouseReleased"):
            send("Input.dispatchMouseEvent", type=typ, x=x, y=y, button="left", clickCount=1)
            time.sleep(0.05)
        time.sleep(0.1)

    def row(n):
        return f'#mem-table tbody tr[data-n="{n}"]'

    def key(k, code, vk, mods=0):
        for typ in ("rawKeyDown", "keyUp"):
            send("Input.dispatchKeyEvent", type=typ, key=k, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        time.sleep(0.1)

    def ch(n, field="name"):
        return ev(f"state.info.channels.find(c=>c.number==={n}).{field}")

    def size(w, h, mobile=False):
        send("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)
        time.sleep(0.2)

    def undo_all():
        ev("(()=>{while(state.hist.undo) historyStep(-1);})()")

    send("Runtime.enable"); send("Page.enable")
    size(1400, 840)
    send("Page.navigate", url=f"http://127.0.0.1:{P1}/index.html")
    for _ in range(600):
        if ev("!!document.querySelector('#app') && !document.querySelector('#app').hidden"):
            break
        time.sleep(0.1)
    ev(f"document.documentElement.dataset.theme='{THEME}'; setLang('cs')")
    ev("(async()=>{const b=await (await fetch('o.img')).arrayBuffer(); await openFile(new File([b],'o.img'));})()")
    check(ev("!state.hist.undo && !state.hist.on && $('#chg-btn').hidden"), "po otevření žádná změna")
    check(ev("!$('#panel').hidden && $('#groups').hidden"), "panel je vidět, skupiny nejsou")

    # --- panel jednoho kanálu ---
    click(row(2))
    check(ev("inPanel() && state.editing===2 && !$('#edit-dlg').open"), "klik na řádek = kanál v panelu")
    ev("$('#f-name').focus()")
    send("Input.insertText", text="PMR 2")
    click(row(3))                       # klik jinam při rozepsaném názvu
    check(ch(2) == "PMR 2" and ch(3) != "PMR 2", "rozepsaný název se uložil správnému kanálu")
    check(ev("state.editing===3 && [...grids.mem.sel].join()==='3'"), "a klik vybral nový kanál")
    check(ev(f"document.querySelector('{row(2)}').classList.contains('chg')"), "změněný řádek má proužek")
    ev("$('#f-power').value='Low'; $('#f-power').dispatchEvent(new Event('change',{bubbles:true}))")
    check(ch(3, "power") == "Low", "výběr platí hned")
    time.sleep(0.2)
    shot("01-panel")
    ev("$('#f-freq').value=''; $('#f-freq').dispatchEvent(new Event('change',{bubbles:true}))")
    check(ch(3, "freq") > 0 and ev("$('#panel-err').textContent.length>0"), "smazaný kmitočet kanál nesmaže")
    ev("document.activeElement.blur()")
    key("z", "KeyZ", 90, 2)
    check(ch(3, "power") == "High" and ev("$('#f-power').value") == "High", "Ctrl+Z vrátí výkon i v panelu")
    key("z", "KeyZ", 90, 2)
    check(ch(2) != "PMR 2" and not ev("state.hist.undo"), "druhé Ctrl+Z vrátí název")
    key("y", "KeyY", 89, 2)
    check(ch(2) == "PMR 2", "Ctrl+Y název zase nastaví")
    undo_all()

    # --- další sloupce vedle panelu ---
    ev("if(!$('#show-extra').checked) $('#show-extra').click()")
    vis = ev("""(()=>{const w=$('#mem-table').parentElement.getBoundingClientRect();
        const h=$$('#mem-table thead th.x'); const r=h[0].getBoundingClientRect();
        const i=[...h[0].parentElement.children].indexOf(h[0]);
        const td=$('#mem-table tbody tr[data-n="2"]').children[i];
        return [h.length, r.right<=w.right, i, td.className, !$('#f-extra-box').hidden];})()""")
    check(vis[0] > 3 and vis[1] and vis[2] == 3 and "x" in vis[3].split() and vis[4], f"další sloupce jsou vidět i vedle panelu {vis}")
    shot("01b-extra")
    # --- název ani frekvence se nesmí zkrátit ---
    CUT = """(()=>[...document.querySelectorAll('#mem-table tbody tr')].slice(0,40).flatMap(r=>
        [...r.querySelectorAll('td:nth-child(2),td.freq,.mr-1 b,.mr-1 .fq')])
        .filter(e=>e.scrollWidth>e.clientWidth+1 && getComputedStyle(e).display!=='inline'
            || getComputedStyle(e).textOverflow==='ellipsis').length)()"""
    ev("""(()=>{const c=state.info.channels.find(c=>c.number===3); window.__n=c.name;
        c.name='WWWWWWWWWWWWWWWW'; renderTable(); state.editing=null; refreshPanel(); openEditor(3)})()""")
    check(ev(CUT) == 0 and ev("$('#f-name').value.length") == 16
          and ev("$('#f-name').scrollWidth<=$('#f-name').clientWidth && $('#f-freq').scrollWidth<=$('#f-freq').clientWidth"),
          "dlouhý název a frekvence jsou celé v tabulce i v panelu")
    shot("01c-long")
    size(360, 800, True); ev("renderTable()")
    check(ev(CUT) == 0, "dlouhý název a frekvence jsou celé i na telefonu")
    shot("01d-long-phone")
    nt = ev("""(()=>{const c=state.info.channels.find(c=>c.number===3); c.comment='70 cm FM simplex (IARU R1)'; renderTable();
        const e=$('#mem-table tr[data-n="3"] .nt'); const r=[e.textContent, e.scrollWidth<=e.clientWidth, e.offsetHeight<24];
        c.comment=''; renderTable(); return r;})()""")
    check(nt == ["70 cm FM simplex (IARU R1)", True, True], f"poznámka je na telefonu na jednom vlastním řádku {nt}")
    size(1400, 840)
    ev("""(()=>{state.info.channels.find(c=>c.number===3).name=window.__n; renderTable(); refreshPanel()})()""")

    # --- víc kanálů ---
    ev("grids.mem.sel=new Set([2,3,4]); renderSel(grids.mem)")
    check(ev("!$('#panel-bulk').hidden && $('#panel-form').hidden"), "víc kanálů = společná políčka")
    ev("""(()=>{const s=$('#panel-bulk [data-k="power"]'); s.value='Low'; s.dispatchEvent(new Event('change',{bubbles:true}))})()""")
    check([ch(n, "power") for n in (2, 3, 4)] == ["Low"] * 3, "hromadná změna platí hned")
    ev("grids.mem.sel=new Set([4,5]); renderSel(grids.mem)")
    check(ev("""$('#panel-bulk [data-k="power"]').selectedOptions[0].textContent""") == "různé", "rozdílné hodnoty = různé")
    shot("02-bulk")

    # --- skupiny ---
    ev("""zoneOp('add','PMR'); zoneOp('assign','PMR',[[2,3],true],0);
          zoneOp('add','RPT'); zoneOp('assign','RPT',[[5],true],1); closeZones()""")
    check(ev("$$('#groups .grp').map(b=>b.textContent.trim()).join('|')").startswith("Vše "), "záložky skupin")
    click("#groups .grp:nth-child(2)")
    check(ev("visibleNums(grids.mem).join()") == "2,3", "záložka ukáže jen svou zónu")
    shot("03-group")
    click("#groups .grp:nth-child(1)")

    check(not ev("$('#toast button')"), "Zpět z hlášky po další změně zmizí")
    # --- přehled změn ---
    ev("grids.mem.sel=new Set([8]); memOp('erase')")
    check(ev("$('#toast button').textContent") == "Zpět", "po smazání hláška nabídne Zpět")
    ev("openChanges()")
    txt = ev("$('#chg-body').innerText")
    check("Výkon: High → Low" in txt and "Smazaný kanál" in txt and "PMR" in txt, "přehled změn")
    shot("04-changes")
    ev("$('#chg-dlg').close()")
    ev("""Object.defineProperty(navigator,'serial',{value:{},configurable:true}); openRw('write')""")
    check(ev("$('#rw-dlg').open && $('#rw-changes').innerText.includes('Smazaný kanál')"), "přehled změn i před zápisem")
    shot("05-write")
    ev("$('#rw-dlg').close()")
    click("#toast button") if ev("$('#toast').classList.contains('show')") else ev("historyStep(-1)")
    check(not ch(8, "empty"), "smazaný kanál je zpátky")

    # --- nastavení rádia ---
    ev("showPage('radio')")
    ev("""(()=>{const s=$$('#rcfg-groups select[data-kind="list"]').find(x=>x.options.length>1&&!x.disabled);
          window.__was=s.value; window.__id=s.dataset.id; s.selectedIndex=(s.selectedIndex+1)%s.options.length;
          s.dispatchEvent(new Event('change',{bubbles:true}));})()""")
    ev("historyStep(-1)")
    check(ev("""$(`#rcfg-groups [data-id="${window.__id}"]`).value===window.__was && !state.rcfgPending && state.hist.redo"""), "Zpět vrátí i nastavení rádia")
    ev("showPage('mem')")

    # --- dočasný seznam si formulář půjčí a vrátí ---
    ev("(async()=>{grids.mem.sel=new Set([2]); renderSel(grids.mem); await addToScratch('mem'); showPage('scr'); openEditor(1,'scr')})()")
    check(ev("$('#edit-dlg').open && !inPanel()"), "úprava v dočasném seznamu je v okně")
    check(ev("!$('#scr-table tr.chg')"), "v dočasném seznamu nejsou proužky")
    ev("$('#edit-dlg').close(); showPage('mem')")
    check(ev("inPanel() && state.editTarget==='mem'"), "v Pamětech je formulář zase v panelu")

    # --- vypnutý panel a úzké okno = okno jako dřív ---
    ev("$('#show-panel').click()")
    ev("openEditor(2)")
    check(ev("$('#edit-dlg').open && $('#panel').hidden"), "vypnutý panel → okno úprav")
    ev("$('#edit-dlg').close(); $('#show-panel').click()")
    size(1100, 760)
    check(ev("$('#panel').hidden && $('#l-panel').hidden"), "úzké okno panel nemá")
    shot("06-narrow")

    # --- nadpisy na úzkém telefonu celé ve všech jazycích ---
    size(320, 700, True)
    cut = ev("""(()=>{const was=state.lang, bad=[]; for (const l of ['cs','sk','en','de','pl','fr','hr','sr','me','uk','it','es','pt','ru','nl','sv','nb','hi']) { setLang(l);
        for (const p of ['mem','radio','scr','blocks','settings']) { showPage(p); const h=$('#title');
          if (h.scrollWidth>h.clientWidth || h.offsetHeight>60) bad.push(l+':'+p+' '+h.textContent); } }
        setLang(was); showPage('mem'); return bad;})()""")
    check(not cut, f"nadpisy na telefonu nejsou uříznuté {cut}")

    # --- rozbalovací seznamy: šipka dál od okraje, zvolený text celý ve všech jazycích ---
    for w, h, mob in ((1464, 875, False), (360, 800, True)):
        size(w, h, mob)
        bad = ev("""(()=>{const was=state.lang, bad=[]; for (const l of ['cs','sk','en','de','pl','fr','hr','sr','me','uk','it','es','pt','ru','nl','sv','nb','hi']) { setLang(l);
            for (const p of ['blocks','settings']) { showPage(p); $('#page-blocks').classList.remove('detail');
              for (const s of $$('#page-'+p+' select')) { if (!s.offsetParent) continue; const cs=getComputedStyle(s);
                if (cs.appearance!=='none' || parseFloat(cs.paddingRight)<30 || !/100% - 1[24]px/.test(cs.backgroundPosition)) bad.push(s.id+' šipka '+cs.backgroundPosition);
                if (!selFits(s)) bad.push(l+' '+s.selectedOptions[0].textContent); } } }
            setLang(was); showPage('mem'); return [...new Set(bad)];})()""")
        check(not bad, f"rozbalovací seznamy při šířce {w}: šipka i text {bad}")

    # dlouhé názvy modelů: celé v seznamu i v „Naposledy použité“
    for w, h, mob in ((1464, 875, False), (360, 800, True)):
        size(w, h, mob)
        r = ev("""(async()=>{openRw('read'); showModelPicker(true); await new Promise(r=>setTimeout(r,300)); const s=$('#rw-model');
            const ids=[...s.options].sort((a,b)=>b.textContent.length-a.textContent.length).slice(0,2).map(o=>o.value);
            const o=[...s.options].find(o=>/Open-UV5R-Mini/.test(o.textContent)); ids.unshift(o.value);
            const keep=localStorage.getItem('kreeket.recent'); ids.slice().reverse().forEach(id=>rememberModel(id,'ble')); renderRecent();
            s.value=ids[0]; o.scrollIntoView({block:'nearest'});
            const cut=$$('#rw-recent .rc-name').filter(e=>e.scrollWidth>e.clientWidth || getComputedStyle(e).textOverflow==='ellipsis').map(e=>e.textContent);
            const res=[s.scrollWidth-s.clientWidth, cut, $$('#rw-recent .rc-name').length, $('#rw-dlg').scrollWidth-$('#rw-dlg').clientWidth];
            if (keep===null) localStorage.removeItem('kreeket.recent'); else localStorage.setItem('kreeket.recent',keep); return res;})()""")
        shot(f"06-models-{w}")
        check(r[:2] == [0, []] and r[2] >= 2 and r[3] == 0, f"názvy modelů celé při šířce {w}: {r}")
        ev("$('#rw-dlg').close(); renderRecent()")

    # --- telefon ---
    size(412, 840, True)
    ev("renderTable()")
    shot("07-phone")
    ev("openEditor(4); $('#f-name').value='TEL'; $('#f-save').click()")
    check(ch(4) == "TEL" and ev("$('#toast button').textContent") == "Zpět", "telefon: uložení nabídne Zpět")
    shot("08-phone-toast")
    ev("historyStep(-1)")
    check(ch(4) != "TEL", "telefon: Zpět funguje")
    ev("$('#m-more').click()")
    check("Přehled změn" in ev("$('#ctx-menu').innerText"), "telefon: nabídka má Zpět a přehled")
    shot("09-phone-menu")
    ev("closeCtx(); openRw('write')")
    shot("10-phone-write")
    ev("$('#rw-dlg').close()")
    check(not ev("document.documentElement.scrollWidth>innerWidth"), "telefon: nic nepřetéká")
    # --- rádio s pamětí na dvě části (Left / Right) ---
    for w, h, mob in ((360, 800, True), (1464, 875, False)):
        size(w, h, mob)
        ev("(async()=>{state.dirty=false; const b=await (await fetch('p.img')).arrayBuffer(); await openFile(new File([b],'p.img'));})()")
        tabs = "$$('#groups .grp').map(b=>b.innerText.replace(/\\s+/g,' ').trim()+(b.classList.contains('on')?'*':'')).join('|')"
        check(ev(tabs) == "Left 34*|Right 36", f"části paměti jako záložky ({w}) {ev(tabs)}")
        left = ev("JSON.stringify(state.info.channels)")
        click("#groups .grp:nth-child(2)")
        check(ev(tabs) == "Left 34|Right 36*" and ev("visibleNums(grids.mem).length") == 36 and ev("usedCount()") == 70, "přepnutí na Right")
        shot(f"11-parts-{w}")
        num = ev("state.info.channels.find(c=>!c.empty).number")
        ev(f"grids.mem.sel=new Set([{num}]); memOp('erase')")
        check(ev("state.hist.changed.join()") == str(num), "změna v části Right")
        click("#groups .grp:nth-child(1)")
        check(ev("JSON.stringify(state.info.channels)") == left and not ev("state.hist.changed.length") and ev("!$('#chg-btn').hidden || isMob()"), "část Left je beze změny, přehled změn zůstal")
        check(f"Right {num}" in ev("changesHtml()"), "přehled změn říká, ve které části")
        ev("historyStep(-1)")
        check(ev(tabs) == "Left 34|Right 36*" and not ev("state.hist.undo"), "Zpět ukáže část, kde se měnilo")
        check(not ev("document.documentElement.scrollWidth>innerWidth"), "nic nepřetéká")
    check(not errors, "žádná chyba JavaScriptu " + " ".join(errors[:3]))
finally:
    chrome.kill(); srv.kill(); time.sleep(0.3)
    shutil.rmtree(tmp, ignore_errors=True)
print("SELHALO: " + ", ".join(fails) if fails else "VŠE OK")
sys.exit(1 if fails else 0)
