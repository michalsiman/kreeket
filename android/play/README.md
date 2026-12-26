# KREEKET na Google Play – postup

Aplikace má dvě varianty (`app/build.gradle.kts`, `productFlavors`):

| Varianta | Kam | Aktualizace | Sestavení |
|---|---|---|---|
| **github** | APK v GitHub Releases | sama sebe (Nastavení → Aktualizace aplikace) | `./release.sh --publish` |
| **play** | AAB pro Google Play | jen přes Google Play; nemá oprávnění instalovat aplikace | `./play.sh` |

Zásady Google Play nedovolují, aby se aplikace z Play aktualizovala jinak než
přes Play, a oprávnění `REQUEST_INSTALL_PACKAGES` je omezené – proto ho má jen
varianta github (`app/src/github/AndroidManifest.xml`).

## Co je připravené v repozitáři

- `play.sh` – podepsaný balíček `build/dist/KREEKET-<verze>.<kód>-play.aab`
  (stejný podpisový klíč jako APK na GitHubu, jen lokálně).
- Cílové API 36 (Android 16) – podmínka Google Play pro nové aplikace od 31. 8. 2026.
- `fastlane/metadata/android/{cs-CZ,en-US}/` – název, krátký a dlouhý popis,
  ikona 512×512, úvodní obrázek 1024×500 (`play/graphics.py`) a snímky telefonu
  1080×1920 (`play/shots.py`, ladicí aplikace v emulátoru).
- Zásady ochrany soukromí: `docs/PRIVACY.md`
  → <https://github.com/michalsiman/kreeket/blob/main/docs/PRIVACY.md>

## Co musí udělat vlastník účtu (jednou)

1. **Vývojářský účet** na <https://play.google.com/console/signup> – osobní
   účet, poplatek 25 USD, ověření totožnosti (doklad), ověření telefonu.
   Kontaktní e-mail pro obchod se zobrazuje veřejně – zvolte adresu, kterou
   chcete zveřejnit.
2. **Vytvořit aplikaci** (název KREEKET, výchozí jazyk čeština, aplikace, zdarma).
3. **Podpis aplikace (Play App Signing)** – zvolit „použít vlastní klíč“
   a nahrát stávající klíč aplikace (export nástrojem PEPK podle návodu
   v konzoli). Pak mají verze z Play i z GitHubu stejný podpis a jde přecházet
   mezi nimi bez odinstalace. (Klíč se nikdy nedává do repozitáře.)
4. **Obsah aplikace** (sekce *Zásady → Obsah aplikace*):
   - zásady ochrany soukromí: odkaz výše,
   - reklamy: ne,
   - přístup do aplikace: vše dostupné bez přihlášení,
   - hodnocení obsahu: dotazník (nástroj, bez násilí apod.),
   - cílová skupina: 18+ (nejjednodušší, aplikace není pro děti),
   - bezpečnost dat: aplikace **neshromažďuje ani nesdílí** žádná data,
   - oprávnění polohy jen do Androidu 11 kvůli vyhledávání Bluetooth (bez
     zjišťování polohy).
5. **Zápis v obchodě** – texty a obrázky z `fastlane/metadata/android/`.
6. **Uzavřený test** (povinný pro osobní účty založené po 13. 11. 2023):
   nahrát AAB z `./play.sh`, přidat **aspoň 12 testerů** (e-maily Google účtů),
   kteří musí být přihlášení k testu **14 dní v kuse**.
7. Po 14 dnech **požádat o produkční přístup** (krátký dotazník o testování),
   po schválení vydat do produkce.

## Každé další vydání pro Play

```sh
./play.sh            # build/dist/KREEKET-<verze>.<kód>-play.aab
```
Nahrát v Play Console (Testování nebo Produkce → Vytvořit nové vydání),
poznámky k vydání z `release-notes.md`.
