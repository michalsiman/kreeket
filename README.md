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

## Screenshot

<div align="center">
<img src="docs/screenshot.png" alt="KREEKET main window" width="820">
</div>

<!-- Drop an English-language screenshot at docs/screenshot.png. -->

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
- **Presets** — ready-made channel blocks (amateur VHF/UHF, PMR446, CB, marine
  VHF, repeaters) you can insert at any position.
- **Scratch list** — build and reorder a set of channels, then drop them into
  the memory list wherever you want.
- **Themes** — light, dark, plus Nord, Dracula, Gruvbox and Solarized Light.
- **10 languages** — Czech, Slovak, English, German, Polish, French, Croatian,
  Serbian, Montenegrin and Ukrainian.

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
