# 6. Vliegen

Lees eerst hoofdstuk 2. Zorg dat je weet waar de spatiebalk zit.

## Voor de start

1. Zet de drone op de vloer, plat, met de voorkant van je af.
2. Klik rechts op **Controle voor de start**. Het paneel kijkt of:
   - de drone verbonden is en sensordata stuurt,
   - er een Flow deck op zit,
   - de accu vol genoeg is,
   - de drone recht op de grond staat,
   - er niets vlak boven de drone zit,
   - de firmware klaar is om te vliegen,
   - de radioverbinding goed genoeg is.
   Wat niet goed is, staat in rood met de oplossing erbij.

## Armen

De Crazyflie 2.1 Brushless vliegt pas als hij **gearmd** is. Armen betekent: je laat de drone weten
dat jij klaar bent en de controle hebt. Pas daarna laten de motoren zich aansturen.

- Klik op **Armen**. De knop wordt "Gearmd ✓". De drone stijgt nog niet op.
- **Ontarmen** zet de motoren weer vast.
- Klik je op Opstijgen zonder te armen, dan armt het paneel de drone eerst zelf.
- Na een noodstop of na het landen is de drone niet meer gearmd. Opstijgen armt hem dan opnieuw.

## Opstijgen

Klik op **Opstijgen** of druk op **T**. Het paneel:

1. wacht tot de drone helemaal stilstaat en zet zijn positie op nul (dit kan tot 10 seconden duren;
   in het logboek staat wat hij doet),
2. wacht na het armen nog 1 seconde,
3. stijgt rustig op naar de ingestelde hoogte (standaard 0,4 m) en blijft daar hangen.

Ziet het Flow deck op de grond te weinig (donkere of egale vloer), dan kan je docent in Admin
**Opstijgen op IMU** aanzetten. De eerste 15 cm stijgt de drone dan op zonder de camera van het Flow
deck, alleen met de IMU en de hoogtemeter. Boven 15 cm doet het Flow deck weer mee; in het logboek
staat dan "Flow deck doet weer mee". De drone kan daarbij wel meer opzij schuiven.

## Besturen

Houd een toets ingedrukt om te bewegen. Laat je los, dan blijft de drone op zijn plek hangen.

| Toets | Beweging |
| --- | --- |
| W / S | vooruit / achteruit |
| A / D | links / rechts |
| Q / E | draaien naar links / rechts |
| R / F | hoger / lager |
| T | opstijgen |
| L | landen |
| spatiebalk | noodstop: motoren direct uit |
| 1 tot 9 | andere drone kiezen (bij meerdere drones) |

Je kunt ook op de knoppen met pijltjes klikken. Met het schuifje **Snelheid** bepaal je hoe snel de
drone beweegt, en met **Maximale hoogte** hoe hoog hij mag.

"Vooruit" is de richting van de voorkant van de drone. Heb je hem gedraaid, dan draait vooruit mee.

## Met een gamecontroller

Een Xbox-controller werkt ook. Steek hem met een USB-kabel in de laptop: het paneel leest hem zelf en
binnen een paar seconden staat in het logboek "Controller verbonden via USB". De controller stuurt de
drone die in beeld is. Andere controllers werken meestal ook.

Wat elke knop en stick doet, stel je zelf in: **Instellingen**, tabblad **Controller**. Dat tabblad
zie je alleen als er een controller verbonden is. Druk op een knop of beweeg een stick, dan licht de
regel op. Kies daar wat hij doet, zet **omkeren** aan als een richting andersom voelt, en sla op.
Knoppen kunnen ook armen, ontarmen, de motoren uitzetten, hoogte vasthouden aan of uit zetten, een
andere drone kiezen, de snelheid in stappen hoger of lager zetten of een script starten en stoppen.
**Standaardwaarden** onderaan zet de indeling hieronder terug.

| Controller | Beweging |
| --- | --- |
| Linker stick omhoog / omlaag | hoger / lager |
| Linker stick links / rechts | draaien naar links / rechts |
| Rechter stick omhoog / omlaag | vooruit / achteruit |
| Rechter stick links / rechts | links / rechts |
| A | opstijgen |
| B | landen |
| X | hoogte vasthouden aan / uit |
| Y | noodstop voor alle drones |
| LB / RB | sneller / langzamer |
| Back (twee vierkantjes) | noodstop voor alle drones |
| Start (drie streepjes) | het script dat open staat in het tabblad Scripts starten, of stoppen als het al draait |
| Linker of rechter stick indrukken | motoren uit (de drone valt) |

