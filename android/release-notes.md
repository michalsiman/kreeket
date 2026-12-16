**KREEKET pro Android – zkušební verze 11**

- **Baofeng UV-5R Mini a UV-5G Mini přes Bluetooth (pokusně):** v dialogu Načíst / Zapsat lze u těchto modelů zvolit Bluetooth. Rádio používá přes Bluetooth stejný protokol jako kabel; zápis jede menšími bloky (jako oficiální CHIRP). V rádiu musí být zapnutý Bluetooth.
- V seznamu nalezených zařízení se UV-5R Mini označí jako rádio.
- **Oprava (verze 11):** u UV-5R Mini se zapisuje i čte přes stejnou charakteristiku FFE1 (dřív se zapisovalo do jiného kanálu FF31 a rádio odpovídalo „!“).
- **Oprava (verze 10):** úvodní hláška Bluetooth modulu rádia se před spojením zahodí (dřív končilo čtení chybou „Unexpected response from radio“). Když spojení přesto selže, chyba ukáže použitou linku a přenesené bajty – pošli ji prosím.
- Z verze 8: v úpravě kanálu lze zadat přímo TX frekvenci, srozumitelné volby místo pomlčky.

**Instalace:** stáhni `KREEKET-…-android.apk` a otevři ho v telefonu (nainstaluje se přes předchozí verzi). Android 8.0+, 64bitový telefon (ARM64).

---

**KREEKET for Android – test build 11.** Baofeng UV-5R Mini / UV-5G Mini over Bluetooth LE (experimental; same protocol as the cable, smaller upload blocks as in upstream CHIRP).
