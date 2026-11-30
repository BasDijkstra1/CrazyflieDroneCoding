#!/bin/bash
# Zet een icoon "Control Panel updaten" op het bureaublad. Dubbelklikken haalt de nieuwste versie op
# (zelfde als ./update.sh) in een terminalvenster. Eén keer draaien per laptop:
#     bash maak_update_icoon.sh          -> icoon voor de branch dev
#     bash maak_update_icoon.sh main     -> icoon voor de branch main
set -euo pipefail
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BRANCH="${1:-dev}"
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
mkdir -p "$DESKTOP_DIR" "$HOME/.local/share/applications"

# Welke terminal is er? (Ubuntu 24.04: gnome-terminal, nieuwere versies: ptyxis)
if command -v gnome-terminal >/dev/null 2>&1; then
    TERM_CMD="gnome-terminal --wait --"
elif command -v ptyxis >/dev/null 2>&1; then
    TERM_CMD="ptyxis --"
else
    TERM_CMD="x-terminal-emulator -e"
fi

FILE="$DESKTOP_DIR/control-panel-updaten.desktop"
cat > "$FILE" <<DESK
[Desktop Entry]
Type=Application
Name=Control Panel updaten ($BRANCH)
Comment=Nieuwste versie ophalen en het paneel herstarten
Icon=system-software-update
Terminal=false
Exec=$TERM_CMD bash -c 'cd "$APP" && ./update.sh $BRANCH; echo; read -rp "Klaar. Druk op Enter om dit venster te sluiten."'
DESK
chmod +x "$FILE"
cp "$FILE" "$HOME/.local/share/applications/control-panel-updaten.desktop"
gio set "$FILE" metadata::trusted true 2>/dev/null || true
echo "Icoon staat op het bureaublad: Control Panel updaten ($BRANCH)"
echo "Werkt dubbelklikken niet meteen? Rechtsklik op het icoon en kies 'Starten toestaan'."
