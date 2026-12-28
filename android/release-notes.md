**KREEKET pro Android – zkušební verze 30**

- **Celé názvy rádií:** dlouhý název se v seznamu modelů i v „Naposledy použité“ zalomí na další řádek. Dřív utíkal za okraj nebo končil třemi tečkami.
- **Načíst z rádia:** ve světlém motivu jsou políčka a naposledy použitá rádia zase odlišená od bílého pozadí.

Vyzkoušeno v emulátoru, na telefonu s rádiem ne – mějte prosím zálohu rádia.

Z verze 29:

- **Aktualizace aplikace napoprvé:** na některých telefonech skončil první pokus hláškou „Stahování zrušeno“ a povedl se až druhý. Stažená verze se teď otevře v běžném instalátoru Androidu, kde klepnete na *Aktualizovat*. Když instalaci nepotvrdíte, jde hned zopakovat bez nového stahování.
- Na tuhle verzi ještě aktualizuje ta stará, takže se první pokus může naposledy nepovést. Pak to zkuste znovu, nebo stáhněte APK odtud.

Z verze 28:

- **Důležitá oprava, tóny CTCSS:** u některých rádií (Wouxun řady KG, Rocky Talkie) se při otevření obrazu nebo čtení z rádia mohly potichu poškodit tóny, a to i u kanálů, které jste neměnili. Pokud jste do takového rádia zapisovali starší verzí, zkontrolujte prosím tóny kanálů, nebo zapište starší zálohu.
- **Wouxun KG-935G, KG-UV980P a příbuzné:** uložení nastavení už neposune frekvenci VFO o 10 Hz.
- **Jádro** je sloučené s CHIRPem z 26. 12. 2026.

Z verze 27:

- **Rozbalovací seznamy:** šipka je dál od pravého okraje políčka.
- **Zvolený text je vidět celý:** země a kategorie v knihovně bloků, vzhled a jazyk v Nastavení, Dup/TX v úpravě kanálu. Když se nevejde vedle, je na dalším řádku.
- **Vyhledávání:** příliš dlouhá nápověda končí třemi tečkami místo useknutého písmene.

Z verze 26:

- **Poznámka u kanálu** má na telefonu vlastní řádek. Dřív se na úzkém displeji zalomila doprostřed řádku s údaji.
- **Nadpis Dočasného seznamu** se na telefonu neuřízne.

Z verze 25:

- **Zpět a Znovu:** v nabídce ⋮, po úpravě nebo smazání kanálu je tlačítko Zpět i přímo v hlášce. Vrací úpravy kanálů, zóny i nastavení rádia. Dočasný seznam je zatím nemá.
- **Přehled změn:** změněné kanály mají barevný proužek a seznam změn se ukáže i před zápisem do rádia. Zapisuje se dál celý obsah, nejen změny.
- **Skupiny nad kanály:** záložky s počty podle zón nebo scan-listů, u rádií, která je mají.
- **Název kanálu a frekvence se nezkracují:** dlouhý název pokračuje na dalším řádku.
- **Panel úprav** vedle seznamu je jen na hodně široké obrazovce, na telefonu zůstává okno úprav.

Vyzkoušeno v emulátoru, na telefonu s rádiem ne – mějte prosím zálohu rádia.

Z verze 24:

- **Oprava Nastavení:** název modelu a číslo verze se na telefonu smačkaly do sloupce po jednom písmenu. Teď jsou pod popiskem na celou šířku.
- **Větší písmo v telefonu:** všechny stránky jsou zkontrolované i se zvětšeným písmem a na úzkém displeji.

Z verze 23:

- **Nový vzhled.** Každý kanál má dva řádky, nic se neposouvá do stran. Klepnutím kanál upravíte, podržením (nebo klepnutím na číslo) vyberete a dole se ukáže lišta s úpravami. Nový kanál přidáte tlačítkem **+**, méně časté věci jsou v nabídce ⋮.
- **Nastavení rádia** je v rozbalovacích skupinách, knihovna bloků ukazuje nejdřív seznam a po klepnutí detail.
- **Bluetooth:** při čekání na rádio aplikace průběžně ukazuje, co se děje.
- **Oprava:** po přepnutí jazyka zůstávaly popisky dalších údajů v původním jazyce.

Vyzkoušeno v emulátoru, na telefonu s rádiem zatím ne – mějte prosím zálohu rádia.

Z verze 22:

- **Squelch, krok ladění a modulace u každého kanálu** pro UV-5R Mini s firmwarem Open-UV5R-Mini: v úpravě kanálu, v „Upravit vybrané…“ i v dalších sloupcích. „—“ znamená podle rádia. AM a USB jsou v tomto firmwaru jen pro příjem. Na počítači vyzkoušeno na skutečném rádiu, na telefonu zatím ne – mějte prosím zálohu rádia.
- **Oprava:** úprava kanálu tyto hodnoty nastavené v rádiu mazala, teď zůstávají.

Z verze 21:

- **Zóny kanálů** pro UV-5R Mini s firmwarem Open-UV5R-Mini (od verze 1.0.24): tlačítko „Zóny…“ nad pamětmi, zařazení kanálů i v úpravě kanálu a v „Upravit vybrané…“. Do rádia se zapíšou spolu s kanály, jen když se změnily. Na počítači vyzkoušeno na skutečném rádiu, na telefonu zatím ne – mějte prosím zálohu rádia.
- **Bezpečnější čtení** (Open-UV5R-Mini): kontroluje se každá odpověď rádia a další zápis nebo čtení jde spustit hned po předchozím.
- **Bluetooth:** když rádio na připojení neodpoví, aplikace poradí, co zkusit.

Z verze 20:

