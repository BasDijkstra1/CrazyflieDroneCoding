# Sensoren en decks

## Flow deck v2
Meet de hoogte en de beweging boven de vloer. Zonder Flow deck weet de drone zijn positie niet. Een vloer zonder structuur (bijvoorbeeld een effen glanzende vloer) geeft slechte metingen.

## Drone drijft weg of verliest zijn positie
De positie komt uit de Kalman-schatter van de drone: gyroscoop en versnellingsmeter, plus het Flow deck dat beweging over de vloer ziet. Met alleen de gyroscoop kan een positie niet, want die meet draaisnelheid. Het paneel wacht voor het opstijgen tot de drone stilstaat en zijn positie rustig is. Helpt dat niet: kies een vloer met een patroon (niet effen of glanzend), zorg voor genoeg licht, vlieg tussen 0,2 en 3 m en maak de lens van het Flow deck schoon.

## Multi-ranger deck
Meet afstanden naar voren, achteren, links, rechts en omhoog. Afstanden zijn in millimeters, 8000 betekent dat er niets gezien is. Het paneel toont ze onder Afstanden.

## Andere decks
Het paneel herkent welke decks er op de drone zitten en toont ze als labels. Per deck is er een testknop: buzzer, LED-ring, AI-deck (camera via wifi), micro-SD, Flow en Z-ranger. Onder Logwaarden volgen kun je andere sensorwaarden live bekijken.
