# Uit de Bitcraze-tutorials
Samenvatting in eigen woorden van https://www.bitcraze.io/documentation/tutorials/ . De volledige tutorials staan in het zijpaneel Handleiding. Pas dit bestand gerust aan.

## Opladen en LED's
Zet de accu erop, zet de Crazyflie aan en sluit hem met micro-USB aan. De blauwe led linksachter knippert tijdens het laden en brandt continu als de accu vol is. M2 en M3 blauw continu met M1 die twee keer per seconde rood knippert: klaar om te vliegen. M1 die langzaam knippert (elke 2 seconden): sensoren kalibreren, laat hem stil op een vlak oppervlak staan. M1 continu rood: accu bijna leeg, landen en opladen. M4 flikkert groen of rood: radioverbinding actief. M2 en M3 knipperen samen ongeveer elke seconde: bootloader. M1 vijf korte rode pulsen met pauze: zelftest mislukt.

## Vliegproblemen
Stijgt hij niet op: controleer of de propellers op de juiste armen zitten en de goede draairichting hebben. Drijft hij weg bij het opstijgen: zet de accu in het midden, controleer dat de propellers vrij draaien (geen haar of stof) en dat ze in balans zijn. Vlak boven de grond is de lucht glad (grondeffect), geef bij het opstijgen iets meer gas en neem dan terug.

## Flow deck
Het Flow deck voelt beweging in alle richtingen en houdt de drone stabiel in de lucht. Update eerst de firmware en de client. Hover werkt tussen 0,2 en 3,0 m (Flow deck v1 en Z-ranger v1 tot 1,0 m). De sensor gaat uit van een vlakke vloer en heeft moeite met een kale, egale vloer zonder patroon, en met muren of obstakels vlak naast de drone. De afstandssensor meet in een kegel en kan op grotere hoogte een muur voor de vloer aanzien. Blijft de drone te hoog hangen boven 1 m (bij oudere decks), duw hem dan omlaag of stop de hulpmodus.

## Crazyradio op Linux
De Crazyradio wordt op Linux direct herkend, maar je gebruiker heeft udev-rechten nodig. Dat regelt het installatiescript (groep plugdev). Log daarna eenmaal uit en weer in. Bij een Crazyradio 2.0: antenne erop schroeven; firmware bijwerken kan door de knop in te houden bij het insteken, dan verschijnt een schijf Crazyradio2 waar je het .uf2-bestand naartoe kopieert. Een foutmelding over een onvoltooide kopie is normaal, want de radio herstart meteen.

## Scripts met MotionCommander (cflib)
Nodig: een Flow deck, een Multi-ranger is optioneel. Maak `MotionCommander(scf, default_height=...)`, die stijgt op tot die hoogte. `up()`, `forward()`, `back()`, `turn_left()` wachten tot de beweging klaar is. `start_forward()`, `start_linear_motion(x, y, z)` blijven bewegen tot je stopt. Verlaat je het `with`-blok, dan stopt en landt de drone. Controleer eerst of het deck er zit (parameter deck.bcFlow2), houd grenzen klein genoeg voor je vliegruimte, en reken op wegdrijven van de kijkrichting met alleen een Flow deck. Ctrl+C stopt het script en laat de drone landen.

## Meerdere drones (Swarm)
Zet de adressen (URI's) van alle drones in een lijst. Drones die één Crazyradio delen moeten hetzelfde kanaal gebruiken. `Swarm(uris, factory=CachedCfFactory(...))` verbindt ze, `parallel_safe()` draait een functie op alle drones tegelijk, `sequential()` één voor één. Doe eerst een zichtcontrole (led aan), daarna `reset_estimators()` voor het opstijgen. Begin met één drone in `sequential()` voordat je naar `parallel_safe()` gaat. Met alleen een Flow deck loopt de positie na verloop van tijd uit, gebruik relatieve bewegingen voorzichtig.
