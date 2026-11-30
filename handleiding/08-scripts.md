# 8. Python-scripts

In het tabblad **Scripts** schrijf je Python-code die de drone bestuurt. Het is echte Python met de
bibliotheek `cflib` van Bitcraze.

## Het tabblad

- **Links** staan de scripts. Scripts met "standaard" erachter heeft je docent klaargezet.
- **In het midden** staat de editor met je code.
- **Onder** zie je de console: alles wat je script print, en foutmeldingen in rood.
- **Uitvoeren** start het script, **Stop** stopt het. **Noodstop** stopt het script en zet de motoren uit.

Pas je een standaard script aan en sla je het op, dan wordt het jouw eigen kopie (dan staat er
"aangepast"). Met **Terugzetten** krijg je het origineel terug. Een nieuw script maak je met **Nieuw**.

Een script heeft de radio nodig. Is je drone in het paneel verbonden, dan vraagt het paneel of het
die verbinding mag verbreken. Na het script verbind je weer in het tabblad Panel.

## De voorbeelden

| Script | Wat het doet |
| --- | --- |
| 00_voorbeeld_zonder_drone.py | Werkt zonder drone; laat zien hoe uitvoer en een foutmelding eruitzien |
| 01_batterij_lezen.py | Verbindt met drone A en leest vijf keer de accuspanning |
| 02_hover_5_seconden.py | Drone A stijgt op naar 0,4 m, hangt 5 seconden en landt |

Begin met 00, dan 01, dan 02.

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

with SyncCrazyflie(URI, cf=Crazyflie(rw_cache="./cache")) as scf:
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
  zodat je dat niet zelf hoeft over te typen.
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

Snap je de fout niet, vraag het dan aan Buzz. Buzz kijkt mee met je script en de console.
