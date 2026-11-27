#!/bin/bash
# Installatie op Ubuntu 22.04 of nieuwer.
#
#   ./install_ubuntu.sh              pakketten, Python-omgeving en udev-regels (voor de Crazyradio)
#   ./install_ubuntu.sh --service    daarnaast een systemd-service die het panel bij het opstarten start
#   ./install_ubuntu.sh --no-ollama  sla de installatie van Ollama en het taalmodel over
#
# Standaard wordt ook Ollama geïnstalleerd (voor de dronehulp) met het model llama3.2:3b (ongeveer 2 GB).
# Daarvoor is internet nodig.
#
# Het script gebruikt sudo alleen voor apt, de udev-regels en de service.
set -euo pipefail

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE=0
OLLAMA=1
MODEL="llama3.2:3b"
while [ $# -gt 0 ]; do
    case "$1" in
        --service) SERVICE=1 ;;
        --no-ollama) OLLAMA=0 ;;
        *) echo "Onbekende optie: $1 (kan: --service, --no-ollama)" >&2; exit 1 ;;
    esac
    shift
done
if [ "$(id -u)" -eq 0 ]; then
    echo "Draai dit script als gewone gebruiker, niet als root (het vraagt zelf om sudo)." >&2
    exit 1
fi

echo "==> 1/5 Systeempakketten"
sudo apt-get update -qq
sudo apt-get install -y python3 python3-venv python3-pip libusb-1.0-0 udev curl zstd git wmctrl

echo "==> 2/5 Python-omgeving in $APP/.venv"
python3 -m venv "$APP/.venv"
"$APP/.venv/bin/python" -m pip install --upgrade pip -q
"$APP/.venv/bin/python" -m pip install -r "$APP/requirements.txt"

echo "==> 3/5 USB-toegang voor de Crazyradio (udev-regels)"
sudo cp "$APP/deploy/99-crazyradio.rules" /etc/udev/rules.d/99-crazyradio.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
sudo groupadd -f plugdev
if ! id -nG "$USER" | tr ' ' '\n' | grep -qx plugdev; then
    sudo usermod -aG plugdev "$USER"
    NEWGROUP=1
fi

echo "==> 4/5 Controle"
"$APP/.venv/bin/python" -c "import aiohttp, numpy, matplotlib, cflib; print('Python-pakketten: ok')"

echo "==> 5/5 Icoon en automatisch openen bij het inloggen"
PY="$APP/.venv/bin/python"
ICONDIR="$HOME/.local/share/icons/hicolor/scalable/apps"
mkdir -p "$ICONDIR" "$HOME/.local/share/applications" "$HOME/.config/autostart"
cp "$APP/deploy/crazyflie-panel.svg" "$ICONDIR/crazyflie-panel.svg"
DESKTOP_FILE="$HOME/.local/share/applications/crazyflie-panel.desktop"
sed -e "s|@PY@|$PY|g" -e "s|@APP@|$APP|g" "$APP/deploy/crazyflie-panel.desktop.in" > "$DESKTOP_FILE"
chmod +x "$DESKTOP_FILE"
cp "$DESKTOP_FILE" "$HOME/.config/autostart/crazyflie-panel.desktop"      # opent de browser bij het inloggen
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESKTOP_DIR" ]; then
    cp "$DESKTOP_FILE" "$DESKTOP_DIR/Crazyflie Control.desktop"
    chmod +x "$DESKTOP_DIR/Crazyflie Control.desktop"
    gio set "$DESKTOP_DIR/Crazyflie Control.desktop" metadata::trusted true 2>/dev/null || true
fi
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true

if [ "$SERVICE" -eq 1 ]; then
    echo "==> Service installeren (crazyflie-panel): start bij het opstarten van de laptop"
    sed -e "s|@USER@|$USER|g" -e "s|@APP@|$APP|g" "$APP/deploy/crazyflie-panel.service.in" \
        | sudo tee /etc/systemd/system/crazyflie-panel.service >/dev/null
    # Starten mag voor iedereen in plugdev (het icoon gebruikt dat), stoppen alleen via de admin-pagina of met sudo.
    sudo mkdir -p /etc/polkit-1/rules.d
    sudo cp "$APP/deploy/50-crazyflie-panel.rules" /etc/polkit-1/rules.d/50-crazyflie-panel.rules
    sudo systemctl daemon-reload
    sudo systemctl enable --now crazyflie-panel.service
    echo "Service draait. Status: systemctl status crazyflie-panel   Logboek: journalctl -u crazyflie-panel -f"
fi

if [ "$OLLAMA" -eq 1 ]; then
    echo "==> Ollama en taalmodel $MODEL voor de dronehulp"
    if ! command -v ollama >/dev/null 2>&1; then
        curl -fsSL https://ollama.com/install.sh | sh || echo "Ollama installeren mislukt. Probeer later opnieuw of gebruik --no-ollama."
    fi
    if command -v ollama >/dev/null 2>&1; then
        sudo systemctl enable --now ollama 2>/dev/null || true
        for _ in $(seq 1 30); do
            curl -fs http://127.0.0.1:11434/api/tags >/dev/null 2>&1 && break
            sleep 1
        done
        ollama pull "$MODEL" || echo "Model ophalen mislukt. Later opnieuw proberen met: ollama pull $MODEL"
    fi
fi

if [ -f "$APP/deploy/admin_preset.json" ]; then
    echo "Gedeeld admin-wachtwoord gevonden (deploy/admin_preset.json): dat geldt op deze laptop."
else
    echo "Let op: nog geen gedeeld admin-wachtwoord. Maak het met:  python3 set_admin_password.py"
fi

echo
echo "Klaar. Steek de Crazyradio in een USB-poort (haal hem er eerst uit en steek hem opnieuw in)."
if [ "${NEWGROUP:-0}" = "1" ]; then
    echo "Je bent toegevoegd aan de groep plugdev: log één keer uit en weer in, anders heeft je sessie nog geen USB-toegang."
fi
echo "Starten: dubbelklik op het icoon \"Crazyflie Control\" (of ./start.sh --sim om zonder drones te proberen)."
echo "Het paneel staat op http://localhost:8080"
