# Změny ChirpOK oproti CHIRP

ChirpOK je odvozené dílo projektu CHIRP (GPLv3). Tento soubor dokumentuje
úpravy oproti upstreamu, jak vyžaduje licence GPL (uvedení provedených změn).

## Přidáno

- **`chirp/okui/`** – nové moderní uživatelské rozhraní postavené na Fletu
  (Material 3). Nemění původní wxPython GUI (`chirp/wxui/`), které zůstává
  funkční.
  - `app.py` – hlavní okno a obrazovky (Kanály, Radia, Předvolby, Repeatery,
    O programu).
  - `backend.py` – tenká vrstva nad jádrem CHIRP (seznam radií, otevření
    obrazu, čtení a zápis kanálů).
  - `blockformat.py` – formát a validace „bloků" kanálů (JSON
    `kreeket-block`). Čistě standardní knihovna; kopie slouží jako validátor
    ve veřejném repozitáři bloků.
  - `blocks.py` – knihovna bloků: stažení repozitáře
    github.com/michalsiman/kreeket-blocks (ZIP) na vyžádání, lokální cache,
    hledání, převod na kanály a online bloky (zabudovaní poskytovatelé).
    Bloky nejsou součástí aplikace (dřívější `presets.py` byl odstraněn a jeho
    data převedena do repozitáře bloků).
  - `repeaters.py` – stažení seznamu převaděčů (prevadece.smoce.net,
    RepeaterBook) včetně souřadnic; používají ho online bloky.
  - `updater.py` – kontrola a nabídka automatické aktualizace.
  - `compat.py` – lehký shim, aby šly datové zdroje CHIRP (`chirp.sources`)
    použít bez wxPython.

## Upraveno

- `pyproject.toml` – přidán konzolový příkaz `chirpok` a volitelná skupina
  závislostí `ok` (Flet).

## Nezměněno

- Jádro `chirp/` (ovladače, datový model) je ponecháno beze změn kvůli snadnému
  přebírání aktualizací z upstreamu.
