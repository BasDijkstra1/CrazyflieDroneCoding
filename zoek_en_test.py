"""
Zoekt naar drones, verbindt met alle gevonden drones en doet een motortest.
Makkelijker: dubbelklik zoek_en_test.bat

    python zoek_en_test.py          echte drones
    python zoek_en_test.py --sim    nepdrones
    python zoek_en_test.py --geen-motortest   alleen zoeken, verbinden en controleren

De motoren draaien één voor één kort op laag vermogen. Zet de drones plat neer en
houd je handen weg van de propellers.
"""

import argparse
import sys

from core.errors import explain


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim", action="store_true")
    parser.add_argument("--geen-motortest", action="store_true")
    args = parser.parse_args()

    from gui.hub import Hub
    hub = Hub(sim=args.sim, echo=False)

    print("Zoeken naar drones...")
    found = hub.scan()
    for f in found:
        print(f"  {f['uri']:32s} {f['name'] or 'nieuw, nog niet in de instellingen'}")
    if not found:
        print("Geen drones gevonden. Staan ze aan en zit de Crazyradio in de pc?")
        return 1
    names = [f["name"] for f in found if f["name"]]
    missing = [n for n in hub.drones if n not in names]
    if missing:
        print(f"Niet gevonden: {', '.join(missing)}. Staat hij aan en klopt het adres in de instellingen?")
    if not names:
        print("Geen van de gevonden drones staat in de instellingen. Voeg ze toe via de interface.")
        return 1

    print(f"\nVerbinden met {', '.join(names)}...")
    for n in names:
        d = hub.drones[n]
        print(f"  {n}: {'verbonden' if d.connect(quiet=True) else 'verbinden mislukt'}")

    ready = [hub.drones[n] for n in names if hub.drones[n].status == "connected"]
    import time
    time.sleep(1.0)
    print("\nControle voor de start:")
    for d in ready:
        ok, items = d.preflight(log=False)
        print(f"  {d.name}: {'in orde' if ok else 'NIET in orde'}")
        for i in items:
            print(f"     {'ok' if i['ok'] else 'X '} {i['text']}")

    results = {}
    if not args.geen_motortest and ready:
        try:
            input("\nDe motoren gaan één voor één kort draaien. Propellers vrij? Druk op Enter (Ctrl+C = overslaan)...")
            for d in ready:
                print(f"  {d.name}: motortest...")
                results[d.name] = d.motor_test()
                for m in d.motor_result["motors"]:
                    print(f"     motor {m['motor']}: {'kreeg vermogen' if m['ok'] else 'GEEN vermogen'}")
        except (KeyboardInterrupt, EOFError):
            print("\nMotortest overgeslagen")

    for d in hub.drones.values():
        if d.scf is not None:
            d.disconnect()

    print("\nKlaar.")
    for n, ok in results.items():
        print(f"  {n}: motoren {'in orde' if ok else 'NIET in orde'}")
    print("Kijk ook zelf: draaide elke motor, en in de goede volgorde (1, 2, 3, 4)?")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        print(explain(e))
        sys.exit(1)
