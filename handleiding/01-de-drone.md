# 1. De drone

Je werkt met de **Crazyflie 2.1 Brushless** van Bitcraze. Het is een kleine drone van ongeveer 35 gram
die je met Python kunt programmeren.

## Wat zit er in de doos

- de drone zelf (het printplaatje met processor, radio en sensoren)
- 4 motoren
- propellers: 5 die met de klok mee draaien (CW) en 5 die tegen de klok in draaien (CCW), 3 van elk
  zijn reserve
- pootjes en propellerbeschermers
- een LiPo-accu van 350 mAh met een houder
- schroefjes, een schroevendraaier, een propellertool en een micro-USB-kabel

## Waar is voor

Het kleine bultje van de antenne zit aan de **voorkant**. Aan de **achterkant** zitten twee blauwe
lampjes. Zet de drone voor het vliegen altijd zo neer dat de voorkant van je af wijst: dan doet
"vooruit" op het scherm ook echt vooruit.

## De vier motoren

Van boven gezien, met de voorkant van je af:

![De drone van boven: voorkant, M1 tot M4 en de lampjes](afbeeldingen/drone-bovenaanzicht.svg)

| Motor | Plek |
| --- | --- |
| M1 | rechtsvoor |
| M2 | rechtsachter |
| M3 | linksachter |
| M4 | linksvoor |

M4 en M1 zitten dus voor, M2 en M3 achter. In het paneel zie je dezelfde nummers bij de motorbalkjes
en in de 3D-weergave.

## Propellers

Er zijn twee soorten propellers:

- **CW** (met de klok mee), gemerkt met 55-35R
- **CCW** (tegen de klok in), gemerkt met 55-35

Naast elke motor staat op de printplaat een pijltje dat de draairichting aangeeft. Zet op elke motor
de propeller die bij die richting hoort, met de bolle kant naar boven. Een verkeerde propeller is de
meest voorkomende reden dat een drone wel draait maar niet opstijgt.

## Decks: uitbreidingen

Een deck is een klein extra printplaatje dat je op of onder de drone klikt. In deze cursus gebruik je:

| Deck | Waar | Wat het doet |
| --- | --- | --- |
| Flow deck v2 | onderkant | meet hoe hoog de drone is (0,2 tot 3 m) en of hij over de vloer schuift, met een kleine camera die naar de vloer kijkt |
| Multi-ranger | bovenkant | meet de afstand tot het dichtstbijzijnde voorwerp voor, achter, links, rechts en boven, tot ongeveer 4 m |
| Color LED deck | bovenkant | een felle gekleurde LED onder een ronde lichtkap, zodat je de drone goed ziet |

Welke decks er op jouw drone zitten, leest het paneel zelf uit bij het verbinden. Je ziet ze als
labels op de kaart van je drone en op de 3D-drone in het midden van het scherm.

Zonder Flow deck weet de drone niet waar hij is en kan hij niet zelf stil blijven hangen. Het paneel
laat hem dan niet opstijgen; verbinden en de motortest kunnen wel.

De Multi-ranger meet alleen afstanden. De drone ontwijkt uit zichzelf niets. Het Control Panel
gebruikt de metingen wel: tijdens het vliegen met de hand stuurt het niet verder naar een obstakel toe
dan de ingestelde afstand (zie hoofdstuk 6).

## In het kort

| | |
| --- | --- |
| Gewicht | ongeveer 34 g met pootjes, 37 g met beschermers |
| Vliegtijd | ongeveer 10 minuten met de standaard accu |
| Laden | ongeveer 60 minuten |
| Motoren | 4 brushless motoren, samen veel sterker dan de oudere Crazyflie |
| Sensoren aan boord | gyroscoop en versnellingsmeter (IMU), luchtdruksensor |
| Radio | Crazyradio-dongel aan de laptop, op 2,4 GHz |

Omdat de motoren van deze Crazyflie sterk zijn, is hij minder onschuldig dan hij eruitziet. Lees
hoofdstuk 2 voordat je gaat vliegen.
