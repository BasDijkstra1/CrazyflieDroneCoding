#!/bin/bash
# Buzz bijwerken naar een nieuwere versie van de repositories van Buzz:
#   - het figuurtje:  github.com/dhrzwakenberg/dcc-buzz        -> web/vendor/buzz/
#   - het brein:      github.com/dhrzwakenberg/dcc-buzz-brain  -> vendor/buzz_brain/
# Gebruik (op de computer met de master-kopie, daarna committen en pushen):
#   bash tools/buzz_bijwerken.sh                      nieuwste versie van beide
#   bash tools/buzz_bijwerken.sh <commit-buzz> <commit-brain>
set -euo pipefail
APP="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

git clone -q https://github.com/dhrzwakenberg/dcc-buzz.git "$TMP/dcc-buzz"
git clone -q https://github.com/dhrzwakenberg/dcc-buzz-brain.git "$TMP/dcc-buzz-brain"
[ -n "${1:-}" ] && git -C "$TMP/dcc-buzz" checkout -q "$1"
[ -n "${2:-}" ] && git -C "$TMP/dcc-buzz-brain" checkout -q "$2"

rm -rf "$APP/web/vendor/buzz" "$APP/vendor/buzz_brain"
mkdir -p "$APP/web/vendor/buzz" "$APP/vendor/buzz_brain"
cp "$TMP/dcc-buzz/src/"* "$APP/web/vendor/buzz/"
( cd "$TMP/dcc-buzz-brain/buzz_brain" &&
  find . -path ./lab -prune -o -path '*/__pycache__' -prune -o -type f \( -name '*.py' -o -name '*.md' -o -name '*.json' \) -print |
  grep -v '^./server.py$' | while read -r f; do
    mkdir -p "$APP/vendor/buzz_brain/$(dirname "$f")"
    cp "$f" "$APP/vendor/buzz_brain/$f"
  done )
cp "$TMP/dcc-buzz-brain/buzz_brain/lab/character-bridge.js" "$APP/web/buzz-bridge.js"
sed -i "s#'/character/src/buzz.js'#'/web/vendor/buzz/buzz.js'#" "$APP/web/buzz-bridge.js"
# Leestijd van de tekstballon instelbaar maken (het paneel geeft langere teksten meer tijd)
sed -i "s#duration: 6100,#duration: this.readTime ? this.readTime(result.reply.message) : 6100,#" "$APP/web/buzz-bridge.js"

BUZZ=$(git -C "$TMP/dcc-buzz" rev-parse --short HEAD)
BRAIN=$(git -C "$TMP/dcc-buzz-brain" rev-parse --short HEAD)
sed -i "s/^Figuurtje: .*/Figuurtje: dcc-buzz $BUZZ/; s/^Brein: .*/Brein: dcc-buzz-brain $BRAIN/" "$APP/vendor/LEESMIJ.txt"
echo "Buzz bijgewerkt: figuurtje $BUZZ, brein $BRAIN. Test het paneel en commit daarna."
