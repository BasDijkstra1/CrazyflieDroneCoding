"""
Hulpfuncties voor de sensoren: positie (Flow deck) en afstanden (Multi-ranger deck).
Het uitlezen zelf gebeurt in drivers/.
"""

import math

RANGE_NAMES = ["front", "back", "left", "right", "up"]


def mm_to_m(value):
    """De Multi-ranger geeft 8000 of meer als hij niets ziet."""
    if value >= 8000:
        return None
    return value / 1000.0


def to_world(lx, ly, lyaw, start, start_yaw):
    """
    Elke drone begint op (0, 0) in zijn eigen assenstelsel.
    Hier wordt dat omgerekend naar het gezamenlijke assenstelsel van de kamer.
    """
    a = math.radians(start_yaw)
    wx = start[0] + math.cos(a) * lx - math.sin(a) * ly
    wy = start[1] + math.sin(a) * lx + math.cos(a) * ly
    return wx, wy, lyaw + start_yaw


# supervisor.info: bitveld van de firmware dat zegt of de drone mag vliegen.
SUPERVISOR_BITS = ["can_be_armed", "armed", "auto_arm", "can_fly", "flying",
                   "tumbled", "locked", "crashed"]


def decode_supervisor(value):
    """Van getal naar {naam: True/False}. None als de firmware het niet meestuurt."""
    if value is None:
        return None
    value = int(value)
    return {name: bool(value >> i & 1) for i, name in enumerate(SUPERVISOR_BITS)}


def supervisor_text(sv):
    """Korte omschrijving van de toestand, voor in de interface."""
    if sv is None:
        return "onbekend"
    if sv["locked"]:
        return "vergrendeld"
    if sv["crashed"]:
        return "gecrasht"
    if sv["tumbled"]:
        return "ligt scheef"
    if sv["flying"]:
        return "vliegt"
    if sv["armed"]:
        return "gearmd, klaar"
    if sv["can_be_armed"]:
        return "klaar om te armen"
    if sv["can_fly"]:
        return "klaar"
    return "controle niet gehaald"


def supervisor_problem(sv):
    """Uitleg + oplossing als de firmware vliegen tegenhoudt, anders None."""
    if sv is None:
        return None
    if sv["locked"]:
        return ("De firmware is vergrendeld na een noodstop of crash. Zet de drone uit en "
                "weer aan (knopje), dan is hij weer vrij")
    if sv["crashed"]:
        return ("De firmware denkt dat de drone gecrasht is. Zet hem recht neer. Lukt het "
                "dan nog niet, zet hem uit en weer aan")
    if sv["tumbled"]:
        return "De drone ligt scheef of op zijn kop. Zet hem plat en recht neer"
    # Na het armen zet de firmware "kan gearmd worden" uit: dat is dan geen fout.
    if not sv["can_be_armed"] and not (sv["armed"] or sv["can_fly"] or sv["flying"]):
        return ("De firmware-controle is niet gehaald, bijvoorbeeld door een deckfout. "
                "Controleer of de decks goed vastzitten en zet de drone uit en aan")
    return None
