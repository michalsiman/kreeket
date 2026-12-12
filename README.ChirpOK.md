# ChirpOK

**Moderní programovací nástroj pro radiostanice, zaměřený na radioamatéry
z České republiky (OK).**

ChirpOK je **fork projektu [CHIRP](https://chirpmyradio.com)** (autor Dan Smith
/ KK7DS a přispěvatelé CHIRP). Přebírá osvědčené jádro CHIRP – datový model
a více než 560 ovladačů radiostanic – a doplňuje ho o **moderní uživatelské
rozhraní** (Flet / Material 3) a funkce cílené na OK komunitu.

## Vztah k CHIRP

- Jádro `chirp/` (ovladače, datový model, bandplany, import/export) pochází
  z projektu CHIRP a je ponecháno pokud možno beze změn, aby se daly snadno
  přebírat aktualizace z upstreamu (git remote `upstream`).
- Nové části ChirpOK jsou v balíčku **`chirp/okui/`** (moderní GUI) a jsou
  jasně odděleny od původního wxPython GUI (`chirp/wxui/`), které zůstává
  zachováno.
- Seznam úprav oproti CHIRP je v souboru [`CHANGES.ChirpOK.md`](CHANGES.ChirpOK.md).

## Licence

ChirpOK je svobodný software pod licencí **GNU GPL v3** (viz [`COPYING`](COPYING)),
stejně jako CHIRP. Používáním, úpravou a šířením přijímáte podmínky této licence.
Zdrojové kódy všech úprav jsou veřejně dostupné.

CHIRP je ochranná známka svého projektu; název „ChirpOK" používáme pro odvozené
dílo a nejsme s projektem CHIRP oficiálně spojeni.

## Instalace (vývojová)

```bash
git clone <tento-repozitář> chirpok
cd chirpok
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[ok]'     # jádro CHIRP + Flet
chirpok                     # spuštění moderního GUI
```

Původní rozhraní CHIRP zůstává dostupné příkazy `chirp` (wxPython GUI, vyžaduje
`pip install -e '.[wx]'`) a `chirpc` (příkazová řádka).

## Cílové platformy

Desktop: **Linux, Windows, macOS** (jádro CHIRP i Flet jsou multiplatformní).
Mobil zatím neřešíme.

## Stav

Rané vývojové stádium. Hotovo / ve vývoji:

- Moderní shell GUI (horní lišta, navigace, světlý/tmavý režim).
- Otevření uloženého obrazu radia (`.img`) a zobrazení paměťových kanálů.
- Přehled podporovaných modelů radií.
- Předvolby: sdílené VKV/UKV kanály a PMR446 (PMR jen pro poslech).
- Stažení českých repeaterů (RepeaterBook).
- Automatická aktualizace (nabídne novou verzi).

Plánováno: editace kanálů, čtení/zápis do radia přes sériový port, OK band plan,
další OK zdroje, kompletní čeština.