- **Upravit vybrané…:** když vyberete víc kanálů, tlačítko Upravit otevře hromadnou úpravu. Zaškrtnuté vlastnosti (výkon, mód, tón, Přeskočit při skenování, BCL, PTT ID, S-CODE…) dostanou všechny vybrané kanály, ostatní hodnoty zůstanou.

Z verze 19:

- **Přeskočit při skenování (Scan skip):** nový sloupec „Přeskočit“ mezi dalšími sloupci a volba v úpravě kanálu – pro rádia, jejichž ovladač to umí (např. UV-5R Mini), i v CSV seznamu.
- **Načíst z rádia / Zapsat do rádia** jsou v horní liště i v sekci Rádio, ne jen v Pamětech; zapsat jde i jen nastavení (bez pamětí, s potvrzením).
- **Změny nastavení rádia se neztratí:** při odchodu ze stránky nebo při zápisu do rádia se samy uloží do obrazu.
- **F4HWN:** místo nefunkčního zaškrtávátka „select this box“ je odkaz na stránku firmwaru.

Z verze 18:

- **Převaděče ČR ze smoce:** online blok „Převaděče ČR“ (prevadece.smoce.net) jde v aplikaci přidat do Dočasného seznamu – seznam se stáhne živě, jako na počítači.
- **Menu:** Nastavení je vpravo ve spodní liště, odděleně od nastavení rádia; „O programu“ je druhá záložka Nastavení.

Z verze 17:

- **Nastavení rádia přehledněji:** oddělovače „===== … =====“ z ovladače F4HWN jsou nadpisy sekcí, informace ovladače (verze, nápověda) jsou obyčejný text místo šedých polí.

Z verze 16:

- **Nový model „Quansheng UV-K10 Pro (F4HWN Fusion)“** pro UV-K10 Pro s firmwarem F4HWN 8.x – oficiální CHIRP ovladač autora firmwaru: kanály i nastavení firmwaru (GPS, APRS, tlačítka, skenování…). Jen USB-C kabelem (přes OTG), tento firmware přes Bluetooth neprogramuje.
- **Jádro CHIRP aktualizováno (24. 12. 2026):** nové rádio Retevis RA89R, delší názvy kanálů u Radioddity GS-5B, seznam kanálů US CB a drobné opravy ovladačů.

Z verze 15:

- **Jádro CHIRP aktualizováno (19. 12. 2026):** nové ovladače Rocky Talkie RT5WV1, Retevis RB48 Plus, Retevis RT24 V2 a Wouxun KG-989G; 38 dalších názvů rádií (dříve jen aliasy, např. klony UV-5R, BTECH, H-777) je teď přímo v seznamu modelů; popisy nastavení UV-K5, opravy VX-6 a CTCSS u Kenwoodu.

Z verze 14:

- **Nový model „Baofeng UV-5R Mini (Open-UV5R-Mini)“** pro rádia s otevřeným firmwarem Open-UV5R-Mini. Přes Bluetooth zapisuje po 64 B, jak tento firmware vyžaduje. Původní model „Baofeng UV-5R Mini“ zůstává beze změny pro originální firmware (s ním zápis do Open-UV5R-Mini skončí chybou na bloku 8000 a aplikace poradí správný model).
- **Párování s Open-UV5R-Mini:** na rádiu MENU → BLUETOOTH → položku BLUETOOTH vypnout a znovu zapnout (2 minuty na spárování), spustit přenos a kód, který rádio ukáže (CODE …), zadat v dialogu Androidu. Spárovat stačí jednou.
- Pokud máte obraz načtený původním modelem, načtěte rádio znovu novým modelem a kanály přeneste (např. přes Dočasný seznam).

Z verze 13: štítek „Aplikace pro Android“ v O programu, zalamování popisků spodní lišty. Z verze 12: automatické aktualizace aplikace, cíl Android 16. Android 8.0+, 64bitový telefon (ARM64).

---

**KREEKET for Android – test build 20.** Edit selected…: with several channels selected, Edit opens a batch edit; ticked fields (power, mode, tone, Skip, BCL, PTT ID, S-CODE…) are applied to all of them, everything else stays. From build 19: New "Skip" column and channel editor option to skip a channel when scanning (radios whose driver supports it, e.g. UV-5R Mini, and CSV lists). Read from radio / Write to radio in the top bar and in the Radio section; writing settings only works too. Radio settings changes are saved to the image automatically. F4HWN: the "select this box" checkbox is now a link to the firmware page. From build 18: Czech repeaters from prevadece.smoce.net can be added to the scratch list (downloaded live); Settings is now last in the bottom bar with About as its second tab. From build 17: Radio settings: the F4HWN driver's "=====" separators are now section headings and driver info is plain text. From build 16: New model "Quansheng UV-K10 Pro (F4HWN Fusion)" for the UV-K10 Pro with F4HWN 8.x firmware (official CHIRP driver by the firmware author; USB-C cable only). CHIRP core updated (24 Dec 2026): Retevis RA89R, longer channel names on the Radioddity GS-5B, US CB stock config. From build 15: CHIRP core updated (19 Dec 2026): new drivers Rocky Talkie RT5WV1, Retevis RB48 Plus, Retevis RT24 V2, Wouxun KG-989G; 38 former alias models now listed directly. From build 14: New model "Baofeng UV-5R Mini (Open-UV5R-Mini)" for radios with the Open-UV5R-Mini firmware: writes in 64-byte blocks over Bluetooth as that firmware requires; the stock model is unchanged. Pairing: on the radio switch MENU → BLUETOOTH → BLUETOOTH off and on, start the transfer within 2 minutes and enter the CODE shown on the radio.
