"""
De hele missie in één keer, zonder interface:
verbinden, controleren, opstijgen, verkennen, landen, kaart, export en verslag.

    python main.py                  alle drones uit de instellingen
    python main.py --drones A       alleen drone A
    python main.py --sim            met nepdrones
    python main.py --pattern grid   ander zoekpatroon (wall, grid, bounce)
    python main.py --yes            niet wachten op Enter

Drones die geen verbinding maken of niet door de controle komen, doen niet mee.
Valt een drone tijdens de vlucht uit, dan vliegt de rest door.
Ctrl+C = noodstop: alle drones landen.
"""

import argparse
import sys
import time

import config
from core.errors import explain


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--drones", nargs="+", default=None, help="bijvoorbeeld: --drones A")
    parser.add_argument("--sim", action="store_true", help="nepdrones gebruiken")
    parser.add_argument("--pattern", choices=list(config.PATTERNS), default=None)
    parser.add_argument("--time", type=float, default=None, help="maximale vliegtijd in seconden")
    parser.add_argument("--yes", action="store_true", help="niet wachten op Enter")
    args = parser.parse_args()

    unknown = [n for n in (args.drones or []) if n not in config.DRONES]
    if unknown:
        print(f"Onbekende drone: {', '.join(unknown)}. Kies uit: {', '.join(config.DRONES)}")
        return 1

    from gui.hub import Hub
    hub = Hub(sim=args.sim)

    def confirm(names):
        if args.yes:
            return True
        try:
            input(f"\nKlaar: {', '.join(names)}. Druk op Enter om op te stijgen (Ctrl+C = stoppen)...")
            return True
        except (KeyboardInterrupt, EOFError):
            return False

    try:
        if not hub.mission.start(args.time, args.pattern, args.drones, confirm):
            return 1
        while hub.mission.active or hub.mission.busy:
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\nNoodstop! Alle drones landen.")
        hub.emergency()
        while hub.mission.active or hub.mission.busy:
            try:
                time.sleep(0.2)
            except KeyboardInterrupt:
                pass
    finally:
        for d in hub.drones.values():
            if d.scf is not None:
                try:
                    d.disconnect()
                except Exception:
                    pass

    result = hub.mission.result
    if result:
        print(f"\nKlaar. Dekking {result['coverage'] * 100:.0f} %. "
              f"Alles staat in data/{result['session']} (open verslag.md)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(explain(e))
        sys.exit(1)
