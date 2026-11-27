"""
Decks: welke uitbreidingen op een drone zitten en hoe je ze test.

De firmware heeft per deck een parameter deck.bcXXX die 1 is als het deck erop zit.
De app leest die bij het verbinden uit. Elk deck dat de firmware kent wordt dus
herkend, ook als het hieronder niet staat (dan met zijn technische naam).

Een test voor een nieuw deck toevoegen: zet hem in DECKS en schrijf de test in
gui/drone_link.py (functie deck_test).
"""

# naam van de parameter -> (label, groep met parameters, soort test)
DECKS = {
    "bcFlow2": ("Flow deck v2", "motion", "lift"),
    "bcFlow": ("Flow deck v1", "motion", "lift"),
    "bcZRanger2": ("Z-ranger v2", None, "lift"),
    "bcZRanger": ("Z-ranger", None, "lift"),
    "bcMultiranger": ("Multi-ranger", None, "hand"),
    "bcBuzzer": ("Buzzer deck", "sound", "buzzer"),
    "bcLedRing": ("LED-ring deck", "ring", "ring"),
    "bcColorLedBot": ("Color LED deck (onder)", "colorLedBot", None),
    "bcColorLedTop": ("Color LED deck (boven)", "colorLedTop", None),
    "bcAI": ("AI-deck", "aideck", "camera"),
    "bcUSD": ("Micro SD deck", "usd", "usd"),
    "bcLighthouse4": ("Lighthouse deck", "lighthouse", None),
    "bcLoco": ("Loco positioning deck", "loco", None),
    "bcActiveMarker": ("Active marker deck", "activeMarker", "marker"),
    "bcCPPM": ("CPPM (afstandsbediening)", None, None),
    "bcGTGPS": ("GPS deck", None, None),
    "bcOA": ("Obstacle avoidance deck", None, None),
    "bcServo": ("Servo deck", None, None),
    "bcFlapperDeck": ("Flapper deck", None, None),
    "bcLoadcell": ("Loadcell deck", None, None),
    "bcACS37800": ("Stroommeter deck", None, None),
    "bcCam": ("Camera deck", None, None),
}

# Decks waarmee de drone zijn eigen positie weet en dus zelf kan blijven hangen.
POSITION_DECKS = {"bcFlow2", "bcFlow", "bcLighthouse4", "bcLoco"}
# Nodig om een kamer in kaart te brengen.
MAPPING_DECKS = {"bcMultiranger"}

BUZZER_EFFECTS = {
    0: "Uit", 1: "Fabriekstest", 2: "USB aangesloten", 3: "USB losgemaakt",
    4: "Opladen klaar", 5: "Accu bijna leeg", 6: "Opstarten", 7: "Gekalibreerd",
    8: "Afstand langzaam", 9: "Afstand snel", 10: "Imperial March", 11: "Vaste toon (freq)",
    12: "Sirene", 13: "Kantelen = geluid",
}
RING_EFFECTS = {
    0: "Uit", 1: "Witte spinner", 2: "Kleur spinner", 3: "Kantelen", 4: "Helderheid",
    5: "Kleur spinner 2", 6: "Dubbele spinner", 7: "Vaste kleur", 8: "Fabriekstest",
    9: "Accu", 10: "Bootlichten", 11: "Alarm", 12: "Zwaartekracht", 14: "Kleur faden",
    15: "Signaalsterkte", 16: "Positiestatus", 18: "Lighthouse",
}
TESTS = {
    "lift": "Til de drone langzaam op tot ongeveer 30 cm en zet hem weer neer",
    "hand": "Houd je hand voor elke sensor: voor, achter, links, rechts en boven",
    "buzzer": "Speelt het opstartdeuntje. Hoor je het?",
    "ring": "Rood, groen, blauw, wit en dan de koplampen. Zie je ze alle vijf?",
    "camera": "Laat het camerabeeld zien via wifi (verbind de pc met de wifi van het AI-deck)",
    "usd": "Controleert of de SD-kaart klaar is om te loggen",
    "marker": "Zet de LED's van het marker deck een paar seconden aan",
}


def label(param):
    """'bcBuzzer' -> 'Buzzer deck'. Onbekende decks krijgen hun technische naam."""
    if param in DECKS:
        return DECKS[param][0]
    return param[2:] + " deck" if param.startswith("bc") else param


def describe(present):
    """Lijst met info per gevonden deck, voor de interface."""
    out = []
    for param in present:
        name, group, test = DECKS.get(param, (label(param), None, None))
        out.append({"id": param, "label": name, "group": group, "test": test,
                    "how": TESTS.get(test, "")})
    return out


def can_hover(present):
    return bool(set(present) & POSITION_DECKS)


def can_map(present):
    return can_hover(present) and MAPPING_DECKS <= set(present)
