#!/bin/sh
# KREEKET pro Android – podepsané vydání (jen lokálně: klíč je v
# ~/.config/kreeket-release/, nikdy v repu ani v CI) a nahrání na GitHub
set -e
cd "$(dirname "$0")"
[ -f ~/.config/kreeket-release/android-signing.properties ] || { echo "chybí podpisový klíč"; exit 1; }
BLOCKS="${BLOCKS:-$HOME/src/kreeket-blocks}" ./dev.sh assembleGithubRelease -Pabis=arm64-v8a
export JAVA_HOME="${JAVA_HOME:-$(ls -d ~/.local/share/kreeket-android/jdk-17* | head -1)}"
export PATH="$JAVA_HOME/bin:$PATH"
APK=app/build/outputs/apk/github/release/app-github-release.apk
BT=$(ls -d "${ANDROID_HOME:-$HOME/Android/Sdk}"/build-tools/* | sort -V | tail -1)
"$BT/apksigner" verify --print-certs "$APK" | head -2
VER=$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' ../chirp/okui/__init__.py)
CODE=$(git rev-list --count HEAD)
# jedno číslo verze = jedno vydání (uživatel vidí jen verzi, ne build)
if git tag -l "android-v$VER.*" | grep -qv "^android-v$VER.$CODE\$"; then
    echo "Android $VER už vyšel – zvyšte APP_VERSION v chirp/okui/__init__.py"; exit 1
fi
mkdir -p build/dist
OUT="build/dist/KREEKET-$VER-android.apk"
cp "$APK" "$OUT"
sha256sum "$OUT" | tee "$OUT.sha256"
if [ "$1" = "--publish" ]; then
    TAG="android-v$VER.$CODE"
    gh release create "$TAG" "$OUT" "$OUT.sha256" -R michalsiman/kreeket --prerelease \
        --title "KREEKET pro Android $VER" --notes-file "${NOTES:-release-notes.md}"
fi
