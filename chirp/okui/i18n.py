# ChirpOK - vícejazyčnost (i18n)
# Copyright (C) 2026 OK1SIM
# Licence: GPLv3 (viz COPYING). Fork projektu CHIRP (KK7DS a přispěvatelé).

"""Jednoduchý překladový systém pro ChirpOK (čeština, slovenština, angličtina).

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
    "status.ready": {"cs": "Připraveno", "sk": "Pripravené", "en": "Ready"},

    # ---- navigace ----
    "nav.channels": {"cs": "Paměti", "sk": "Pamäte", "en": "Memories"},
    "nav.radios": {"cs": "Rádio", "sk": "Rádio", "en": "Radio"},
    "nav.presets": {"cs": "Předvolby", "sk": "Predvoľby", "en": "Presets"},
    "nav.repeaters": {"cs": "Repeatery", "sk": "Prevádzače",
                      "en": "Repeaters"},
    "nav.about": {"cs": "O programu", "sk": "O programe", "en": "About"},
    "nav.temp": {"cs": "Dočasný seznam", "sk": "Dočasný zoznam",
                 "en": "Scratch list"},
    "nav.settings": {"cs": "Nastavení", "sk": "Nastavenia",
                     "en": "Settings"},

    # ---- nastavení ----
    "settings.appearance": {"cs": "Vzhled", "sk": "Vzhľad",
                            "en": "Appearance"},
    "settings.theme": {"cs": "Režim", "sk": "Režim", "en": "Theme"},
    "settings.theme_light": {"cs": "Světlý", "sk": "Svetlý", "en": "Light"},
    "settings.theme_dark": {"cs": "Tmavý", "sk": "Tmavý", "en": "Dark"},
    "settings.language": {"cs": "Jazyk", "sk": "Jazyk", "en": "Language"},

    # ---- dočasný seznam ----
    "temp.title": {"cs": "Dočasný seznam kanálů", "sk": "Dočasný zoznam kanálov",
                   "en": "Scratch channel list"},
    "temp.intro": {
        "cs": "Připravte si seznam (načtěte, upravte, přeuspořádejte) a pak "
              "ho vložte do hlavního seznamu od zvolené pozice. Vkládat lze "
              "i pravým klikem na řádek v Kanálech.",
        "sk": "Pripravte si zoznam (načítajte, upravte, preusporiadajte) a "
              "potom ho vložte do hlavného zoznamu od zvolenej pozície.",
        "en": "Build a list (load, edit, reorder) and insert it into the main "
              "list at a chosen position. You can also insert via right-click "
              "on a row in Channels."},
    "temp.load_menu": {"cs": "Načíst blok", "sk": "Načítať blok",
                       "en": "Load block"},
    "temp.load_vhf": {"cs": "Amatérské VKV/UKV (simplex)",
                      "sk": "Amatérske VKV/UKV (simplex)",
                      "en": "Amateur VHF/UHF (simplex)"},
    "temp.load_pmr": {"cs": "PMR446 (16 kanálů, veřejnost)",
                      "sk": "PMR446 (16 kanálov, verejnosť)",
                      "en": "PMR446 (16 channels, public)"},
    "temp.load_cb": {"cs": "CB 27 MHz (40 kanálů, veřejnost)",
                     "sk": "CB 27 MHz (40 kanálov, verejnosť)",
                     "en": "CB 27 MHz (40 channels, public)"},
    "temp.load_rep": {"cs": "Repeatery ČR (online)",
                      "sk": "Prevádzače ČR (online)",
                      "en": "Repeaters CZ (online)"},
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
    "temp.pos_empty": {"cs": "(prázdná)", "sk": "(prázdna)", "en": "(empty)"},
    "temp.pos_invalid": {"cs": "Vyberte platnou pozici ze seznamu.",
                         "sk": "Vyberte platnú pozíciu zo zoznamu.",
                         "en": "Pick a valid position from the list."},
    "temp.insert_btn": {"cs": "Vložit", "sk": "Vložiť", "en": "Insert"},
    "temp.need_main": {
        "cs": "Nejdřív otevřete obraz nebo vytvořte nový seznam (Kanály).",
        "sk": "Najprv otvorte obraz alebo vytvorte nový zoznam (Kanály).",
        "en": "First open an image or create a new list (Channels)."},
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
    "ed.erase": {"cs": "Vyprázdnit", "sk": "Vyprázdniť", "en": "Clear"},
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
    "ch.col.num": {"cs": "#", "sk": "#", "en": "#"},
    "ch.col.name": {"cs": "Název", "sk": "Názov", "en": "Name"},
    "ch.col.rx": {"cs": "RX [MHz]", "sk": "RX [MHz]", "en": "RX [MHz]"},
    "ch.col.duptx": {"cs": "Dup/TX", "sk": "Dup/TX", "en": "Dup/TX"},
    "ch.col.offset": {"cs": "Offset", "sk": "Offset", "en": "Offset"},
    "ch.col.mode": {"cs": "Mód", "sk": "Mód", "en": "Mode"},
    "ch.col.tone": {"cs": "Tón", "sk": "Tón", "en": "Tone"},
    "ch.col.ctcss": {"cs": "CTCSS", "sk": "CTCSS", "en": "CTCSS"},
    "ch.col.note": {"cs": "Poznámka", "sk": "Poznámka", "en": "Comment"},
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
    "radios.brand_count": {"cs": "{n} značek – klikni pro modely:",
                           "sk": "{n} značiek – klikni pre modely:",
                           "en": "{n} brands – click for models:"},
    "radios.back": {"cs": "Zpět na značky", "sk": "Späť na značky",
                    "en": "Back to brands"},
    "radios.count": {"cs": "Celkem {n} modelů:", "sk": "Celkom {n} modelov:",
                     "en": "{n} models in total:"},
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
    "conn.picked": {"cs": "Vybráno: {label}. Klikni na „Načíst paměti "
                          "z rádia“.",
                    "sk": "Vybrané: {label}. Klikni na „Načítať pamäte "
                          "z rádia“.",
                    "en": "Selected: {label}. Click “Read memories from "
                          "radio”."},
    "conn.need_port": {"cs": "Není vybrán žádný port.",
                       "sk": "Nie je vybraný žiadny port.",
                       "en": "No port selected."},
    "conn.hint": {"cs": "Čtení je bezpečné (do rádia se nic nezapisuje). "
                        "Pro UV-K5/K1 funguje i s alternativním firmwarem.",
                  "sk": "Čítanie je bezpečné (do rádia sa nič nezapisuje). "
                        "Pre UV-K5/K1 funguje aj s alternatívnym firmvérom.",
                  "en": "Reading is safe (nothing is written to the radio). "
                        "For UV-K5/K1 it works with custom firmware too."},

    # ---- předvolby ----
    "presets.title": {"cs": "Předvolby – sdílené kanály",
                      "sk": "Predvoľby – zdieľané kanály",
                      "en": "Presets – shared channels"},
    "presets.intro": {
        "cs": "Sdílené VKV/UKV kanály a PMR446 k zapsání do radia.",
        "sk": "Zdieľané VKV/UKV kanály a PMR446 na zápis do rádia.",
        "en": "Shared VHF/UHF channels and PMR446 to write to the radio."},
    "presets.pmr_warn": {
        "cs": "PMR446 jsou jen pro poslech – na amatérské radiostanici se "
              "na nich nesmí vysílat (zapisují se s vypnutým vysíláním).",
        "sk": "PMR446 sú len na počúvanie – na amatérskej rádiostanici sa "
              "na nich nesmie vysielať (zapisujú sa s vypnutým vysielaním).",
        "en": "PMR446 are receive-only – transmitting on them with an amateur "
              "radio is not allowed (written with transmit disabled)."},
    "presets.apply": {
        "cs": "Přidat do načteného radia a uložit",
        "sk": "Pridať do načítaného rádia a uložiť",
        "en": "Add to loaded radio and save"},
    "presets.need_image": {
        "cs": "Nejdřív otevřete obraz radia (.img), pak půjde předvolby "
              "zapsat.",
        "sk": "Najprv otvorte obraz rádia (.img), potom pôjde predvoľby "
              "zapísať.",
        "en": "Open a radio image (.img) first, then presets can be written."},
    "presets.group.vhf": {
        "cs": "Sdílené VKV/UKV", "sk": "Zdieľané VKV/UKV",
        "en": "Shared VHF/UHF"},
    "presets.group.pmr": {
        "cs": "PMR446 (jen poslech)", "sk": "PMR446 (len počúvanie)",
        "en": "PMR446 (receive only)"},
    "presets.col.name": {"cs": "Název", "sk": "Názov", "en": "Name"},
    "presets.col.freq": {"cs": "Frekvence [MHz]", "sk": "Frekvencia [MHz]",
                         "en": "Frequency [MHz]"},
    "presets.col.mode": {"cs": "Mód", "sk": "Mód", "en": "Mode"},
    "presets.col.note": {"cs": "Poznámka", "sk": "Poznámka", "en": "Note"},
    "presets.rx_only": {"cs": "jen příjem", "sk": "len príjem",
                        "en": "RX only"},

    # ---- repeatery ----
    "rep.title": {"cs": "České repeatery", "sk": "České prevádzače",
                  "en": "Czech repeaters"},
    "rep.intro": {
        "cs": "Stáhne aktuální seznam českých repeaterů z RepeaterBooku "
              "(přes zdroj CHIRP). Data se ukládají do mezipaměti.",
        "sk": "Stiahne aktuálny zoznam českých prevádzačov z RepeaterBooku "
              "(cez zdroj CHIRP). Dáta sa ukladajú do vyrovnávacej pamäte.",
        "en": "Downloads the current list of Czech repeaters from RepeaterBook "
              "(via the CHIRP source). Data is cached."},
    "rep.download": {
        "cs": "Stáhnout české repeatery (RepeaterBook)",
        "sk": "Stiahnuť české prevádzače (RepeaterBook)",
        "en": "Download Czech repeaters (RepeaterBook)"},
    "rep.found": {"cs": "Nalezeno {n} repeaterů:",
                  "sk": "Nájdených {n} prevádzačov:",
                  "en": "Found {n} repeaters:"},
    "rep.add": {
        "cs": "Přidat repeatery do načteného radia a uložit",
        "sk": "Pridať prevádzače do načítaného rádia a uložiť",
        "en": "Add repeaters to loaded radio and save"},
    "rep.downloading": {"cs": "Stahuji české repeatery…",
                        "sk": "Sťahujem české prevádzače…",
                        "en": "Downloading Czech repeaters…"},
    "rep.downloaded": {"cs": "Staženo {n} repeaterů.",
                       "sk": "Stiahnutých {n} prevádzačov.",
                       "en": "Downloaded {n} repeaters."},
    "rep.failed": {"cs": "Repeatery se nepodařilo stáhnout: {err}",
                   "sk": "Prevádzače sa nepodarilo stiahnuť: {err}",
                   "en": "Failed to download repeaters: {err}"},

    # ---- o programu ----
    "about.tagline": {
        "cs": "Moderní nástroj pro programování radiostanic.",
        "sk": "Moderný nástroj na programovanie rádiostaníc.",
        "en": "A modern radio programming tool."},
    "about.author": {"cs": "Autor", "sk": "Autor", "en": "Author"},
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
    "what.presets": {"cs": "předvolby", "sk": "predvoľby", "en": "presets"},
    "what.repeaters": {"cs": "repeatery", "sk": "prevádzače",
                       "en": "repeaters"},

    # ---- aktualizace ----
    "upd.available": {"cs": "K dispozici je nová verze {v}.",
                      "sk": "K dispozícii je nová verzia {v}.",
                      "en": "A new version {v} is available."},
    "upd.available_beta": {"cs": "K dispozici je beta verze {v}.",
                           "sk": "K dispozícii je beta verzia {v}.",
                           "en": "A beta version {v} is available."},
    "upd.now": {"cs": "Aktualizovat teď", "sk": "Aktualizovať teraz",
                "en": "Update now"},
    "upd.checking": {"cs": "Kontroluji aktualizace…",
                     "sk": "Kontrolujem aktualizácie…",
                     "en": "Checking for updates…"},
    "upd.latest": {"cs": "Máte nejnovější verzi.",
                   "sk": "Máte najnovšiu verziu.",
                   "en": "You have the latest version."},
    "upd.downloading": {"cs": "Stahuji aktualizaci {v}…",
                        "sk": "Sťahujem aktualizáciu {v}…",
                        "en": "Downloading update {v}…"},
    "upd.downloaded": {
        "cs": "Aktualizace stažena: {path}. Zavřete KREEKET a soubor "
              "spusťte/nainstalujte.",
        "sk": "Aktualizácia stiahnutá: {path}. Zatvorte KREEKET a súbor "
              "spustite/nainštalujte.",
        "en": "Update downloaded: {path}. Close KREEKET and run/install it."},
    "upd.failed": {"cs": "Aktualizace selhala: {err}",
                   "sk": "Aktualizácia zlyhala: {err}",
                   "en": "Update failed: {err}"},
}


_current = {"lang": DEFAULT_LANG}


def _config_path() -> str | None:
    try:
        from chirp import platform as chirp_platform
        return chirp_platform.get_platform().config_file("chirpok_lang")
    except Exception:
        return None


def load_saved_lang() -> None:
    path = _config_path()
    if path and os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                code = f.read().strip()
            if code in LANGS:
                _current["lang"] = code
        except Exception:
            pass


def get_lang() -> str:
    return _current["lang"]


def set_lang(code: str) -> None:
    if code not in LANGS:
        return
    _current["lang"] = code
    path = _config_path()
    if path:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(code)
        except Exception:
            pass


def t(key: str, **kwargs) -> str:
    entry = STRINGS.get(key)
    if not entry:
        return key
    text = entry.get(_current["lang"]) or entry.get(DEFAULT_LANG) or key
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
