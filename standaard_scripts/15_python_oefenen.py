"""Python oefenen zonder drone: een lijst, een lus en een eigen functie.
Pas de getallen aan en druk op Start. Dit script werkt ook in simulatie.
Niveau: makkelijk."""
import time

# ---- Pas dit aan ----
ZIJDEN = [0.3, 0.5, 0.8]   # lengtes in meters waarvoor je de omtrek wilt weten
# ---------------------


def omtrek_vierkant(zijde):
    """Een vierkant heeft vier gelijke zijden."""
    return 4 * zijde


for zijde in ZIJDEN:
    print(f"Een vierkant met zijde {zijde} m vliegt {omtrek_vierkant(zijde):.1f} m")
    time.sleep(0.5)

totaal = sum(omtrek_vierkant(z) for z in ZIJDEN)
print(f"Samen: {totaal:.1f} m. Bij 0,2 m/s duurt dat {totaal / 0.2:.0f} seconden")
