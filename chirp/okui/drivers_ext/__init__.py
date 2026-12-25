# KREEKET - externí (komunitní) ovladače radiostanic
# SPDX-License-Identifier: GPL-3.0-or-later
"""Balíček s komunitními CHIRP ovladači, které nejsou součástí jádra CHIRP.

Tyto ovladače se NEnačítají automaticky přes ``directory.import_drivers()``
(ten prohledává jen ``chirp/drivers``). Importují se cíleně, až když jsou
potřeba (viz ``chirp.okui.comm``), aby případná chyba importu nerozbila
celou aplikaci.

Obsah:

* ``f4hwn_v7_0_0`` – oficiální CHIRP ovladač firmwaru **F4HWN v7.0.0** pro
  Quansheng **UV-K1 / UV-K5 V3** (MCU PY32). Stažen z vydání projektu
  https://github.com/armel/uv-k1-k5v3-firmware-custom (asset
  ``f4hwn.chirp.v7.0.0.py``, release v7.0.0). GPLv2+ (c) Jacek Lipkowski
  (SQ5BPF), EGZUMER, JOC2, F4HWN. Soubor je ponechán beze změny. Umí číst
  i **zapisovat** do stanice s tímto firmwarem.

* ``f4hwn_k10pro_v8_0_0`` – oficiální CHIRP ovladač firmwaru **F4HWN Fusion
  v8.0.0** pro Quansheng **UV-K10 Pro**. Stažen z vydání projektu
  https://github.com/armel/uv-k10pro-firmware-custom (asset
  ``f4hwn.chirp.k10-pro.v8.0.0.py``, release v8.0.0). GPLv2+ (c) Jacek
  Lipkowski (SQ5BPF), EGZUMER, JOC2, F4HWN. Soubor je ponechán beze změny.
  V registru „Quansheng UV-K10 Pro (F4HWN Fusion)“. Firmware mluví
  protokolem UV-K5, K10 Pro se pozná podle bajtu modelu v pozdravu
  (``comm._probe_f4hwn_k10``). Jen kabel (bez BLE).

* ``uvk10pro_f4wat`` – komunitní CHIRP ovladač pro Quansheng **UV-K10 Pro**
  s **originálním** firmwarem. Stažen beze změny z
  https://github.com/jdenoy/chirp-uvk10pro (``uvk10pro.py`` v0.2.1), GPLv3+
  (c) Johan Denoyer (F4WAT). V registru „Quansheng UV-K10 Pro (F4WAT)". Umí
  číst i **zapisovat** (diff jen do oblasti kanálů, s ověřením). Protokol je
  reverzně odvozený, proto experimentální.

* ``uv5rmini_open`` – vlastní ovladač KREEKETu pro Baofeng **UV-5R Mini**
  s firmwarem **Open-UV5R-Mini**: podtřída ``UV5RMini`` z jádra, která přes
  Bluetooth zapisuje po 64 B (firmware delší bloky s výplní odmítne).
  V registru „Baofeng UV-5R Mini (Open-UV5R-Mini)“; původní ovladač zůstává
  beze změny pro originální firmware.
"""
