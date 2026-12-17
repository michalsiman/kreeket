#!/bin/sh
# KREEKET pro Android – balíček AAB pro Google Play (varianta play: bez vlastních
# aktualizací). Podepisuje se jen lokálně (klíč v ~/.config/kreeket-release/,
# nikdy v repu ani v CI). Výsledek se nahrává ručně v Play Console.
set -e
cd "$(dirname "$0")"
[ -f ~/.config/kreeket-release/android-signing.properties ] || { echo "chybí podpisový klíč"; exit 1; }
BLOCKS="${BLOCKS:-$HOME/src/kreeket-blocks}" ./dev.sh bundlePlayRelease
AAB=app/build/outputs/bundle/playRelease/app-play-release.aab
VER=$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' ../chirp/okui/__init__.py)
CODE=$(git rev-list --count HEAD)
mkdir -p build/dist
OUT="build/dist/KREEKET-$VER.$CODE-play.aab"
cp "$AAB" "$OUT"
sha256sum "$OUT"
echo "Hotovo: $OUT – nahrajte v Play Console (Testování → Uzavřené testování → Vytvořit nové vydání)."
