#!/bin/bash
# Een kale Ubuntu-laptop (24.04) in één keer klaarzetten voor het Control Panel.
# In een terminal op de nieuwe laptop:
#
#   curl -fsSL https://raw.githubusercontent.com/BasDijkstra1/CrazyflieDroneCoding/main/nieuwe_laptop.sh | bash
#
# of met de testversie:  ... | bash -s dev
#
# Wat het doet: git installeren, de repository ophalen naar ~/CrazyflieDroneCoding, dan
# install_ubuntu.sh --service (pakketten, Python, Crazyradio, service, iconen, Ollama en het taalmodel).
# Staat de map er al, dan haalt het alleen de nieuwste versie op en installeert het opnieuw.
set -euo pipefail

REPO="https://github.com/BasDijkstra1/CrazyflieDroneCoding.git"
BRANCH="${1:-main}"
DIR="${CF_DIR:-$HOME/CrazyflieDroneCoding}"

if [ "$(id -u)" -eq 0 ]; then
    echo "Draai dit als gewone gebruiker, niet als root (het vraagt zelf om sudo)." >&2
    exit 1
fi

echo "==> git installeren"
sudo apt-get update -qq
sudo apt-get install -y git curl

if [ -d "$DIR/.git" ]; then
    echo "==> $DIR bestaat al: nieuwste versie ophalen"
    git -C "$DIR" fetch origin "$BRANCH"
    git -C "$DIR" checkout -B "$BRANCH" "origin/$BRANCH"
else
    echo "==> Ophalen naar $DIR (branch $BRANCH)"
    git clone --branch "$BRANCH" "$REPO" "$DIR"
fi

cd "$DIR"
chmod +x install_ubuntu.sh update.sh start.sh
./install_ubuntu.sh --service --branch "$BRANCH"

echo
echo "Laptop klaar. Herstart hem één keer; daarna opent het paneel vanzelf."
echo "Admin-wachtwoord: zonder deploy/admin_preset.json geldt het standaardwachtwoord. Gebruiken jullie een"
echo "eigen gedeeld wachtwoord, zet dat bestand dan van een andere laptop (USB-stick) in $DIR/deploy/."
