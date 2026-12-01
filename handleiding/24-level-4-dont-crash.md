# Level 4: Don't Crash

Je laat de drone zelf beslissen op basis van wat de sensoren zien: doorvliegen of stoppen.

## Je hebt nodig

- [Level 3](23-level-3-see-without-a-camera.md) gehaald
- een drone met Multi-ranger
- een muur of een grote doos als obstakel

## Doen

1. Draai `06_duwen_met_je_hand.py`. Duw de drone met je hand door de ruimte en laat hem landen met
   je hand erboven.
2. Lees in het script het stuk met `if dichtbij(...)`. Wat doet de drone bij elke kant?
3. Draai `07_vooruit_tot_de_muur.py` met de drone 2 meter voor een muur.
4. Zet STOP_BIJ op 0.8 en daarna op 0.3. Wat verandert er?

## Begrijpen

- Een `if` kiest tussen twee dingen. Welke twee in `07_vooruit_tot_de_muur.py`?
- Waarom staat er een MAX_TIJD in het script?
- De drone stopt soms iets later dan STOP_BIJ. Hoe komt dat? Denk aan snelheid en hoe vaak de
  sensor meet.

## Verdiepen

Pas `07_vooruit_tot_de_muur.py` aan:

- laat hem langzamer gaan als de muur dichterbij komt, in plaats van in één keer te stoppen
- laat hem ook stoppen als er iets van opzij te dichtbij komt
- laat hem landen als je je hand boven hem houdt, net als in script 06

## Klaar als

- de drone zelf stopt voor de muur, op de afstand die jij kiest
- je kunt uitleggen wat er gebeurt als de sensor niets ziet (`None`)
- minstens één van de uitbreidingen werkt

## Vraag het Buzz

"Hoe laat ik de drone afremmen in plaats van meteen stoppen?" Buzz geeft je een hint, niet de code.
