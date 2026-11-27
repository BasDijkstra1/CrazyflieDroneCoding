#!/bin/sh
# Het control panel starten (Linux). Met nepdrones: ./start.sh --sim
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then
    PY=.venv/bin/python
else
    PY=python3
    $PY -c "import aiohttp, numpy, matplotlib, cflib" 2>/dev/null || {
        echo "Er ontbreken Python-pakketten. Draai eerst:  ./install_ubuntu.sh"; exit 1; }
fi
exec $PY start_interface.py "$@"
