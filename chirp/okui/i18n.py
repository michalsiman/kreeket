# KREEKET - vícejazyčnost (i18n)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Jednoduchý překladový systém pro KREEKET (čeština, slovenština, angličtina).

Použití::

    from chirp.okui import i18n
    i18n.t("nav.channels")          # dle aktuálního jazyka
    i18n.set_lang("sk")

Volba jazyka se ukládá do konfigurace CHIRP a přežívá restart.
"""

from __future__ import annotations

import os

LANGS: dict[str, str] = {
    "cs": "Čeština",
    "sk": "Slovenčina",
    "en": "English",
}

DEFAULT_LANG = "cs"

STRINGS: dict[str, dict[str, str]] = {
    # ---- obecné / app bar ----
    "app.subtitle": {
        "cs": "programování radiostanic",
        "sk": "programovanie rádiostaníc",
        "en": "radio programming"},
    "app.open_image": {
        "cs": "Otevřít obraz (.img)", "sk": "Otvoriť obraz (.img)",
        "en": "Open image (.img)"},
    "app.toggle_theme": {
        "cs": "Světlý/tmavý režim", "sk": "Svetlý/tmavý režim",
        "en": "Light/dark mode"},
    "app.language": {"cs": "Jazyk", "sk": "Jazyk", "en": "Language"},
    "app.toggle_menu": {"cs": "Sbalit/rozbalit menu",
                        "sk": "Zbaliť/rozbaliť menu",
                        "en": "Collapse/expand menu"},
    "app.new": {"cs": "Nový prázdný seznam", "sk": "Nový prázdny zoznam",
                "en": "New empty list"},
    "app.save_image": {"cs": "Uložit obraz", "sk": "Uložiť obraz",
                       "en": "Save image"},
    "save.nothing": {"cs": "Není co uložit – nejdřív otevři nebo vytvoř "
                           "seznam.",
                     "sk": "Nie je čo uložiť – najprv otvor alebo vytvor "
                           "zoznam.",
                     "en": "Nothing to save – open or create a list first."},
    "save.ok": {"cs": "Uloženo do {file}.", "sk": "Uložené do {file}.",
                "en": "Saved to {file}."},
    "save.error": {"cs": "Uložení selhalo: {err}",
                   "sk": "Uloženie zlyhalo: {err}",
                   "en": "Save failed: {err}"},
    "close.title": {"cs": "Neuložené změny",
                    "sk": "Neuložené zmeny",
                    "en": "Unsaved changes"},
    "close.text": {"cs": "V sekci Paměti máš neuložené změny. Chceš je před "
                         "zavřením uložit?",
                   "sk": "V sekcii Pamäte máš neuložené zmeny. Chceš ich pred "
                         "zatvorením uložiť?",
                   "en": "You have unsaved changes in Memories. Save them "
                         "before closing?"},
    "close.save": {"cs": "Uložit a zavřít", "sk": "Uložiť a zatvoriť",
                   "en": "Save and close"},
    "close.discard": {"cs": "Zavřít bez uložení",
                      "sk": "Zatvoriť bez uloženia",
                      "en": "Close without saving"},
    "status.ready": {"cs": "Připraveno", "sk": "Pripravené", "en": "Ready"},
    "win.resize_hint": {"cs": "Táhnutím za roh změníš velikost okna",
                        "sk": "Potiahnutím za roh zmeníš veľkosť okna",
                        "en": "Drag this corner to resize the window"},
    "comm.dir_read": {"cs": "↓ čtení z rádia", "sk": "↓ čítanie z rádia",
                      "en": "↓ reading from radio"},
    "comm.dir_write": {"cs": "↑ zápis do rádia", "sk": "↑ zápis do rádia",
                       "en": "↑ writing to radio"},
    "comm.dir_detect": {"cs": "↔ hledání rádia", "sk": "↔ hľadanie rádia",
                        "en": "↔ detecting radio"},

    # ---- navigace ----
    "nav.channels": {"cs": "Paměti", "sk": "Pamäte", "en": "Memories"},
    "nav.radios": {"cs": "Rádio", "sk": "Rádio", "en": "Radio"},
    "nav.about": {"cs": "O programu", "sk": "O programe", "en": "About"},
    "nav.temp": {"cs": "Dočasný seznam", "sk": "Dočasný zoznam",
                 "en": "Scratch list"},
    "nav.settings": {"cs": "Nastavení", "sk": "Nastavenia",
                     "en": "Settings"},
    "nav.radio_cfg": {"cs": "Rádio", "sk": "Rádio", "en": "Radio"},
    "rcfg.need_image": {
        "cs": "Nejdřív načti obraz rádia (z rádia nebo ze souboru) – teprve "
              "pak lze zobrazit a měnit jeho nastavení.",
        "sk": "Najprv načítaj obraz rádia (z rádia alebo zo súboru) – až potom "
              "možno zobraziť a meniť jeho nastavenia.",
        "en": "Load a radio image first (from the radio or a file) – only then "
              "can its settings be shown and changed."},
    "rcfg.auto_blank": {
        "cs": "Prázdný obraz pro {model}. Nastavení i paměti můžeš upravovat "
              "rovnou; změny ulož a nahraj do rádia (sekce Paměti).",
        "sk": "Prázdny obraz pre {model}. Nastavenia aj pamäte môžeš upravovať "
              "rovno; zmeny ulož a nahraj do rádia (sekcia Pamäte).",
        "en": "Blank image for {model}. You can edit settings and memories right "
              "away; save and write them to the radio (Memories section)."},
    "rcfg.unsupported": {
        "cs": "Tento model nemá v ovladači žádné obecné nastavení "
              "(jen paměti kanálů).",
        "sk": "Tento model nemá v ovládači žiadne všeobecné nastavenia "
              "(len pamäte kanálov).",
        "en": "This model exposes no general settings in the driver "
              "(channel memories only)."},
    "rcfg.read_err": {"cs": "Nastavení se nepodařilo načíst: {err}",
                      "sk": "Nastavenia sa nepodarilo načítať: {err}",
                      "en": "Could not read settings: {err}"},
    "rcfg.intro": {
        "cs": "Obecné nastavení stanice načtené z obrazu. Změny ulož tlačítkem "
              "níže; do rádia se zapíšou při zápisu do rádia.",
        "sk": "Všeobecné nastavenia stanice z obrazu. Zmeny ulož tlačidlom "
              "nižšie; do rádia sa zapíšu pri zápise do rádia.",
        "en": "General radio settings read from the image. Save changes with "
              "the button below; they reach the radio when you write to it."},
    "rcfg.warn": {
        "cs": "Měň jen volby, kterým rozumíš. Kalibrační hodnoty uprav jen "
              "když víš, co děláš – špatné hodnoty mohou rádio rozladit.",
        "sk": "Meň len voľby, ktorým rozumieš. Kalibračné hodnoty uprav len "
              "keď vieš, čo robíš – zlé hodnoty môžu rádio rozladiť.",
        "en": "Change only options you understand. Edit calibration values "
              "only if you know what you are doing – wrong values can detune "
              "the radio."},
    "rcfg.save": {"cs": "Uložit nastavení do obrazu",
                  "sk": "Uložiť nastavenia do obrazu",
                  "en": "Save settings to image"},
    "rcfg.saved": {
        "cs": "Nastavení uloženo do obrazu. Nahraj do rádia tlačítkem pro "
              "zápis.",
        "sk": "Nastavenia uložené do obrazu. Nahraj do rádia tlačidlom pre "
              "zápis.",
        "en": "Settings saved to the image. Write to the radio via "
              "“Write to radio”."},
    "rcfg.save_err": {"cs": "Uložení nastavení selhalo: {err}",
                      "sk": "Uloženie nastavení zlyhalo: {err}",
                      "en": "Saving settings failed: {err}"},
    "rcfg.invalid": {"cs": "Neplatná hodnota: {err}",
                     "sk": "Neplatná hodnota: {err}",
                     "en": "Invalid value: {err}"},

    # ---- nastavení ----
    "settings.connection": {"cs": "Připojení k rádiu",
                            "sk": "Pripojenie k rádiu",
                            "en": "Radio connection"},
    "settings.appearance": {"cs": "Vzhled", "sk": "Vzhľad",
                            "en": "Appearance"},
    "settings.theme": {"cs": "Režim", "sk": "Režim", "en": "Theme"},
    "settings.theme_light": {"cs": "Světlý", "sk": "Svetlý", "en": "Light"},
    "settings.theme_dark": {"cs": "Tmavý", "sk": "Tmavý", "en": "Dark"},
    "settings.theme_auto": {"cs": "Automaticky (podle systému)",
                            "sk": "Automaticky (podľa systému)",
                            "en": "Automatic (follow system)"},
    "settings.language": {"cs": "Jazyk", "sk": "Jazyk", "en": "Language"},
    "settings.lang_auto": {"cs": "Automaticky (podle systému)",
                           "sk": "Automaticky (podľa systému)",
                           "en": "Automatic (follow system)"},
    "settings.radio": {"cs": "Čtení a zápis", "sk": "Čítanie a zápis",
                       "en": "Read / write"},
    "settings.confirm_rw": {
        "cs": "Ptát se před přepsáním při čtení a zápisu do rádia",
        "sk": "Pýtať sa pred prepísaním pri čítaní a zápise do rádia",
        "en": "Ask before overwriting on radio read and write"},
    "settings.confirm_rw_hint": {
        "cs": "Když je zapnuto, program se před načtením z rádia (přepíše "
              "seznam v programu) a před zápisem do rádia (přepíše obsah "
              "rádia) zeptá na potvrzení.",
        "sk": "Keď je zapnuté, program sa pred načítaním z rádia a pred "
              "zápisom do rádia opýta na potvrdenie.",
        "en": "When on, the app asks for confirmation before reading from "
              "the radio (overwrites the in-app list) and before writing to "
              "the radio (overwrites the radio's contents)."},
    "settings.repeaters": {"cs": "Převaděče", "sk": "Prevádzače",
                           "en": "Repeaters"},
    "settings.rb_hint": {
        "cs": "Bez tokenu se převaděče ČR stahují z veřejného zdroje "
              "prevadece.smoce.net. Chcete-li místo toho RepeaterBook "
              "(celosvětově), vložte svůj token – získáte ho na "
              "<a href=\"https://www.repeaterbook.com/api/token_request.php\">"
              "repeaterbook.com</a> (zdarma pro nekomerční použití).",
        "sk": "Bez tokenu sa prevádzače ČR sťahujú z verejného zdroja "
              "prevadece.smoce.net. Ak chcete RepeaterBook (celosvetovo), "
              "vložte svoj token – získate ho na "
              "<a href=\"https://www.repeaterbook.com/api/token_request.php\">"
              "repeaterbook.com</a>.",
        "en": "Without a token, Czech repeaters are downloaded from the "
              "public source prevadece.smoce.net. To use RepeaterBook "
              "(worldwide) instead, enter your token – get one at "
              "<a href=\"https://www.repeaterbook.com/api/token_request.php\">"
              "repeaterbook.com</a> (free for non-commercial use)."},
    "settings.rb_token": {"cs": "RepeaterBook token", "sk": "RepeaterBook token",
                          "en": "RepeaterBook token"},
    "settings.rb_contact": {"cs": "Kontakt (do User-Agent)",
                            "sk": "Kontakt (do User-Agent)",
                            "en": "Contact (for User-Agent)"},
    "settings.rb_contact_ph": {
        "cs": "např. e-mail, který jste u tokenu uvedli",
        "sk": "napr. e-mail, ktorý ste pri tokene uviedli",
        "en": "e.g. the email you registered with the token"},
    "settings.rb_hint2": {
        "cs": "Token i kontakt zůstávají jen ve vašem počítači. Kontakt se "
              "posílá RepeaterBooku v hlavičce User-Agent (jejich požadavek) – "
              "zadejte ten, který jste u žádosti o token uvedli.",
        "sk": "Token aj kontakt zostávajú len vo vašom počítači. Kontakt sa "
              "posiela RepeaterBooku v hlavičke User-Agent.",
        "en": "Token and contact stay on your computer only. The contact is "
              "sent to RepeaterBook in the User-Agent header (their "
              "requirement) – use the one you registered with the token."},

    # ---- dočasný seznam ----
    "temp.title": {"cs": "Dočasný seznam kanálů", "sk": "Dočasný zoznam kanálov",
                   "en": "Scratch channel list"},
    "temp.intro": {
        "cs": "Připravte si seznam (načtěte, upravte, přeuspořádejte) a pak "
              "ho vložte do hlavního seznamu od zvolené pozice. Vkládat lze "
              "i pravým klikem na řádek v Pamětech.",
        "sk": "Pripravte si zoznam (načítajte, upravte, preusporiadajte) a "
              "potom ho vložte do hlavného zoznamu od zvolenej pozície.",
        "en": "Build a list (load, edit, reorder) and insert it into the main "
              "list at a chosen position. You can also insert via right-click "
              "on a row in Memories."},
    "temp.load_menu": {"cs": "Načíst blok", "sk": "Načítať blok",
                       "en": "Load block"},
    "temp.clear": {"cs": "Vymazat celý seznam", "sk": "Vymazať celý zoznam",
                   "en": "Clear whole list"},
    "temp.import": {"cs": "Importovat", "sk": "Importovať", "en": "Import"},
    "temp.import_ok": {"cs": "Importováno {n} položek z {file}.",
                       "sk": "Importovaných {n} položiek z {file}.",
                       "en": "Imported {n} items from {file}."},
    "temp.import_empty": {"cs": "V souboru se nenašly žádné frekvence/kanály.",
                          "sk": "V súbore sa nenašli žiadne frekvencie/kanály.",
                          "en": "No frequencies/channels found in the file."},
    "temp.import_err": {"cs": "Import selhal: {err}",
                        "sk": "Import zlyhal: {err}",
                        "en": "Import failed: {err}"},
    "temp.count": {"cs": "Položek: {n}", "sk": "Položiek: {n}",
                   "en": "Items: {n}"},
    "temp.add_title": {"cs": "Dočasný seznam není prázdný",
                       "sk": "Dočasný zoznam nie je prázdny",
                       "en": "Scratch list is not empty"},
    "temp.add_q": {
        "cs": "V dočasném seznamu už je {n} položek.\n"
              "Kam přidat nově načtené?",
        "sk": "V dočasnom zozname už je {n} položiek.\n"
              "Kam pridať novo načítané?",
        "en": "The scratch list already has {n} items.\n"
              "Where should the new ones go?"},
    "temp.add_end": {"cs": "Na konec", "sk": "Na koniec", "en": "At the end"},
    "temp.add_replace": {"cs": "Nahradit celý seznam",
                         "sk": "Nahradiť celý zoznam",
                         "en": "Replace whole list"},
    "temp.add_start": {"cs": "Na začátek", "sk": "Na začiatok",
                       "en": "At the start"},
    "temp.cancel": {"cs": "Zrušit", "sk": "Zrušiť", "en": "Cancel"},
    "temp.clear_title": {"cs": "Vymazat celý dočasný seznam?",
                         "sk": "Vymazať celý dočasný zoznam?",
                         "en": "Clear the whole scratch list?"},
    "temp.clear_confirm": {
        "cs": "Opravdu vymazat celý dočasný seznam ({n} položek)?\n"
              "Tato akce je nevratná – přijdete o všechno v dočasném seznamu.",
        "sk": "Naozaj vymazať celý dočasný zoznam ({n} položiek)?\n"
              "Táto akcia je nevratná – prídete o všetko v dočasnom zozname.",
        "en": "Really clear the whole scratch list ({n} items)?\n"
              "This cannot be undone – you will lose everything in it."},
    "temp.clear_yes": {"cs": "Ano, vymazat vše", "sk": "Áno, vymazať všetko",
                       "en": "Yes, clear all"},
    "temp.conflict_title": {"cs": "Místo je obsazené",
                            "sk": "Miesto je obsadené",
                            "en": "Target slots are occupied"},
    "temp.conflict_msg": {
        "cs": "Na pozici {pos} by {count} pamětí z dočasného seznamu "
              "přepsalo {n} obsazených pamětí.\nCo chcete udělat?",
        "sk": "Na pozícii {pos} by {count} pamätí z dočasného zoznamu "
              "prepísalo {n} obsadených pamätí.\nČo chcete urobiť?",
        "en": "At position {pos}, {count} scratch memories would overwrite "
              "{n} occupied memories.\nWhat do you want to do?"},
    "temp.conflict_oob": {
        "cs": "Od pozice {pos} se {count} pamětí nevejde – poslední paměť "
              "je {hi}.\nCo chcete udělat?",
        "sk": "Od pozície {pos} sa {count} pamätí nezmestí – posledná pamäť "
              "je {hi}.\nČo chcete urobiť?",
        "en": "From position {pos}, {count} memories do not fit – the last "
              "memory is {hi}.\nWhat do you want to do?"},
    "temp.opt_shift": {"cs": "Posunout dolů a vložit",
                       "sk": "Posunúť dole a vložiť",
                       "en": "Shift down and insert"},
    "temp.opt_overwrite": {"cs": "Přepsat obsazené",
                           "sk": "Prepísať obsadené",
                           "en": "Overwrite occupied"},
    "temp.opt_nothing": {"cs": "Nedělat nic", "sk": "Nerobiť nič",
                         "en": "Do nothing"},
    "temp.empty": {"cs": "Dočasný seznam je prázdný – něco načtěte.",
                   "sk": "Dočasný zoznam je prázdny – niečo načítajte.",
                   "en": "The scratch list is empty – load something."},
    "temp.insert": {"cs": "Vložit do seznamu pamětí od pozice:",
                    "sk": "Vložiť do zoznamu pamätí od pozície:",
                    "en": "Insert into memory list from position:"},
    "temp.insert_n": {
        "cs": "Vložit {n} do seznamu pamětí od pozice:",
        "sk": "Vložiť {n} do zoznamu pamätí od pozície:",
        "en": "Insert {n} into memory list from position:"},
    "temp.pos_empty": {"cs": "(prázdná)", "sk": "(prázdna)", "en": "(empty)"},
    "temp.pos_invalid": {"cs": "Vyberte platnou pozici ze seznamu.",
                         "sk": "Vyberte platnú pozíciu zo zoznamu.",
                         "en": "Pick a valid position from the list."},
    "temp.insert_btn": {"cs": "Vložit", "sk": "Vložiť", "en": "Insert"},
    "temp.need_main": {
        "cs": "Nejdřív otevřete obraz nebo vytvořte nový seznam (Paměti).",
        "sk": "Najprv otvorte obraz alebo vytvorte nový zoznam (Pamäte).",
        "en": "First open an image or create a new list (Memories)."},
    "temp.inserted": {
        "cs": "Vloženo {n} kanálů od pozice {pos} a uloženo.",
        "sk": "Vložených {n} kanálov od pozície {pos} a uložené.",
        "en": "Inserted {n} channels from position {pos} and saved."},

    # ---- editace / kontextové menu ----
    "edit.title": {"cs": "Úprava kanálu {n}", "sk": "Úprava kanála {n}",
                   "en": "Edit channel {n}"},
    "edit.save": {"cs": "Uložit", "sk": "Uložiť", "en": "Save"},
    "edit.cancel": {"cs": "Zrušit", "sk": "Zrušiť", "en": "Cancel"},
    "edit.name": {"cs": "Název", "sk": "Názov", "en": "Name"},
    "edit.freq": {"cs": "RX frekvence [MHz]", "sk": "RX frekvencia [MHz]",
                  "en": "RX frequency [MHz]"},
    "edit.offset": {"cs": "Offset [MHz]", "sk": "Offset [MHz]",
                    "en": "Offset [MHz]"},
    "dup.none": {"cs": "Simplex (bez posunu)", "sk": "Simplex (bez posunu)",
            "en": "Simplex (no offset)"},
    "dup.plus": {"cs": "+ kladný posun", "sk": "+ kladný posun",
            "en": "+ positive offset"},
    "dup.minus": {"cs": "− záporný posun", "sk": "− záporný posun",
            "en": "− negative offset"},
    "dup.split": {"cs": "Split (jiná TX frekvence)", "sk": "Split (iná TX frekvencia)",
            "en": "Split (separate TX freq.)"},
    "dup.off": {"cs": "TX vypnuto", "sk": "TX vypnuté",
            "en": "TX off"},
    "dup.tx": {"cs": "TX frekvence (zadat přímo)", "sk": "TX frekvencia (zadať priamo)",
            "en": "TX frequency (enter directly)"},
    "edit.txfreq": {"cs": "TX frekvence [MHz]", "sk": "TX frekvencia [MHz]",
            "en": "TX frequency [MHz]"},
    "dup.hint_tx": {"cs": "TX = {f} MHz", "sk": "TX = {f} MHz",
            "en": "TX = {f} MHz"},
    "dup.hint_off": {"cs": "posun {o} MHz", "sk": "posun {o} MHz",
            "en": "offset {o} MHz"},
    "ble.pair_needed": {"cs": "Rádio vyžaduje spárování přes Bluetooth. Open-UV5R-Mini: v MENU → BLUETOOTH vypněte a znovu zapněte položku BLUETOOTH, do 2 minut spusťte přenos znovu a kód, který rádio ukáže (CODE …), zadejte v dialogu systému.",
            "sk": "Rádio vyžaduje spárovanie cez Bluetooth. Open-UV5R-Mini: v MENU → BLUETOOTH vypnite a znova zapnite položku BLUETOOTH, do 2 minút spustite prenos znova a kód, ktorý rádio ukáže (CODE …), zadajte v dialógu systému.",
            "en": "The radio requires Bluetooth pairing. Open-UV5R-Mini: in MENU → BLUETOOTH switch BLUETOOTH off and on again, start the transfer again within 2 minutes and enter the code the radio shows (CODE …) in the system dialog."},
    "ble.open_fw": {"cs": "Rádio odmítlo zápis nastavení (blok {block}). Pokud má firmware Open-UV5R-Mini, načtěte rádio znovu s modelem „Baofeng UV-5R Mini (Open-UV5R-Mini)“ a zapisujte z tohoto obrazu.",
            "sk": "Rádio odmietlo zápis nastavení (blok {block}). Ak má firmvér Open-UV5R-Mini, načítajte rádio znova s modelom „Baofeng UV-5R Mini (Open-UV5R-Mini)“ a zapisujte z tohto obrazu.",
            "en": "The radio refused to write the settings (block {block}). If it runs the Open-UV5R-Mini firmware, read the radio again with the model “Baofeng UV-5R Mini (Open-UV5R-Mini)” and write from that image."},
    "edit.extra_title": {"cs": "Další volby (podle modelu rádia)",
                         "sk": "Ďalšie voľby (podľa modelu rádia)",
                         "en": "More options (radio-specific)"},
    "ctx.edit": {"cs": "Upravit kanál", "sk": "Upraviť kanál",
                 "en": "Edit channel"},
    "ctx.insert_here": {"cs": "Vložit dočasný seznam od této pozice ({n})",
                        "sk": "Vložiť dočasný zoznam od tejto pozície ({n})",
                        "en": "Insert scratch list from this position ({n})"},
    "ctx.insert_here_empty": {
        "cs": "Vložit dočasný seznam (prázdný – nejdřív něco načtěte)",
        "sk": "Vložiť dočasný zoznam (prázdny – najprv niečo načítajte)",
        "en": "Insert scratch list (empty – load something first)"},
    "ctx.delete": {"cs": "Smazat kanál", "sk": "Zmazať kanál",
                   "en": "Delete channel"},
    "ctx.remove_temp": {"cs": "Odebrat z dočasného seznamu",
                        "sk": "Odobrať z dočasného zoznamu",
                        "en": "Remove from scratch list"},

    # ---- editor tabulky ----
    "ed.loading": {"cs": "Načítám tabulku…", "sk": "Načítavam tabuľku…",
                   "en": "Loading table…"},
    "ed.edit": {"cs": "Upravit", "sk": "Upraviť", "en": "Edit"},
    "ed.move_up": {"cs": "Nahoru", "sk": "Hore", "en": "Up"},
    "ed.move_down": {"cs": "Dolů", "sk": "Dole", "en": "Down"},
    "ed.insert": {"cs": "Vložit řádek", "sk": "Vložiť riadok",
                  "en": "Insert row"},
    "ed.delete": {"cs": "Smazat řádek", "sk": "Zmazať riadok",
                  "en": "Delete row"},
    "ed.delete_shift": {"cs": "Smazat řádek a posunout",
                        "sk": "Zmazať riadok a posunúť",
                        "en": "Delete row and shift up"},
    "ed.erase": {"cs": "Vyprázdnit", "sk": "Vyprázdniť", "en": "Clear"},
    "del.shift_title": {"cs": "Smazat a posunout paměti?",
                        "sk": "Zmazať a posunúť pamäte?",
                        "en": "Delete and shift memories?"},
    "del.shift_confirm": {
        "cs": "Smaže se {n} vybraných pamětí a všechny následující se posunou "
              "nahoru – tím se změní ČÍSLA pamětí.\n\nKdo v rádiu hledá kanály "
              "podle čísla, tomu se čísla posunou. Chcete jen uvolnit kanál bez "
              "přečíslování? Použijte „Vyprázdnit“.\n\nPokračovat v mazání "
              "a posunu?",
        "sk": "Zmaže sa {n} vybraných pamätí a všetky nasledujúce sa posunú "
              "nahor – tým sa zmenia ČÍSLA pamätí.\n\nKto v rádiu hľadá kanály "
              "podľa čísla, tomu sa čísla posunú. Chcete len uvoľniť kanál bez "
              "prečíslovania? Použite „Vyprázdniť“.\n\nPokračovať v mazaní "
              "a posune?",
        "en": "{n} selected memories will be deleted and all following ones "
              "shifted up – this CHANGES their numbers.\n\nAnyone who looks up "
              "channels by number on the radio will see them renumbered. Want "
              "to just free the slot without renumbering? Use “Clear”.\n\n"
              "Proceed with delete and shift?"},
    "del.shift_yes": {"cs": "Smazat a posunout",
                      "sk": "Zmazať a posunúť",
                      "en": "Delete and shift"},
    "ed.clear_sel": {"cs": "Zrušit výběr", "sk": "Zrušiť výber",
                     "en": "Clear selection"},
    "ed.selected": {"cs": "Vybráno: {n}", "sk": "Vybrané: {n}",
                    "en": "Selected: {n}"},
    "ed.hint": {"cs": "Klik = výběr řádku · dvojklik = úprava",
                "sk": "Klik = výber riadku · dvojklik = úprava",
                "en": "Click = select row · double-click = edit"},
    "ed.hint_qt": {
        "cs": "Klik = vybrat řádek · Ctrl / zatržítko = přidat · "
              "Shift = rozsah · dvojklik = úprava",
        "sk": "Klik = vybrať riadok · Ctrl / zaškrtávatko = pridať · "
              "Shift = rozsah · dvojklik = úprava",
        "en": "Click = select row · Ctrl / checkbox = add · "
              "Shift = range · double-click = edit"},
    "ed.need_sel": {"cs": "Nejdřív vyberte řádek(y) kliknutím.",
                    "sk": "Najprv vyberte riadok(y) kliknutím.",
                    "en": "First select row(s) by clicking."},
    "ed.saved": {"cs": "Paměť {n} uložena.", "sk": "Pamäť {n} uložená.",
                 "en": "Memory {n} saved."},
    "ed.bad_freq": {"cs": "Neplatná frekvence.", "sk": "Neplatná frekvencia.",
                    "en": "Invalid frequency."},

    # ---- kanály ----
    "ch.none_loaded": {
        "cs": "Zatím není načtený žádný obraz radia.",
        "sk": "Zatiaľ nie je načítaný žiadny obraz rádia.",
        "en": "No radio image loaded yet."},
    "ch.none_used": {
        "cs": "Žádné obsazené kanály.", "sk": "Žiadne obsadené kanály.",
        "en": "No used channels."},
    "ch.title": {
        "cs": "Paměti – {radio} ({n} obsazených)",
        "sk": "Pamäte – {radio} ({n} obsadených)",
        "en": "Memories – {radio} ({n} used)"},
    "ch.filter_hint": {
        "cs": "Filtr: název nebo frekvence…",
        "sk": "Filter: názov alebo frekvencia…",
        "en": "Filter: name or frequency…"},
    "ch.hide_empty": {"cs": "Skrýt prázdné řádky",
                      "sk": "Skryť prázdne riadky",
                      "en": "Hide empty rows"},
    "ch.show_extra": {"cs": "Další sloupce",
                      "sk": "Ďalšie stĺpce",
                      "en": "More columns"},
    "ch.col.num": {"cs": "#", "sk": "#", "en": "#"},
    "ch.col.name": {"cs": "Název", "sk": "Názov", "en": "Name"},
    "ch.col.rx": {"cs": "RX [MHz]", "sk": "RX [MHz]", "en": "RX [MHz]"},
    "ch.col.duptx": {"cs": "Dup/TX", "sk": "Dup/TX", "en": "Dup/TX"},
    "ch.col.offset": {"cs": "Offset", "sk": "Offset", "en": "Offset"},
    "ch.col.mode": {"cs": "Mód", "sk": "Mód", "en": "Mode"},
    "ch.col.tone": {"cs": "Tón", "sk": "Tón", "en": "Tone"},
    "ch.col.ctcss": {"cs": "CTCSS", "sk": "CTCSS", "en": "CTCSS"},
    "ch.col.note": {"cs": "Poznámka", "sk": "Poznámka", "en": "Comment"},
    "bulk.title": {"cs": "Upravit vybrané (kanálů: {n})",
        "sk": "Upraviť vybrané (kanálov: {n})",
        "en": "Edit selected ({n} channels)"},
    "bulk.info": {"cs": "Zaškrtněte, co se má změnit. Zaškrtnuté hodnoty dostanou všechny vybrané kanály, ostatní zůstanou.",
        "sk": "Zaškrtnite, čo sa má zmeniť. Zaškrtnuté hodnoty dostanú všetky vybrané kanály, ostatné zostanú.",
        "en": "Tick what to change. All selected channels get the ticked values; everything else stays as it is."},
    "bulk.apply": {"cs": "Použít",
        "sk": "Použiť",
        "en": "Apply"},
    "bulk.nothing": {"cs": "Nic není zaškrtnuté.",
        "sk": "Nič nie je zaškrtnuté.",
        "en": "Nothing is ticked."},
    "bulk.done": {"cs": "Upravené kanály: {n}.",
        "sk": "Upravené kanály: {n}.",
        "en": "{n} channels updated."},
    "bulk.done_warn": {"cs": "Upravené kanály: {n}, nepodařilo se: {w} ({first}).",
        "sk": "Upravené kanály: {n}, nepodarilo sa: {w} ({first}).",
        "en": "{n} channels updated, {w} failed ({first})."},
    "bulk.menu": {"cs": "Upravit vybrané… ({n})",
        "sk": "Upraviť vybrané… ({n})",
        "en": "Edit selected… ({n})"},
    "zone.btn": {"cs": "Zóny…",
        "sk": "Zóny…",
        "en": "Zones…"},
    "zone.col": {"cs": "Zóny",
        "sk": "Zóny",
        "en": "Zones"},
    "ble.st_retry": {"cs": "Rádio se zatím neozvalo, zkouším to znovu…",
        "sk": "Rádio sa zatiaľ neozvalo, skúšam to znova…",
        "en": "No answer from the radio yet, trying again…"},
    "ble.st_talk": {"cs": "Spojeno, čekám na odpověď rádia…",
        "sk": "Spojené, čakám na odpoveď rádia…",
        "en": "Connected, waiting for the radio to answer…"},
    "ble.st_wait": {"cs": "Připojení přes Bluetooth může trvat i půl minuty, je to v pořádku. Nechte rádio zapnuté a blízko.",
        "sk": "Pripojenie cez Bluetooth môže trvať aj pol minúty, je to v poriadku. Nechajte rádio zapnuté a blízko.",
        "en": "Connecting over Bluetooth can take up to half a minute, this is normal. Keep the radio on and nearby."},
    "zone.title": {"cs": "Zóny kanálů",
        "sk": "Zóny kanálov",
        "en": "Channel zones"},
    "zone.info": {"cs": "Zóna je skupina kanálů; v rádiu se vybírá v MENU → SCAN → ZONE. Nejvýš {n} zón, název do {len} znaků bez diakritiky. Do rádia se zóny zapíšou spolu s kanály.",
        "sk": "Zóna je skupina kanálov; v rádiu sa vyberá v MENU → SCAN → ZONE. Najviac {n} zón, názov do {len} znakov bez diakritiky. Do rádia sa zóny zapíšu spolu s kanálmi.",
        "en": "A zone is a group of channels; pick it on the radio in MENU → SCAN → ZONE. Up to {n} zones, names up to {len} plain characters. Zones are written to the radio together with the channels."},
    "zone.name": {"cs": "Název zóny",
        "sk": "Názov zóny",
        "en": "Zone name"},
    "zone.add": {"cs": "Přidat",
        "sk": "Pridať",
        "en": "Add"},
    "zone.rename": {"cs": "Přejmenovat",
        "sk": "Premenovať",
        "en": "Rename"},
    "zone.delete": {"cs": "Smazat",
        "sk": "Zmazať",
        "en": "Delete"},
    "hist.undo": {"cs": "Zpět",
        "sk": "Späť",
        "en": "Undo"},
    "hist.redo": {"cs": "Znovu",
        "sk": "Znova",
        "en": "Redo"},
    "hist.undone": {"cs": "Změna je vrácená.",
        "sk": "Zmena je vrátená.",
        "en": "Change undone."},
    "hist.redone": {"cs": "Změna je znovu provedená.",
        "sk": "Zmena je znova vykonaná.",
        "en": "Change redone."},
    "hist.title": {"cs": "Přehled změn",
        "sk": "Prehľad zmien",
        "en": "Changes"},
    "hist.file": {"cs": "Porovnání s otevřeným souborem.",
        "sk": "Porovnanie s otvoreným súborom.",
        "en": "Compared with the opened file."},
    "hist.radio": {"cs": "Porovnání s posledním čtením z rádia nebo zápisem do něj.",
        "sk": "Porovnanie s posledným čítaním z rádia alebo zápisom doň.",
        "en": "Compared with the last read from or write to the radio."},
    "hist.base_new": {"cs": "Porovnání s prázdným seznamem.",
        "sk": "Porovnanie s prázdnym zoznamom.",
        "en": "Compared with an empty list."},
    "hist.none": {"cs": "Žádné změny.",
        "sk": "Žiadne zmeny.",
        "en": "No changes."},
    "hist.new": {"cs": "Nový kanál",
        "sk": "Nový kanál",
        "en": "New channel"},
    "hist.removed": {"cs": "Smazaný kanál",
        "sk": "Zmazaný kanál",
        "en": "Deleted channel"},
    "hist.moved": {"cs": "Přesunuto o {d}",
        "sk": "Presunuté o {d}",
        "en": "Moved by {d}"},
    "hist.other": {"cs": "Změnila se jiná data než kanály.",
        "sk": "Zmenili sa iné údaje ako kanály.",
        "en": "Data other than channels changed."},
    "hist.more": {"cs": "… a další ({n})",
        "sk": "… a ďalšie ({n})",
        "en": "… and more ({n})"},
    "hist.whole": {"cs": "Do rádia se zapíše celý obsah, nejen změny.",
        "sk": "Do rádia sa zapíše celý obsah, nielen zmeny.",
        "en": "The whole content is written to the radio, not only the changes."},
    "grp.all": {"cs": "Vše",
        "sk": "Všetko",
        "en": "All"},
    "panel.show": {"cs": "Panel úprav",
        "sk": "Panel úprav",
        "en": "Edit panel"},
    "panel.none": {"cs": "Klikněte na kanál v tabulce a upravte ho tady.",
        "sk": "Kliknite na kanál v tabuľke a upravte ho tu.",
        "en": "Click a channel in the table and edit it here."},
    "panel.live": {"cs": "Změna platí hned. Vrátíte ji tlačítkem Zpět.",
        "sk": "Zmena platí hneď. Vrátite ju tlačidlom Späť.",
        "en": "Changes apply at once. Use Undo to take them back."},
    "panel.mixed": {"cs": "různé",
        "sk": "rôzne",
        "en": "mixed"},
    "panel.extra_later": {"cs": "Objeví se, jakmile kanálu zadáte frekvenci.",
        "sk": "Objavia sa, keď kanálu zadáte frekvenciu.",
        "en": "They appear once the channel has a frequency."},
    "panel.extra_none": {"cs": "Tento model nebo seznam žádné nemá.",
        "sk": "Tento model alebo zoznam žiadne nemá.",
        "en": "This model or list has none."},
    "zone.close": {"cs": "Zavřít",
        "sk": "Zavrieť",
        "en": "Close"},
    "zone.none": {"cs": "Zatím žádná zóna. Napište název a stiskněte Přidat.",
        "sk": "Zatiaľ žiadna zóna. Napíšte názov a stlačte Pridať.",
        "en": "No zones yet. Type a name and press Add."},
    "zone.members": {"cs": "Kanály v zóně {name}:",
        "sk": "Kanály v zóne {name}:",
        "en": "Channels in zone {name}:"},
    "zone.bulk_add": {"cs": "Přidat do zóny",
        "sk": "Pridať do zóny",
        "en": "Add to zone"},
    "zone.bulk_del": {"cs": "Odebrat ze zóny",
        "sk": "Odobrať zo zóny",
        "en": "Remove from zone"},
    "zone.err_name": {"cs": "Zadejte název zóny (písmena a číslice bez diakritiky).",
        "sk": "Zadajte názov zóny (písmená a číslice bez diakritiky).",
        "en": "Enter a zone name (plain letters and digits)."},
    "zone.err_dup": {"cs": "Zóna {name} už existuje.",
        "sk": "Zóna {name} už existuje.",
        "en": "Zone {name} already exists."},
    "zone.err_max": {"cs": "Rádio umí nejvýš {n} zón.",
        "sk": "Rádio podporuje najviac {n} zón.",
        "en": "The radio supports at most {n} zones."},
    "zone.err_fw": {"cs": "Kanály jsou zapsané, ale zóny rádio odmítlo. Zóny umí firmware Open-UV5R-Mini od verze 1.0.24.",
        "sk": "Kanály sú zapísané, ale zóny rádio odmietlo. Zóny podporuje firmvér Open-UV5R-Mini od verzie 1.0.24.",
        "en": "The channels were written, but the radio refused the zones. Zones need Open-UV5R-Mini firmware 1.0.24 or newer."},
    "zone.err_write": {"cs": "Kanály jsou zapsané, ale zóny se nezapsaly správně. Zkuste zápis zopakovat.",
        "sk": "Kanály sú zapísané, ale zóny sa nezapísali správne. Skúste zápis zopakovať.",
        "en": "The channels were written, but the zones were not written correctly. Please write again."},
    "ch.skip": {"cs": "Přeskočit při skenování", "sk": "Preskočiť pri skenovaní", "en": "Skip when scanning"},
    "app.unsaved": {"cs": "neuloženo", "sk": "neuložené", "en": "not saved"},
    "ch.skip_short": {"cs": "Přeskočit", "sk": "Preskočiť", "en": "Skip"},
    "ch.show_empty": {"cs": "Zobrazit prázdné paměti",
                      "sk": "Zobraziť prázdne pamäte",
                      "en": "Show empty memories"},
    "ch.new_title": {"cs": "Nový seznam ({n} pamětí)",
                     "sk": "Nový zoznam ({n} pamätí)",
                     "en": "New list ({n} memories)"},
    "ch.more": {"cs": "… a dalších {n} (zobrazeno prvních {shown})",
                "sk": "… a ďalších {n} (zobrazených prvých {shown})",
                "en": "… and {n} more (showing first {shown})"},
    "act.new_created": {"cs": "Nový prázdný seznam vytvořen ({file})",
                        "sk": "Nový prázdny zoznam vytvorený ({file})",
                        "en": "New empty list created ({file})"},
    "act.new_for_model": {
        "cs": "Nový prázdný obraz pro {model} ({n} pamětí)",
        "sk": "Nový prázdny obraz pre {model} ({n} pamätí)",
        "en": "New empty image for {model} ({n} memories)"},
    "act.new_model_unsupported": {
        "cs": "{model} nemá prázdný obraz (proměnná velikost) – vytvořen "
              "univerzální seznam. Pro tento model radši „Načíst z rádia\".",
        "sk": "{model} nemá prázdny obraz (premenná veľkosť) – vytvorený "
              "univerzálny zoznam. Pre tento model radšej „Načítať z rádia\".",
        "en": "{model} has no blank image (variable size) – created a generic "
              "list instead. For this model prefer “Read from radio”."},

    # ---- radia ----
    "radios.title": {"cs": "Rádio – připojení a modely",
                     "sk": "Rádio – pripojenie a modely",
                     "en": "Radio – connection and models"},
    "radios.models_heading": {"cs": "Podporované modely",
                              "sk": "Podporované modely",
                              "en": "Supported models"},
    "radios.loading": {"cs": "Načítám seznam modelů…",
                       "sk": "Načítavam zoznam modelov…",
                       "en": "Loading model list…"},
    "radios.search_hint": {"cs": "Hledat model…  (Baofeng UV-5R)",
                           "sk": "Hľadať model…  (Baofeng UV-5R)",
                           "en": "Search model…  (Baofeng UV-5R)"},
    "radios.recent": {"cs": "Naposledy použité:", "sk": "Naposledy použité:",
                      "en": "Recently used:"},
    "radios.brand_count": {"cs": "{n} značek – klikni pro modely:",
                           "sk": "{n} značiek – klikni pre modely:",
                           "en": "{n} brands – click for models:"},
    "radios.back": {"cs": "Zpět na značky", "sk": "Späť na značky",
                    "en": "Back to brands"},
    "radios.count": {"cs": "Celkem {n} modelů:", "sk": "Celkom {n} modelov:",
                     "en": "{n} models in total:"},
    "radios.blankable_hint": {
        "cs": "{label} – pro tento model lze vytvořit prázdný obraz (nastavení "
              "i paměti upravíš i bez čtení z rádia).",
        "sk": "{label} – pre tento model možno vytvoriť prázdny obraz (nastavenia "
              "aj pamäte upravíš aj bez čítania z rádia).",
        "en": "{label} – a blank image can be created for this model (edit "
              "settings and memories without reading from the radio)."},
    "radios.blankable_legend": {
        "cs": "✓ = lze začít bez rádia (prázdný obraz)",
        "sk": "✓ = možno začať bez rádia (prázdny obraz)",
        "en": "✓ = can start without the radio (blank image)"},
    # ---- připojení k rádiu ----
    "conn.heading": {"cs": "Připojené rádio", "sk": "Pripojené rádio",
                     "en": "Connected radio"},
    "conn.port": {"cs": "Port:", "sk": "Port:", "en": "Port:"},
    "conn.detect_ports": {"cs": "Obnovit porty", "sk": "Obnoviť porty",
                          "en": "Refresh ports"},
    "conn.no_ports": {"cs": "Žádný sériový port nenalezen",
                      "sk": "Žiadny sériový port nenájdený",
                      "en": "No serial port found"},
    "conn.auto": {"cs": "Automaticky identifikovat",
                  "sk": "Automaticky identifikovať",
                  "en": "Auto-identify"},
    "conn.auto_running": {"cs": "Hledám připojené rádio…",
                          "sk": "Hľadám pripojené rádio…",
                          "en": "Searching for connected radio…"},
    "conn.auto_none": {"cs": "Žádné rádio se nepodařilo identifikovat. "
                             "Zkontroluj kabel a zapnuté rádio, nebo vyber "
                             "model ručně níže.",
                       "sk": "Žiadne rádio sa nepodarilo identifikovať. "
                             "Skontroluj kábel a zapnuté rádio, alebo vyber "
                             "model ručne nižšie.",
                       "en": "No radio could be identified. Check the cable "
                             "and that the radio is on, or pick a model "
                             "manually below."},
    "conn.auto_found": {"cs": "Nalezeno: {label} na {dev}",
                        "sk": "Nájdené: {label} na {dev}",
                        "en": "Found: {label} on {dev}"},
    "conn.model": {"cs": "Model:", "sk": "Model:", "en": "Model:"},
    "conn.model_none": {"cs": "— není vybrán (klikni na model v seznamu "
                              "níže nebo použij automatickou identifikaci) —",
                        "sk": "— nie je vybraný (klikni na model v zozname "
                              "nižšie alebo použi automatickú identifikáciu) —",
                        "en": "— none selected (click a model below or use "
                              "auto-identify) —"},
    "conn.read": {"cs": "Načíst paměti z rádia",
                  "sk": "Načítať pamäte z rádia",
                  "en": "Read memories from radio"},
    "conn.ble_scan": {"cs": "Hledat přes Bluetooth (BLE)",
                      "sk": "Hľadať cez Bluetooth (BLE)",
                      "en": "Search over Bluetooth (BLE)"},
    "conn.ble_hint": {
        "cs": "Zapněte na rádiu Bluetooth a vyhledejte ho. Po výběru rádia "
              "můžete rovnou číst i zapisovat paměti.",
        "sk": "Zapnite na rádiu Bluetooth a vyhľadajte ho. Po výbere rádia "
              "môžete rovno čítať aj zapisovať pamäte.",
        "en": "Turn on Bluetooth on the radio and search for it. Once you pick "
              "the radio you can read and write memories right away."},
    "conn.ble_title": {"cs": "Bluetooth (BLE)", "sk": "Bluetooth (BLE)",
                       "en": "Bluetooth (BLE)"},
    "conn.ble_no_bleak": {
        "cs": "Pro BLE je potřeba knihovna „bleak“. Nainstalujte ji příkazem:\n\n"
              "    .venv/bin/pip install bleak\n\npoté KREEKET restartujte.",
        "sk": "Pre BLE je potrebná knižnica „bleak“. Nainštalujte ju:\n\n"
              "    .venv/bin/pip install bleak\n\npotom KREEKET reštartujte.",
        "en": "BLE needs the “bleak” library. Install it with:\n\n"
              "    .venv/bin/pip install bleak\n\nthen restart KREEKET."},
    "conn.ble_scanning": {"cs": "Hledám BLE zařízení (10 s)…",
                          "sk": "Hľadám BLE zariadenia (10 s)…",
                          "en": "Scanning for BLE devices (10 s)…"},
    "conn.ble_reading": {"cs": "Čtu BLE služby zařízení…",
                         "sk": "Čítam BLE služby zariadenia…",
                         "en": "Reading the device's BLE services…"},
    "conn.ble_dir": {"cs": "BLE", "sk": "BLE", "en": "BLE"},
    "conn.ble_none": {"cs": "Nenalezeno žádné BLE zařízení. Je na rádiu "
                            "zapnuté Bluetooth?",
                      "sk": "Nenašlo sa žiadne BLE zariadenie. Je na rádiu "
                            "zapnuté Bluetooth?",
                      "en": "No BLE devices found. Is Bluetooth on at the "
                            "radio?"},
    "conn.ble_found": {"cs": "Nalezeno {n} zařízení. Vyberte rádio (★ = "
                             "pravděpodobné):",
                       "sk": "Nájdených {n} zariadení. Vyberte rádio (★ = "
                             "pravdepodobné):",
                       "en": "Found {n} devices. Pick the radio (★ = likely):"},
    "conn.ble_done": {"cs": "BLE služby přečteny – jsou v okně i v logu.",
                      "sk": "BLE služby prečítané – sú v okne aj v logu.",
                      "en": "BLE services read – shown in the window and log."},
    "conn.ble_err": {"cs": "BLE chyba: {err}", "sk": "BLE chyba: {err}",
                     "en": "BLE error: {err}"},
    "conn.ble_gatt": {"cs": "BLE služby zařízení", "sk": "BLE služby zariadenia",
                      "en": "Device BLE services"},
    "conn.ble_gatt_hint": {
        "cs": "Výpis BLE služeb zařízení – slouží k diagnostice (UUID "
              "charakteristik „write“ a „notify“).",
        "sk": "Výpis BLE služieb zariadenia – slúži na diagnostiku (UUID "
              "charakteristík „write“ a „notify“).",
        "en": "The device's BLE services – for diagnostics (the “write” and "
              "“notify” characteristic UUIDs)."},
    "conn.ble_close": {"cs": "Zavřít", "sk": "Zavrieť", "en": "Close"},
    "conn.ble_rescan": {"cs": "Nové hledání", "sk": "Nové hľadanie",
                        "en": "New scan"},
    "conn.ble_noname": {"cs": "(bez názvu)", "sk": "(bez názvu)",
                        "en": "(no name)"},
    "ble.no_answer": {"cs": "Rádio na připojení neodpovědělo. Vypněte a znovu zapněte Bluetooth v rádiu (Open-UV5R-Mini: MENU → BLUETOOTH → BLUETOOTH) a do 2 minut to zkuste znovu. Rádio zvládne jen jedno spojení, odpojte proto i telefon.",
        "sk": "Rádio na pripojenie neodpovedalo. Vypnite a znova zapnite Bluetooth v rádiu (Open-UV5R-Mini: MENU → BLUETOOTH → BLUETOOTH) a do 2 minút to skúste znova. Rádio zvládne len jedno spojenie, odpojte preto aj telefón.",
        "en": "The radio did not answer the connection. Switch Bluetooth on the radio off and on again (Open-UV5R-Mini: MENU → BLUETOOTH → BLUETOOTH) and retry within 2 minutes. The radio handles one connection only, so disconnect your phone too."},
    "conn.ble_sysconn": {"cs": "připojeno k systému",
                           "sk": "pripojené k systému",
                           "en": "connected to the system"},
    "conn.ble_services": {"cs": "služby", "sk": "služby", "en": "services"},
    "conn.ble_gatt_btn": {"cs": "Zobrazit BLE služby (GATT)",
                          "sk": "Zobraziť BLE služby (GATT)",
                          "en": "Show BLE services (GATT)"},
    "conn.ble_copy_list": {"cs": "Kopírovat seznam",
                           "sk": "Kopírovať zoznam", "en": "Copy list"},
    "conn.ble_list_copied": {"cs": "Seznam zařízení zkopírován do schránky.",
                             "sk": "Zoznam zariadení skopírovaný do schránky.",
                             "en": "Device list copied to clipboard."},
    "conn.ble_read_btn": {"cs": "Načíst z rádia (BLE)",
                          "sk": "Načítať z rádia (BLE)",
                          "en": "Read from radio (BLE)"},
    "conn.ble_connect_btn": {"cs": "Připojit k rádiu",
                             "sk": "Pripojiť k rádiu",
                             "en": "Connect to radio"},
    "conn.ble_pick_hint": {
        "cs": "Vyber rádio a klikni Připojit – naváže a ověří spojení (nic se "
              "nestahuje). Čtení a zápis pak dělej na kartě Paměti tlačítky "
              "„Načíst z rádia\" / „Zapsat do rádia\", stejně jako přes kabel.",
        "sk": "Vyber rádio a klikni Pripojiť – naviaže a overí spojenie (nič sa "
              "nesťahuje). Čítanie a zápis potom rob na karte Pamäte tlačidlami "
              "„Načítať z rádia\" / „Zapísať do rádia\", rovnako ako cez kábel.",
        "en": "Pick a radio and click Connect — it establishes and verifies the "
              "link (nothing is downloaded). Then read and write from the "
              "Memories tab with “Read from radio” / “Write to radio”, just like "
              "over a cable."},
    "conn.ble_connecting": {"cs": "Připojuji k rádiu přes BLE…",
                            "sk": "Pripájam sa k rádiu cez BLE…",
                            "en": "Connecting to the radio over BLE…"},
    "conn.ble_connected": {
        "cs": "Připojeno, spojení ověřeno. Na kartě Paměti teď můžeš „Načíst z "
              "rádia\" nebo „Zapsat do rádia\" (přes BLE) – stejně jako u kabelu.",
        "sk": "Pripojené, spojenie overené. Na karte Pamäte teraz môžeš „Načítať "
              "z rádia\" alebo „Zapísať do rádia\" (cez BLE) – ako pri kábli.",
        "en": "Connected and link verified. From the Memories tab you can now "
              "“Read from radio” or “Write to radio” over BLE — just like a "
              "cable."},
    "conn.ble_reading_mem": {"cs": "Čtu paměti z rádia přes BLE…",
                             "sk": "Čítam pamäte z rádia cez BLE…",
                             "en": "Reading memories from radio over BLE…"},
    "conn.ble_writing": {"cs": "Zapisuji do rádia přes BLE…",
                         "sk": "Zapisujem do rádia cez BLE…",
                         "en": "Writing to radio over BLE…"},
    "conn.ble_no_driver": {"cs": "Ovladač UV-K10 Pro se nepodařilo načíst.",
                           "sk": "Ovládač UV-K10 Pro sa nepodarilo načítať.",
                           "en": "Could not load the UV-K10 Pro driver."},
    "conn.ble_need_model": {
        "cs": "Nejdřív vyber model rádia (sekce Rádio), který podporuje "
              "Bluetooth. Teprve pak lze hledat a připojit se přes BLE.",
        "sk": "Najprv vyber model rádia (sekcia Rádio), ktorý podporuje "
              "Bluetooth. Až potom možno hľadať a pripojiť sa cez BLE.",
        "en": "First pick a radio model (Radio section) that supports "
              "Bluetooth. Only then can you scan and connect over BLE."},
    "conn.read_running": {"cs": "Čtu z rádia… ({dev})",
                          "sk": "Čítam z rádia… ({dev})",
                          "en": "Reading from radio… ({dev})"},
    "conn.read_progress": {"cs": "Čtu z rádia… {cur}/{max} B",
                           "sk": "Čítam z rádia… {cur}/{max} B",
                           "en": "Reading from radio… {cur}/{max} B"},
    "conn.read_ok": {"cs": "Načteno {n} obsazených pamětí z {label}.",
                     "sk": "Načítaných {n} obsadených pamätí z {label}.",
                     "en": "Loaded {n} used memories from {label}."},
    "conn.read_empty": {"cs": "Rádio {label} je přečteno, ale nemá žádné "
                              "uložené kanály (prázdné paměti).",
                        "sk": "Rádio {label} je prečítané, ale nemá žiadne "
                              "uložené kanály (prázdne pamäte).",
                        "en": "Radio {label} was read but has no stored "
                              "channels (empty memories)."},
    "conn.read_err": {"cs": "Čtení selhalo: {err}",
                      "sk": "Čítanie zlyhalo: {err}",
                      "en": "Read failed: {err}"},
    "conn.need_model": {"cs": "Nejdřív vyber model rádia nebo použij "
                             "automatickou identifikaci.",
                       "sk": "Najprv vyber model rádia alebo použi "
                             "automatickú identifikáciu.",
                       "en": "First pick a radio model or use auto-identify."},
    # ---- čtení/zápis z rádia v sekci Paměti ----
    "common.yes": {"cs": "Ano", "sk": "Áno", "en": "Yes"},
    "common.no": {"cs": "Ne", "sk": "Nie", "en": "No"},
    "common.dont_warn": {"cs": "Příště neupozorňovat",
                         "sk": "Nabudúce neupozorňovať",
                         "en": "Don't warn again"},
    "rw.read": {"cs": "Načíst z rádia", "sk": "Načítať z rádia",
                "en": "Read from radio"},
    "rw.write": {"cs": "Zapsat do rádia", "sk": "Zapísať do rádia",
                 "en": "Write to radio"},
    "rw.read_title": {"cs": "Načíst z rádia", "sk": "Načítať z rádia",
                      "en": "Read from radio"},
    "rw.read_confirm": {"cs": "V seznamu máš {n} pamětí. Přepsat je tím, "
                              "co je uložené v rádiu?",
                        "sk": "V zozname máš {n} pamätí. Prepísať ich tým, "
                              "čo je uložené v rádiu?",
                        "en": "You have {n} memories in the list. Replace "
                              "them with what is stored in the radio?"},
    "rw.no_radio": {"cs": "Nenašlo se žádné připojené rádio. Připoj ho a "
                          "zkus to znovu (nebo vyber model v sekci Rádio).",
                    "sk": "Nenašlo sa žiadne pripojené rádio. Pripoj ho a "
                          "skús znova (alebo vyber model v sekcii Rádio).",
                    "en": "No connected radio found. Connect it and try "
                          "again (or pick a model in the Radio section)."},
    "rw.write_title": {"cs": "Zapsat do rádia", "sk": "Zapísať do rádia",
                       "en": "Write to radio"},
    "rw.write_confirm": {"cs": "Opravdu přepsat obsah rádia {n} paměťmi ze "
                               "seznamu? Co je teď v rádiu, bude přepsáno a "
                               "nelze to vrátit.",
                         "sk": "Naozaj prepísať obsah rádia {n} pamäťami zo "
                               "zoznamu? Čo je teraz v rádiu, bude prepísané "
                               "a nedá sa to vrátiť.",
                         "en": "Really overwrite the radio with {n} memories "
                               "from the list? What is in the radio now will "
                               "be overwritten and cannot be undone."},
    "rw.write_confirm_empty": {
        "cs": "Seznam nemá žádné paměti. Zapsat do rádia jen nastavení? "
              "Paměti v rádiu se tím vyprázdní a nelze to vrátit.",
        "sk": "Zoznam nemá žiadne pamäte. Zapísať do rádia len nastavenia? "
              "Pamäte v rádiu sa tým vyprázdnia a nedá sa to vrátiť.",
        "en": "The list has no memories. Write only the radio settings? "
              "The memories in the radio will be cleared and this cannot "
              "be undone."},
    "rw.write_yes": {"cs": "Ano, zapsat", "sk": "Áno, zapísať",
                     "en": "Yes, write"},
    "rw.write_empty": {"cs": "Seznam je prázdný – není co zapsat.",
                       "sk": "Zoznam je prázdny – nie je čo zapísať.",
                       "en": "The list is empty – nothing to write."},
    "rw.writing": {"cs": "Zapisuji do rádia… ({dev})",
                   "sk": "Zapisujem do rádia… ({dev})",
                   "en": "Writing to radio… ({dev})"},
    "rw.write_progress": {"cs": "Zapisuji do rádia… {cur}/{max} B",
                          "sk": "Zapisujem do rádia… {cur}/{max} B",
                          "en": "Writing to radio… {cur}/{max} B"},
    "rw.write_ok": {"cs": "Zapsáno {n} pamětí do rádia.",
                    "sk": "Zapísaných {n} pamätí do rádia.",
                    "en": "Wrote {n} memories to the radio."},
    "rw.write_err": {"cs": "Zápis selhal: {err}", "sk": "Zápis zlyhal: {err}",
                     "en": "Write failed: {err}"},
    "rw.write_readonly": {"cs": "Do tohoto rádia nelze zapisovat – má "
                                "nepodporovaný (alternativní) firmware, "
                                "CHIRP ho umí jen číst.",
                          "sk": "Do tohto rádia nemožno zapisovať – má "
                                "nepodporovaný (alternatívny) firmvér, "
                                "CHIRP ho vie len čítať.",
                          "en": "This radio cannot be written to – it has "
                                "unsupported (custom) firmware; CHIRP can "
                                "only read it."},
    "conn.picked": {"cs": "Vybráno: {label}. Paměti stáhneš v sekci Paměti "
                          "tlačítkem „Načíst z rádia“.",
                    "sk": "Vybrané: {label}. Pamäte stiahneš v sekcii Pamäte "
                          "tlačidlom „Načítať z rádia“.",
                    "en": "Selected: {label}. Download memories in the Memories "
                          "section with “Read from radio”."},
    "conn.need_port": {"cs": "Není vybrán žádný port.",
                       "sk": "Nie je vybraný žiadny port.",
                       "en": "No port selected."},
    "conn.test_btn": {"cs": "🔌 Vyzkoušet spojení",
                      "sk": "🔌 Vyskúšať spojenie",
                      "en": "🔌 Test connection"},
    "conn.test_hint": {
        "cs": "Jen ověří komunikaci na vybraném portu – nic nestahuje ani "
              "nezapisuje.",
        "sk": "Len overí komunikáciu na vybranom porte – nič nesťahuje ani "
              "nezapisuje.",
        "en": "Only checks communication on the selected port – reads nothing "
              "and writes nothing."},
    "conn.test_need_port": {"cs": "Nejdřív vyber port (nebo připoj rádio).",
                            "sk": "Najprv vyber port (alebo pripoj rádio).",
                            "en": "Select a port first (or connect the radio)."},
    "conn.test_running": {"cs": "Zkouším spojení na {port}…",
                          "sk": "Skúšam spojenie na {port}…",
                          "en": "Testing connection on {port}…"},
    "conn.test_ok": {"cs": "Spojení OK: {label}",
                     "sk": "Spojenie OK: {label}",
                     "en": "Connection OK: {label}"},
    "conn.test_ok_port": {
        "cs": "Port {port} je dostupný, ale {label} nemá rychlý test "
              "komunikace – spojení ověříš až „Načíst z rádia“.",
        "sk": "Port {port} je dostupný, ale {label} nemá rýchly test "
              "komunikácie – spojenie overíš až „Načítať z rádia“.",
        "en": "Port {port} is available, but {label} has no quick comms test "
              "– verify the link with “Read from radio”."},
    "conn.test_err": {"cs": "Spojení se nezdařilo: {err}",
                      "sk": "Spojenie sa nepodarilo: {err}",
                      "en": "Connection failed: {err}"},

    # ---- předvolby ----

    # ---- repeatery ----

    # ---- o programu ----
    "about.tagline": {
        "cs": "Moderní nástroj pro programování radiostanic.",
        "sk": "Moderný nástroj na programovanie rádiostaníc.",
        "en": "A modern radio programming tool."},
    "about.author": {"cs": "Autor", "sk": "Autor", "en": "Author"},
    "about.coauthor": {"cs": "Spoluautor", "sk": "Spoluautor",
                       "en": "Co-author"},
    "about.whatsnew": {"cs": "Novinky ve verzi {v}",
                       "sk": "Novinky vo verzii {v}",
                       "en": "What's new in {v}"},
    "about.fork": {
        "cs": "KREEKET je fork projektu CHIRP (https://chirpmyradio.com), "
              "autor Dan Smith (KK7DS) a přispěvatelé CHIRP.",
        "sk": "KREEKET je fork projektu CHIRP (https://chirpmyradio.com), "
              "autor Dan Smith (KK7DS) a prispievatelia CHIRP.",
        "en": "KREEKET is a fork of CHIRP (https://chirpmyradio.com) by "
              "Dan Smith (KK7DS) and CHIRP contributors."},
    "about.license": {
        "cs": "Licence: GNU GPL v3 – viz soubor COPYING.",
        "sk": "Licencia: GNU GPL v3 – pozri súbor COPYING.",
        "en": "License: GNU GPL v3 – see the COPYING file."},
    "about.log": {"cs": "Log / diagnostika",
                  "sk": "Log / diagnostika",
                  "en": "Log / diagnostics"},
    "about.log_hint": {
        "cs": "Záznam běhu a informace o systému pro řešení problémů "
              "(neobsahuje osobní údaje). Zkopírujte do schránky nebo uložte "
              "do souboru a pošlete.",
        "sk": "Záznam behu a informácie o systéme pre riešenie problémov "
              "(neobsahuje osobné údaje). Skopírujte alebo uložte do súboru "
              "a pošlite.",
        "en": "Run log and system info for troubleshooting (no personal data). "
              "Copy to clipboard or save to a file and send it."},
    "about.log_save": {"cs": "Uložit do souboru…",
                       "sk": "Uložiť do súboru…", "en": "Save to file…"},
    "about.log_show": {"cs": "Zobrazit", "sk": "Zobraziť", "en": "Show"},
    "about.log_hide": {"cs": "Skrýt", "sk": "Skryť", "en": "Hide"},
    "about.log_saved": {"cs": "Log uložen do {file}.",
                        "sk": "Log uložený do {file}.",
                        "en": "Log saved to {file}."},
    "about.log_save_err": {"cs": "Uložení logu selhalo: {err}",
                           "sk": "Uloženie logu zlyhalo: {err}",
                           "en": "Saving the log failed: {err}"},
    "about.log_copy": {"cs": "Kopírovat", "sk": "Kopírovať", "en": "Copy"},
    "about.log_refresh": {"cs": "Obnovit", "sk": "Obnoviť", "en": "Refresh"},
    "about.log_clear": {"cs": "Vymazat", "sk": "Vymazať", "en": "Clear"},
    "about.log_debug": {"cs": "Podrobný log (ladění komunikace)",
                        "sk": "Podrobný log (ladenie komunikácie)",
                        "en": "Verbose log (debug communication)"},
    "about.log_file": {"cs": "Zapisovat log do souboru",
                       "sk": "Zapisovať log do súboru",
                       "en": "Write log to file"},
    "about.log_file_hint": {
        "cs": "Log se ukládá do {path} s automatickou rotací podle velikosti "
              "(max ~4 MB), takže nikdy nepřeroste.",
        "sk": "Log sa ukladá do {path} s automatickou rotáciou podľa veľkosti "
              "(max ~4 MB), takže nikdy neprerastie.",
        "en": "The log is saved to {path} with automatic size-based rotation "
              "(max ~4 MB), so it never grows unbounded."},
    "about.log_copied": {"cs": "Log zkopírován do schránky ({n} řádků)",
                         "sk": "Log skopírovaný do schránky ({n} riadkov)",
                         "en": "Log copied to clipboard ({n} lines)"},
    "about.check_update": {"cs": "Zkontrolovat aktualizace",
                           "sk": "Skontrolovať aktualizácie",
                           "en": "Check for updates"},
    "about.beta_opt": {"cs": "Nabízet i beta verze (předběžné)",
                       "sk": "Ponúkať aj beta verzie (predbežné)",
                       "en": "Offer beta (pre-release) versions"},

    # ---- akce / hlášení ----
    "act.loaded": {"cs": "Načteno: {radio} – {n} kanálů ({file})",
                   "sk": "Načítané: {radio} – {n} kanálov ({file})",
                   "en": "Loaded: {radio} – {n} channels ({file})"},
    "act.need_image": {"cs": "Nejdřív otevřete obraz radia (.img).",
                       "sk": "Najprv otvorte obraz rádia (.img).",
                       "en": "Open a radio image (.img) first."},
    "act.file_not_found": {"cs": "Soubor nenalezen: {file}",
                           "sk": "Súbor sa nenašiel: {file}",
                           "en": "File not found: {file}"},
    "act.load_error": {"cs": "Chyba při načítání: {err}",
                       "sk": "Chyba pri načítaní: {err}",
                       "en": "Error while loading: {err}"},
    "act.write_error": {"cs": "Chyba při zápisu: {err}",
                        "sk": "Chyba pri zápise: {err}",
                        "en": "Error while writing: {err}"},
    "act.written": {
        "cs": "Zapsáno {n} kanálů ({what}) a uloženo. Záloha: {bak}",
        "sk": "Zapísaných {n} kanálov ({what}) a uložené. Záloha: {bak}",
        "en": "Wrote {n} channels ({what}) and saved. Backup: {bak}"},
    "act.skipped": {"cs": "  (přeskočeno {n})", "sk": "  (preskočených {n})",
                    "en": "  (skipped {n})"},

    # ---- aktualizace ----
    "upd.available": {"cs": "K dispozici je nová verze {v}.",
                      "sk": "K dispozícii je nová verzia {v}.",
                      "en": "A new version {v} is available."},
    "upd.available_beta": {"cs": "K dispozici je beta verze {v}.",
                           "sk": "K dispozícii je beta verzia {v}.",
                           "en": "A beta version {v} is available."},
    "upd.checking": {"cs": "Kontroluji aktualizace…",
                     "sk": "Kontrolujem aktualizácie…",
                     "en": "Checking for updates…"},
    "upd.latest": {"cs": "Máte nejnovější verzi.",
                   "sk": "Máte najnovšiu verziu.",
                   "en": "You have the latest version."},
    "upd.failed": {"cs": "Aktualizace selhala: {err}",
                   "sk": "Aktualizácia zlyhala: {err}",
                   "en": "Update failed: {err}"},
    # ---- knihovna bloků (GitHub) ----
    "blk.library": {"cs": "Knihovna bloků…",
        "sk": "Knižnica blokov…",
        "en": "Block library…"},
    "blk.from_file": {"cs": "Blok ze souboru…",
        "sk": "Blok zo súboru…",
        "en": "Block from file…"},
    "blk.title": {"cs": "Knihovna bloků",
        "sk": "Knižnica blokov",
        "en": "Block library"},
    "blk.search_ph": {"cs": "Hledat blok, kanál, kmitočet, místo… (např. PMR, 446, Split)",
        "sk": "Hľadať blok, kanál, frekvenciu, miesto… (napr. PMR, 446, Split)",
        "en": "Search blocks, channels, frequencies, places… (e.g. PMR, 446, Split)"},
    "blk.country_all": {"cs": "Všechny země",
        "sk": "Všetky krajiny",
        "en": "All countries"},
    "blk.cat_all": {"cs": "Všechny kategorie",
        "sk": "Všetky kategórie",
        "en": "All categories"},
    "blk.update": {"cs": "Aktualizovat bloky",
        "sk": "Aktualizovať bloky",
        "en": "Update blocks"},
    "blk.updating": {"cs": "Stahuji bloky z GitHubu…",
        "sk": "Sťahujem bloky z GitHubu…",
        "en": "Downloading blocks from GitHub…"},
    "blk.updated": {"cs": "Staženo bloků: {n}.",
        "sk": "Stiahnutých blokov: {n}.",
        "en": "Downloaded {n} blocks."},
    "blk.update_err": {"cs": "Bloky se nepodařilo stáhnout: {err}",
        "sk": "Bloky sa nepodarilo stiahnuť: {err}",
        "en": "Could not download blocks: {err}"},
    "blk.invalid_some": {"cs": "Neplatné bloky přeskočeny: {n}.",
        "sk": "Neplatné bloky preskočené: {n}.",
        "en": "Invalid blocks skipped: {n}."},
    "blk.status": {"cs": "Bloků: {n} · aktualizováno {date}",
        "sk": "Blokov: {n} · aktualizované {date}",
        "en": "{n} blocks · updated {date}"},
    "blk.status_none": {"cs": "Zatím nemáte žádné bloky.",
        "sk": "Zatiaľ nemáte žiadne bloky.",
        "en": "No blocks yet."},
    "blk.empty": {"cs": "Bloky nejsou součástí programu – stahují se z veřejného repozitáře na GitHubu.\nKlikněte na „Aktualizovat bloky“ (je potřeba internet).",
        "sk": "Bloky nie sú súčasťou programu – sťahujú sa z verejného repozitára na GitHube.\nKliknite na „Aktualizovať bloky“ (je potrebný internet).",
        "en": "Blocks are not bundled with the program – they are downloaded from a public repository on GitHub.\nClick “Update blocks” (internet connection required)."},
    "blk.none_found": {"cs": "Hledání neodpovídá žádný blok.",
        "sk": "Hľadaniu nezodpovedá žiadny blok.",
        "en": "No block matches your search."},
    "blk.pick": {"cs": "Vyberte blok vlevo.",
        "sk": "Vyberte blok vľavo.",
        "en": "Pick a block on the left."},
    "blk.add": {"cs": "Přidat do dočasného seznamu",
        "sk": "Pridať do dočasného zoznamu",
        "en": "Add to scratch list"},
    "blk.added": {"cs": "Přidáno {n} kanálů z bloku „{name}“.",
        "sk": "Pridaných {n} kanálov z bloku „{name}“.",
        "en": "Added {n} channels from block “{name}”."},
    "blk.howto": {"cs": "Jak vytvořit blok",
        "sk": "Ako vytvoriť blok",
        "en": "How to create a block"},
    "blk.close": {"cs": "Zavřít",
        "sk": "Zavrieť",
        "en": "Close"},
    "blk.n_channels": {"cs": "{n} kanálů",
        "sk": "{n} kanálov",
        "en": "{n} channels"},
    "blk.channels_lbl": {"cs": "Kanály",
        "sk": "Kanály",
        "en": "Channels"},
    "blk.with_pos": {"cs": "{n} se souřadnicemi",
        "sk": "{n} so súradnicami",
        "en": "{n} with coordinates"},
    "blk.countries": {"cs": "Země",
        "sk": "Krajiny",
        "en": "Countries"},
    "blk.all_countries": {"cs": "všechny země",
        "sk": "všetky krajiny",
        "en": "all countries"},
    "blk.category": {"cs": "Kategorie",
        "sk": "Kategória",
        "en": "Category"},
    "blk.author": {"cs": "Autor",
        "sk": "Autor",
        "en": "Author"},
    "blk.created": {"cs": "Vytvořeno",
        "sk": "Vytvorené",
        "en": "Created"},
    "blk.updated_on": {"cs": "Aktualizováno",
        "sk": "Aktualizované",
        "en": "Updated"},
    "blk.source": {"cs": "Zdroj",
        "sk": "Zdroj",
        "en": "Source"},
    "blk.local": {"cs": "ze souboru",
        "sk": "zo súboru",
        "en": "from file"},
    "blk.rx_only": {"cs": "jen RX",
        "sk": "len RX",
        "en": "RX only"},
    "blk.dir": {"cs": "↓ bloky z internetu",
        "sk": "↓ bloky z internetu",
        "en": "↓ blocks from internet"},
    "blk.file_title": {"cs": "Otevřít blok (JSON)",
        "sk": "Otvoriť blok (JSON)",
        "en": "Open block (JSON)"},
    "blk.file_err": {"cs": "Blok není platný:\n{err}",
        "sk": "Blok nie je platný:\n{err}",
        "en": "The block is not valid:\n{err}"},
    "blk.file_ok": {"cs": "Blok „{name}“ načten ze souboru – můžete ho vyzkoušet.",
        "sk": "Blok „{name}“ načítaný zo súboru – môžete ho vyskúšať.",
        "en": "Block “{name}” loaded from file – you can try it out."},
    "blk.online": {"cs": "Online blok",
        "sk": "Online blok",
        "en": "Online block"},
    "blk.online_info": {"cs": "Online blok – kanály se stáhnou aktuálně ze služby až při přidání do dočasného seznamu.",
        "sk": "Online blok – kanály sa stiahnu aktuálne zo služby až pri pridaní do dočasného zoznamu.",
        "en": "Online block – the channels are fetched live from the service when you add it to the scratch list."},
    "blk.online_unsupported": {"cs": "Tento online blok potřebuje novější verzi KREEKETu.",
        "sk": "Tento online blok potrebuje novšiu verziu KREEKETu.",
        "en": "This online block needs a newer version of KREEKET."},
    "blk.online_fetching": {"cs": "Stahuji „{name}“…",
        "sk": "Sťahujem „{name}“…",
        "en": "Downloading “{name}”…"},
    "blk.online_err": {"cs": "Blok „{name}“ se nepodařilo stáhnout: {err}",
        "sk": "Blok „{name}“ sa nepodarilo stiahnuť: {err}",
        "en": "Could not download “{name}”: {err}"},
    "blk.need_rb_token": {"cs": "Tento blok používá RepeaterBook – zadejte svůj token v Nastavení (Převaděče).",
        "sk": "Tento blok používa RepeaterBook – zadajte svoj token v Nastaveniach (Prevádzače).",
        "en": "This block uses RepeaterBook – enter your token in Settings (Repeaters)."},
    "blk.col.name": {"cs": "Název",
        "sk": "Názov",
        "en": "Name"},
    "blk.col.rx": {"cs": "RX [MHz]",
        "sk": "RX [MHz]",
        "en": "RX [MHz]"},
    "blk.col.tx": {"cs": "TX [MHz]",
        "sk": "TX [MHz]",
        "en": "TX [MHz]"},
    "blk.col.mode": {"cs": "Mód",
        "sk": "Mód",
        "en": "Mode"},
    "blk.col.tone": {"cs": "Tóny",
        "sk": "Tóny",
        "en": "Tones"},
    "blk.col.power": {"cs": "Výkon",
        "sk": "Výkon",
        "en": "Power"},
    "blk.col.place": {"cs": "Místo",
        "sk": "Miesto",
        "en": "Location"},
    "blk.col.note": {"cs": "Poznámka",
        "sk": "Poznámka",
        "en": "Note"},
    "blk.cat.amateur": {"cs": "Radioamatéři",
        "sk": "Rádioamatéri",
        "en": "Amateur radio"},
    "blk.cat.repeater": {"cs": "Převaděče",
        "sk": "Prevádzače",
        "en": "Repeaters"},
    "blk.cat.pmr": {"cs": "PMR",
        "sk": "PMR",
        "en": "PMR"},
    "blk.cat.cb": {"cs": "CB",
        "sk": "CB",
        "en": "CB"},
    "blk.cat.shared": {"cs": "Sdílené kanály",
        "sk": "Zdieľané kanály",
        "en": "Shared channels"},
    "blk.cat.marine": {"cs": "Námořní",
        "sk": "Námorné",
        "en": "Marine"},
    "blk.cat.aviation": {"cs": "Letectví",
        "sk": "Letectvo",
        "en": "Aviation"},
    "blk.cat.emergency": {"cs": "Záchranné složky",
        "sk": "Záchranné zložky",
        "en": "Emergency services"},
    "blk.cat.weather": {"cs": "Počasí",
        "sk": "Počasie",
        "en": "Weather"},
    "blk.cat.satellite": {"cs": "Satelity",
        "sk": "Satelity",
        "en": "Satellites"},
    "blk.cat.railway": {"cs": "Železnice",
        "sk": "Železnice",
        "en": "Railway"},
    "blk.cat.broadcast": {"cs": "Rozhlas",
        "sk": "Rozhlas",
        "en": "Broadcast"},
    "blk.cat.other": {"cs": "Ostatní",
        "sk": "Ostatné",
        "en": "Other"},
    # ---- filtr dočasného seznamu ----
    "temp.filter_hint": {"cs": "Hledat v názvu, frekvenci, poznámce (od 3 znaků)…",
        "sk": "Hľadať v názve, frekvencii, poznámke (od 3 znakov)…",
        "en": "Search name, frequency, comment (3+ characters)…"},
    "temp.count_filtered": {"cs": "Zobrazeno {shown} z {n}",
        "sk": "Zobrazené {shown} z {n}",
        "en": "Showing {shown} of {n}"},
    # ---- barevná témata ----
    "settings.theme_contrast": {"cs": "Vysoký kontrast",
        "sk": "Vysoký kontrast",
        "en": "High contrast"},
    # ---- aktualizace (GitHub, podepsané) ----
    "upd.title": {"cs": "Aktualizace KREEKET",
        "sk": "Aktualizácia KREEKET",
        "en": "KREEKET update"},
    "upd.versions": {"cs": "Nainstalováno {cur}  →  nová verze {new}",
        "sk": "Nainštalované {cur}  →  nová verzia {new}",
        "en": "Installed {cur}  →  new version {new}"},
    "upd.is_beta": {"cs": "Předběžná (beta) verze – může obsahovat chyby.",
        "sk": "Predbežná (beta) verzia – môže obsahovať chyby.",
        "en": "Pre-release (beta) – may contain bugs."},
    "upd.notes": {"cs": "Co je nového",
        "sk": "Čo je nové",
        "en": "What's new"},
    "upd.no_notes": {"cs": "Popis změn najdete na stránce vydání.",
        "sk": "Popis zmien nájdete na stránke vydania.",
        "en": "See the release page for the list of changes."},
    "upd.secure": {"cs": "Před instalací se balíček ověří podpisem vydavatele (Ed25519) a otiskem SHA-256 – podvržený nebo poškozený soubor se nenainstaluje.",
        "sk": "Pred inštaláciou sa balík overí podpisom vydavateľa (Ed25519) a odtlačkom SHA-256 – podvrhnutý alebo poškodený súbor sa nenainštaluje.",
        "en": "Before installing, the package is checked against the publisher's signature (Ed25519) and SHA-256 fingerprint – a forged or damaged file is never installed."},
    "upd.install": {"cs": "Aktualizovat a restartovat",
        "sk": "Aktualizovať a reštartovať",
        "en": "Update and restart"},
    "upd.later": {"cs": "Později",
        "sk": "Neskôr",
        "en": "Later"},
    "upd.page": {"cs": "Stránka vydání",
        "sk": "Stránka vydania",
        "en": "Release page"},
    "upd.progress": {"cs": "Stahuji {done} / {total} MB…",
        "sk": "Sťahujem {done} / {total} MB…",
        "en": "Downloading {done} / {total} MB…"},
    "upd.verifying": {"cs": "Ověřuji a rozbaluji…",
        "sk": "Overujem a rozbaľujem…",
        "en": "Verifying and unpacking…"},
    "upd.restarting": {"cs": "Hotovo – KREEKET se restartuje…",
        "sk": "Hotovo – KREEKET sa reštartuje…",
        "en": "Done – KREEKET is restarting…"},
    "upd.blk.source": {"cs": "KREEKET běží ze zdrojových kódů – aktualizujte příkazem „git pull“, nebo si stáhněte hotový balíček ze stránky vydání.",
        "sk": "KREEKET beží zo zdrojových kódov – aktualizujte príkazom „git pull“, alebo si stiahnite hotový balík zo stránky vydania.",
        "en": "KREEKET is running from source – update with “git pull”, or download a ready-made package from the release page."},
    "upd.blk.translocated": {"cs": "macOS spouští KREEKET z dočasného umístění. Přesuňte KREEKET.app do složky Aplikace, spusťte ho znovu a pak aktualizujte.",
        "sk": "macOS spúšťa KREEKET z dočasného umiestnenia. Presuňte KREEKET.app do priečinka Aplikácie, spustite ho znova a potom aktualizujte.",
        "en": "macOS is running KREEKET from a temporary location. Move KREEKET.app to the Applications folder, start it again and then update."},
    "upd.blk.readonly": {"cs": "Do složky s programem nemáte právo zapisovat – stáhněte novou verzi ručně ze stránky vydání.",
        "sk": "Do priečinka s programom nemáte právo zapisovať – stiahnite novú verziu ručne zo stránky vydania.",
        "en": "You can't write to the program folder – download the new version manually from the release page."},
    "upd.err.network": {"cs": "Nelze se spojit s GitHubem: {err}",
        "sk": "Nedá sa spojiť s GitHubom: {err}",
        "en": "Can't reach GitHub: {err}"},
    "upd.err.rate_limit": {"cs": "GitHub dočasně omezil počet dotazů – zkuste to za chvíli.",
        "sk": "GitHub dočasne obmedzil počet dopytov – skúste to o chvíľu.",
        "en": "GitHub is temporarily limiting requests – try again in a while."},
    "upd.err.bad_hash": {"cs": "Stažený soubor nesouhlasí s podepsaným otiskem – aktualizace byla zrušena.",
        "sk": "Stiahnutý súbor nesúhlasí s podpísaným odtlačkom – aktualizácia bola zrušená.",
        "en": "The downloaded file doesn't match the signed fingerprint – update cancelled."},
    "upd.err.bad_archive": {"cs": "Balíček aktualizace je poškozený nebo podezřelý – aktualizace byla zrušena.",
        "sk": "Balík aktualizácie je poškodený alebo podozrivý – aktualizácia bola zrušená.",
        "en": "The update package is damaged or suspicious – update cancelled."},
    "upd.err.bad_signature": {"cs": "Vydání nemá platný podpis – z bezpečnostních důvodů se nenainstaluje.",
        "sk": "Vydanie nemá platný podpis – z bezpečnostných dôvodov sa nenainštaluje.",
        "en": "The release has no valid signature – it won't be installed for security reasons."},
    "upd.err.cancelled": {"cs": "Stahování zrušeno.",
        "sk": "Sťahovanie zrušené.",
        "en": "Download cancelled."},
    "upd.rejected": {"cs": "Verze {v} na GitHubu nemá platný podpis – z bezpečnostních důvodů se nenabízí.",
        "sk": "Verzia {v} na GitHube nemá platný podpis – z bezpečnostných dôvodov sa neponúka.",
        "en": "Version {v} on GitHub has no valid signature – not offered for security reasons."},
    "upd.check_err": {"cs": "Kontrola aktualizací selhala: {err}",
        "sk": "Kontrola aktualizácií zlyhala: {err}",
        "en": "Update check failed: {err}"},
    "upd.unsaved": {"cs": "Máte neuložené změny v pamětech. Uložit je před aktualizací?",
        "sk": "Máte neuložené zmeny v pamätiach. Uložiť ich pred aktualizáciou?",
        "en": "You have unsaved changes in the memories. Save them before updating?"},
    "upd.done_from": {"cs": "KREEKET byl aktualizován z verze {old} na {new}.",
        "sk": "KREEKET bol aktualizovaný z verzie {old} na {new}.",
        "en": "KREEKET was updated from {old} to {new}."},
    "upd.failed_restart": {"cs": "Aktualizaci se nepodařilo dokončit – běží původní verze. Zkuste to znovu, nebo stáhněte balíček ručně.",
        "sk": "Aktualizáciu sa nepodarilo dokončiť – beží pôvodná verzia. Skúste to znova alebo stiahnite balík ručne.",
        "en": "The update could not be completed – the previous version is running. Try again or download the package manually."},
    "upd.about_new": {"cs": "Nová verze {v} je připravena.",
        "sk": "Nová verzia {v} je pripravená.",
        "en": "New version {v} is ready."},
    "upd.open": {"cs": "Aktualizovat…",
        "sk": "Aktualizovať…",
        "en": "Update…"},
}


# --- další jazyky z i18n_more (přimíchání do STRINGS) --------------------
# Základní trojice cs/sk/en je výše; další jazyky jsou v samostatném modulu,
# ať hlavní soubor nebobtná. Chybějící klíč spadne při překladu na angličtinu.
try:
    from chirp.okui import i18n_more as _more
    for _lang, _table in _more.TABLES.items():
        LANGS.setdefault(_lang, _more.LANG_NAMES.get(_lang, _lang))
        for _key, _val in _table.items():
            if _key in STRINGS:
                STRINGS[_key][_lang] = _val
except Exception:       # chybný překladový modul nesmí shodit aplikaci
    pass


_current = {"lang": DEFAULT_LANG, "pref": "auto"}


def detect_system_lang() -> str:
    """Odhadne jazyk podle systémového nastavení; nepodporovaný → en."""
    locs = []
    try:
        import locale
        locs.append(locale.getlocale()[0] or "")
    except Exception:
        pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        locs.append(os.environ.get(var) or "")
    for loc in locs:
        code = _lang_from_locale(loc)
        if code:
            return code
    return "en"


# jména locale na Windows (např. "Czech_Czechia") → kód jazyka
_LOCALE_NAMES = {
    "czech": "cs", "slovak": "sk", "english": "en", "german": "de",
    "polish": "pl", "french": "fr", "croatian": "hr", "serbian": "sr",
    "montenegrin": "me", "ukrainian": "uk", "italian": "it",
    "spanish": "es", "portuguese": "pt", "russian": "ru", "dutch": "nl",
    "swedish": "sv", "norwegian": "nb", "hindi": "hi",
}
# varianty kódů → kód, který máme
_LOCALE_ALIASES = {"cnr": "me", "no": "nb", "nn": "nb", "c": "", "posix": ""}


def _lang_from_locale(loc: str) -> str:
    loc = (loc or "").strip().lower()
    if not loc:
        return ""
    for name, code in _LOCALE_NAMES.items():
        if loc.startswith(name):
            return code if code in LANGS else ""
    base = loc.split(":")[0].replace("-", "_").split(".")[0].split("_")[0]
    base = _LOCALE_ALIASES.get(base, base)
    if base == "sr" and ("_me" in loc or "-me" in loc):
        base = "me"
    return base if base in LANGS else ""


def _config_path() -> str | None:
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file("kreeket_lang")
    except Exception:
        return None


def load_saved_lang() -> None:
    """Načte uloženou volbu. Bez souboru = automaticky podle systému."""
    code = "auto"
    path = _config_path()
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                code = f.read().strip()
        except Exception:
            code = "auto"
    if code in LANGS:
        _current["pref"] = code
        _current["lang"] = code
    else:
        _current["pref"] = "auto"
        _current["lang"] = detect_system_lang()


def get_lang() -> str:
    return _current["lang"]


def get_lang_pref() -> str:
    """Uložená volba: 'auto' nebo konkrétní kód jazyka."""
    return _current.get("pref", "auto")


def set_lang(code: str) -> None:
    if code == "auto":
        _current["pref"] = "auto"
        _current["lang"] = detect_system_lang()
    elif code in LANGS:
        _current["pref"] = code
        _current["lang"] = code
    else:
        return
    path = _config_path()
    if path:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(_current["pref"])
        except Exception:
            pass


def t(key: str, **kwargs) -> str:
    entry = STRINGS.get(key)
    if not entry:
        return key
    # pořadí: zvolený jazyk → angličtina → čeština → klíč
    text = (entry.get(_current["lang"]) or entry.get("en")
            or entry.get(DEFAULT_LANG) or key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
