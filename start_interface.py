"""
Interface starten. Makkelijker: dubbelklik op start.bat (of start_simulatie.bat).

    python start_interface.py          met echte drones (Crazyradio nodig)
    python start_interface.py --sim    met nepdrones, om alles zonder drones te proberen

De browser opent vanzelf op http://localhost:8080
Ctrl+C in dit venster: alle drones landen en de verbindingen sluiten.
"""

import argparse
import importlib.util
import sys
import threading
import launcher


def missing_packages(sim):
    needed = ["aiohttp", "numpy", "matplotlib"] + ([] if sim else ["cflib"])
    return [p for p in needed if importlib.util.find_spec(p) is None]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim", action="store_true", help="nepdrones gebruiken")
    parser.add_argument("--port", type=int, default=None, help="standaard: de poort uit de admin-instellingen")
    parser.add_argument("--host", default=None, help="standaard: het adres uit de admin-instellingen")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    missing = missing_packages(args.sim)
    if missing:
        print(f"Deze Python-pakketten ontbreken: {', '.join(missing)}")
        print("Start via start.bat, of typ:  python -m pip install -r requirements.txt")
        sys.exit(1)

    if args.sim:
        # Nepdrones krijgen eigen instellingen en vluchten: zo raakt de simulatie het echte paneel niet,
        # ook niet als die tegelijk draait (start de simulatie dan met een andere --port)
        import os
        root = os.path.dirname(os.path.abspath(__file__))
        os.environ.setdefault("CF_SETTINGS_FILE", os.path.join(root, "settings_sim.json"))
        os.environ.setdefault("CF_DATA_DIR", os.path.join(root, "data_sim"))

    from gui import admin, cleanstart
    from gui.server import run

    if cleanstart.run():
        print("Laptop opnieuw opgestart: opgeslagen gegevens zijn gewist (schoon starten)")

    port = args.port or admin.get("port")
    if not args.no_browser and admin.get("auto_open_browser"):
        threading.Timer(1.5, launcher.open_browser, [f"http://localhost:{port}", admin.get("fullscreen")]).start()
    try:
        run(sim=args.sim, port=port, host=args.host)
        if cleanstart.EXIT_CODE:
            sys.exit(cleanstart.EXIT_CODE)       # herstart gevraagd vanuit Admin: systemd start het paneel opnieuw
    except OSError as e:
        from core.errors import explain
        print(explain(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
