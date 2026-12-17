#!/bin/sh
# KREEKET pro Android – lokální sestavení a instalace do zařízení/emulátoru
# (JDK a Gradle v ~/.local/share/kreeket-android, SDK v ~/Android/Sdk)
set -e
cd "$(dirname "$0")"
export JAVA_HOME="${JAVA_HOME:-$(ls -d ~/.local/share/kreeket-android/jdk-17* | head -1)}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
export KREEKET_BUILD_PYTHON="${KREEKET_BUILD_PYTHON:-/usr/bin/python3.12}"
PY="${PY:-../.venv/bin/python}"
[ "$1" = "--no-prepare" ] && shift || "$PY" prepare.py ${BLOCKS:+--blocks-dir "$BLOCKS"}
[ $# -eq 0 ] && set -- assembleGithubDebug
./gradlew "$@" --console=plain -q
