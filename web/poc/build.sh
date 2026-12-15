#!/bin/sh
# KREEKET web PoC: sestaví wheel jádra CHIRP, přidá testovací obraz a spustí
# lokální server. Pak otevřete http://127.0.0.1:8765/ v Chrome/Edge/Firefoxu.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
OUT="$HERE/_site"
rm -rf "$OUT"; mkdir -p "$OUT"
python3 -m pip wheel -q "$ROOT" --no-deps -w "$OUT"
mv "$OUT"/chirp-*.whl "$OUT/chirp-0.0.0-py3-none-any.whl"
cp "$ROOT/tests/images/Baofeng_UV-5R.img" "$OUT/test.img"
cp "$HERE/index.html" "$OUT/"
echo "http://127.0.0.1:8765/"
cd "$OUT" && python3 -m http.server 8765 --bind 127.0.0.1
