#!/bin/bash
# Een laptop waar het Control Panel al op staat in één keer bijwerken. In een terminal op de laptop:
#
#   curl -fsSL https://raw.githubusercontent.com/BasDijkstra1/CrazyflieDroneCoding/main/laptop_bijwerken.sh | bash
#
# of met de testversie:  curl -fsSL https://raw.githubusercontent.com/BasDijkstra1/CrazyflieDroneCoding/dev/laptop_bijwerken.sh | bash -s dev
#
# Wat het doet (via update.sh): nieuwste versie ophalen, Python-pakketten bijwerken, het paneel het recht
# geven om de laptop uit te zetten (knop in Admin), het update-icoon op het bureaublad zetten en het
# paneel herstarten. Vraagt één keer om het wachtwoord van de laptop.
# Staat het paneel nog niet op de laptop? Gebruik dan nieuwe_laptop.sh.
set -euo pipefail
BRANCH="${1:-main}"

if [ "$(id -u)" -eq 0 ]; then
    echo "Draai dit als gewone gebruiker, niet als root (het vraagt zelf om sudo)." >&2
    exit 1
fi

# Waar staat het paneel? CF_DIR, de standaardmap, of zoeken in de thuismap
DIR="${CF_DIR:-}"
if [ -z "$DIR" ] && [ -f "$HOME/CrazyflieDroneCoding/update.sh" ]; then
    DIR="$HOME/CrazyflieDroneCoding"
fi
if [ -z "$DIR" ]; then
    FOUND="$(find "$HOME" -maxdepth 4 -name start_interface.py -path '*/*' 2>/dev/null \
             | while read -r f; do d="$(dirname "$f")"; [ -f "$d/update.sh" ] && echo "$d"; done | head -n 1)"
    DIR="$FOUND"
fi
if [ -z "$DIR" ] || [ ! -f "$DIR/update.sh" ]; then
    echo "Het Control Panel staat niet op deze laptop (geen map met update.sh gevonden)." >&2
    echo "Nieuwe laptop? Gebruik: curl -fsSL https://raw.githubusercontent.com/BasDijkstra1/CrazyflieDroneCoding/main/nieuwe_laptop.sh | bash" >&2
    exit 1
fi

echo "==> Control Panel in $DIR bijwerken (branch $BRANCH)"
cd "$DIR"
bash ./update.sh "$BRANCH" </dev/null     # stdin is het script zelf (curl | bash): niet laten opeten
# Nog een keer, met de nieuwe bestanden: een oude update.sh kende deze stappen nog niet
sudo mkdir -p /etc/polkit-1/rules.d
sudo cp deploy/50-crazyflie-panel.rules /etc/polkit-1/rules.d/50-crazyflie-panel.rules
bash maak_update_icoon.sh "$BRANCH" </dev/null
echo
echo "Klaar. De knop 'Wissen, bijwerken en uitzetten' in Admin kan nu de laptop uitzetten."
