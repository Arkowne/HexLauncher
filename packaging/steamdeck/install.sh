#!/usr/bin/env bash
# Installe / desinstalle HexLauncher sur Steam Deck (SteamOS), sans droits root.
#   ./install.sh [chemin-du-binaire]   installe (defaut : HexLauncher-steamdeck-* a cote)
#   ./install.sh --uninstall           desinstalle (les donnees dans ~/.local/share/HexLauncher-data sont conservees)
set -euo pipefail

ICI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$HOME/.local/share/HexLauncher"
DEST_BIN="$DEST/HexLauncher"
ICONE="$HOME/.local/share/icons/hicolor/256x256/apps/hexlauncher.png"
APPS="$HOME/.local/share/applications"
DESKTOP_FILE="$APPS/hexlauncher.desktop"

if [ "${1:-}" = "--uninstall" ]; then
    rm -rf "$DEST" "$ICONE" "$DESKTOP_FILE"
    rm -f "$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")/hexlauncher.desktop"
    update-desktop-database "$APPS" 2>/dev/null || true
    echo "HexLauncher desinstalle. Vos instances restent dans ~/.local/share/HexLauncher-data"
    exit 0
fi

if [ "${1:-}" != "" ]; then
    SOURCE="$1"
else
    SOURCE="$(ls -1 "$ICI"/HexLauncher-steamdeck-* 2>/dev/null | head -n1 || true)"
fi
if [ -z "${SOURCE:-}" ] || [ ! -f "$SOURCE" ]; then
    echo "Erreur : binaire HexLauncher introuvable." >&2
    echo "Usage : ./install.sh /chemin/vers/HexLauncher-steamdeck-<version>" >&2
    exit 1
fi

rm -rf "$DEST"
mkdir -p "$DEST"
cp "$SOURCE" "$DEST_BIN"
chmod +x "$DEST_BIN"

mkdir -p "$(dirname "$ICONE")"
if [ -f "$ICI/HexLauncher.png" ]; then
    cp "$ICI/HexLauncher.png" "$ICONE"
elif [ -f "$ICI/../icon.png" ]; then
    cp "$ICI/../icon.png" "$ICONE"
fi

mkdir -p "$APPS"
cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=HexLauncher
Comment=Launcher Minecraft pour modpacks Modrinth
Exec=$DEST_BIN
Path=$DEST
Icon=$ICONE
Terminal=false
Categories=Game;
EOF
chmod +x "$DESKTOP_FILE"

BUREAU="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$BUREAU" ]; then
    cp "$DESKTOP_FILE" "$BUREAU/hexlauncher.desktop"
    chmod +x "$BUREAU/hexlauncher.desktop"
fi
update-desktop-database "$APPS" 2>/dev/null || true

cat <<'EOF'

HexLauncher est installe.

Pour le lancer depuis le mode Jeu :
  1. En mode Bureau, ouvrez Steam > Jeux > « Ajouter un jeu non-Steam a ma bibliotheque »
  2. Selectionnez ~/.local/share/HexLauncher/HexLauncher puis « Ajouter les programmes selectionnes »
  3. Revenez en mode Jeu : il apparait dans « Non-Steam »

Astuce : dans les proprietes du raccourci Steam, choisissez la disposition
de manette « Clavier + Souris » pour naviguer dans le launcher.
EOF
