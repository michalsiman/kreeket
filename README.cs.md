<div align="center">

<img src="chirp/okui/assets/icon_256.png" alt="KREEKET" width="128" height="128">

# KREEKET

**Moderní program pro programování ručních radiostanic — na počítači, v
prohlížeči i na Androidu.**

Fork [CHIRPu](https://chirpmyradio.com) s nativním rozhraním Qt (PySide6) —
přes 600 radiostanic, Bluetooth&nbsp;LE pro Quansheng UV-K10 Pro a Baofeng UV-5R Mini, komunitní
bloky kanálů z GitHubu a rozhraní v **18 jazycích**.

[English](README.md) · **Čeština**

<p>
<a href="https://github.com/michalsiman/kreeket/releases"><img alt="Release" src="https://img.shields.io/github/v/release/michalsiman/kreeket?include_prereleases&filter=v*&label=vyd%C3%A1n%C3%AD&color=2ea44f"></a>
<a href="https://github.com/michalsiman/kreeket/actions/workflows/build.yml"><img alt="Build" src="https://img.shields.io/github/actions/workflow/status/michalsiman/kreeket/build.yml?branch=main&label=sestaven%C3%AD"></a>
<a href="COPYING"><img alt="License GPLv3" src="https://img.shields.io/badge/licence-GPLv3-blue"></a>
<a href="SECURITY.md"><img alt="Signed updates" src="https://img.shields.io/badge/aktualizace-podepsan%C3%A9%20Ed25519-6E40C9?logo=letsencrypt&logoColor=white"></a>
<a href="https://michalsiman.github.io/kreeket/"><img alt="Web" src="https://img.shields.io/badge/web-vyzkou%C5%A1et%20v%20prohl%C3%AD%C5%BEe%C4%8Di-2FD4BF?logo=webassembly&logoColor=white"></a>
<br>
<a href="https://www.python.org"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"></a>
<a href="https://doc.qt.io/qtforpython-6/"><img alt="Qt 6 / PySide6" src="https://img.shields.io/badge/Qt%206-PySide6-41CD52?logo=qt&logoColor=white"></a>
<a href="https://chirpmyradio.com"><img alt="CHIRP core" src="https://img.shields.io/badge/j%C3%A1dro-CHIRP-E8762D"></a>
<img alt="Bluetooth LE" src="https://img.shields.io/badge/Bluetooth-LE-0082FC?logo=bluetooth&logoColor=white">
<br>
<img alt="Linux" src="https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black">
<img alt="Raspberry Pi" src="https://img.shields.io/badge/Raspberry%20Pi-3%20%7C%204%20%7C%205-A22846?logo=raspberrypi&logoColor=white">
<img alt="Windows" src="https://img.shields.io/badge/Windows-0078D6?logo=data:image/svg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoMTEuNHYxMS40SDB6TTEyLjYgMEgyNHYxMS40SDEyLjZ6TTAgMTIuNmgxMS40VjI0SDB6TTEyLjYgMTIuNkgyNFYyNEgxMi42eiIvPjwvc3ZnPg%3D%3D">
<img alt="macOS" src="https://img.shields.io/badge/macOS-6E6E73?logo=apple&logoColor=white">
<a href="https://github.com/michalsiman/kreeket/releases?q=android&amp;expanded=true"><img alt="Android" src="https://img.shields.io/badge/Android-APK-3DDC84?logo=android&logoColor=white"></a>
<img alt="Radios" src="https://img.shields.io/badge/radiostanice-600%2B-orange">
<img alt="Languages" src="https://img.shields.io/badge/jazyky-18-brightgreen">
</p>

</div>

## Tři způsoby, jak KREEKET používat

| | Co to je | Kde to získat |
|---|---|---|
| 🖥️ **Desktopová aplikace** | Plný program pro Windows, Linux, Raspberry Pi a macOS. USB kabel i Bluetooth&nbsp;LE, online bloky převaděčů, podepsané automatické aktualizace. | [Ke stažení](#ke-stažení-hned-ke-spuštění) |
| 🌐 **Webová aplikace** | Běží v prohlížeči, nic se neinstaluje. Kabel (Web Serial) i Bluetooth&nbsp;LE v Chrome a Edge; přizpůsobí se i displeji telefonu. | [Otevřít v prohlížeči](https://michalsiman.github.io/kreeket/) · [více](#vyzkoušejte-v-prohlížeči-pokusná-verze) |
| 📱 **Aplikace pro Android** | Stejné rozhraní jako aplikace v telefonu, s vlastním připojením k rádiu přes USB (OTG kabel) i Bluetooth&nbsp;LE, převaděči ČR online a aktualizacemi přímo v aplikaci. | [Stáhnout APK](https://github.com/michalsiman/kreeket/releases?q=android&expanded=true) · [více](#aplikace-pro-android-pokusná-verze) |

Všechny tři používají stejné ovladače CHIRPu, otevírají a ukládají stejné
soubory `.img` a `.csv`, sdílejí bloky kanálů z
[kreeket-blocks](https://github.com/michalsiman/kreeket-blocks) a mluví stejnými
18 jazyky. Vypadají také stejně a mají společné číslo verze; některé vydání
může vyjít jen pro počítač nebo jen pro Android.

> ⚠️ **Velmi raná vývojová verze.** KREEKET se rychle vyvíjí a ještě nemusí
> být všechno doladěné. Mějte zálohu svého rádia — zápis do rádia může
> přepsat jeho obsah. Používáte na vlastní odpovědnost.

<div align="center">
<img src="docs/screenshots/cs/memories.png" alt="Seznam pamětí" width="860">
<br><sub>Seznam pamětí — nad tabulkou skupiny podle zón, vpravo panel úprav a u každého změněného kanálu oranžový proužek</sub>
</div>

<div align="center">
<img src="docs/screenshots/cs/phone.png" alt="KREEKET na Androidu" width="860">
<br><sub>Totéž v telefonu: seznam pamětí, úprava kanálu, knihovna bloků a čtení přes Bluetooth</sub>
</div>

---

## V kostce

- 🌍 **18 jazyků** — čeština, slovenština, angličtina, němčina, polština,
  francouzština, chorvatština, srbština, černohorština, ukrajinština,
  italština, španělština, brazilská portugalština, ruština, nizozemština,
  švédština, norština a hindština. Program se spustí v jazyce systému a v
  *Nastavení* ho kdykoli přepnete.
- 🧩 **Bloky kanálů, které může vytvořit kdokoli** — PMR446, CB, radioamatérské
  simplexy, námořní VHF, letiště, sdílené kanály, převaděče… každý blok je
  jeden JSON soubor ve veřejném repozitáři
  [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks). Stahují se
  na vyžádání, dají se prohledávat a filtrovat podle země.
- ↩️ **Zpět a Znovu** — úpravy kanálů, zóny i nastavení rádia jde krok po kroku
  vrátit (Ctrl+Z / Ctrl+Y). Dočasný seznam to zatím neumí.
- 🔍 **Přehled změn** — změněné kanály jsou označené a před zápisem do rádia
  vidíte přesně, co se změnilo.
- 📝 **Panel úprav** — klepnete na kanál a upravíte ho vedle tabulky; při výběru
  více kanálů platí změna pro všechny.
- 🗂️ **Skupiny a zóny** — záložky s počty kanálů podle zón nebo scan-listů. Zóny
  jde upravovat u UV-5R Mini s firmwarem Open-UV5R-Mini.
- 🎚️ **Rádia s pamětí rozdělenou na části** — levá a pravá strana, VHF a UHF
  nebo zóny (Yaesu FT-8800, BTECH UV-50X3, Kenwood TK…) jsou záložky nad tabulkou.
- 📋 **Dočasný seznam** — pracovní plocha pro kanály: spojíte několik bloků
  a souborů, vyfiltrujete, seřadíte a vložíte do pamětí od libovolné pozice.
- 📻 **Přes 600 radiostanic po USB kabelu** — všechny modely, které umí CHIRP,
  včetně celé řady Quansheng.
- 📶 **Bluetooth LE** — čtení i zápis **Quansheng UV-K10 Pro** a **Baofeng
  UV-5R Mini** bez kabelu, obojí **vyzkoušeno na skutečných rádiích**.
  Funguje v desktopové aplikaci, ve webové verzi (Chrome/Edge) i v aplikaci pro Android.
- 🆕 **Začít i bez rádia** — vyberete model a dostanete prázdný obraz s
  pamětmi i nastavením přesně tohoto rádia (✓ označuje modely, které to umí).
- ⚙️ **Nastavení rádia** generované z ovladače a doplňkové volby u kanálů
  (APRS, scan listy, scrambler, signalizace…).
- 🎨 **10 barevných témat** — včetně vysokého kontrastu pro práci na slunci.
- 🔄 **Bezpečné aktualizace jedním tlačítkem** — nové verze (volitelně
  i beta) přicházejí z GitHub Releases; každé vydání je podepsané a před
  instalací ověřené.
- 💻 **Linux, Windows, macOS i Raspberry Pi** — hotové balíčky, Python není potřeba.
- 🔁 **Kompatibilní s CHIRPem** — jádro programu *je* CHIRP, průběžně
  slučované s upstreamem; soubory `.img` fungují oběma směry.
- 🛡️ **Žádné nechtěné změny** — kolečko myši při rolování nemění rozbalovací
  seznamy ani číselná pole.

## Jak se s tím pracuje

```mermaid
flowchart LR
    L["🧩 Knihovna bloků<br/>(GitHub)"] --> S["📋 Dočasný seznam"]
    F["📄 Blok ze souboru<br/>import .img / .csv / .txt"] --> S
    S -->|vložit od pozice| M["💾 Paměti<br/>(obraz rádia)"]
    R[("📻 Rádio")] -->|načíst| M
    M -->|zapsat| R
    M <-->|otevřít / uložit| I["soubor .img<br/>(kompatibilní s CHIRPem)"]
```

1. **Vyberte rádio** — v *Nastavení* zvolte model a sériový port (u UV-K10 Pro
   a UV-5R Mini případně Bluetooth LE). Tlačítko *Vyzkoušet spojení* ověří komunikaci, aniž
   by cokoli četlo nebo zapisovalo.
2. **Získejte paměti** — *Načíst z rádia*, otevřít uložený `.img`, nebo
   *Nový prázdný seznam* pro vybraný model.
3. **Nasbírejte kanály do Dočasného seznamu** — bloky z knihovny, blok ze
   souboru, import obrazu/CSV z CHIRPu nebo obyčejného seznamu kmitočtů.
4. **Vložte je** — vyberte pozici v pamětech a klikněte na *Vložit* (nebo
   pravým tlačítkem na řádek v *Pamětech*). Výsledek zkontrolujte, dolaďte
   v tabulce nebo v panelu úprav a případně změňte nastavení samotného rádia
   na stránce *Rádio*.
5. **Zapište do rádia** — nejdřív se ukáže přehled změn — a obraz si uložte jako zálohu `.img`.

## Co je Dočasný seznam?

**Dočasný seznam** je pracovní plocha pro kanály, nezávislá na rádiu. Něco
jako schránka s rozšířenými schopnostmi: nejdřív si v klidu poskládáte
přesně ty kanály, které chcete, a teprve potom je umístíte do pamětí rádia.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/cs/scratch-list.png" alt="Dočasný seznam"><br><sub>PMR446, sdílené kanály ČR a letiště v jednom seznamu — zatržené jsou tři, takže <i>Vložit 3…</i> vloží jen je</sub></td>
<td width="50%"><img src="docs/screenshots/cs/scratch-filter.png" alt="Filtr dočasného seznamu"><br><sub>Filtr zužuje seznam už během psaní (od 3 znaků)</sub></td>
</tr>
</table>

- **Plní se odkudkoli:** bloky z knihovny (kolik chcete, jeden po druhém),
  blok ze souboru, `.img`/`.csv` z CHIRPu z jiného rádia nebo obyčejný `.txt`
  se seznamem kmitočtů.
- **Dá se upravit:** editace libovolné buňky, posun řádků nahoru a dolů,
  mazání řádků nebo celého seznamu. **Filtr** hledá v názvu, RX/TX kmitočtu
  a poznámce už během psaní, nezáleží na diakritice a kmitočet jde psát
  s čárkou i tečkou (`145,5` i `145.5`).
- **Vyberete, co se přenese:** zatržené řádky = přenesou se jen ty; bez
  zatržení se přenese celý seznam.
- **Vložení od libovolné pozice:** jsou-li cílové paměti volné, kanály se
  prostě vloží. Jsou-li obsazené, KREEKET se zeptá, jestli stávající kanály
  **posunout** dolů, nebo je **přepsat**.
- **Přizpůsobí se rádiu:** názvy převede na znaky bez diakritiky a zkrátí na
  délku, kterou rádio umí; mód, tóny a výkon namapuje na to, co rádio
  podporuje; co uložit nejde, ohlásí — nic se nemění potichu.
- Vložení změní **obraz** (s automatickou zálohou), ne rádio — do rádia jde
  až po kliknutí na *Zapsat do rádia*. Samotný Dočasný seznam žije jen po
  dobu běhu programu.

## Bloky kanálů — vytvořit může kdokoli

KREEKET nemá zabudované žádné seznamy kanálů. Všechny jsou ve veřejném
repozitáři [**kreeket-blocks**](https://github.com/michalsiman/kreeket-blocks),
**každý blok = jeden JSON soubor**, takže blok může přidat nebo opravit
kdokoli, aniž by sahal do programu.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/cs/block-library.png" alt="Knihovna bloků"><br><sub>Knihovna bloků — autor, data, zdroj a náhled všech kanálů (tady letiště se souřadnicemi)</sub></td>
<td width="50%"><img src="docs/screenshots/cs/block-library-search.png" alt="Hledání v blocích"><br><sub>Hledání v názvech bloků, kanálech, kmitočtech i místech</sub></td>
</tr>
</table>

**Jak bloky použít:** *Dočasný seznam → Načíst blok → Knihovna bloků…* →
**Aktualizovat bloky**. Program jednou stáhne celý repozitář (jeden malý ZIP),
každý blok zkontroluje a uloží si kopii, takže pak funguje i bez internetu.
Hledejte, filtrujte podle země a kategorie, prohlédněte si náhled a klikněte
na **Přidat do dočasného seznamu**.

**Co blok obsahuje:** název a popis (i s překlady), země, kde platí (`all`,
kódy jako `CZ, SK` nebo skupiny `EU` / `CEPT`), kategorii, **autora s
kontaktem**, **datum vzniku a poslední aktualizace**, zdroj dat a kanály —
RX/TX kmitočet, mód (FM, NFM, AM, USB…), šířku pásma, výkon, tóny CTCSS/DCS,
poznámku a u pevných stanic, jako jsou převaděče a letiště, **souřadnice nebo
lokátor**.

**Online bloky** kanály neobsahují; odkazují na poskytovatele zabudovaného
v KREEKETu (převaděče ČR z prevadece.smoce.net, RepeaterBook) a aktuální
kanály stáhnou ve chvíli, kdy je přidáte. Bloky nikdy neobsahují kód — jen
data.

**Vlastní blok v pěti krocích:**

1. Zkopírujte
   [`templates/block-template.json`](https://github.com/michalsiman/kreeket-blocks/blob/main/templates/block-template.json)
   a vyplňte ho (VS Code soubor kontroluje proti zveřejněnému JSON Schema už
   během psaní).
2. V KREEKETu otevřete *Načíst blok → **Blok ze souboru…*** a zkontrolujte,
   že vypadá správně — ještě před zveřejněním.
3. Volitelně spusťte validátor:
   `python tools/kreeket_block.py blocks/xx/vas-blok.json`.
4. Pošlete pull request do
   [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks); automatická
   kontrola blok ověří.
5. Po začlenění ho všichni dostanou tlačítkem **Aktualizovat bloky**.

Git vám nic neříká? Založte
[issue](https://github.com/michalsiman/kreeket-blocks/issues/new?template=block-request.md)
s kmitočty a zdrojem a někdo z nich blok udělá. Celý formát a pravidla jsou
v [README repozitáře kreeket-blocks](https://github.com/michalsiman/kreeket-blocks#readme)
(anglicky).

## Ve vašem jazyce

<div align="center">
<img src="docs/screenshots/languages.png" alt="KREEKET česky, německy, francouzsky, rusky, portugalsky a hindsky" width="860">
<br><sub>Stejná obrazovka česky, německy, francouzsky, rusky, brazilsky portugalsky a hindsky</sub>
</div>

Celé rozhraní — nabídky, hlášení, nápovědy i nejčastější položky nastavení
rádia — je přeložené do **18 jazyků**: čeština, slovenština, angličtina,
němčina, polština, francouzština, chorvatština, srbština, černohorština,
ukrajinština, italština, španělština, brazilská portugalština, ruština,
nizozemština, švédština, norština a hindština. Bloky nesou vlastní překlady,
takže název a poznámky bloku uvidíte ve svém jazyce, pokud je autor doplnil. Opravy překladů od rodilých mluvčích jsou velmi vítané.

## Barevná témata

<div align="center">
<img src="docs/screenshots/themes.png" alt="Barevná témata" width="860">
<br><sub>Světlé, Rosé, Ocean · Nord, Forest, Vysoký kontrast — a dále Tmavé, Solarized Light, Dracula a Gruvbox</sub>
</div>

Deset barevných témat, světlých i tmavých, nebo *Automaticky* podle systému.
Téma s vysokým kontrastem (černá, bílá, žlutá) zůstane čitelné i venku na
přímém slunci.

## Další snímky

<table>
<tr>
<td width="50%"><img src="docs/screenshots/cs/radio-settings.png" alt="Nastavení rádia"><br><sub><b>Nastavení rádia</b> generované z ovladače — u modelů s ✓ hned po výběru modelu, i bez čtení z rádia</sub></td>
<td width="50%"><img src="docs/screenshots/cs/settings-radios.png" alt="Připojení a modely"><br><sub><b>Připojení</b> (test kabelu, Bluetooth LE) a <b>seznam modelů</b> — ✓ označuje rádia, se kterými lze začít bez čtení</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/cs/channel-edit.png" alt="Úprava kanálu"><br><sub><b>Úprava kanálu</b> — všechna pole včetně voleb specifických pro rádio</sub></td>
<td><img src="docs/screenshots/cs/changes.png" alt="Přehled změn"><br><sub><b>Přehled změn</b> — čím se liší od otevřeného souboru nebo od rádia</sub></td>
</tr>
</table>

## Vyzkoušejte v prohlížeči (pokusná verze)

**[michalsiman.github.io/kreeket](https://michalsiman.github.io/kreeket/)** —
stejné jádro CHIRP přímo v prohlížeči (Python zkompilovaný do WebAssembly),
nic se neinstaluje. Otevřete `.img` nebo `.csv`, upravte paměti (výběr více
řádků, menu na pravém tlačítku: posun, vložení, smazání, vyprázdnění)
s funkcí **Zpět** a **přehledem změn**, použijte **dočasný seznam** a **knihovnu bloků**, změňte **nastavení rádia**
i rozšířené volby kanálů, založte prázdný obraz pro svůj model a uložte ho —
se stejnými barevnými tématy jako desktop. Vše zůstává ve vašem počítači.
V Chrome nebo Edge umí i **číst a zapisovat rádio kabelem** (Web Serial) —
stejnými ovladači CHIRPu jako desktopová aplikace – a pokusně i **přes
Bluetooth LE** (Web Bluetooth) u UV-K10 Pro a UV-5R Mini. Online bloky
převaděčů v prohlížeči nefungují, jejich servery to nepovolují; použijte
aplikaci pro počítač nebo pro Android.

## Aplikace pro Android (pokusná verze)

Nejnovější `KREEKET-…-android.apk` stáhněte z
[**vydání (Releases)**](https://github.com/michalsiman/kreeket/releases?q=android&expanded=true) (značky `android-v…`) a otevřete ho v
telefonu. Potřebuje Android 8.0 nebo novější a 64bitový telefon (ARM64).

Je to stejné rozhraní jako webová verze, uspořádané pro telefon, a navíc umí:

- **USB kabel** přes OTG redukci — běžné čipy programovacích kabelů (CH340,
  CP210x, FTDI, PL2303, CDC) fungují bez instalace ovladačů.
- **Bluetooth&nbsp;LE** u UV-K10 Pro a UV-5R Mini, s výběrem zařízení, kde jsou
  rádia nahoře.
- Naposledy použité modely rádií nabízí přednostně, i se způsobem připojení
  (kabel nebo Bluetooth).
- **Převaděče ČR online** (prevadece.smoce.net) v knihovně bloků;
  RepeaterBook zůstává v aplikaci pro počítač.
- **Aktualizace přímo v aplikaci** — *Nastavení → Aktualizace aplikace* najde
  novou verzi, stáhne ji, ověří otisk i podpis a otevře instalátor Androidu.

APK není z Google Play: Android se zeptá, jestli povolit instalaci z tohoto
zdroje, a Google Play Protect může varovat před neznámou aplikací (*Další
podrobnosti → Přesto nainstalovat*). Nová verze se nainstaluje přes starou a
data zůstanou.

## Ke stažení (hned ke spuštění)

Hotové balíčky pro počítač jsou u každého
[**vydání (Release)**](https://github.com/michalsiman/kreeket/releases) —
Python není potřeba (aplikace pro Android je [výše](#aplikace-pro-android-pokusná-verze)):

| Systém | Soubor | Spuštění |
|---|---|---|
| **Windows** 10/11 | `kreeket-windows-x86_64.zip` | Rozbalte kamkoli, spusťte `kreeket\kreeket.exe`. |
| **Linux** x86_64 | `kreeket-linux-x86_64.tar.gz` | `tar -xzf kreeket-linux-x86_64.tar.gz`, spusťte `./kreeket/kreeket`. Pro USB kabel se přidejte do skupiny `dialout` (viz níže). |
| **Raspberry Pi** 3/4/5 (ARM64) | `kreeket-linux-arm64.tar.gz` | 64bitový Raspberry Pi OS 13 *Trixie* s grafickým prostředím (nebo Ubuntu 24.04+). `tar -xzf kreeket-linux-arm64.tar.gz`, spusťte `./kreeket/kreeket`. 32bitový systém a starší *Bookworm* nejsou podporované. |
| **macOS** 11+ (Apple Silicon) | `kreeket-macos-arm64.tar.gz` | Rozbalte a přesuňte **KREEKET.app** do *Aplikací*. |
| **macOS** 11+ (Intel) | `kreeket-macos-x86_64.tar.gz` | Stejně jako výše. |

> Balíčky nejsou podepsané certifikátem Applu ani Microsoftu. **Windows**
> SmartScreen může při prvním spuštění varovat (*Další informace → Přesto
> spustit*). Na **macOS** aplikaci poprvé spusťte pravým tlačítkem →
> *Otevřít* (nebo *Nastavení systému → Soukromí a zabezpečení → Přesto
> otevřít*).

## Aktualizace a bezpečnost

*Nastavení → O programu → Zkontrolovat aktualizace* hledá novou verzi v GitHub Releases;
se zaškrtnutým *Nabízet i beta verze* nabízí i předběžné verze. Tlačítko
**Aktualizovat a restartovat** stáhne balíček pro váš systém, vymění
nainstalovanou kopii a spustí novou verzi. Neuložené paměti nabídne nejdřív
uložit.

Aktualizace jsou chráněné tak, aby vám nikdo nemohl podstrčit jiný software:

- každé vydání nese manifest s velikostí a otiskem **SHA-256** každého
  balíčku, **podepsaný Ed25519**; soukromý klíč nikdy neopouští počítač
  vydavatele (není na GitHubu ani v CI), veřejné klíče jsou zabudované
  v aplikaci;
- KREEKET nainstaluje jen vydání s platným podpisem, se souhlasící verzí
  novější než běžící (žádný návrat ke starší) a s balíčkem, který odpovídá
  podepsané velikosti i otisku;
- stahuje se jen přes HTTPS z GitHubu a archivy se rozbalují bezpečně (žádné
  cesty mimo cílovou složku, žádné odkazy ven).

Podrobnosti a otisky klíčů: [`SECURITY.md`](SECURITY.md).

## Instalace ze zdrojových kódů

KREEKET potřebuje **Python 3.10 nebo novější**.

### Linux

```bash
git clone https://github.com/michalsiman/kreeket.git
cd kreeket
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[ok,ble]'     # Qt rozhraní + Bluetooth LE
kreeket                         # spustí KREEKET
```

Pro přístup k sériovému portu (USB kabel) musí být uživatel obvykle ve skupině
`dialout`:

```bash
sudo usermod -aG dialout "$USER"   # pak se odhlaste a znovu přihlaste
```

### Windows

1. Nainstalujte **Python 3.10+** z [python.org](https://www.python.org/downloads/)
   (při instalaci zaškrtněte *„Add Python to PATH"*).
2. Otevřete *PowerShell* a spusťte:

   ```powershell
   git clone https://github.com/michalsiman/kreeket.git
   cd kreeket
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[ok,ble]"
   kreeket
   ```

## Podporované radiostanice

Vše, co CHIRP ovládá přes programovací USB kabel, včetně celé řady Quansheng.
**Bluetooth LE** funguje s **Quansheng UV-K10 Pro** a **Baofeng UV-5R Mini**
(čtení i zápis vyzkoušeny na skutečných rádiích); UV-5G Mini používá stejný
ovladač, ale zatím vyzkoušený není. Ostatní rádia se připojují kabelem.

**UV-5R Mini s otevřeným firmwarem [Open-UV5R-Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini)**
má vlastní model *Baofeng UV-5R Mini (Open-UV5R-Mini)*: přes Bluetooth
zapisuje po 64bajtových blocích, jak tento firmware vyžaduje (původní model
zůstává u 128bajtových bloků originálního firmwaru). Firmware pustí jen
spárovaný telefon nebo počítač: na rádiu v MENU → BLUETOOTH vypněte a zapněte
položku BLUETOOTH, do 2 minut spusťte přenos a kód, který rádio ukáže
(CODE …), zadejte v telefonu nebo počítači. Pokusně.

**UV-K10 Pro s firmwarem [F4HWN Fusion](https://github.com/armel/uv-k10pro-firmware-custom)
8.x** má vlastní model *Quansheng UV-K10 Pro (F4HWN Fusion)* s oficiálním
CHIRP ovladačem od autora firmwaru: kanály i nastavení firmwaru (GPS, APRS,
tlačítka, skenování…). Jen USB-C kabelem – tento firmware přes Bluetooth
neprogramuje. Při čtení ho KREEKET rozpozná sám. Pokusně.

## Kompatibilita s CHIRPem

Rádiové jádro KREEKETu je přímo CHIRP a pravidelně se slučuje s
[upstreamem](https://github.com/kk7ds/chirp). Soubory obrazů jsou plně
zaměnitelné: `.img` uložený v CHIRPu otevřete v KREEKETu a naopak. Jedinou
výjimkou jsou rádia obsluhovaná vlastními ovladači KREEKETu (UV-K10 Pro
s originálním firmwarem, UV-K10 Pro s F4HWN 8.x, UV-K1/UV-K5 V3 s F4HWN 7.x,
UV-5R Mini s Open-UV5R-Mini)
— tyto obrazy CHIRP otevře po
načtení stejného souboru ovladače přes *Help → Developer → Load Module*.

## Autoři

- **OK1SIM** — autor: nápad, směr vývoje, testování na skutečných rádiích
  ([ok1sim.cz](https://ok1sim.cz))
- **Claude** (AI od [Anthropicu](https://www.anthropic.com)) — spoluautor:
  napsal velkou část kódu, překlady, webovou verzi a dokumentaci společně
  s OK1SIM

## Vztah k CHIRPu a licence

KREEKET je fork projektu [CHIRP](https://chirpmyradio.com), jehož autory jsou
Dan Smith (KK7DS) a přispěvatelé CHIRPu. Jádro CHIRPu v adresáři `chirp/` je
shodné s upstreamem; vše, co přidává KREEKET, je v `chirp/okui/`.

KREEKET je svobodný software pod licencí **GNU GPL v3** — viz
[`COPYING`](COPYING). CHIRP je ochranná známka svého projektu; název
„KREEKET" označuje toto odvozené dílo, které není oficiálně spojeno s
projektem CHIRP. Bloky kanálů v kreeket-blocks jsou pod CC0 (volné dílo).

Původní README projektu CHIRP je zachováno jako [`README.CHIRP.md`](README.CHIRP.md).

---

<div align="center">
<sub>Postaveno na CHIRPu · OK1SIM a Claude · Pro radioamatérskou komunitu · 73!</sub>
</div>