Met **Start** draait de opgeslagen versie van het script. Is de drone verbonden met het paneel, dan
maakt het paneel die verbinding eerst los, net als bij **Uitvoeren**.

Hoe verder je de stick duwt, hoe sneller, tot de snelheid van het schuifje. Laat je los, dan blijft de
drone hangen. Een heel klein beetje uitslag telt niet mee. De grenzen hieronder gelden ook voor de
controller.

## Hoogte vasthouden

De drone meet zijn hoogte vanaf wat er onder hem ligt. Houd je je hand eronder, dan denkt hij dat hij
te laag hangt en gaat hij omhoog. Zet je boven **Motoren uit** de schakelaar **Hoogte vasthouden** aan,
dan negeert het paneel wat er onder de drone schuift: hij blijft op dezelfde hoogte. Haal je de hand
weg, dan blijft hij ook op die hoogte. Uit (standaard): hij volgt de ondergrond, zoals de firmware dat
zelf doet.

Zo werkt het: de drone meet zijn hoogte met hetzelfde sensortje dat ook je hand ziet. Het paneel let
daarom op hoe snel die meting verandert. Met Hoogte vasthouden aan stijgt en daalt de drone zelf
rustig (8 cm per seconde). Verandert de meting sneller, dan komt dat van iets eronder en schuift het
paneel het doel mee. Stuur je zelf hoger of lager, dan gaat dat in het gewone tempo.

Schuif je je hand er heel langzaam onder (langzamer dan ongeveer 15 cm per seconde), dan is dat niet
te onderscheiden van de drone die zelf beweegt. Hij stijgt dan toch een stukje mee. Met een gewone
handbeweging blijft hij op een paar centimeter na op zijn hoogte.

Na elke vlucht met Hoogte vasthouden bewaart het paneel de metingen in de map
`data/hoogte_vasthouden`. Gaat het niet goed, stuur dat bestand dan mee.

## Wat het paneel tegenhoudt

- **Obstakels**: met een Multi-ranger stopt de drone voor een muur of voorwerp. In de laatste 25 cm
  remt hij al af, en eerder naarmate hij sneller vliegt. Standaard komt hij niet dichter dan 30 cm;
  komt hij toch dichterbij, dan schuift hij vanzelf terug (standaard 0,3 m/s, bij Instellingen:
  **Wegschuiven van een obstakel**). Wegsturen van het obstakel kan altijd.
- **Hoogte**: hoger dan de maximale hoogte gaat niet. Nooit hoger dan 1,2 m.
- **Stijgsnelheid**: de drone meet zijn hoogte vanaf wat er onder hem ligt. Schuift er iets onder
  (een hand, een doos), dan gaat hij omhoog, maar niet sneller dan de **Maximale stijgsnelheid** bij
  Instellingen (standaard 0,3 m/s).
- **Andere drone**: bij meerdere drones stuurt het paneel niet naar een andere drone toe als die
  dichterbij is dan de ingestelde afstand.
- **Accu**: onder de landspanning landt de drone zelf.
- **Geen toetsen meer**: krijgt het paneel een halve seconde geen commando, dan blijft de drone
  stil hangen. Sluit je de browser, dan landt hij.

Er is geen muur op basis van waar de drone denkt dat hij is. Die schatting loopt na een tijdje weg
(zie hoofdstuk 7). Let dus zelf op waar hij vliegt.

## Landen

Klik op **Landen** of druk op **L**. De drone zakt rustig. Zodra hij op de grond staat, gaan de
motoren uit en is hij ontarmd, zodat de propellers meteen stilstaan.

## Tips voor je eerste vlucht

- Vlak boven de vloer voelt de drone alsof hij op ijs glijdt. Dat komt door de lucht die tegen de vloer
  wordt geblazen. Op 40 cm hoogte is hij rustiger.
- Een beetje wegdrijven is normaal. Stuur rustig bij, met korte tikjes.
- Draaien de motoren wel maar stijgt hij niet op, kijk dan of de propellers op de goede motoren zitten
  en vrij draaien. Haal haren of pluisjes weg.
