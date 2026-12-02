#!/bin/bash
# De nieuwste versie ophalen (git) en het paneel herstarten.
# Doe dit niet tijdens een vlucht: bij het herstarten landen de drones.
# Werkt ook als je deze map niet met git hebt gekloond: dan koppelt het script hem eerst aan de repository.
set -euo pipefail
# Alles staat in een functie: bash leest dan eerst het hele script. Dit script vervangt zichzelf
# tijdens het bijwerken (git); zonder functie zou bash verder lezen in de nieuwe versie.
main() {
cd "$(dirname "${BASH_SOURCE[0]}")"

REPO="${CF_REPO:-https://github.com/BasDijkstra1/CrazyflieDroneCoding.git}"     # CF_REPO: andere bron (alleen voor tests)
BRANCH="main"           # ./update.sh dev haalt de branch dev op
FROM_PANEL=0            # --from-panel: aangeroepen door de adminknop; geen sudo nodig, het paneel herstart zichzelf
for arg in "$@"; do
    case "$arg" in
        --from-panel) FROM_PANEL=1 ;;
        *) BRANCH="$arg" ;;
    esac
done

if ! command -v git >/dev/null 2>&1; then
    if [ "$FROM_PANEL" = "1" ]; then echo "git is niet geïnstalleerd. Draai eenmalig ./update.sh in een terminal." >&2; exit 1; fi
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
chmod +x update.sh install_ubuntu.sh start.sh tools/buzz_installeren.sh 2>/dev/null || true

# Staat Buzz op deze laptop (map external/), zet hem dan op de versie die bij deze update hoort.
# Mislukt dat, dan werkt het paneel gewoon door.
if [ -d external/dcc-buzz ] || [ -d external/dcc-buzz-brain ]; then
    echo "==> Buzz bijwerken"
    bash tools/buzz_installeren.sh || echo "Buzz bijwerken mislukt; het paneel werkt zonder. Later: bash tools/buzz_installeren.sh"
fi

echo "==> Python-pakketten bijwerken"
if [ -x .venv/bin/python ]; then
    .venv/bin/python -m pip install -q -r requirements.txt
else
    echo "Geen .venv gevonden. Draai eerst ./install_ubuntu.sh --service" >&2
    exit 1
fi

if [ "$FROM_PANEL" = "0" ] && ! command -v wmctrl >/dev/null 2>&1; then
    echo "==> wmctrl installeren (voor volledig scherm)"
    sudo apt-get install -y wmctrl || echo "wmctrl installeren mislukt; het paneel gaat dan in kioskmodus of op de eerste klik naar volledig scherm."
fi

if [ "$FROM_PANEL" = "1" ]; then
    echo "Klaar. Versie: $(git log -1 --format='%h %s')"
    exit 0
fi

# Rechten van het paneel (onder andere de laptop uitzetten vanuit Admin) en het update-icoon
RULES=/etc/polkit-1/rules.d/50-crazyflie-panel.rules
if ! sudo cmp -s deploy/50-crazyflie-panel.rules "$RULES"; then
    echo "==> Rechten van het paneel bijwerken (vraagt om sudo)"
    sudo mkdir -p /etc/polkit-1/rules.d
    sudo cp deploy/50-crazyflie-panel.rules "$RULES"
fi
echo "==> Update-icoon op het bureaublad ($BRANCH)"
bash maak_update_icoon.sh "$BRANCH" >/dev/null || echo "Update-icoon maken mislukt; later: bash maak_update_icoon.sh $BRANCH"

if systemctl list-unit-files crazyflie-panel.service 2>/dev/null | grep -q crazyflie-panel; then
    echo "==> Paneel herstarten (vraagt om sudo)"
    sudo systemctl restart crazyflie-panel
    echo "Klaar. Versie: $(git log -1 --format='%h %s')"
else
    echo "Klaar. Start het paneel opnieuw met het icoon. Versie: $(git log -1 --format='%h %s')"
fi
}
main "$@"
exit $?
