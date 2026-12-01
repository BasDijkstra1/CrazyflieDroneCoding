# Level 2: Your First Python Flight

Je laat de drone vliegen met een Python-script in plaats van met de toetsen.

## Je hebt nodig

- [Level 1](21-level-1-fly.md) gehaald
- het tabblad **Scripts** ([Python-scripts](08-scripts.md))

## Doen

1. Open `00_voorbeeld_zonder_drone.py` en druk op **Uitvoeren**. Kijk wat er in de console komt.
2. Maak expres een fout in de laatste regel en draai het opnieuw. Lees de foutmelding.
3. Open `02_hover_5_seconden.py`. Lees het hele script voordat je het uitvoert.
4. Voer het uit. De drone armt, stijgt op naar 0,4 m, hangt 5 seconden en landt.
5. Open `03_vierkant_vliegen.py` en pas in het blok **Pas dit aan** de ZIJDE aan naar 0.3.
   Voer het uit.

## Begrijpen

- Welke regel zorgt ervoor dat de drone armt? Wat gebeurt er als je die weghaalt?
- Waar in het script staat hoe hoog de drone vliegt?
- Waarom landt de drone vanzelf aan het eind? Kijk naar het woord `with`.
- Het paneel stopt niet voor obstakels als een script vliegt. Waarom is dat belangrijk om te weten?

## Verdiepen

Maak van het vierkant een driehoek. Je hebt `mc.turn_left(graden)` en `mc.forward(meter)` nodig.
Kopieer het script eerst, zodat het origineel blijft.

## Klaar als

- je een script kunt openen, aanpassen, uitvoeren en stoppen
- je een foutmelding kunt lezen en weet in welke regel het misging
- je eigen variant van het vierkant goed vliegt

## Vraag het Buzz

"Wat betekent `with MotionCommander(...) as mc`?" of "Mijn script geeft een fout in regel 20, wat
moet ik controleren?"
