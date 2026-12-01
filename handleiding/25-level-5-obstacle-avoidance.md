# Level 5: Obstacle Avoidance: A → B

De drone moet van A naar B, ook als er iets in de weg staat. Stoppen is niet genoeg: hij moet eromheen.

## Je hebt nodig

- [Level 4](24-level-4-dont-crash.md) gehaald
- een strook van 3 meter, met halverwege een doos als obstakel
- tape om A en B op de vloer te markeren

## Doen

1. Open `08_van_a_naar_b.py` en lees het hele script. Het vliegen, meten en de veiligheid staan al
   klaar. Alleen `kies_actie()` doet nog weinig.
2. Draai het zonder iets te veranderen. De drone stopt voor de doos.
3. Schrijf in `kies_actie()` wat de drone moet doen als er iets voor hem staat.
4. Test eerst met de doos ver opzij, dan in het midden.

## Begrijpen

- Het script telt hoe ver de drone vooruit en opzij is gegaan. Hoe weet het dat zonder GPS? Hoe
  nauwkeurig is dat?
- Wat gebeurt er als links en rechts allebei vol staan?
- Waarom zit de veiligheid buiten `kies_actie()`, en niet erin?

## Verdiepen

- Laat de drone na het obstakel terug naar de middenlijn gaan (gebruik `opzij`).
- Zet een tweede obstakel neer. Werkt je code nog?
- Laat de drone bij B landen en meet hoe ver hij naast de tape staat.

## Klaar als

- de drone met de doos in het midden bij B komt zonder iets te raken
- je in je eigen woorden kunt uitleggen hoe `kies_actie()` beslist

## Vraag het Buzz

"Hoe kies ik tussen links en rechts?" of "Hoe weet de drone dat hij weer in het midden is?"
