# KREEKET Web – plán a ověření proveditelnosti

*Stav: 15. 12. 2026. Pokusná webová verze běží na
<https://michalsiman.github.io/kreeket/> (zdroj `web/`, sestavení
`web/build.py`, test v prohlížeči `web/test_web.py`, nasazení
`.github/workflows/pages.yml`).*

## Co už pokusná verze umí (etapa 2 – editor souborů)

- otevřít `.img` (i přetažením do okna), tabulka pamětí, filtr, úprava
  a vyprázdnění kanálu, uložení `.img` (stáhne se);
- nový prázdný obraz pro vybraný model (586 modelů);
- knihovna bloků (přibalená k webu, denně čerstvá) a vložení bloku do pamětí;
- 18 jazyků (stejné překlady jako aplikace, výchozí podle prohlížeče),
  světlé a tmavé téma;
- **čtení a zápis rádia kabelem** v Chrome/Edge (Web Serial + JSPI,
  `web/app/serial.js` a `WebSerialPipe` v `kreeket_web.py`) – etapa 3;
  ověřeno testem proti emulátoru UV-5R (`web/test_fake_uv5r.js`) se
  skutečným ovladačem CHIRP: čtení 104 bloků za 6 s, zápis 385 bloků za 21 s.
  **Na skutečném rádiu ověřeno 15. 12. 2026: Quansheng UV-K10 Pro po kabelu
  – čtení i zápis bez problémů.** Rádia v živém režimu (CAT) zatím ne;
- z desktopu převzato (15. 12. 2026): výběr řádků a kontextové menu pamětí,
  nastavení rádia, rozšířené sloupce, **dočasný seznam** (bloky, import
  .img/.csv/.txt, kopie z pamětí, vložení od pozice s dotazem při kolizi –
  drží se v localStorage), blok ze souboru, univerzální seznam CSV
  (otevření i uložení), všech 10 barevných témat z theme.py, novinky;
- **online bloky (převaděče ČR, RepeaterBook) ve webu nejdou**: servery
  neposílají CORS hlavičky (RepeaterBook navíc chce osobní token) a kopii
  cizích dat na náš web nedáváme → zůstávají v desktopu;
- Python (Pyodide) i jádro CHIRP se načítají z téhož webu – žádné cizí CDN;
  Pyodide je připnutý otiskem SHA-256, stránka má přísné CSP.

## Shrnutí

