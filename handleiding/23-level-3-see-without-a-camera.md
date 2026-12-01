# Level 3: See Without a Camera

De drone heeft geen camera, maar wel sensoren. Je leert wat ze meten en hoe betrouwbaar dat is.

## Je hebt nodig

- [Level 2](22-level-2-first-python-flight.md) gehaald
- een drone met Flow deck en Multi-ranger
- een rolmaat of liniaal

## Doen

1. Lees [Sensoren](07-sensoren.md).
2. Draai `05_sensoren_lezen.py`. Houd een boek op 20, 50 en 100 cm voor de drone en schrijf op wat
   de sensor zegt.
3. Doe hetzelfde met een donker kledingstuk en met een spiegel of raam.
4. Kijk in het paneel naar de hoogte (de onderste balk bij **Afstanden**) terwijl je de drone met de
   hand langzaam optilt.
5. Laat de drone op de grond liggen en kijk een minuut naar de positie x en y. Schuif hem daarna
   30 cm over de vloer.

## Begrijpen

- Hoeveel centimeter zit de sensor ernaast bij 20, 50 en 100 cm?
- Welk materiaal ziet de Multi-ranger slecht? Wat betekent dat voor het vliegen?
- Vanaf welke afstand ziet de sensor niets meer?
- Waarom klopt de positie na het schuiven niet precies? (Zie "De positie loopt weg".)

## Verdiepen

Pas `05_sensoren_lezen.py` aan zodat het ook `stateEstimate.x` en `stateEstimate.y` meet (type
`float`, in meter). Schuif de drone over verschillende vloeren: tapijt, tegels, een effen tafel. Op
welke vloer klopt de afstand het best?

## Klaar als

- je een tabel hebt met echte afstand tegenover gemeten afstand
- je twee situaties kunt noemen waarin een sensor zich vergist
- je zelf een waarde aan een logscript kunt toevoegen

## Vraag het Buzz

"Hoe meet het Flow deck hoe ver de drone schuift?" of "Waarom ziet de sensor soms niets?"
