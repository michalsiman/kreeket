<div align="center">

<img src="chirp/okui/assets/icon_256.png" alt="KREEKET" width="128" height="128">

# KREEKET

**A modern tool for programming handheld radios — on the desktop, in the
browser and on Android.**

A native Qt (PySide6) GUI fork of [CHIRP](https://chirpmyradio.com) — 600+
radios, Bluetooth&nbsp;LE for the Quansheng UV-K10 Pro and Baofeng UV-5R Mini, community channel
blocks from GitHub and an interface in **18 languages**.

**English** · [Čeština](README.cs.md)

<p>
<a href="https://github.com/michalsiman/kreeket/releases"><img alt="Release" src="https://img.shields.io/github/v/release/michalsiman/kreeket?include_prereleases&filter=v*&label=release&color=2ea44f"></a>
<a href="https://github.com/michalsiman/kreeket/actions/workflows/build.yml"><img alt="Build" src="https://img.shields.io/github/actions/workflow/status/michalsiman/kreeket/build.yml?branch=main&label=build"></a>
<a href="COPYING"><img alt="License GPLv3" src="https://img.shields.io/badge/license-GPLv3-blue"></a>
<a href="SECURITY.md"><img alt="Signed updates" src="https://img.shields.io/badge/updates-signed%20Ed25519-6E40C9?logo=letsencrypt&logoColor=white"></a>
<a href="https://michalsiman.github.io/kreeket/"><img alt="Web" src="https://img.shields.io/badge/web-try%20in%20browser-2FD4BF?logo=webassembly&logoColor=white"></a>
<br>
<a href="https://www.python.org"><img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white"></a>
<a href="https://doc.qt.io/qtforpython-6/"><img alt="Qt 6 / PySide6" src="https://img.shields.io/badge/Qt%206-PySide6-41CD52?logo=qt&logoColor=white"></a>
<a href="https://chirpmyradio.com"><img alt="CHIRP core" src="https://img.shields.io/badge/core-CHIRP-E8762D"></a>
<img alt="Bluetooth LE" src="https://img.shields.io/badge/Bluetooth-LE-0082FC?logo=bluetooth&logoColor=white">
<br>
<img alt="Linux" src="https://img.shields.io/badge/Linux-FCC624?logo=linux&logoColor=black">
<img alt="Raspberry Pi" src="https://img.shields.io/badge/Raspberry%20Pi-3%20%7C%204%20%7C%205-A22846?logo=raspberrypi&logoColor=white">
<img alt="Windows" src="https://img.shields.io/badge/Windows-0078D6?logo=data:image/svg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0id2hpdGUiIGQ9Ik0wIDBoMTEuNHYxMS40SDB6TTEyLjYgMEgyNHYxMS40SDEyLjZ6TTAgMTIuNmgxMS40VjI0SDB6TTEyLjYgMTIuNkgyNFYyNEgxMi42eiIvPjwvc3ZnPg%3D%3D">
<img alt="macOS" src="https://img.shields.io/badge/macOS-6E6E73?logo=apple&logoColor=white">
<a href="https://github.com/michalsiman/kreeket/releases?q=android&amp;expanded=true"><img alt="Android" src="https://img.shields.io/badge/Android-APK-3DDC84?logo=android&logoColor=white"></a>
<img alt="Radios" src="https://img.shields.io/badge/radios-600%2B-orange">
<img alt="Languages" src="https://img.shields.io/badge/languages-18-brightgreen">
</p>

</div>

## Three ways to use KREEKET

| | What it is | Get it |
|---|---|---|
| 🖥️ **Desktop app** | The full program for Windows, Linux, Raspberry Pi and macOS. USB cable and Bluetooth&nbsp;LE, online repeater blocks, signed automatic updates. | [Download](#download-ready-to-run) |
| 🌐 **Web app** | Runs in the browser, nothing to install. Cable (Web Serial) and Bluetooth&nbsp;LE in Chrome and Edge; adapts to a phone screen. | [Open in browser](https://michalsiman.github.io/kreeket/) · [more](#try-it-in-your-browser-experimental) |
| 📱 **Android app** | The same interface as a phone app, with its own USB (OTG cable) and Bluetooth&nbsp;LE connection to the radio, Czech repeaters online and built-in updates. | [Download APK](https://github.com/michalsiman/kreeket/releases?q=android&expanded=true) · [more](#android-app-experimental) |

All three use the same CHIRP drivers, open and save the same `.img` and
`.csv` files, share the channel blocks from
[kreeket-blocks](https://github.com/michalsiman/kreeket-blocks) and speak the
same 18 languages. They also look the same and share one version number; a
release may come out for the desktop only or for Android only.

> ⚠️ **Very early development version.** KREEKET is a work in progress and
> changes fast. Expect rough edges and keep a backup of your radio. Writing to
> a radio can overwrite its contents — use at your own risk.

<div align="center">
<img src="docs/screenshots/en/memories.png" alt="Memory list" width="860">
<br><sub>The memory list — groups by zone above the table, the edit panel on the right, and an orange bar at every changed channel</sub>
</div>

<div align="center">
<img src="docs/screenshots/en/phone.png" alt="KREEKET on Android" width="860">
<br><sub>The same on a phone: memory list, channel editing, block library and reading over Bluetooth</sub>
</div>

---

## Highlights

- 🌍 **18 languages** — Czech, Slovak, English, German, Polish, French,
  Croatian, Serbian, Montenegrin, Ukrainian, Italian, Spanish, Brazilian
  Portuguese, Russian, Dutch, Swedish, Norwegian and Hindi. The app starts in
  your system language and can be switched any time in *Settings*.
- 🧩 **Channel blocks anyone can create** — PMR446, CB, amateur simplex grids,
  marine VHF, airports, shared channels, repeaters… one JSON file per block in
  the public [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks)
  repository. Download on demand, search, filter by country.
- ↩️ **Undo and redo** — channel edits, zones and radio settings can be taken
  back step by step (Ctrl+Z / Ctrl+Y). The scratch list has no undo yet.
- 🔍 **List of changes** — changed channels are marked, and you see exactly what
  changed before anything is written to the radio.
- 📝 **Edit panel** — click a channel and edit it next to the table; with several
  channels selected, a change applies to all of them.
- 🗂️ **Groups and zones** — tabs with channel counts by zone or scan list. Zones
  can be edited for the UV-5R Mini with the Open-UV5R-Mini firmware.
- 🎚️ **Radios with split memory** — left and right side, VHF and UHF or zones
  (Yaesu FT-8800, BTECH UV-50X3, Kenwood TK…) are tabs above the table.
- 📋 **Scratch list** — a workbench for channels: combine several blocks and
  files, filter, reorder, then drop them into the memories at any position.
- 📻 **600+ radios over a USB cable** — every model CHIRP supports, the whole
  Quansheng line included.
- 📶 **Bluetooth LE** — read and write the **Quansheng UV-K10 Pro** and the
  **Baofeng UV-5R Mini** without a cable, both **tested on real radios**.
  Available in the desktop app, the web version (Chrome/Edge) and the Android app.
- 🆕 **Start without the radio** — pick a model and get a blank image with that
  exact radio's memories and settings (✓ marks models that support it).
- ⚙️ **Radio settings** generated from the driver, plus per-channel extras
  (APRS, scan lists, scrambler, signalling…).
- 🎨 **10 colour themes** — including a high-contrast one for bright sunlight.
- 🔄 **Secure one-click updates** — new versions (and optional betas) come
  from GitHub Releases; every release is signed and verified before it is
  installed.
- 💻 **Linux, Windows, macOS and Raspberry Pi** — ready-to-run packages, no Python needed.
- 🔁 **Compatible with CHIRP** — the radio core *is* CHIRP, kept in sync with
  upstream; `.img` files open in both directions.
- 🛡️ **No accidental changes** — the mouse wheel never changes drop-down lists
  or number fields while you scroll.

## How it works

```mermaid
flowchart LR
    L["🧩 Block library<br/>(GitHub)"] --> S["📋 Scratch list"]
    F["📄 Block from file<br/>.img / .csv / .txt import"] --> S
    S -->|insert at position| M["💾 Memories<br/>(radio image)"]
    R[("📻 Radio")] -->|read| M
    M -->|write| R
    M <-->|open / save| I[".img file<br/>(CHIRP compatible)"]
```

1. **Choose your radio** — in *Settings* pick the model and the serial port
   (or Bluetooth LE for the UV-K10 Pro / UV-5R Mini). *Test connection* checks the link
   without reading anything.
2. **Get the memories** — *Read from radio*, open a saved `.img`, or create a
   *New empty list* for the selected model.
3. **Collect channels in the Scratch list** — load blocks from the library,
   a block from a file, or import a CHIRP image/CSV or a plain list of
   frequencies.
4. **Insert them** — choose a memory position and click *Insert* (or
   right-click a row in *Memories*). Check the result, fine-tune it in the
   table or in the edit panel, and adjust the radio's own settings on the
   *Radio* page.
5. **Write to the radio** — the list of changes is shown first — and save the image as a `.img` backup.

## What is the Scratch list?

The **Scratch list** is a temporary workbench for channels that is
independent of the radio. Think of it as a clipboard with superpowers: you put
together exactly the channels you want first, and only then place them into
the radio's memories.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/en/scratch-list.png" alt="Scratch list"><br><sub>PMR446, Czech shared channels and an airport combined — three are checked, so <i>Insert 3…</i> places just those</sub></td>
<td width="50%"><img src="docs/screenshots/en/scratch-filter.png" alt="Scratch list filter"><br><sub>The filter narrows the list as you type (from 3 characters)</sub></td>
</tr>
</table>

- **Fill it from anywhere:** blocks from the library (as many as you like, one
  after another), a block file, a CHIRP `.img`/`.csv` from another radio, or a
  plain `.txt` list of frequencies.
- **Shape it:** edit any cell, move rows up and down, delete rows or clear the
  whole list. The **filter** searches names, RX/TX frequencies and comments as
  you type, ignoring accents, and accepts `145,5` as well as `145.5`.
- **Pick what goes in:** check rows to transfer only those; with nothing
  checked, the whole list is transferred.
- **Insert at any position:** if the target memories are empty, the channels
  are simply placed there. If they are occupied, KREEKET asks whether to
  **shift** the existing channels down or **overwrite** them.
- **Adapted to the radio:** names are converted to plain ASCII and shortened
  to the radio's limit, modes,
  tones and power are mapped to what the radio supports, and anything that
  can't be stored is reported instead of being silently changed.
- Inserting changes the **image** (with an automatic backup), not the radio —
  nothing is sent until you click *Write to radio*. The Scratch list itself
  lives only while the app is running.

## Channel blocks — anyone can create one

KREEKET ships **without** built-in channel lists. All of them live in the
public [**kreeket-blocks**](https://github.com/michalsiman/kreeket-blocks)
repository, **one JSON file per block**, so anyone can add or fix a block
without touching the application.

<table>
<tr>
<td width="50%"><img src="docs/screenshots/en/block-library.png" alt="Block library"><br><sub>The block library — author, dates, source and a preview of all channels (here an airport with coordinates)</sub></td>
<td width="50%"><img src="docs/screenshots/en/block-library-search.png" alt="Searching blocks"><br><sub>Search across block names, channels, frequencies and places</sub></td>
</tr>
</table>

**Using blocks:** *Scratch list → Load block → Block library…* → **Update
blocks**. The app downloads the repository once (a single small ZIP), checks
every block and keeps a local copy, so it then works offline. Search, filter
by country and category, look at the preview and click **Add to scratch
list**.

**What a block contains:** a name and description (with translations), the
countries where it applies (`all`, codes like `CZ, SK`, or the groups
`EU` / `CEPT`), a category, **the author with a contact**, **created /
updated dates**, the source, and the channels — RX/TX frequency, mode (FM,
NFM, AM, USB…), bandwidth, power, CTCSS/DCS tones, a note, and for fixed
stations such as repeaters and airports **coordinates or a Maidenhead
locator**.

**Online blocks** contain no channels; they name a provider built into
KREEKET (Czech repeaters from prevadece.smoce.net, RepeaterBook) and fetch
up-to-date channels when you add them. Blocks never contain code — only data.

**Create your own block in five steps:**

1. Copy [`templates/block-template.json`](https://github.com/michalsiman/kreeket-blocks/blob/main/templates/block-template.json)
   and fill it in (VS Code checks the file against the published JSON Schema
   as you type).
2. In KREEKET, open *Load block → **Block from file…*** and check that it looks
   right — before publishing anything.
3. Optionally run the validator:
   `python tools/kreeket_block.py blocks/xx/your-block.json`.
4. Open a pull request in
   [kreeket-blocks](https://github.com/michalsiman/kreeket-blocks); an
   automatic check validates the block.
5. After merging, everyone gets it with **Update blocks**.

Not into Git? Open an
[issue](https://github.com/michalsiman/kreeket-blocks/issues/new?template=block-request.md)
with the frequencies and a source, and someone will turn it into a block. The
full format and rules are in the
[kreeket-blocks README](https://github.com/michalsiman/kreeket-blocks#readme).

## Your language

<div align="center">
<img src="docs/screenshots/languages.png" alt="KREEKET in Czech, German, French, Russian, Portuguese and Hindi" width="860">
<br><sub>The same screen in Czech, German, French, Russian, Brazilian Portuguese and Hindi</sub>
</div>

The whole interface — menus, messages, help texts and the most common
radio-setting labels — is translated into **18 languages**: Czech, Slovak, English,
German, Polish, French, Croatian, Serbian, Montenegrin, Ukrainian, Italian,
Spanish, Brazilian Portuguese, Russian, Dutch, Swedish, Norwegian and Hindi.
Blocks carry their own translations, so a block shows its name and notes in
your language when the author provided them. Improvements from native speakers are
very welcome.

## Themes

<div align="center">
<img src="docs/screenshots/themes.png" alt="Colour themes" width="860">
<br><sub>Light, Rosé, Ocean · Nord, Forest, High contrast — plus Dark, Solarized Light, Dracula and Gruvbox</sub>
</div>

Ten colour themes, light and dark, or *Automatic* to follow the system. The
high-contrast theme (black, white and yellow) stays readable outdoors in
bright sunlight.

## More screenshots

<table>
<tr>
<td width="50%"><img src="docs/screenshots/en/radio-settings.png" alt="Radio settings"><br><sub><b>Radio settings</b> generated from the driver — for ✓ models available right after choosing the model, even without reading the radio</sub></td>
<td width="50%"><img src="docs/screenshots/en/settings-radios.png" alt="Connection and models"><br><sub><b>Connection</b> (cable test, Bluetooth LE) and the <b>model list</b> — ✓ marks radios you can start without reading them</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/en/channel-edit.png" alt="Edit channel"><br><sub><b>Edit channel</b> — every field, including radio-specific extras</sub></td>
<td><img src="docs/screenshots/en/changes.png" alt="List of changes"><br><sub><b>List of changes</b> — what is different from the opened file or from the radio</sub></td>
</tr>
</table>

## Try it in your browser (experimental)

**[michalsiman.github.io/kreeket](https://michalsiman.github.io/kreeket/)** —
the same CHIRP core running in your browser (Python compiled to WebAssembly),
nothing to install. Open an `.img` or `.csv`, edit memories (multi-select,
right-click menu: move, insert, delete, clear) with **undo** and a **list of
changes**, use the **scratch list** and the **block library**, change **radio settings** and per-channel extra options,
create a blank image for your model and save it back — with the same colour
themes as the desktop app. Everything stays on your computer. In Chrome or Edge
it also **reads and writes the radio by cable** (Web Serial) — the same CHIRP
drivers as the desktop app — and, as an experimental feature, **over
Bluetooth LE** (Web Bluetooth) for the UV-K10 Pro and UV-5R Mini. Online
repeater blocks do not work in the browser, because their servers do not allow
it; use the desktop or the Android app.

## Android app (experimental)

Download the newest `KREEKET-…-android.apk` from
[**Releases**](https://github.com/michalsiman/kreeket/releases?q=android&expanded=true) (tags `android-v…`) and open it on the phone.
Requires Android 8.0 or newer on a 64-bit (ARM64) phone.

It is the same interface as the web version, laid out for a phone, and it
adds:

- **USB cable** through a USB-OTG adapter — the usual programming-cable chips
  (CH340, CP210x, FTDI, PL2303, CDC) work without any drivers.
- **Bluetooth&nbsp;LE** for the UV-K10 Pro and UV-5R Mini, with a device picker
  that lists radios first.
- The last radio models you used are offered first, together with the way you
  connected (cable or Bluetooth).
- **Czech repeaters online** (prevadece.smoce.net) in the block library;
  RepeaterBook stays in the desktop app.
- **Updates in the app** — *Settings → App updates* finds a new version,
  downloads it, checks its fingerprint and signature and opens the Android
  installer.

The APK does not come from Google Play: Android asks you to allow installing
from this source, and Google Play Protect may warn about an unknown app
(*More details → Install anyway*). A new version installs over the old one and
keeps your data.

## Download (ready-to-run)

Prebuilt desktop packages are attached to each
[**Release**](https://github.com/michalsiman/kreeket/releases) — no Python
needed (the Android app is [above](#android-app-experimental)):

| System | File | How to run |
|---|---|---|
| **Windows** 10/11 | `kreeket-windows-x86_64.zip` | Unzip anywhere, run `kreeket\kreeket.exe`. |
| **Linux** x86_64 | `kreeket-linux-x86_64.tar.gz` | `tar -xzf kreeket-linux-x86_64.tar.gz`, run `./kreeket/kreeket`. For a USB cable join the `dialout` group (see below). |
| **Raspberry Pi** 3/4/5 (ARM64) | `kreeket-linux-arm64.tar.gz` | 64-bit Raspberry Pi OS 13 *Trixie* with a desktop (or Ubuntu 24.04+). `tar -xzf kreeket-linux-arm64.tar.gz`, run `./kreeket/kreeket`. 32-bit systems and the older *Bookworm* are not supported. |
| **macOS** 11+ (Apple Silicon) | `kreeket-macos-arm64.tar.gz` | Unpack, move **KREEKET.app** to *Applications*. |
| **macOS** 11+ (Intel) | `kreeket-macos-x86_64.tar.gz` | Same as above. |

> The packages are not code-signed by Apple or Microsoft. **Windows**
> SmartScreen may warn on first run (*More info → Run anyway*). On **macOS**
> start the app the first time with right-click → *Open* (or *System Settings
> → Privacy & Security → Open Anyway*).

## Updates & security

*Settings → About → Check for updates* looks for a newer version on GitHub Releases;
with *Offer beta versions* it also offers pre-releases. **Update and restart**
downloads the package for your system, replaces the installed copy and starts
the new version. Unsaved memories are offered for saving first.

Updates are protected so that nobody can slip you different software:

- every release carries a manifest with the size and **SHA-256** of each
  package, **signed with Ed25519**; the private key never leaves the
  publisher's computer (it is not on GitHub or in CI), the public keys are
  built into the app;
- KREEKET installs only a release whose signature is valid, whose version
  matches and is newer than the running one (no downgrades), and whose
  package matches the signed size and fingerprint;
- downloads use HTTPS to GitHub only, and archives are unpacked safely (no
  paths outside the target folder, no links pointing out).

Details and key fingerprints: [`SECURITY.md`](SECURITY.md).

## Install from source

KREEKET needs **Python 3.10 or newer**.

### Linux

```bash
git clone https://github.com/michalsiman/kreeket.git
cd kreeket
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[ok,ble]'     # Qt GUI + Bluetooth LE
kreeket                         # start KREEKET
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
   kreeket
   ```

## Supported radios

Everything CHIRP drives over a USB programming cable, which includes the whole
Quansheng line. **Bluetooth LE** works with the **Quansheng UV-K10 Pro** and
the **Baofeng UV-5R Mini** (read and write tested on real radios); the UV-5G
Mini uses the same driver but has not been tested yet. All other radios connect
with a cable.

The **UV-5R Mini with the open [Open-UV5R-Mini](https://github.com/MegaTheLEGEND/Open-UV5R-Mini)
firmware** has its own model, *Baofeng UV-5R Mini (Open-UV5R-Mini)*: over
Bluetooth it writes in 64-byte blocks, which this firmware requires (the stock
model keeps the 128-byte blocks of the original firmware). The firmware only
lets paired phones and PCs in: on the radio switch MENU → BLUETOOTH →
BLUETOOTH off and on, start the transfer within 2 minutes and type the code the
radio shows (CODE …) on the phone or PC. Experimental.

The **UV-K10 Pro with [F4HWN Fusion](https://github.com/armel/uv-k10pro-firmware-custom)
firmware 8.x** has its own model, *Quansheng UV-K10 Pro (F4HWN Fusion)*, using
the official CHIRP driver from the firmware author: channels and the
firmware's settings (GPS, APRS, keys, scanning…). USB-C cable only — this
firmware does not program over Bluetooth. KREEKET recognises the radio by
itself when reading. Experimental.

## Compatibility with CHIRP

KREEKET's radio core is CHIRP itself, and it is merged with
[upstream CHIRP](https://github.com/kk7ds/chirp) regularly. Image files are
fully interchangeable: `.img` files saved by CHIRP open in KREEKET and vice
versa. The only exception are radios served by KREEKET's own additional
drivers (UV-K10 Pro with the original firmware, UV-K10 Pro with F4HWN 8.x,
UV-K1/UV-K5 V3 with F4HWN 7.x, UV-5R Mini with Open-UV5R-Mini) — CHIRP
can open those images after loading the same driver file via
*Help → Developer → Load Module*.

## Authors

- **OK1SIM** — author: the idea, direction, testing on real radios
  ([ok1sim.cz](https://ok1sim.cz))
- **Claude** (AI by [Anthropic](https://www.anthropic.com)) — co-author:
  wrote much of the code, the translations, the web version and the
  documentation together with OK1SIM

## Relation to CHIRP & license

KREEKET is a fork of [CHIRP](https://chirpmyradio.com) by Dan Smith (KK7DS) and
the CHIRP contributors. The CHIRP core under `chirp/` is kept identical to
upstream; KREEKET's additions are in `chirp/okui/`.

KREEKET is free software under the **GNU GPL v3** — see [`COPYING`](COPYING).
CHIRP is a trademark of its project; "KREEKET" is used for this derivative work,
which is not officially affiliated with the CHIRP project. Channel blocks in
kreeket-blocks are CC0 (public domain).

The upstream CHIRP README is preserved as [`README.CHIRP.md`](README.CHIRP.md).

---

<div align="center">
<sub>Built on CHIRP · by OK1SIM &amp; Claude · Made for the radio community · 73!</sub>
</div>
