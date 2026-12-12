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
  - `presets.py` – sdílené VKV/UKV kanály a kanály PMR446. PMR446 jsou
    označeny jako „jen pro poslech" (na amatérské radiostanici se na nich
    nesmí vysílat).
  - `repeaters.py` – stažení seznamu českých repeaterů (využívá zabudovaný
    zdroj CHIRP `chirp.sources.repeaterbook`).
  - `updater.py` – kontrola a nabídka automatické aktualizace.
  - `compat.py` – lehký shim, aby šly datové zdroje CHIRP (`chirp.sources`)
    použít bez wxPython.

## Upraveno

- `pyproject.toml` – přidán konzolový příkaz `chirpok` a volitelná skupina
  závislostí `ok` (Flet).

## Nezměněno

- Jádro `chirp/` (ovladače, datový model) je ponecháno beze změn kvůli snadnému
  přebírání aktualizací z upstreamu.
