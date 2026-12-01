"""
Foutmeldingen in gewone taal, met erbij wat je kunt doen.

explain(fout) geeft een zin terug die je aan de gebruiker laat zien.
Nieuwe meldingen voeg je toe aan HINTS: (stukje tekst uit de fout, uitleg).
"""

HINTS = [
    ("Too many packets lost",
     "De drone antwoordt niet. Staat hij aan? Klopt het radio-adres in Instellingen? "
     "Zet hem anders uit en weer aan."),
    ("Cannot find a Crazyradio",
     "Geen Crazyradio gevonden. Steek de Crazyradio in de pc. Op Windows heeft hij de "
     "juiste driver nodig (Zadig, zie README)."),
    ("No such device",
     "Geen Crazyradio gevonden. Steek de Crazyradio in de pc en probeer opnieuw."),
    ("Access denied",
     "Windows geeft geen toegang tot de Crazyradio. Sluit de cfclient en andere scripts "
     "die de radio gebruiken, of installeer de driver opnieuw met Zadig."),
    ("Resource busy",
     "De Crazyradio is in gebruik door een ander programma (bijvoorbeeld de cfclient of een "
     "script). Sluit dat programma en probeer opnieuw."),
    ("LIBUSB_ERROR",
     "Probleem met de USB-verbinding van de Crazyradio. Steek hem in een andere USB-poort "
     "en sluit de cfclient."),
    ("Flow deck", "Het Flow deck wordt niet gezien. Controleer of het goed onder de drone zit "
     "(pinnetjes recht) en zet de drone uit en aan."),
    ("Multi-ranger", "Het Multi-ranger deck wordt niet gezien. Controleer of het goed op de "
     "drone zit en zet de drone uit en aan."),
    ("not in param TOC", "Deze parameter bestaat niet op deze drone. Controleer de naam."),
    ("not in the TOC", "Deze parameter bestaat niet op deze drone. Controleer de naam."),
    ("Invalid URI", "Het radio-adres klopt niet. Het moet er zo uitzien: "
     "radio://0/80/2M/E7E7E7E701"),
    ("No module named 'cflib'",
     "cflib is niet geïnstalleerd. Start via start.bat, of typ: python -m pip install -r requirements.txt"),
    ("No module named", "Er mist een Python-pakket. Start via start.bat, of typ: "
     "python -m pip install -r requirements.txt"),
    ("Address already in use", "De interface draait al (of een ander programma gebruikt "
     "poort 8080). Sluit het andere venster of start met --port 8081."),
    ("Permission denied", "Geen toegang tot een bestand. Staat het open in een ander "
     "programma, zoals Excel? Sluit het en probeer opnieuw."),
    ("Geen metingen", "Er zijn geen metingen opgeslagen. Is de drone wel opgestegen?"),
]


def explain(error):
    text = str(error) or type(error).__name__
    for needle, hint in HINTS:
        if needle.lower() in text.lower() or needle in type(error).__name__:
            return hint
    return f"Er ging iets mis: {text}"
