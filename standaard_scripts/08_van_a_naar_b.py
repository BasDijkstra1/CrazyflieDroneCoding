"""Level 5: van A naar B. Drone A moet een stuk vooruit, ook als er iets in de weg staat.
Het vliegen, de veiligheid en het meten staan klaar. Jij schrijft de keuze in kies_actie().
Zonder jouw code vliegt hij rechtdoor en stopt hij voor het eerste obstakel. Multi-ranger nodig.
Niveau: expert."""
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander
from cflib.utils.multiranger import Multiranger

import cf_script

# ---- Pas dit aan ----
HOOGTE = 0.4      # m
DOEL = 2.0        # m, zo ver moet de drone vooruit (punt B)
SNELHEID = 0.2    # m/s
VEILIG = 0.3      # m, dichterbij dan dit stopt hij altijd, wat je code ook zegt
MAX_TIJD = 40     # s, daarna landt hij vanzelf
# ---------------------


def kies_actie(voor, links, rechts):
    """
    Krijgt de afstanden in meter (None = niets te zien) en geeft terug wat de drone nu doet:
    "vooruit", "links", "rechts" of "stop".
    Opdracht: laat de drone om een obstakel heen gaan in plaats van te stoppen.
    Tip: kijk welke kant de meeste ruimte heeft.
    """
    if voor is not None and voor < 0.6:
        return "stop"
    return "vooruit"


cf_script.stop_if_sim()
cflib.crtp.init_drivers()
URI = cf_script.uri("A")
STAP = 0.1   # s per ronde

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    print("Armen...")
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
    with MotionCommander(scf, default_height=HOOGTE) as mc, Multiranger(scf) as ranger:
        time.sleep(1)
        vooruit = 0.0     # zoveel meter zijn we al richting B
        opzij = 0.0       # zoveel meter naar links (+) of rechts (-) uitgeweken
        start = time.time()
        while vooruit < DOEL and time.time() - start < MAX_TIJD:
            actie = kies_actie(ranger.front, ranger.left, ranger.right)
            vx = vy = 0.0
            if actie == "vooruit":
                vx = SNELHEID
            elif actie == "links":
                vy = SNELHEID
            elif actie == "rechts":
                vy = -SNELHEID
            elif actie == "stop":
                print("Gestopt door kies_actie()")
                break
            # Veiligheid: nooit tegen iets aan, wat kies_actie() ook zegt
            if vx > 0 and ranger.front is not None and ranger.front < VEILIG:
                vx = 0.0
            if vy > 0 and ranger.left is not None and ranger.left < VEILIG:
                vy = 0.0
            if vy < 0 and ranger.right is not None and ranger.right < VEILIG:
                vy = 0.0
            mc.start_linear_motion(vx, vy, 0)
            time.sleep(STAP)
            vooruit += vx * STAP
            opzij += vy * STAP
        mc.stop()
        print(f"Vooruit {vooruit:.2f} m van de {DOEL} m, opzij {opzij:+.2f} m")
        print("Bij B!" if vooruit >= DOEL else "B niet gehaald")
        time.sleep(1)
        print("Landen...")
print("Klaar")
