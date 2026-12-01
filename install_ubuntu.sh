#!/bin/bash
# Installatie op Ubuntu 22.04 of nieuwer.
#
#   ./install_ubuntu.sh              pakketten, Python-omgeving en udev-regels (voor de Crazyradio)
#   ./install_ubuntu.sh --service    daarnaast een systemd-service die het panel bij het opstarten start
#   --no-ollama                      Ollama en het taalmodel voor Buzz overslaan
#   --branch dev                     het update-icoon haalt deze branch op (standaard main)
#
# Het script gebruikt sudo alleen voor apt, de udev-regels en de service.
set -euo pipefail

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE=0
OLLAMA=1
BRANCH=main
while [ $# -gt 0 ]; do
    case "$1" in
        --service) SERVICE=1 ;;
        --no-ollama) OLLAMA=0 ;;
        --branch) BRANCH="${2:?--branch heeft een naam nodig, bijvoorbeeld --branch dev}"; shift ;;
        *) echo "Onbekende optie: $1 (kan: --service, --no-ollama, --branch NAAM)" >&2; exit 1 ;;
    esac
    shift
done
if [ "$(id -u)" -eq 0 ]; then
    echo "Draai dit script als gewone gebruiker, niet als root (het vraagt zelf om sudo)." >&2
    exit 1
fi

echo "==> 1/7 Systeempakketten"
sudo apt-get update -qq
sudo apt-get install -y python3 python3-venv python3-pip libusb-1.0-0 udev curl zstd git wmctrl

echo "==> 2/7 Python-omgeving in $APP/.venv"
python3 -m venv "$APP/.venv"
"$APP/.venv/bin/python" -m pip install --upgrade pip -q
"$APP/.venv/bin/python" -m pip install -r "$APP/requirements.txt"

echo "==> 3/7 USB-toegang voor de Crazyradio (udev-regels)"
sudo cp "$APP/deploy/99-crazyradio.rules" /etc/udev/rules.d/99-crazyradio.rules
sudo udevadm control --reload-rules
sudo udevadm trigger
sudo groupadd -f plugdev
if ! id -nG "$USER" | tr ' ' '\n' | grep -qx plugdev; then
    sudo usermod -aG plugdev "$USER"
    NEWGROUP=1
fi

echo "==> 4/7 Controle"
"$APP/.venv/bin/python" -c "import aiohttp, numpy, matplotlib, cflib; print('Python-pakketten: ok')"

echo "==> 5/7 Icoon en automatisch openen bij het inloggen"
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

echo "==> 6/7 Update-icoon op het bureaublad"
bash "$APP/maak_update_icoon.sh" "$BRANCH" || echo "Update-icoon maken mislukt; later: bash maak_update_icoon.sh $BRANCH"

if [ "$OLLAMA" -eq 1 ]; then
    echo "==> 7/7 Ollama en het taalmodel voor Buzz"
    if ! command -v ollama >/dev/null 2>&1; then
        curl -fsSL https://ollama.com/install.sh | sh || echo "Ollama installeren mislukt. Buzz werkt dan niet; de rest wel."
    fi
    if command -v ollama >/dev/null 2>&1; then
        MODEL="$(cd "$APP" && .venv/bin/python -c 'from gui import admin; print(admin.get("buzz_model"))' 2>/dev/null | tail -1)"
        MODEL="${MODEL:-qwen3.5:2b}"
        # Na een verse installatie draait de Ollama-service soms nog niet meteen
        for _ in 1 2 3 4 5 6 7 8 9 10; do ollama list >/dev/null 2>&1 && break; sleep 1; done
        if ! ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$MODEL"; then
            echo "Taalmodel $MODEL ophalen (een paar GB, eenmalig)"
            ollama pull "$MODEL" || echo "Model ophalen mislukt. Later opnieuw: ollama pull $MODEL"
        fi
    fi
else
    echo "==> 7/7 Ollama overgeslagen (--no-ollama)"
fi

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

if [ -f "$APP/deploy/admin_preset.json" ]; then
    echo "Gedeeld admin-wachtwoord gevonden (deploy/admin_preset.json): dat geldt op deze laptop."
else
    echo "Geen deploy/admin_preset.json: het standaardwachtwoord geldt. Eigen gedeeld wachtwoord: python3 set_admin_password.py"
fi

echo
echo "Klaar. Steek de Crazyradio in een USB-poort (haal hem er eerst uit en steek hem opnieuw in)."
if [ "${NEWGROUP:-0}" = "1" ]; then
    echo "Je bent toegevoegd aan de groep plugdev: log één keer uit en weer in, anders heeft je sessie nog geen USB-toegang."
fi
echo "Starten: dubbelklik op het icoon \"Crazyflie Control\" (of ./start.sh --sim om zonder drones te proberen)."
echo "Het paneel staat op http://localhost:8080"
