#!/bin/bash
# De nieuwste versie ophalen (git) en het paneel herstarten.
# Doe dit niet tijdens een vlucht: bij het herstarten landen de drones.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "Dit is geen git-map. Haal de software op met: git clone <adres-van-de-repository>" >&2
    exit 1
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
    echo "Er zijn lokale wijzigingen in bestanden van het programma. Zet ze eerst opzij (git stash) of commit ze." >&2
    git status --short --untracked-files=no >&2
    exit 1
fi

echo "==> Nieuwste versie ophalen"
git pull --ff-only

echo "==> Python-pakketten bijwerken"
if [ -x .venv/bin/python ]; then
    .venv/bin/python -m pip install -q -r requirements.txt
else
    echo "Geen .venv gevonden. Draai eerst ./install_ubuntu.sh" >&2
    exit 1
fi

if systemctl list-unit-files crazyflie-panel.service 2>/dev/null | grep -q crazyflie-panel; then
    echo "==> Paneel herstarten (vraagt om sudo)"
    sudo systemctl restart crazyflie-panel
    echo "Klaar. Versie: $(git log -1 --format='%h %s')"
else
    echo "Klaar. Start het paneel opnieuw met het icoon. Versie: $(git log -1 --format='%h %s')"
fi
