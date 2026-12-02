#!/usr/bin/env bash
# Haalt Buzz op als losse component: het figuurtje (dcc-buzz) en het brein (dcc-buzz-brain).
# Ze komen in external/ en horen niet bij deze repository; het paneel werkt ook zonder.
# De versies staan vast in external/BUZZ_VERSIES. Opnieuw draaien is veilig.
set -euo pipefail

APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LIST="$APP/external/BUZZ_VERSIES"
[ -f "$LIST" ] || { echo "external/BUZZ_VERSIES ontbreekt" >&2; exit 1; }

if ! command -v git >/dev/null 2>&1; then
    echo "git ontbreekt: sudo apt-get install -y git" >&2
    exit 1
fi

while read -r name url commit; do
    case "$name" in ''|'#'*) continue ;; esac
    dir="$APP/external/$name"
    if [ ! -d "$dir/.git" ]; then
        echo "==> $name ophalen"
        git clone --quiet "$url" "$dir"
    fi
    if [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" != "$commit" ]; then
        echo "==> $name op versie ${commit:0:7} zetten"
        git -C "$dir" fetch --quiet origin
        git -C "$dir" checkout --quiet "$commit"
    else
        echo "==> $name staat al op ${commit:0:7}"
    fi
done < "$LIST"

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null \
        && ! command -v python3.12 >/dev/null 2>&1; then
    echo "Let op: het brein van Buzz heeft Python 3.12 of nieuwer nodig (Ubuntu 24.04). Zonder blijft Buzz uit."
fi

if command -v ollama >/dev/null 2>&1; then
    echo "Ollama staat erop. Model voor Buzz (eenmalig een paar GB): ollama pull qwen3.5:2b"
else
    echo "Ollama staat er nog niet op. Zonder Ollama kan Buzz alleen de vaste testantwoorden geven."
    echo "Installeren: curl -fsSL https://ollama.com/install.sh | sh   en daarna: ollama pull qwen3.5:2b"
fi
echo "Klaar. Herstart het paneel zodat het brein van Buzz opstart."
