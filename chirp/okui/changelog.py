# KREEKET - seznam změn (changelog)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Seznam změn KREEKET pro zobrazení v sekci „O programu".

Novější verze nahoře. Pro aktuálně spuštěnou verzi (``APP_VERSION``) se
v okně „O programu" zobrazí její body. Překládá se jen UI okolo; samotné
body píšeme česky (lze později lokalizovat).
"""

from __future__ import annotations

from chirp.okui import APP_VERSION

# (verze, [body změn])
ENTRIES: list[tuple[str, list[str]]] = [
    ("0.2.0-beta.14", [
        "Oprava: po odchodu z Pamětí (třeba do Rádia nebo Dočasného seznamu) "
        "a návratu zůstala na obrazovce předchozí stránka nebo prázdná "
        "tabulka. Kanály se přitom neztratily, jen nebyly vidět.",
        "Název stránky a vybrané rádio jsou nahoře vidět celé i v malém "
        "okně. Když není místo, tlačítka přejdou na druhý řádek.",
    ]),
    ("0.2.0-beta.13", [
        "Důležitá oprava v programu pro počítač: když jste upravili kanál "
        "(třeba jen název), mohl se potichu změnit jeho tón. U TSQL se "
        "nastavil na 88.5, DCS a Cross se vypnuly. Zkontrolujte prosím tóny "
        "kanálů, které jste v programu upravovali. Webu a Androidu se to "
        "netýkalo.",
        "Tabulka ukazuje u TSQL tón, který rádio opravdu používá.",
        "Rádia s pamětí rozdělenou na části (Yaesu FT-8800, FT-8100, "
        "FTM-350, BTECH UV-50X3, Kenwood TK, Icom IC-W32 a další) ukazovala "
        "prázdný seznam nebo jen první část. Teď se části přepínají "
        "záložkami nad tabulkou.",
        "Nové rádio Alinco DR-635T a další volby kanálů pro AnyTone AT-5189.",
        "Rádia s pevně danými kanály (GMRS, MURS): kanál jde přejmenovat "
        "a měnit to, co rádio dovolí.",
        "Jádro je sloučené s CHIRPem z 29. 12. 2026.",
    ]),
    ("0.2.0-beta.12", [
        "Číslo verze je všude stejné: v aplikaci, na webu i ve vydáních na "
        "GitHubu. Každé vydání má vlastní číslo, takže některá čísla můžou "
        "vyjít jen pro počítač nebo jen pro Android.",
        "Android a web: dlouhý název rádia je v seznamu modelů i v „Naposledy "
        "použité“ vidět celý.",
        "Android: aktualizace se otevře v instalátoru Androidu hned "
        "napoprvé.",
    ]),
    ("0.2.0-beta.11", [
        "Důležitá oprava: u některých rádií (Wouxun řady KG, Rocky Talkie) "
        "se při otevření obrazu nebo čtení z rádia mohly potichu poškodit "
        "tóny CTCSS, a to i u kanálů, které jste neměnili. Chyba byla ve "
        "verzích od beta.2. Pokud jste s nimi do takového rádia zapisovali, "
        "zkontrolujte tóny kanálů.",
        "Wouxun KG-935G, KG-UV980P a příbuzné: uložení nastavení už "
        "neposune frekvenci VFO o 10 Hz.",
        "Jádro je sloučené s CHIRPem z 26. 12. 2026.",
    ]),
    ("0.2.0-beta.10", [
        "Zpět a Znovu: tlačítka nad tabulkou nebo Ctrl+Z a Ctrl+Y. Vrací "
        "úpravy kanálů, zóny i nastavení rádia. Dočasný seznam je zatím "
        "nemá.",
        "Přehled změn: změněné kanály mají barevný proužek a seznam změn "
        "se ukáže i před zápisem do rádia.",
        "Panel úprav vpravo: klepnete na kanál a rovnou ho upravíte, bez "
        "dalšího okna. Při výběru více kanálů platí změna pro všechny. "
        "Panel je v širším okně a jde vypnout.",
        "Skupiny nad tabulkou: záložky s počty kanálů podle zón nebo "
        "scan-listů.",
        "Další sloupce jsou vedle panelu hned za frekvencí, aby nezůstaly "
        "mimo obraz.",
        "Název kanálu a frekvence se nikde nezkracují.",
    ]),
    ("0.2.0-beta.9", [
        "Nový vzhled, stejný na počítači, na webu i v Androidu: zaoblené "
        "karty, přepínače, jednotné ikony a přehlednější horní lišta. Pod "
        "názvem sekce je rádio a upozornění na neuložené změny.",
        "Úpravy kanálů jsou v jedné liště nad tabulkou. Při výběru řádků se "
        "podbarví a ukáže jejich počet, v užším okně zůstanou jen ikony.",
        "Nastavení rádia je v rozbalovacích skupinách; program si pamatuje, "
        "které jste otevřeli, do zavření.",
        "Úprava kanálu a „Upravit vybrané…“ mají dva sloupce, takže se "
        "okno vejde i na menší obrazovku.",
    ]),
    ("0.2.0-beta.8", [
        "UV-5R Mini s firmwarem Open-UV5R-Mini: vlastní squelch, krok ladění "
        "a modulace (AUTO, FM, AM, USB) u každého kanálu – v úpravě kanálu, "
        "hromadně v „Upravit vybrané…“ i v dalších sloupcích. „—“ znamená "
        "podle rádia.",
        "Oprava: úprava kanálu v KREEKETu tyto hodnoty nastavené v rádiu "
        "mazala. Teď zůstávají a při přesunu jdou s kanálem.",
    ]),
    ("0.2.0-beta.7", [
        "Zóny kanálů pro UV-5R Mini s firmwarem Open-UV5R-Mini (od verze "
        "1.0.24): tlačítko „Zóny…“ nad pamětmi, sloupec Zóny, zařazení "
        "v úpravě kanálu i hromadně v „Upravit vybrané…“. Při posunu, "
        "vložení a mazání jdou zóny s kanály. Do rádia se zapíšou spolu "
        "s kanály, jen když se změnily.",
        "Open-UV5R-Mini: čtení kontroluje každou odpověď rádia, takže když "
        "je k němu připojený ještě jiný program, skončí chybou místo "
        "poškozeného obrazu.",
        "Open-UV5R-Mini: zápis nebo další čtení jde spustit hned po "
        "předchozím, dřív rádio první 3 sekundy odmítalo.",
    ]),
    ("0.2.0-beta.6", [
        "Bluetooth LE na Linuxu: k rádiu s firmwarem Open-UV5R-Mini se dá "
        "připojit opakovaně, i po zavření a otevření programu. Bluetooth "
        "v rádiu už není potřeba vypínat a zapínat – chyba byla v tom, jak "
        "se KREEKET připojoval, ne v rádiu.",
        "Web: stejný způsob připojení, pokud ho prohlížeč umožňuje, "
        "a srozumitelná chyba, když se spojení nenaváže.",
    ]),
    ("0.2.0-beta.5", [
        "Bluetooth LE na počítači: KREEKET drží jedno spojení pro Připojit, "
        "Načíst i Zapsat. Rádio s firmwarem Open-UV5R-Mini po odpojení nové "
        "spojení nepřijme, dokud se v něm Bluetooth nevypne a nezapne, takže "
        "čtení po „Připojit“ končilo chybou.",
        "Když rádio na připojení přes Bluetooth neodpoví, program poradí, co "
        "udělat (dřív jen prázdné „BLE chyba:“).",
        "Oprava textu u rádia připojeného k systému v hledání přes Bluetooth.",
        "Tabulka pamětí: políčko v hlavičce prvního sloupce označí všechny "
        "kanály, dalším klikem je všechny odznačí.",
    ]),
    ("0.2.0-beta.4", [
        "Upravit vybrané…: s víc vybranými kanály tlačítko Upravit (i Enter "
        "a kontextové menu) otevře hromadnou úpravu – zaškrtnuté vlastnosti "
        "(výkon, mód, tón, CTCSS, Přeskočit při skenování, BCL, PTT ID, "
        "S-CODE a další volby ovladače) dostanou všechny vybrané kanály, "
        "ostatní hodnoty zůstanou.",
        "Desktop: nový sloupec Výkon v tabulce pamětí (upravitelný přímo "
        "v buňce) a volba výkonu v úpravě kanálu.",
    ]),
    ("0.2.0-beta.3", [
        "Přeskočení kanálu při skenování (Scan skip): nový sloupec "
        "„Přeskočit“ mezi dalšími sloupci a zaškrtávátko v úpravě kanálu – "
        "pro všechna rádia, jejichž ovladač to umí (např. UV-5R Mini), "
        "i v CSV seznamu. Dřív šel příznak z rádia jen zachovat, ne změnit.",
        "Bluetooth LE: rádio, které je už připojené k systému (třeba po "
        "spárování), je vidět v hledání („připojeno k systému“) a KREEKET "
        "se k němu připojí přes existující spojení – dřív ho nenašel, "
        "protože připojené rádio nevysílá.",
    ]),
    ("0.2.0-beta.2", [
        "Menu: Nastavení programu je dole, odděleně od nastavení rádia; "
        "„O programu“ je jeho druhá záložka.",
        "Načíst z rádia / Zapsat do rádia (i Nový, Otevřít a Uložit obraz) "
        "jsou v horní liště v Pamětech i v Rádiu. Zapsat jde i bez pamětí – "
        "jen nastavení rádia, s potvrzením.",
        "Změny v nastavení rádia se už neztratí: do obrazu se uloží samy při "
        "odchodu ze stránky, před zápisem do rádia, uložením obrazu "
        "i zavřením okna.",
        "Zaškrtávátka ovladačů F4HWN „… select this box“ (stránka firmwaru) "
        "jsou klikací odkaz.",
        "Nový model Quansheng UV-K10 Pro (F4HWN Fusion) pro rádia "
        "s firmwarem F4HWN 8.x – oficiální CHIRP ovladač autora firmwaru: "
        "kanály i nastavení (GPS, APRS, tlačítka, skenování), jen USB-C "
        "kabelem. Při čtení se rádio rozpozná samo (K10 Pro i UV-K1/K5 V3 "
        "se stejným firmwarem).",
        "Nový model Baofeng UV-5R Mini (Open-UV5R-Mini) pro rádia "
        "s otevřeným firmwarem Open-UV5R-Mini: přes Bluetooth zapisuje po "
        "64 B, jak tento firmware vyžaduje, a umí se s rádiem spárovat "
        "(MENU → BLUETOOTH → BLUETOOTH vypnout a zapnout, kód CODE … zadat "
        "v počítači nebo telefonu). Původní model UV-5R Mini zůstává beze "
        "změny pro originální firmware.",
        "Bluetooth LE i pro Baofeng UV-5R Mini a UV-5G Mini (čtení i zápis "
        "vyzkoušeny na UV-5R Mini).",
        "Nastavení rádia: oddělovače „===== … =====“ z ovladačů (F4HWN) "
        "jsou přehledné nadpisy sekcí a informace ovladače (verze, nápověda) "
        "obyčejný text místo šedých polí.",
        "Barva podsvícení (UV-K10 Pro) jako paleta barev místo tří čísel "
        "jasu červená/zelená/modrá.",
        "Úprava kanálu: TX frekvenci lze zadat přímo (uloží se jako posun "
        "nebo split); duplex má srozumitelné popisky (Simplex, + posun, "
        "− posun, TX vypnuto).",
        "Naposledy použité modely (3) se nabízejí nahoře, i se způsobem "
        "připojení (kabel / Bluetooth).",
        "Prázdný obraz (bez čtení z rádia) jde vytvořit pro další modely.",
        "Okno se už nesekne po aktualizaci: seznam modelů, které jdou "
        "otevřít bez rádia, se po změně ovladačů přepočítá v samostatném "
        "procesu s nízkou prioritou.",
        "Jádro CHIRP sloučeno s upstreamem (24. 12. 2026) – obrazy .img "
        "zůstávají plně kompatibilní v obou směrech. Nové ovladače Rocky "
        "Talkie RT5WV1, Retevis RB48 Plus, Retevis RT24 V2 a Wouxun "
        "KG-989G; 38 dalších názvů rádií (dříve jen aliasy, např. klony "
        "UV-5R, BTECH, H-777) je teď samostatně v seznamu modelů; popisy "
        "nastavení UV-K5 a opravy VX-6 a CTCSS u Kenwoodu. Dále nově Retevis "
        "RA89R, delší názvy kanálů u Radioddity GS-5B a seznam kanálů US CB.",
    ]),
    ("0.2.0-beta.1", [
        "Bezpečné aktualizace z GitHubu: „Zkontrolovat aktualizace“ najde "
        "novou verzi (volitelně i beta) a tlačítkem „Aktualizovat a "
        "restartovat“ ji nainstaluje. Každé vydání je podepsané (Ed25519) "
        "a balíček se ověřuje otiskem SHA-256 – podvržený soubor se "
        "nenainstaluje.",
        "Hotové balíčky pro Linux, Windows a nově i macOS (Apple Silicon "
        "i Intel, nepodepsané) a Raspberry Pi 3/4/5 (64bitový Raspberry Pi "
        "OS Trixie).",
        "Pokusná webová verze na michalsiman.github.io/kreeket – stejné "
        "jádro CHIRP v prohlížeči: otevření, úprava a uložení .img, bloky "
        "kanálů a čtení/zápis rádia kabelem (Chrome, Edge).",
        "V „O programu“ je uveden spoluautor: Claude (AI od Anthropicu).",
        "Knihovna bloků kanálů: bloky (PMR446, CB, námořní VHF, letiště, "
        "sdílené kanály, převaděče…) se stahují na vyžádání z veřejného "
        "repozitáře github.com/michalsiman/kreeket-blocks – hledání, filtr "
        "země a kategorie, náhled kanálů. Kdokoli může přidat vlastní blok.",
        "Formát bloku (JSON): RX/TX, mód, šířka pásma, výkon, CTCSS/DCS tóny, "
        "poznámka, souřadnice nebo lokátor pevné stanice, autor s kontaktem "
        "a data vytvoření a aktualizace.",
        "Online bloky: převaděče ČR (prevadece.smoce.net) a RepeaterBook se "
        "stahují živě přes zabudované poskytovatele – bez spouštění kódu "
        "z bloků.",
        "Při zápisu bloků do rádia se nastaví i výkon, DCS a cross tóny; "
        "nepodporovaný mód se nahradí příbuzným (NFM→FM, NAM→AM).",
        "Fulltextový filtr i v Dočasném seznamu – filtruje sám od 3 znaků "
        "(název, RX/TX kmitočet, poznámka; bez ohledu na diakritiku, "
        "desetinná čárka i tečka).",
        "Nový obraz podle vybraného modelu (paměti i nastavení) a nastavení "
        "rádia hned po výběru modelu; ✓ v seznamu označuje modely, které "
        "fungují i bez čtení z rádia. Test spojení po kabelu.",
        "Čtyři nová barevná témata: Forest (tmavé zelené), Rosé a Ocean "
        "(světlá) a Vysoký kontrast (černá/bílá/žlutá, čitelné i na slunci).",
        "Kolečko myši už nemění rozbalovací seznamy ani číselná pole (celý "
        "program) – při rolování se nastavení omylem nepřepíše, stránka "
        "roluje dál.",
        "Dialogy mají stejnou horní lištu jako hlavní okno; opraveny "
        "vodorovné posuvníky a šířka levého menu.",
        "Jádro CHIRP sloučeno s upstreamem (15. 12. 2026) – obrazy .img "
        "zůstávají plně kompatibilní v obou směrech.",
        "Překlady do 18 jazyků: k češtině, slovenštině, angličtině, "
        "němčině, polštině, francouzštině, chorvatštině, srbštině, "
        "černohorštině a ukrajinštině přibyla italština, španělština, "
        "brazilská portugalština, ruština, nizozemština, švédština, norština "
        "a hindština. Program se spustí v jazyce systému.",
        "Dlouhé překlady nerozbijí lištu: pole filtru se přizpůsobí textu, "
        "nápověda se zkrátí „…“ (celá v bublině).",
    ]),
    ("0.1.0-dev", [
        "Nativní rozhraní Qt (PySide6) – rychlá tabulka pamětí i pro tisíce "
        "řádků.",
        "Editace pamětí přímo v tabulce (dvojklik na buňku) a ukládání do "
        "obrazu radia.",
        "Výběr pamětí přes zatrhávátka a blokové operace: posun nahoru/dolů, "
        "vložení řádku, smazání, vyprázdnění.",
        "Fulltextový filtr pamětí (hledá v názvu i frekvenci) a sloupec "
        "Poznámka.",
        "Sbalitelné levé menu s ikonami a vlastní tmavá/světlá lišta okna.",
        "Bluetooth LE pro Quansheng UV-K10 Pro.",
        "Kontrola jediné instance.",
    ]),
]


def current_entry() -> tuple[str, list[str]]:
    """Vrátí (verze, body) pro aktuálně spuštěnou verzi, jinak nejnovější."""
    for ver, bullets in ENTRIES:
        if ver == APP_VERSION:
            return ver, bullets
    return ENTRIES[0] if ENTRIES else (APP_VERSION, [])


def all_entries() -> list[tuple[str, list[str]]]:
    return ENTRIES
