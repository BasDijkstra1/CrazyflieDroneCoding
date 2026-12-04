# 8. Python-scripts

In het tabblad **Scripts** schrijf je Python-code die de drone bestuurt. Het is echte Python met de
bibliotheek `cflib` van Bitcraze.

## Het tabblad

- **Links** staan de scripts. Scripts met "standaard" erachter heeft je docent klaargezet.
- **In het midden** staat de editor met je code.
- **Onder** zie je de console: alles wat je script print, en foutmeldingen in rood.
- **Simuleren** start het script met een nagebootste drone. Rechts naast de console zie je de kamer van
  boven, met de drone, zijn spoor en wat de Multi-ranger meet.
- **Uitvoeren** start het script met de echte drone, **Stop** stopt het. **Noodstop** stopt het script
  en zet de motoren uit.

Pas je een standaard script aan en sla je het op, dan wordt het jouw eigen kopie (dan staat er
"aangepast"). Met **Terugzetten** krijg je het origineel terug. Een nieuw script maak je met **Nieuw**.

Een script heeft de radio nodig. Is je drone in het paneel verbonden, dan vraagt het paneel of het
die verbinding mag verbreken. Na het script verbind je weer in het tabblad Panel.

## Lessen en modus

**Rechts** in het tabblad staan de lessen. Klik op een les om te beginnen. Je loopt met **Verder** en
**Terug** onderaan door de stappen, of klikt op een stipje om naar een stap te springen. Het paneel onthoudt
waar je was. Staat er bij een stap een knop als **Open 02_hover_5_seconden.py**, dan opent die het script
in de editor. Met de knop **⇥** maak je het lessenpaneel smal.

Welke scripts en lessen je ziet en wat de editor kan, hangt af van de **modus**. Je kiest die bij
Instellingen, onder **Coderen**.

| Modus | Wat je ziet |
| --- | --- |
| Makkelijk | Alleen makkelijke scripts en lessen. Boven de editor staan bouwstenen (Vooruit, Draai links, Wacht 1 s, ...) die een regel code op je cursor zetten. Een nieuw script begint al als vluchtje. Bij een foutmelding staat er een tip met uitleg. Vóór een echte vlucht vraagt het paneel of de drone vrij staat |
| Normaal | Makkelijke en normale scripts en lessen. De editor zonder extra's |
| Expert | Alles. Naast de lessen staat een tabblad **Commando's** met het naslagwerk, en de editor toont regel en kolom van je cursor |

Scripts van jezelf en scripts die je hebt aangepast zie je in elke modus.

## Paneel en scripts: het verschil

Het tabblad Panel is om snel en veilig met de hand te vliegen. Daar houdt het paneel de drone weg van
muren en obstakels. Een script stuurt de drone zelf, zonder die bescherming: je code bepaalt alles,
dus botsen kan. Daarom eerst **Simuleren**, dan pas **Uitvoeren**.

## Simuleren

Met Simuleren vliegt je script in een kamer op het scherm. Er is geen drone of radio voor nodig. Met de
keuze naast de knop kies je een **lege kamer** of een **kamer met doos** (een doos van 40 bij 60 cm,
1,5 m voor de startplek). De kamer heeft de afmetingen uit Instellingen.

- Vliegt het script tegen een muur, de doos of het plafond, dan staat in de console **BOTSING** en
  stort de drone neer, net als in het echt.
- Vergeet je te armen, dan meldt de console dat de motoren niet draaien.
- De simulatie kent de functies die in de voorbeeldscripts staan: `MotionCommander`, `Multiranger`,
  `LogConfig` met `SyncLogger`, en de commando's van `cf.commander`. Andere functies van cflib zitten
  er niet in; die geven een foutmelding.
- Een drone in de simulatie is netter dan een echte: geen wind, geen wegdrijvend Flow deck en een
  sensor die nooit mist. Werkt het in de simulatie, test het dan nog laag en langzaam met de echte drone.

## De voorbeelden

