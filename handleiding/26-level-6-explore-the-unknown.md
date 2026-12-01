# Level 6: Explore the Unknown

De drone verkent een ruimte die hij niet kent en slaat op wat hij ziet. Daarvan maak je een kaart.

## Je hebt nodig

- [Level 5](25-level-5-obstacle-avoidance.md) gehaald
- een afgezette ruimte met een paar dozen als muren
- voor de kaart: een spreadsheet of Python met matplotlib

## Doen

1. Zet de drone in het midden van de ruimte en draai `09_rondkijken_radar.py`. Hij draait één rondje
   en meet de muren.
2. Open `radar.csv` (naast het script). Elke regel is één meting: de hoek, welke sensor, de afstand
   en een x en y in meter. Welke hoek bij welke sensor hoort, zie je in de tekening bij
   [Sensoren](07-sensoren.md).
3. Maak een spreidingsdiagram van x tegen y. Herken je de ruimte?
4. Vraag je docent om **Mapping** aan te zetten. Daar vliegt het paneel zelf een verkenning en tekent
   het de kaart live ([Het Control Panel](04-het-paneel.md)).

## Begrijpen

- Het script rekent de hoek uit met de tijd en de draaisnelheid. Waarom klopt dat niet precies?
- Waarom geeft een rondje met vier sensoren meer punten dan met één?
- Wat zie je op de kaart van mapping wat je radar-kaart niet heeft, en andersom?

## Verdiepen

- Meet de echte draaihoek in plaats van hem uit te rekenen. Tip: log `stabilizer.yaw`.
- Draai op twee plekken een rondje en zet beide in één kaart. Hoe weet je waar de tweede plek is?
- Combineer met level 5: vlieg naar een open plek, kijk rond, en kies de volgende plek.

## Klaar als

- je een kaart van de ruimte hebt gemaakt van je eigen metingen
- je twee oorzaken kunt noemen waarom de kaart niet precies klopt

## Vraag het Buzz

"Hoe maak ik van een hoek en een afstand een x en y?" of "Hoe teken ik een CSV met matplotlib?"
