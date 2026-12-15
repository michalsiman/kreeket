# KREEKET - izolace testů od skutečné konfigurace uživatele
# SPDX-License-Identifier: GPL-3.0-or-later
"""Testy (hlavně GUI) ukládají nastavení – jazyk, model připojení, BLE
adresu… – přes ``chirp.platform``. Bez izolace by přepsaly skutečnou
konfiguraci uživatele v ``~/.chirp``, proto platformu hned při načtení
přesměrujeme do dočasného adresáře. Kořenový conftest se načte dřív než
balíček ``tests``, který už importuje chirp."""
import atexit
import os
import shutil
import tempfile

# jako upstream tox: chirp.logger pak nepřesměruje stdout do ~/.chirp/debug.log
os.environ.setdefault("CHIRP_TESTENV", "1")
# a žádná automatická kontrola aktualizací přes síť při vytvoření okna
os.environ.setdefault("KREEKET_NO_UPDATE_CHECK", "1")

from chirp import platform as chirp_platform  # noqa: E402

_CFG_DIR = tempfile.mkdtemp(prefix="kreeket-test-cfg-")
chirp_platform.PLATFORM = chirp_platform._get_platform(_CFG_DIR)
atexit.register(shutil.rmtree, _CFG_DIR, True)
