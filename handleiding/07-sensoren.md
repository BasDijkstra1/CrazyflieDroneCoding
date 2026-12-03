# 7. Sensoren

Een drone zonder camera "ziet" met sensoren. Rechts in het paneel zie je wat ze meten.

## Gyroscoop en versnellingsmeter (IMU)

Deze zitten op de drone zelf.

- De **gyroscoop** meet hoe snel de drone draait, in graden per seconde. Staat hij stil, dan is dat
  bijna nul.
- De **versnellingsmeter** meet versnelling, in g. Staat de drone stil en plat, dan meet hij ongeveer
  1 g omhoog: de zwaartekracht.

Met deze twee berekent de drone hoe scheef hij hangt: roll, pitch en yaw. Die zie je linksboven in de
3D-weergave. Kleine trillingen in de grafieken zijn normaal.

Ligt de drone stil op de grond en is hij niet gearmd, dan zet het paneel de weergave stil. Bij de
gyroscoop staat dan "ligt stil". Zo zie je geen schijnbeweging door ruis of een weglopende positie.
Pak je hem op of kantel je hem, dan volgt het beeld meteen weer.

## Flow deck: hoogte en schuiven

Het Flow deck zit onder de drone en heeft twee sensoren:

- een **afstandsmeter** die naar beneden meet: de hoogte. Dat is de balk **Onder**. Het werkt van
  ongeveer 0,2 tot 3 m.
- een kleine **camera** die volgt hoe het patroon van de vloer onder hem beweegt. Zo merkt de drone dat
  hij schuift en kan hij stil blijven hangen.

Dat werkt alleen boven een vloer met een patroon. Boven een egale, witte of glimmende vloer weet hij
niet goed of hij beweegt. Leg zo nodig een kleed of mat met een print neer.

Hoe goed het Flow deck de vloer ziet, staat bij **Onder** achter "vloer". Goed is boven 30. Op de
grond zit de camera te dicht bij de vloer om scherp te zien en valt er weinig licht onder; daarom
schommelt de positie dan. Met **Opstijgen op IMU** in Admin gebruikt de drone de camera pas vanaf
15 cm (de parameter `motion.disable` staat daaronder op 1).

Let op: de afstandsmeter meet in een kegel. Vlieg je hoog en dicht bij een muur, dan kan hij de muur
meten in plaats van de vloer.

### De positie loopt weg

De drone telt al zijn kleine bewegingen bij elkaar op om te weten waar hij is (X en Y in de 3D-weergave).
Elke kleine meetfout telt mee, dus na een paar minuten klopt die positie niet meer precies. Daarom
gebruikt het paneel de positie niet als muur. Wil je opnieuw beginnen, land dan, zet de drone op zijn
startplek en stijg opnieuw op: de positie gaat dan weer op nul.

## Multi-ranger: afstanden rondom

De Multi-ranger zit boven op de drone en meet de afstand tot het dichtstbijzijnde voorwerp in vijf
richtingen: **voor, achter, links, rechts en boven**, tot ongeveer 4 m.

![De vijf meetrichtingen van de Multi-ranger](afbeeldingen/multiranger-richtingen.svg)

In het paneel zie je per richting een balk:

| Kleur | Afstand |
| --- | --- |
| rood | dichter dan 0,4 m |
| geel | 0,4 tot 1 m |
| groen | verder dan 1 m |
| "vrij" | niets gezien binnen het bereik |

In de 3D-weergave zie je dezelfde afstanden als lijnen vanuit de drone.

## Motoren

Onder **Motoren** zie je hoe hard elke motor (M1 tot M4) draait. Bij stil hangen zijn ze ongeveer even
hoog. Wil de drone naar voren, dan gaan de achterste motoren iets harder dan de voorste.

## Zelf meer meten

Onder **Onderdelen** kun je een parameter lezen of schrijven, bijvoorbeeld `led.bitmask`, en onder
**Volgen** kun je zelf logwaarden van de drone toevoegen aan het scherm. Dat heb je nodig in level 3
(See Without a Camera).
