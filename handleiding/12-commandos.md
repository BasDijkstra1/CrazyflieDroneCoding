# Commando's voor scripts

Een overzicht van wat je in je scripts kunt gebruiken. Dit is het naslagwerk dat in de modus Expert naast
de editor staat. De commando's komen uit de bibliotheek `cflib` van Bitcraze, plus een paar hulpfuncties
van het paneel (`cf_script`).

## Hulpfuncties van het paneel

| Functie | Wat het doet |
| --- | --- |
| `cf_script.uri("A")` | Het radio-adres van drone A uit de instellingen van het paneel |
| `cf_script.drones()` | Alle drones uit de instellingen: `{"A": "radio://...", ...}` |
| `cf_script.cache()` | Map voor de cache van cflib (sneller verbinden) |
| `cf_script.stop_if_sim()` | Stopt het script netjes als het paneel zelf in simulatie draait en er geen echte drone is |
| `cf_script.simulated()` | `True` als het paneel in simulatie draait |

## Verbinden en armen

```
cflib.crtp.init_drivers()
with SyncCrazyflie(URI, cf=Crazyflie(rw_cache=cf_script.cache())) as scf:
    scf.cf.platform.send_arming_request(True)
    time.sleep(1.0)
```

De Crazyflie 2.1 Brushless vliegt pas als hij gearmd is. Laat die twee regels staan.

## MotionCommander

Opstijgen gebeurt aan het begin van het `with`-blok, landen aan het einde.

```
with MotionCommander(scf, default_height=0.4) as mc:
    mc.forward(0.3)
```

| Commando | Wat het doet |
| --- | --- |
| `mc.forward(d)`, `mc.back(d)` | `d` meter vooruit of achteruit |
| `mc.left(d)`, `mc.right(d)` | `d` meter naar links of rechts |
| `mc.up(d)`, `mc.down(d)` | `d` meter omhoog of omlaag |
| `mc.turn_left(graden)`, `mc.turn_right(graden)` | Draaien op de plek |
| `mc.circle_left(straal)`, `mc.circle_right(straal)` | Een cirkel vliegen |
| `mc.move_distance(x, y, z)` | Een verplaatsing in één keer |
| `mc.start_forward(v)` en de andere `start_...` | Blijven bewegen met snelheid `v` tot je `mc.stop()` doet |
| `mc.start_linear_motion(vx, vy, vz)` | Bewegen in alle richtingen tegelijk |
| `mc.stop()` | Stoppen met bewegen en blijven hangen |

Elk commando met een afstand heeft ook `velocity=`, de snelheid in m/s. Houd die tussen 0,1 en 0,3.

## Multiranger

```
with MotionCommander(scf) as mc, Multiranger(scf) as ranger:
    if ranger.front is not None and ranger.front < 0.5:
        mc.stop()
```

| Eigenschap | Betekenis |
| --- | --- |
| `ranger.front`, `.back`, `.left`, `.right`, `.up` | Afstand in meters, of `None` als hij niets ziet |

## Meten met LogConfig

```
cfg = LogConfig(name="Batterij", period_in_ms=200)
cfg.add_variable("pm.vbat", "float")
with SyncLogger(scf, cfg) as logger:
    for tijdstip, data, naam in logger:
        print(data["pm.vbat"])
```

Handige namen: `pm.vbat` (accu), `range.front` (mm), `range.zrange` (hoogte in mm), `stateEstimate.x`, `.y`, `.z`.

## Wat de simulatie kent

De simulatie kent `MotionCommander`, `Multiranger`, `LogConfig` met `SyncLogger`, en de commando's van
`cf.commander`. Andere functies van cflib geven in de simulatie een foutmelding. Meer in
[hoofdstuk 8](08-scripts.md#simuleren).

## Regels voor veilig coderen

- Houd de hoogte onder 1,2 m en de snelheid tussen 0,1 en 0,3 m/s.
- Een script heeft de bescherming van het paneel niet: botsen kan. Simuleer eerst.
- De **Noodstop** werkt altijd.