Webová verze **jde udělat**. Jádro CHIRPu (všechny drivery rádií, čtení
a zápis obrazů `.img`) běží v prohlížeči beze změny přes
[Pyodide](https://pyodide.org) (Python zkompilovaný do WebAssembly). Program
by běžel celý u uživatele v prohlížeči. Server je potřeba jen na statické
soubory (např. GitHub Pages), žádná data se nikam neposílají.

Hlavní omezení: připojení rádia kabelem nebo přes Bluetooth umí jen
prohlížeče založené na Chromiu (Chrome, Edge, Opera) na počítači. Firefox
a Safari zvládnou jen práci se soubory (otevřít `.img`, upravit, uložit).

## Co prototyp ověřil

První prototyp (nahrazený pokusnou verzí výš) v Chrome (headless,
15. 12. 2026) změřil:

| Krok | Výsledek |
|---|---|
| Načtení Pyodide 0.27 | 1,1 s |
| Instalace jádra CHIRP (wheel 4,2 MB) | 0,8 s |
| Import všech driverů | **584/584** (stejně jako na desktopu) |
| Otevření `Baofeng_UV-5R.img`, čtení pamětí | ✓ 37 obsazených kanálů |
| Úprava kanálu (145,500 MHz, „WEBTEST“), uložení `.img`, nové načtení | ✓ beze ztráty |
| Celkem od otevření stránky | **3,7 s** |

Co bylo potřeba upravit:
- modul `serial` (pyserial) v prohlížeči nejde, protože chybí systémové porty.
  Prototyp ho nahrazuje prázdnou náhradou, ostrá verze ho napojí na Web
  Serial;
- `micropip` neinstaloval místní wheel spolehlivě, proto se rozbaluje přímo.

Mimo jádro CHIRPu se nic měnit nemusí. Webová verze tak bude pořád
kompatibilní s CHIRPem i s desktopovým KREEKETem.

## Architektura

```
prohlížeč
├── UI: HTML/CSS/JS (nové; Qt/PySide6 v prohlížeči neběží)
│     tabulka pamětí, Dočasný seznam, knihovna bloků, nastavení rádia
├── Web Worker: Pyodide + jádro CHIRP + chirp.okui (backend, bloky, i18n)
│     komunikace s UI přes zprávy (JSON)
├── Web Serial  → USB kabel (programovací kabel rádia)
├── Web Bluetooth → BLE (Quansheng UV-K10 Pro)
└── soubory: otevřít/uložit .img (File System Access API, jinak stažení)
```

- **Znovupoužití kódu:** z desktopové verze půjde použít `backend.py`
  (převod kanálů), `blockformat.py` / `blocks.py` (knihovna bloků),
  překladové tabulky (`i18n*.py`, `locales/`) a témata (barvy z `theme.py`).
  Nové bude jen samotné UI v HTML.
- **Sériová linka:** drivery CHIRPu čtou synchronně (`radio.pipe.read(n)`),
  Web Serial je asynchronní. Řešení: Pyodide s **JSPI** (JavaScript Promise
  Integration; Chrome ji má zapnutou od verze 137). Přes `pyodide.ffi.run_sync`
  pak synchronní `read()` počká na asynchronní čtení z portu. Záložní řešení
  je Web Worker + `SharedArrayBuffer` + `Atomics.wait`; to vyžaduje hlavičky
  COOP/COEP, které GitHub Pages neumí, takže by bylo potřeba jiné hostování.
- **Bluetooth LE:** `bleak` v prohlížeči nefunguje. Nahradí ho malý adaptér
  nad Web Bluetooth se stejným rozhraním, jaké používá `ble.py`.

## Co web neumí / rizika

| Oblast | Poznámka |
|---|---|
| Firefox, Safari | Nemají Web Serial ani Web Bluetooth: jen práce se soubory. |
| Mobilní telefony | Android Chrome má Web Bluetooth; Web Serial na Androidu je třeba ověřit. iOS nic z toho nemá. |
| RepeaterBook, prevadece.smoce.net | Prohlížeč může blokovat dotazy na cizí server (CORS). Buď se ověří, že to povolují, nebo bude potřeba malá proxy. Bloky z GitHubu (raw.githubusercontent.com) CORS povolují. |
| Časování sériové linky | Některá rádia mají přísné časování. JSPI přidá malou prodlevu, je potřeba vyzkoušet na skutečných rádiích (UV-5R, UV-K5/K10). |
| Velikost | Pyodide ~10 MB + jádro 4 MB při první návštěvě, pak z cache (PWA). |

## Postup po etapách

1. **Ověření sériové linky (1–2 dny):** adaptér `serial.Serial` nad Web
   Serial + JSPI. Stažení z jednoho skutečného rádia kabelem (UV-5R nebo
   UV-K5). Tím se potvrdí nebo vyvrátí hlavní technické riziko.
2. **Editor souborů (MVP):** otevřít/uložit `.img`, tabulka pamětí s úpravami,
   Dočasný seznam, knihovna bloků, 18 jazyků, témata. Funguje ve všech
   prohlížečích.
3. **Čtení a zápis rádia kabelem** (Chrome/Edge), výběr modelu, průběh.
4. **Bluetooth LE** pro UV-K10 Pro (Web Bluetooth).
5. **PWA:** instalace jako aplikace, běh offline, automatické aktualizace
   (statický web se aktualizuje sám; podpis není potřeba, protože se kód
   nestahuje do počítače natrvalo jako u desktopové verze).
6. **Hostování:** GitHub Pages z tohoto repozitáře (např.
   `michalsiman.github.io/kreeket`, případně vlastní doména). Build v CI
   z tagu, stejně jako desktopové balíčky.

## Doporučení

Začít etapou 1. Je krátká a rozhodne, jestli web zvládne i programování
rádií, nebo zůstane u editoru souborů. Desktopová verze zůstává hlavní; web
je doplněk pro rychlé úpravy bez instalace.
