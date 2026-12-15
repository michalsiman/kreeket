<div align="center">

<img src="chirp/okui/assets/icon_256.png" alt="KREEKET" width="128" height="128">

# KREEKET

**A modern desktop tool for programming handheld radios.**

A native Qt (PySide6) GUI fork of [CHIRP](https://chirpmyradio.com), with
Bluetooth&nbsp;LE support for the Quansheng UV-K10 Pro and a clean,
multi-language interface.

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](COPYING)
![Status](https://img.shields.io/badge/status-early%20development-orange)
![Python](https://img.shields.io/badge/python-%E2%89%A5%203.10-blue)

</div>

> ⚠️ **Very early development version.** KREEKET is a work in progress and
> changes fast. Expect rough edges and keep a backup of your radio. Writing to
> a radio can overwrite its contents — use at your own risk.

---

## Screenshots

<div align="center">
<img src="docs/screenshots/memories-dark.png" alt="Memory list (dark theme)" width="820">
<br><sub>Memory list – inline editing, sortable and movable columns</sub>
</div>

<table>
<tr>
<td width="50%"><img src="docs/screenshots/block-library.png" alt="Block library"><br><sub><b>Block library</b> – channel blocks downloaded from GitHub, with search, country and category filters and a preview (here an airport with coordinates)</sub></td>
<td width="50%"><img src="docs/screenshots/block-library-search.png" alt="Searching blocks"><br><sub><b>Search</b> across block names, channels, frequencies and places</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/scratch-list.png" alt="Scratch list"><br><sub><b>Scratch list</b> – combine blocks, reorder, then insert at any memory position</sub></td>
<td><img src="docs/screenshots/radio-settings.png" alt="Radio settings"><br><sub><b>Radio settings</b> generated from the driver</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/settings-radios.png" alt="Connection and models"><br><sub><b>Connection</b> (cable test, Bluetooth LE) and <b>model list</b> – ✓ marks radios you can start without reading them first</sub></td>
<td><img src="docs/screenshots/memories-light.png" alt="Light theme"><br><sub><b>Light theme</b> (one of 10 colour themes)</sub></td>
</tr>
</table>

## What is KREEKET?

KREEKET keeps CHIRP's proven core — its data model and 580+ radio drivers —
and adds a modern, native desktop interface built with Qt (PySide6). The new
code lives in the `chirp/okui/` package and is kept separate from the original
wxPython GUI, so updates from CHIRP upstream stay easy to merge.

### Highlights

- **Native Qt interface** — fast memory table, inline editing, and a per-radio
  settings screen generated from the driver.
- **Bluetooth LE** — read and write the **Quansheng UV-K10 Pro** wirelessly
  (no cable), with real-time progress.
- **580+ radios over USB cable** — every model CHIRP supports, Quansheng
  included (UV-K5 and its community firmwares, UV-K5 egzumer, UV-K10 Pro, and
  more).
- **Per-channel "extra" options** — radio-specific fields (APRS, scan lists,
  scrambler, signaling…) both in the edit dialog and as optional table columns.
- **Channel blocks from GitHub** — ready-made blocks (PMR446, CB, amateur
  simplex grids, marine VHF, airports, national shared channels, repeaters…)
  live in the public [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks)
  repository, one JSON file each. Download them on demand, search them, filter
  by country and insert them at any position. Anyone can contribute a block.
- **Model-aware new images** — pick a radio model and start from a blank image
  of that exact model (memories and settings) without reading the radio first.
- **Scratch list** — build and reorder a set of channels, filter them as you
  type (name, RX/TX frequency, comment), then drop them into the memory list
  wherever you want.
- **Themes** — light, dark, Solarized Light, Rosé, Ocean, Nord, Dracula,
  Gruvbox, Forest and a high-contrast theme for bright sunlight.
- **Safe scrolling** — the mouse wheel never changes drop-down lists or number
  fields, so settings can't be altered by accident while scrolling.
- **Image files compatible with CHIRP** — the radio core is upstream CHIRP,
  kept in sync; `.img` files open in both directions.
- **10 languages** — Czech, Slovak, English, German, Polish, French, Croatian,
  Serbian, Montenegrin and Ukrainian.

## Channel blocks

KREEKET ships **without** built-in channel lists. Open **Scratch list → Load
block → Block library…** and click **Update blocks**: the app downloads the
public [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks)
repository once (a single ZIP), validates every block and keeps a local copy –
so it then works offline. **Block from file…** loads a block you are writing,
so you can try it before publishing.

A block is one JSON file with a header (name, description and translations,
countries – `all`, ISO codes like `CZ, SK`, or the groups `EU` / `CEPT` –,
category, **author with contact**, **created / updated dates**, source) and a
list of channels: RX/TX frequency, mode (FM, NFM, AM, USB…), bandwidth, power,
CTCSS/DCS tones, note, and **coordinates or Maidenhead locator** for fixed
stations such as repeaters and airports (ready for a future “find nearby”
feature).

**Online blocks** don't list channels; they name a provider built into KREEKET
(Czech repeaters from prevadece.smoce.net, RepeaterBook) and fetch the
channels live. Blocks never contain code – only data.

The full format, a template and the contribution guide are in the
[kreeket-blocks README](https://github.com/michalsiman/kreeket-blocks#readme).

## Download (ready-to-run)

Prebuilt bundles are attached to each
[**Release**](https://github.com/michalsiman/kreeket/releases) — no Python
needed:

- **Windows** — download `kreeket-windows-x86_64.zip`, unzip it anywhere, run
  `kreeket.exe`.
- **Linux** — download `kreeket-linux-x86_64.tar.gz`, extract it
  (`tar -xzf kreeket-linux-x86_64.tar.gz`), run `./kreeket/kreeket`. For USB
  cable access add yourself to the `dialout` group (see below).

> These are early development builds — unsigned, so Windows SmartScreen or your
> antivirus may warn on first run.

## Install from source

KREEKET needs **Python 3.10 or newer**.

### Linux

```bash
git clone https://github.com/michalsiman/kreeket.git
cd kreeket
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[ok,ble]'     # Qt GUI + Bluetooth LE
chirpok                         # start KREEKET
```

For serial (USB cable) access your user usually has to be in the `dialout`
group:

```bash
sudo usermod -aG dialout "$USER"   # then log out and back in
```

### Windows

1. Install **Python 3.10+** from [python.org](https://www.python.org/downloads/)
   (tick *"Add Python to PATH"* during setup).
2. Open *PowerShell* and run:

   ```powershell
   git clone https://github.com/michalsiman/kreeket.git
   cd kreeket
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[ok,ble]"
   chirpok
   ```


## Supported radios

Everything CHIRP drives over a USB programming cable, which includes the whole
Quansheng line. **Bluetooth LE** is currently specific to the **Quansheng
UV-K10 Pro**; all other radios connect with a cable.

## Relation to CHIRP & license

KREEKET is a fork of [CHIRP](https://chirpmyradio.com) by Dan Smith (KK7DS) and
the CHIRP contributors. The CHIRP core under `chirp/` is kept as close to
upstream as possible; KREEKET's additions are in `chirp/okui/`.

KREEKET is free software under the **GNU GPL v3** — see [`COPYING`](COPYING).
CHIRP is a trademark of its project; "KREEKET" is used for this derivative work,
which is not officially affiliated with the CHIRP project.

The upstream CHIRP README is preserved as [`README.CHIRP.md`](README.CHIRP.md).

---

<div align="center">
<sub>Built on CHIRP · Made for the radio community · 73!</sub>
</div>