| Script | Wat het doet | Niveau |
| --- | --- | --- |
| 00_voorbeeld_zonder_drone.py | Werkt zonder drone; laat zien hoe uitvoer en een foutmelding eruitzien | makkelijk |
| 01_batterij_lezen.py | Verbindt met drone A en leest vijf keer de accuspanning | makkelijk |
| 02_hover_5_seconden.py | Drone A stijgt op naar 0,4 m, hangt 5 seconden en landt | makkelijk |
| 03_vierkant_vliegen.py | Vliegt een vierkant en landt weer op de startplek | normaal |
| 04_rondje_vliegen.py | Vliegt een cirkel en draait daarna op de plek | normaal |
| 05_sensoren_lezen.py | Toont 10 seconden de afstanden rondom en de hoogte, zonder te vliegen | normaal |
| 06_duwen_met_je_hand.py | Schuift weg van je hand; hand boven de drone is landen | normaal |
| 07_vooruit_tot_de_muur.py | Vliegt rechtdoor tot een muur, draait om en vliegt terug | normaal |
| 08_van_a_naar_b.py | Level 5: jij schrijft hoe de drone om een obstakel heen gaat | expert |
| 09_rondkijken_radar.py | Level 6: draait een rondje en slaat de afstanden op in een CSV-bestand | expert |
| 10_op_en_neer.py | Stijgt en zakt een paar keer, zoals een lift | makkelijk |
| 11_heen_en_terug.py | Vliegt vooruit en weer terug naar de startplek | makkelijk |
| 12_draaien.py | Draait op de plek naar links en naar rechts | makkelijk |
| 13_zigzag.py | Vliegt in een zigzag vooruit | normaal |
| 14_trap_omhoog.py | Klimt in stapjes omhoog en wacht na elke trede | normaal |
| 15_python_oefenen.py | Python oefenen zonder drone: lijst, lus en functie (werkt ook in simulatie) | makkelijk |

Begin met 00, dan 01, dan 02. Bovenin elk vliegscript staat een blok "Pas dit aan" met de getallen
die je het eerst wilt veranderen, zoals hoogte en snelheid.

Let op: een script stuurt de drone zelf. De obstakelstop en de maximale hoogte van het paneel gelden
dan niet. De noodstop werkt wel. Probeer een script daarom eerst met **Simuleren**.

## Een script, regel voor regel

```python
import time

import cflib.crtp
from cflib.crazyflie import Crazyflie
from cflib.crazyflie.syncCrazyflie import SyncCrazyflie
from cflib.positioning.motion_commander import MotionCommander

import cf_script

cflib.crtp.init_drivers()          # de Crazyradio klaarzetten
URI = cf_script.uri("A")           # het radio-adres van drone A uit het paneel

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    scf.cf.platform.send_arming_request(True)   # armen: nodig bij de Brushless
    time.sleep(1.0)
    with MotionCommander(scf, default_height=0.4) as mc:   # opstijgen naar 0,4 m
        mc.forward(0.3)            # 30 cm vooruit
        time.sleep(1)
        mc.turn_left(90)           # kwart slag naar links
        time.sleep(1)
    # einde van het with-blok: de drone landt
print("Klaar")
```

- `cf_script` is een hulpje van het paneel. `cf_script.uri("A")` geeft het radio-adres van drone A,
  zodat je dat niet zelf hoeft over te typen. `cf_script.cache()` gebruikt dezelfde cache als het
  paneel, zodat verbinden snel gaat.
- Is de drone nog met het paneel verbonden, dan vraagt het paneel of het die verbinding mag sluiten.
  Een script en het paneel kunnen de Crazyradio niet tegelijk gebruiken.
- Bij de Crazyflie 2.1 Brushless moet je **armen** voordat de motoren draaien. Vergeet je dat, dan
  gebeurt er niets.
- `MotionCommander` stijgt op aan het begin van het `with`-blok en landt aan het einde.

## Fouten lezen

Een foutmelding staat in rood in de console. De laatste regel zegt wat er mis is, de regels erboven
waar. Twee die je vaak ziet:

| Melding | Betekenis |
| --- | --- |
| `NameError: name 'x' is not defined` | Je gebruikt een naam die nog geen waarde heeft. Typfout? |
| `IndentationError` | De inspringing klopt niet. Python let op spaties aan het begin van een regel |

Snap je de fout niet, kijk dan in hoofdstuk 9 of vraag het je docent.
