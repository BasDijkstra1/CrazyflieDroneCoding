---
titel: Je eerste vlucht met code
niveau: makkelijk
samenvatting: De drone laten opstijgen, even hangen en landen, eerst in de simulatie.
---
Nu laat je de drone vliegen met een script. Je begint met **Simuleren**: dat gebruikt een nagebootste drone op het scherm. Er kan niets kapot.

## Open het script
@open 02_hover_5_seconden.py

Kijk naar het stuk met `MotionCommander(scf, default_height=0.4)`. Alles wat daaronder gebeurt, doet de drone in de lucht. Als dat blok klaar is, landt hij vanzelf.

## Simuleer het
Druk op **Simuleren**. Rechtsonder verschijnt een bovenaanzicht van de kamer. Je ziet de drone opstijgen, hangen en landen. In de console staat wat er gebeurt.

## Vlieg echt
Doe dit pas als de simulatie goed ging:

1. Zet de drone plat op de grond, met minstens 1 x 1 meter vrije ruimte om hem heen.
2. Controleer in het tabblad **Panel** dat de drone is verbonden.
3. Druk op **Uitvoeren**.

De **Noodstop** (onder de console, of rechtsboven) zet direct alle motoren uit. Een script heeft geen bescherming van het paneel: botsen kan.

## Pas de hoogte aan
Verander `0.4` naar `0.6` bij `default_height`. Simuleer, en vlieg daarna echt. Blijf onder 1,2 meter.

Hoe lang hangt hij stil? Dat bepaalt `time.sleep(5)`. Maak er `time.sleep(2)` van.
