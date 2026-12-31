#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="${VERSION:-0.1.0}"

if [ ! -x .venv-build/bin/python ]; then
  python3 -m venv .venv-build
fi
. .venv-build/bin/activate

python -m pip install --upgrade pip
python -m pip install pyinstaller .

rm -rf build dist release/HexLauncher-steamdeck-* release/steamdeck
mkdir -p release

python3 -m PyInstaller --noconfirm --clean --onefile --windowed \
  --name "HexLauncher-steamdeck-$VERSION" \
  --icon icon.png \
  --paths . \
  --collect-data minecraft_launcher_lib \
  --collect-submodules minecraft_launcher_lib \
  packaging/entry.py

BIN="dist/HexLauncher-steamdeck-$VERSION"
if [ ! -x "$BIN" ]; then
  echo "Erreur : $BIN introuvable apres PyInstaller." >&2
  exit 1
fi

STAGE="release/steamdeck"
mkdir -p "$STAGE"
cp "$BIN" "$STAGE/"
cp packaging/steamdeck/install.sh "$STAGE/"
cp icon.png "$STAGE/HexLauncher.png"
chmod +x "$STAGE/HexLauncher-steamdeck-$VERSION" "$STAGE/install.sh"

tar -C release -czf "release/HexLauncher-$VERSION-steamdeck-$(uname -m).tar.gz" steamdeck
rm -rf "$STAGE"

echo "Build Steam Deck termine : release/HexLauncher-$VERSION-steamdeck-$(uname -m).tar.gz"
