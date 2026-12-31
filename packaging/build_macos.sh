#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="${VERSION:-0.1.0}"
ARCH="$(uname -m)"

if [ ! -x .venv-build/bin/python ]; then
  python3 -m venv .venv-build
fi
. .venv-build/bin/activate

python -m pip install --upgrade pip
python -m pip install pyinstaller .

rm -rf build dist release/*.dmg
mkdir -p release

python3 -m PyInstaller --noconfirm --clean --windowed \
  --name HexLauncher \
  --icon HexLauncher.icns \
  --osx-bundle-identifier com.arkowne.hexlauncher \
  --paths . \
  --collect-data minecraft_launcher_lib \
  --collect-submodules minecraft_launcher_lib \
  packaging/entry.py

APP="dist/HexLauncher.app"
if [ ! -d "$APP" ]; then
  echo "Erreur : $APP introuvable apres PyInstaller." >&2
  exit 1
fi

PLIST="$APP/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Delete :NSMicrophoneUsageDescription" "$PLIST" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string HexLauncher utilise le microphone pour le chat vocal en jeu." "$PLIST"

codesign --force --deep --sign - --entitlements packaging/entitlements.plist "$APP"
codesign --verify --verbose "$APP"

rm -rf dmg
mkdir -p dmg
cp -R "$APP" dmg/
ln -s /Applications dmg/Applications
hdiutil create -volname HexLauncher -srcfolder dmg -ov -format UDZO \
  "release/HexLauncher-$VERSION-macos-$ARCH.dmg"
rm -rf dmg

echo "Build macOS termine : release/HexLauncher-$VERSION-macos-$ARCH.dmg"
