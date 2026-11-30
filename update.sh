#!/bin/bash
# De nieuwste versie ophalen (git) en het paneel herstarten.
# Doe dit niet tijdens een vlucht: bij het herstarten landen de drones.
# Werkt ook als je deze map niet met git hebt gekloond: dan koppelt het script hem eerst aan de repository.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

REPO="https://github.com/BasDijkstra1/CrazyflieDroneCoding.git"
BRANCH="${1:-main}"     # ./update.sh dev haalt de branch dev op

if ! command -v git >/dev/null 2>&1; then
    echo "==> git installeren"
    sudo apt-get install -y git
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "==> Deze map is nog geen git-map. Koppelen aan $REPO"
    git init -q -b "$BRANCH"
    git remote add origin "$REPO"
    FIRST=1
fi
# Bestandsrechten (chmod) tellen niet als wijziging
git config core.fileMode false
git remote set-url origin "$REPO" 2>/dev/null || git remote add origin "$REPO"

echo "==> Nieuwste versie ophalen"
if ! git fetch origin "$BRANCH"; then
    echo >&2
    echo "Ophalen is mislukt. Mogelijke oorzaken:" >&2
    echo "  - geen internet op deze laptop" >&2
    echo "  - de repository is privé: log in met je GitHub-gebruikersnaam en een token met leesrechten als wachtwoord" >&2
    exit 1
fi

if [ "${FIRST:-0}" = "1" ]; then
    # Programmabestanden worden vervangen door de nieuwste versie; eigen bestanden (settings.json,
    # admin.json, data, cache, eigen scripts, deploy/admin_preset.json) blijven staan.
    git checkout -f -B "$BRANCH" "origin/$BRANCH"
    git branch --set-upstream-to="origin/$BRANCH" "$BRANCH" >/dev/null
else
    if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
        echo "Er zijn lokale wijzigingen in bestanden van het programma:" >&2
        git status --short --untracked-files=no >&2
        echo "Zet ze opzij met 'git stash' en draai dit script opnieuw. (Of weggooien: git checkout -- .)" >&2
        exit 1
    fi
    if [ "$(git rev-parse --abbrev-ref HEAD)" != "$BRANCH" ]; then
        # Andere branch gevraagd (bijvoorbeeld ./update.sh dev): daarnaar overstappen
        git checkout -B "$BRANCH" "origin/$BRANCH"
        git branch --set-upstream-to="origin/$BRANCH" "$BRANCH" >/dev/null
    else
        git merge --ff-only "origin/$BRANCH"
    fi
fi
chmod +x update.sh install_ubuntu.sh start.sh 2>/dev/null || true

echo "==> Python-pakketten bijwerken"
if [ -x .venv/bin/python ]; then
    .venv/bin/python -m pip install -q -r requirements.txt
else
    echo "Geen .venv gevonden. Draai eerst ./install_ubuntu.sh --service" >&2
    exit 1
fi

# Taalmodel voor Buzz (de AI-assistent). Alleen als Ollama op deze laptop staat; mislukt het, dan gaat de update door.
if command -v ollama >/dev/null 2>&1; then
    MODEL="$(.venv/bin/python -c 'from gui import admin; print(admin.get("buzz_model"))' 2>/dev/null | tail -1)"
    MODEL="${MODEL:-qwen3.5:2b}"
    if ! ollama list 2>/dev/null | awk '{print $1}' | grep -qx "$MODEL"; then
        echo "==> Taalmodel $MODEL voor Buzz ophalen (een paar GB, eenmalig)"
        ollama pull "$MODEL" || echo "Model ophalen mislukt. Later opnieuw: ollama pull $MODEL"
    fi
else
    echo "Let op: Ollama staat niet op deze laptop. Buzz heeft het nodig: curl -fsSL https://ollama.com/install.sh | sh"
fi

if ! command -v wmctrl >/dev/null 2>&1; then
    echo "==> wmctrl installeren (voor volledig scherm)"
    sudo apt-get install -y wmctrl || echo "wmctrl installeren mislukt; het paneel gaat dan in kioskmodus of op de eerste klik naar volledig scherm."
fi

if systemctl list-unit-files crazyflie-panel.service 2>/dev/null | grep -q crazyflie-panel; then
    echo "==> Paneel herstarten (vraagt om sudo)"
    sudo systemctl restart crazyflie-panel
    echo "Klaar. Versie: $(git log -1 --format='%h %s')"
else
    echo "Klaar. Start het paneel opnieuw met het icoon. Versie: $(git log -1 --format='%h %s')"
fi
